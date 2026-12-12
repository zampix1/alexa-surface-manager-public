"""Exercise the real HA boundary using local HA stubs and synthetic devices."""

import copy
import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from test_c3_confirm_gating import fa

bridge = importlib.import_module("alexa_surface_manager.master_control_ha")
MASTER, POWER, FEATURE = "light.fixture_master", "switch.fixture_power", "light.fixture_bulb"


def policy(**changes):
    binding = {"master_entity": MASTER, "power_entities": [POWER], "feature_entities": [FEATURE],
               "supported_features": ["brightness", "color", "color_temperature"], **changes}
    return {"semantic_devices": {"fixture": binding}}


class Node:
    def __init__(self):
        self.node_id = 17
        self.available = True
        self.endpoints = {1: NS(endpoint_id=1)}
        self.values = {}

    def update_attribute(self, path, value):
        self.values[path] = value


class Client:
    def __init__(self, node):
        self.node = node
        self.server_info = NS()
        self.events = []
        self.read_attribute = AsyncMock()

    def get_node(self, node_id):
        return self.node

    def _signal_event(self, event, data=None, node_id=None, attribute_path=None):
        self.events.append((event, data, node_id, attribute_path, dict(self.node.values)))


def resolved_port(*, unique_id="fixture-device-1-MatterLight-6-0", platform="matter", same_node=True):
    node = Node()
    client = Client(node)
    entity = NS(platform=platform, config_entry_id="fixture-entry", device_id="fixture-device", unique_id=unique_id)
    registry = NS(async_get=lambda entity_id: entity)
    entry = NS(runtime_data=NS(adapter=NS(matter_client=client)))
    hass = NS(config_entries=NS(async_get_entry=lambda entry_id: entry),
              states=NS(get=lambda entity_id: NS(state="on", attributes={"supported_color_modes": ["hs", "color_temp"]})),
              services=NS(async_call=AsyncMock()))
    er = importlib.import_module("homeassistant.helpers.entity_registry")
    matter = types.ModuleType("homeassistant.components.matter")
    helpers = types.ModuleType("homeassistant.components.matter.helpers")
    helpers.get_device_id = lambda server_info, endpoint: "fixture-device"
    helpers.node_from_ha_device_id = lambda hass, device_id: node if same_node else Node()
    models = types.ModuleType("matter_server.common.models")
    models.EventType = NS(ATTRIBUTE_UPDATED="attribute_updated")
    modules = {"homeassistant.components.matter": matter,
               "homeassistant.components.matter.helpers": helpers,
               "matter_server": types.ModuleType("matter_server"),
               "matter_server.common": types.ModuleType("matter_server.common"),
               "matter_server.common.models": models}
    with patch.dict(sys.modules, modules), patch.object(er, "async_get", return_value=registry):
        port = bridge.HAMasterPort(hass, "fixture-context", FEATURE)
    return port, client, node, hass


