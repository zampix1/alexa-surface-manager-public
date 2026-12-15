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

from jinja2.nativetypes import NativeEnvironment
import yaml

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

    async def test_active_color_mode_requires_its_own_complete_values(self):
        for mode, kelvin_mireds in ((1, 370), (2, None)):
            port, client, node, _ = resolved_port()
            client.read_attribute.return_value = {
                "1/768/8": mode, "1/768/7": kelvin_mireds, "1/768/0": 0, "1/768/1": 254,
            }
            with self.subTest(mode=mode), self.assertRaises(bridge.MasterBoundaryError):
                await port.read(FEATURE, "color")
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

    async def test_generated_actions_use_generated_policy_and_actual_controller_with_simulated_matter(self):
        schemas = importlib.import_module("alexa_surface_manager.service_schemas")
        snippets = fa._master_feature_create_plan_report(
            name="Fixture", master_entity=MASTER, power_entity=POWER, feature_entity=FEATURE,
            area="", supported_features=["brightness", "color", "color_temperature"],
            inferred_supported_features=[], entity_exists={}, package_path="packages/example.yaml",
            yaml_path="alexa.yaml", semantic_policy_path="semantic_devices.yaml", display_category="LIGHT",
            verified_matter=True, feature_platform="matter",
        )["rows"][0]["snippets"]
        light = yaml.safe_load(snippets["package_yaml"])["template"][0]["light"][0]
        port, client, node, hass = resolved_port()
        attrs = {"supported_color_modes": ["hs", "color_temp"]}
        states = {POWER: NS(state="off", attributes={}), MASTER: NS(state="off", attributes={}),
                  FEATURE: NS(state="unavailable", attributes=attrs)}
        hass.states.get = states.get
        hass.bus = NS(async_fire=Mock())
        hass.data = {fa.DOMAIN: {"output_dir": "fixture"}}
        hass.async_add_executor_job = AsyncMock(side_effect=lambda fn: fn())
        commands = []

        async def command(domain, service, data, *, blocking, context):
            self.assertTrue(blocking)
            self.assertEqual(context, "fixture-context")
            commands.append((domain, service, data))
            states[data["entity_id"]].state = "on" if service == "turn_on" else "off"

        def publish(event, data, node_id, attribute_path):
            if attribute_path == "1/6/0":
                states[FEATURE].state = "on" if data else "off"
            if attribute_path == "1/768/8" and data == 0:
                attrs.update(color_mode="hs", hs_color=[node.values["1/768/0"], node.values["1/768/1"] * 100 / 254])
            if attribute_path == "1/768/8" and data == 2:
                attrs.update(color_mode="color_temp", color_temp_kelvin=round(1000000 / node.values["1/768/7"]))
            if attribute_path == "1/8/0":
                attrs.update(brightness=data)

        hass.services.async_call.side_effect = command
        client._signal_event = publish
        client.read_attribute.side_effect = [
            {"1/6/0": False, "1/8/0": 96},
            {"1/768/8": 0, "1/768/0": 0, "1/768/1": 254, "1/768/7": None},
            {"1/6/0": True, "1/8/0": 123},
            {"1/768/8": 2, "1/768/0": 0, "1/768/1": 254, "1/768/7": 286},
        ]
        env = NativeEnvironment()
        with tempfile.TemporaryDirectory() as root, patch.object(bridge, "HAMasterPort", return_value=port):
            hass.config = NS(config_dir=root)
            directory = Path(root) / "fixture"
            directory.mkdir()
            (directory / "semantic_devices.yaml").write_text(snippets["semantic_policy_yaml"], encoding="utf-8")
            for name, inputs, status in (
                ("set_rgb", {"r": 255, "g": 0, "b": 0, "brightness": 123}, "on"),
                ("set_temperature", {"color_temp_kelvin": 3500, "brightness": None}, "on"),
                ("turn_off", {}, "off"),
            ):
                def render(value):
                    if isinstance(value, list):
                        return [render(item) for item in value]
                    return env.from_string(value).render(**inputs) if isinstance(value, str) else value
                data = schemas.CONTROL_MASTER_LIGHT_SCHEMA({k: render(v) for k, v in light[name][0]["data"].items()})
                await bridge.handle_control_master_light(hass, NS(data=data, context="fixture-context"))
                event = hass.bus.async_fire.call_args.args[1]
                self.assertEqual(event["status"], status)
                self.assertEqual(event["refreshed"], status == "on")
        self.assertEqual(client.read_attribute.await_count, 4)
        self.assertEqual(commands, [
            ("switch", "turn_on", {"entity_id": POWER}),
            ("light", "turn_on", {"entity_id": FEATURE, "rgb_color": [255, 0, 0], "brightness": 123}),
            ("light", "turn_on", {"entity_id": FEATURE, "color_temp_kelvin": 3500}),
            ("light", "turn_off", {"entity_id": FEATURE}),
            ("switch", "turn_off", {"entity_id": POWER}),
        ])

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

    async def test_known_incompatible_modes_and_kelvin_bounds_block_preview_and_execution(self):
        cases = (
            (["onoff"], {"brightness": 80}, "unsupported_light_feature"),
            (["color_temp"], {"rgb_color": [0, 0, 255]}, "unsupported_light_feature"),
            (["color_temp"], {"hs_color": [210, 80]}, "unsupported_light_feature"),
            (["xy"], {"color_temp_kelvin": 3000}, "unsupported_light_feature"),
            (["color_temp"], {"color_temp_kelvin": 1800}, "temperature_out_of_range"),
            (["color_temp"], {"color_temp_kelvin": 6000}, "temperature_out_of_range"),
        )
        declared = {"supported_features": ["brightness", "color", "color_temperature"]}
        for execute in (True, False):
            for modes, payload, expected in cases:
                hass, call = self.make(execute=execute, **payload)
                attrs = {"supported_color_modes": modes, "min_color_temp_kelvin": 2200,
                         "max_color_temp_kelvin": 5000}
                hass.states.get = lambda entity: NS(state="on", attributes=attrs if entity == FEATURE else {})
                with self.subTest(execute=execute, payload=payload), patch.object(
                    bridge, "_binding_from_policy", new=AsyncMock(return_value=declared)
                ), patch.object(bridge, "HAMasterPort"), patch.object(bridge, "MasterController") as controller:
                    with self.assertRaises(bridge.ServiceValidationError):
                        await bridge.handle_control_master_light(hass, call)
                    self.assertEqual(hass.bus.async_fire.call_args.args[1]["error"], expected)
                    controller.assert_not_called()

    async def test_preview_accepts_convertible_colors_rounding_and_unknown_capabilities(self):
        cases = (
            (["xy"], {"hs_color": [180, 90], "brightness": 80}),
            (["hs"], {"rgb_color": [255, 0, 0]}),
            (["rgb"], {"hs_color": [0, 100]}),
            (["color_temp"], {"color_temp_kelvin": 6535}),
            ([], {"rgb_color": [255, 0, 0]}),
            (["unknown"], {"hs_color": [0, 100]}),
        )
        declared = {"supported_features": ["brightness", "color", "color_temperature"]}
        for modes, payload in cases:
            hass, call = self.make(execute=False, **payload)
            attrs = {"supported_color_modes": modes, "max_color_temp_kelvin": 6500}
            hass.states.get = lambda entity: NS(state="off", attributes=attrs if entity == FEATURE else {})
            with self.subTest(modes=modes), patch.object(
                bridge, "_binding_from_policy", new=AsyncMock(return_value=declared)
            ), patch.object(bridge, "HAMasterPort"), patch.object(bridge, "MasterController") as controller:
                await bridge.handle_control_master_light(hass, call)
                self.assertEqual(hass.bus.async_fire.call_args.args[1]["status"], "preview")
                controller.assert_not_called()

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