class MasterBindingTest(unittest.TestCase):
    def test_only_exact_declared_pair_is_accepted(self):
        self.assertEqual(bridge.declared_binding(policy(), MASTER, POWER, FEATURE)["master_entity"], MASTER)
        for data in (policy(power_entities=[POWER, "switch.fixture_extra"]),
                     policy(feature_entities=["light.fixture_other"]), {},
                     policy(master_entity="light.fixture_other")):
            with self.subTest(data=data), self.assertRaises(ValueError):
                bridge.declared_binding(data, MASTER, POWER, FEATURE)

    def test_duplicate_master_entries_are_rejected_even_if_identical(self):
        data = policy()
        data["semantic_devices"]["duplicate"] = copy.deepcopy(data["semantic_devices"]["fixture"])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            bridge.declared_binding(data, MASTER, POWER, FEATURE)

    def test_resolver_rejects_foreign_node_endpoint_and_platform(self):
        for values in ({"same_node": False}, {"unique_id": "fixture-device-2-MatterLight-6-0"},
                       {"platform": "template"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                resolved_port(**values)


class MasterMatterPortTest(unittest.IsolatedAsyncioTestCase):
    async def test_fresh_read_is_atomic_before_every_native_notification(self):
        port, client, node, _ = resolved_port()
        expected = {"1/768/8": 0, "1/768/7": 370, "1/768/0": 0, "1/768/1": 254}
        client.read_attribute.return_value = expected
        result = await port.read(FEATURE, "color")
        self.assertEqual(result, expected)
        client.read_attribute.assert_awaited_once_with(17, list(expected))
        self.assertEqual(len(client.events), 4)
        self.assertTrue(all(event[4] == expected for event in client.events))
        self.assertEqual(node.values, expected)

    async def test_cct_only_device_is_not_read_as_hs_capable(self):
        port, client, _, hass = resolved_port()
        hass.states.get = lambda entity_id: NS(state="on", attributes={"supported_color_modes": ["color_temp"]})
        expected = {"1/768/8": 2, "1/768/7": 370}
        client.read_attribute.return_value = expected
        self.assertEqual(await port.read(FEATURE, "color"), expected)
        client.read_attribute.assert_awaited_once_with(17, list(expected))

    async def test_xy_device_uses_full_width_coordinates(self):
        port, client, _, hass = resolved_port()
        hass.states.get = lambda entity_id: NS(state="on", attributes={"supported_color_modes": ["xy"]})
        expected = {"1/768/8": 1, "1/768/3": 65535, "1/768/4": 32768}
        client.read_attribute.return_value = expected
        self.assertEqual(await port.read(FEATURE, "color"), expected)
        client.read_attribute.assert_awaited_once_with(17, list(expected))

    async def test_invalid_or_incomplete_read_publishes_nothing(self):
        for values in ({}, {"1/6/0": 1}, {"1/6/0": None}, {"1/6/0": "on"}):
            port, client, node, _ = resolved_port()
            client.read_attribute.return_value = values
            with self.subTest(values=values), self.assertRaises(ValueError):
                await port.read(FEATURE, "ready")
            self.assertEqual(node.values, {})
            self.assertEqual(client.events, [])

    async def test_typed_bounds_reject_bad_color_without_partial_publication(self):
        valid = {"1/768/0": 0, "1/768/1": 254, "1/768/7": 370, "1/768/8": 0}
        for path, value in (("1/768/0", True), ("1/768/1", 255),
                            ("1/768/7", 0), ("1/768/8", 3)):
            port, client, node, _ = resolved_port()
            client.read_attribute.return_value = {**valid, path: value}
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                await port.read(FEATURE, "color")
            self.assertEqual(node.values, {})
            self.assertEqual(client.events, [])

    async def test_foreign_feature_and_unknown_kind_never_reach_matter(self):
        port, client, _, _ = resolved_port()
        for entity, kind in (("light.fixture_other", "ready"), (FEATURE, "arbitrary")):
            with self.subTest(entity=entity, kind=kind), self.assertRaises(ValueError):
                await port.read(entity, kind)
        client.read_attribute.assert_not_awaited()

    async def test_read_failure_propagates_without_fabricated_values(self):
        port, client, node, _ = resolved_port()
        client.read_attribute.side_effect = RuntimeError("Channel is closed")
        with self.assertRaises(RuntimeError):
            await port.read(FEATURE, "ready")
        self.assertEqual(node.values, {})
        self.assertEqual(client.events, [])

    async def test_action_preserves_context_and_propagates_failure(self):
        port, _, _, hass = resolved_port()
        hass.services.async_call.side_effect = RuntimeError("fixture failure")
        with self.assertRaises(RuntimeError):
            await port.call("light", "turn_on", {"entity_id": FEATURE})
        hass.services.async_call.assert_awaited_once_with("light", "turn_on", {"entity_id": FEATURE},
                                                      blocking=True, context="fixture-context")


class MasterControlHandlerTest(unittest.IsolatedAsyncioTestCase):
    def make(self, **changes):
        data = {"master_entity": MASTER, "power_entity": POWER, "feature_entity": FEATURE,
                "operation": "turn_on", "execute": True, "confirm": True, **changes}
        hass = NS(data={}, bus=NS(async_fire=Mock()), states=NS(get=lambda entity: NS(state="on")))
        return hass, NS(data=data, context="fixture-context")

    async def test_policy_setup_errors_are_actionable_and_do_not_leak_file_contents(self):
        hass, call = self.make(execute=False, confirm=False)
        with tempfile.TemporaryDirectory() as root, patch.object(bridge, "HAMasterPort") as port:
            hass.config = NS(config_dir=root)
            hass.async_add_executor_job = AsyncMock(side_effect=lambda fn: fn())
            directory = Path(root) / "private_test_directory"
            directory.mkdir()
            hass.data[fa.DOMAIN] = {"output_dir": directory.name}
            target = directory / "semantic_devices.yaml"
            for content, code in (
                (None, "semantic_policy_missing"),
                (b"secret_example: [", "invalid_semantic_policy"),
                (b"\xff", "invalid_semantic_policy"),
            ):
                if content is not None:
                    target.write_bytes(content)
                with self.subTest(code=code), self.assertRaises(bridge.ServiceValidationError) as caught:
                    await bridge.handle_control_master_light(hass, call)
                event = hass.bus.async_fire.call_args.args[1]
                self.assertEqual(event["status"], "failed")
                self.assertFalse(event["execute"])
                self.assertEqual(event["error"], code)
                self.assertIn("semantic_devices.yaml", event["message"])
                self.assertEqual(event["message"], str(caught.exception))
                self.assertNotIn(directory.name, str(event))
                self.assertNotIn("secret_example", str(event))
            port.assert_not_called()

    async def test_non_matter_target_is_rejected_with_guidance_before_control(self):
        er = importlib.import_module("homeassistant.helpers.entity_registry")
        for execute in (True, False):
            hass, call = self.make(execute=execute)
            with self.subTest(execute=execute), patch.object(
                bridge, "_binding_from_policy", new=AsyncMock(return_value={"supported_features": []})
            ), patch.object(er, "async_get", return_value=NS(async_get=lambda _: None)), \
                    patch.object(bridge, "MasterController") as controller:
                with self.assertRaisesRegex(bridge.ServiceValidationError, "Matter"):
                    await bridge.handle_control_master_light(hass, call)
                self.assertEqual(hass.bus.async_fire.call_args.args[1]["error"], "feature_must_be_registered_matter_light")
                controller.assert_not_called()

    async def test_missing_confirmation_is_rejected_before_resolving_or_writing(self):
        hass, call = self.make(confirm=False)
        with patch.object(bridge, "_binding_from_policy", new=AsyncMock()) as binding, \
             patch.object(bridge, "HAMasterPort") as port:
            with self.assertRaises(bridge.HomeAssistantError):
                await bridge.handle_control_master_light(hass, call)
            binding.assert_not_awaited()
            port.assert_not_called()

    async def test_preview_never_constructs_or_runs_controller(self):
        hass, call = self.make(execute=False, confirm=False)
        with patch.object(bridge, "_binding_from_policy", new=AsyncMock(return_value={"supported_features": []})), \
             patch.object(bridge, "HAMasterPort"), patch.object(bridge, "MasterController") as controller:
            await bridge.handle_control_master_light(hass, call)
            controller.assert_not_called()
        self.assertEqual(hass.bus.async_fire.call_args.args[1]["status"], "preview")

    async def test_undeclared_feature_and_policy_mismatch_never_reach_port(self):
        for binding in ({"supported_features": []}, ValueError("master_binding_mismatch")):
            hass, call = self.make(hs_color=[0, 100])
            resolve = AsyncMock(side_effect=binding) if isinstance(binding, Exception) else AsyncMock(return_value=binding)
            with patch.object(bridge, "_binding_from_policy", new=resolve), patch.object(bridge, "HAMasterPort") as port:
                with self.assertRaises(bridge.HomeAssistantError):
                    await bridge.handle_control_master_light(hass, call)
                port.assert_not_called()

    async def test_singleton_controller_and_outcome_warning_are_preserved(self):
        hass, call = self.make(operation="turn_off")
        outcome = {"status": "power_only_off", "warnings": [{"code": "bulb_off_failed"}],
                   "refreshed": False, "readiness_verified": False}
        controller = NS(control=AsyncMock(return_value=outcome))
        hass.data[fa.DOMAIN] = {"master_controller": controller}
        with patch.object(bridge, "_binding_from_policy", new=AsyncMock(return_value={"supported_features": []})), \
             patch.object(bridge, "HAMasterPort", return_value="fixture-port"):
            await bridge.handle_control_master_light(hass, call)
        controller.control.assert_awaited_once_with(MASTER, POWER, FEATURE, "turn_off", {}, "fixture-port")
        self.assertEqual(hass.data[fa.DOMAIN]["last_master_outcomes"][MASTER], outcome)
        self.assertEqual(hass.bus.async_fire.call_args.args[1]["warnings"], outcome["warnings"])

    async def test_sdk_valueerror_does_not_expose_private_identifiers(self):
        hass, call = self.make()
        with patch.object(bridge, "_binding_from_policy", new=AsyncMock(return_value={"supported_features": []})), \
             patch.object(bridge, "HAMasterPort", side_effect=ValueError("private_fixture_identifier")):
            with self.assertRaises(bridge.HomeAssistantError) as caught:
                await bridge.handle_control_master_light(hass, call)
        self.assertNotIn("private_fixture_identifier", str(caught.exception))
        self.assertNotIn("private_fixture_identifier", str(hass.bus.async_fire.call_args))
