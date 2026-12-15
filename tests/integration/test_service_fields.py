"""Reconcile HA form metadata with registered schemas and native dispatch inputs."""

import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

import voluptuous as vol
import yaml

from test_c3_confirm_gating import FakeCall, _make, fa
from test_configured_ignore_paths import SchemaAwareServices
from test_panel_bound_preview import Request, View
from alexa_surface_manager import native_bridge, panel


DISPATCH = fa.SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN
STATE = fa.SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW
FIXTURES = fa.SERVICE_BUILD_NATIVE_HANDLER_FIXTURES


class ServiceFieldsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass, self.client, cfg, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.config = Path(cfg)
        self.hass.services = SchemaAwareServices()
        fa._async_register_services(self.hass)
        self.schemas = self.hass.services.schemas
        self.handlers = self.hass.services.handlers

    def test_form_has_only_the_documented_exceptions(self):
        aliases = {
            "export_report", "build_approved_policy_plan", "build_alexa_yaml_plan",
            "build_yaml_editor", "build_yaml_cleanup_plan", "build_semantic_yaml_plan",
            "build_approved_yaml_plan", "apply_alexa_yaml_plan", "apply_ha_area_suggestions",
        }
        services = yaml.safe_load(Path(fa.__file__).with_name("services.yaml").read_text(encoding="utf-8"))
        self.assertEqual(len(services), 60)
        self.assertEqual(services.keys(), self.schemas.keys())
        for name, metadata in services.items():
            with self.subTest(service=name):
                fields = set(metadata.get("fields", {}))
                if name in aliases:
                    self.assertIn("report_path", fields)
                    self.assertNotIn("plan_path", fields)
                    fields.add("plan_path")
                if name == "sync_rooms_from_ha_areas":
                    self.assertNotIn("ignore_path", fields)
                    fields.add("ignore_path")
                self.assertEqual(fields, {str(key) for key in self.schemas[name].schema})
                self.assertEqual(
                    {field for field, info in metadata["fields"].items() if info.get("required")},
                    {str(key) for key in self.schemas[name].schema if isinstance(key, vol.Required)},
                )

    async def test_sync_must_not_silently_disregard_an_explicit_policy(self):
        service = fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS
        for execute in (True, False):
            data = self.schemas[service]({"ignore_path": "policy.yaml", "execute": execute, "confirm": True})
            with self.subTest(execute=execute), self.assertRaisesRegex(fa.ServiceValidationError, "exclusions"):
                await self.handlers[service](FakeCall(data))
        self.assertEqual(self.client.fetch_calls, 0)
        self.assertEqual(self.client.membership_calls, [])
        self.assertEqual(self.hass.bus.events, [])

    async def test_source_pins_stop_each_handler_before_side_effects(self):
        source = self.config / "private-source.json"
        self.client.async_write_report = AsyncMock()
        for service, report, sections in (
            (fa.SERVICE_APPLY_ALEXA_YAML_PLAN, {}, {}),
            (fa.SERVICE_APPLY_POLICY, {}, {}),
            (fa.SERVICE_APPLY_REPAIR_PLAN, {"findings": {}}, {}),
            (fa.SERVICE_APPLY_REPAIR_PLAN, {"physical_contract_version": 1}, {"sections": ["physical_changes"]}),
        ):
            content = json.dumps(report).encode()
            source.write_bytes(content)
            for execute in (True, False):
                data = self.schemas[service]({
                    **sections, "execute": execute, "confirm": True,
                    "report_path": str(source), "expected_source_hash": "0" * 64,
                })
                with self.subTest(service=service, report=report, execute=execute):
                    with self.assertRaisesRegex(fa.ServiceValidationError, "expected_source_hash") as caught:
                        await self.handlers[service](FakeCall(data))
                    for private in (source.name, "0" * 64, hashlib.sha256(content).hexdigest()):
                        self.assertNotIn(private, str(caught.exception))
                    self.assertEqual(source.read_bytes(), content)
        self.assertEqual(list(self.config.iterdir()), [source])
        self.client.async_write_report.assert_not_awaited()
        self.assertEqual(self.client.fetch_calls, 0)
        self.assertEqual(self.hass.bus.events, [])

    def test_panel_hash_is_scoped_to_services_accepting_it(self):
        for service, schema in self.schemas.items():
            with self.subTest(service=service):
                accepts = "expected_source_hash" in schema.schema
                cleaned = panel._clean_action(service, {"expected_source_hash": "sample"})
                self.assertEqual("expected_source_hash" in cleaned, accepts)
                if accepts:
                    with self.assertRaises(ValueError):
                        panel._clean_action(service, {"expected_source_hash": []})

    def test_digest_and_apply_use_the_same_bytes(self):
        path = self.config / "source.json"
        original = b'{"value": "reviewed"}'
        digest = hashlib.sha256(original).hexdigest()
        with patch.object(Path, "read_bytes", side_effect=[original, b'{"value": "different"}']) as read:
            plan, source = fa._read_apply_source(path, FakeCall({"expected_source_hash": digest}))
        read.assert_called_once()
        self.assertEqual(plan, {"value": "reviewed"})
        self.assertEqual(source, {"path": str(path), "sha256": digest})

    async def test_panel_rejects_bad_hash_and_unsupported_policy_without_preview(self):
        self.hass.data[fa.DOMAIN][panel.DATA_PANEL_REGISTERED] = True
        self.client.async_write_report = AsyncMock()
        source = self.config / "private-source.json"
        source.write_text('{"physical_contract_version": 1}', encoding="utf-8")
        request = Request(hass_user=type("Admin", (), {"is_admin": True})())
        request.app = {"hass": self.hass}

        async def route(domain, service, data, blocking):
            self.assertFalse(data["execute"])
            await self.handlers[service](FakeCall(self.schemas[service](data)))

        self.hass.services.async_call = route
        pin = {"report_path": str(source), "expected_source_hash": "wrong-digest"}
        for service, data, field in (
            (fa.SERVICE_APPLY_ALEXA_YAML_PLAN, pin, "expected_source_hash"),
            (fa.SERVICE_APPLY_POLICY, pin, "expected_source_hash"),
            (fa.SERVICE_APPLY_REPAIR_PLAN, {**pin, "sections": ["physical_changes"]}, "expected_source_hash"),
            (fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS, {"ignore_path": "private.yaml"}, "ignore_path"),
        ):
            with self.subTest(service=service):
                request.payload = {"service": service, "data": data}
                status, result = await View().post(request)
                self.assertEqual(status, 400)
                self.assertFalse(result["ok"])
                self.assertIn(field, result["error"])
                self.assertNotIn("private", result["error"])
                self.assertNotIn("wrong-digest", result["error"])
                self.assertNotIn("preview_token", result)
        self.client.async_write_report.assert_not_awaited()
        self.assertEqual(self.client.fetch_calls, 0)
        self.assertEqual(self.hass.bus.events, [])


class NativeDispatchTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass, self.client, cfg, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.hass.services = SchemaAwareServices()
        fa._async_register_services(self.hass)
        self.hass.services.async_call = AsyncMock()
        self.schema = self.hass.services.schemas[DISPATCH]
        self.config = Path(cfg)
        self.reports = self.config / "reports"
        self.reports.mkdir()
        preview = {"rows": [{
            "status": "ready", "entity_id": "light.fixture", "domain": "light",
            "endpoint": {"endpointId": "ha:light.fixture", "capabilities": [{"interface": "Alexa.PowerController"}]},
        }]}
        self.plan = native_bridge.native_directive_plan_report(preview)
        self.fixtures = native_bridge.native_handler_fixture_report(self.plan)
        self.state = native_bridge.native_state_report_preview(preview, {"light.fixture": {"state": "on"}})
        self.write(f"{FIXTURES}_sample.json", self.fixtures)

    def write(self, name, data):
        path = self.reports / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    async def dispatch(self, **fields):
        action = panel._clean_action(DISPATCH, {"output_dir": "reports", **fields})
        await self.hass.services.handlers[DISPATCH](FakeCall(self.schema(action)))
        self.hass.services.async_call.assert_not_called()
        self.assertEqual(self.client.fetch_calls, 0)
        return self.hass.data[fa.DOMAIN]["last_native_dispatch_dry_run"]

    async def test_explicit_report_wins_over_latest_and_resolves_context(self):
        chosen = self.write("chosen.json", self.state)
        self.write(f"{STATE}_sample.json", native_bridge.native_state_report_preview({}, {}))
        report = await self.dispatch(state_report_path="reports/chosen.json")
        self.assertEqual(Path(report["source_state_report_path"]), chosen.resolve())
        row = report["dispatch_rows"][0]
        self.assertEqual(row["context_properties"][0]["source"], "state_report")
        self.assertEqual(row["context_properties"][0]["value"], "ON")
        self.assertEqual(panel._clean_action(FIXTURES, {"state_report_path": "chosen.json"}), {})

    async def test_omitted_path_remains_optional_and_uses_latest_when_present(self):
        report = await self.dispatch()
        self.assertIsNone(report["source_state_report_path"])
        latest = self.write(f"{STATE}_sample.json", self.state)
        report = await self.dispatch()
        self.assertEqual(Path(report["source_state_report_path"]), latest.resolve())

    async def test_invalid_or_wrong_type_does_not_fall_back_to_latest(self):
        self.write(f"{STATE}_sample.json", self.state)
        for value in (None, {}, self.fixtures, self.plan, {"state_rows": []}):
            invalid = self.write("other.json", value)
            with self.subTest(kind=type(value)), self.assertRaises(fa.HomeAssistantError):
                await self.dispatch(state_report_path=str(invalid))
        with self.assertRaises(fa.HomeAssistantError):
            await self.dispatch(report_path=f"reports/{STATE}_sample.json")
        self.assertEqual(self.hass.bus.events, [])

    async def test_outside_and_missing_inputs_are_blocked(self):
        outside = self.config.parent / "outside.json"
        outside.write_text(json.dumps(self.state), encoding="utf-8")
        for path in (str(outside), "../outside.json", "reports/missing.json"):
            with self.subTest(path=path), self.assertRaises(fa.HomeAssistantError):
                await self.dispatch(state_report_path=path)
        for value in ("", "  ", 42, False, None):
            with self.subTest(value=value), self.assertRaises(fa.vol.Invalid):
                await self.dispatch(state_report_path=value)
        self.assertEqual(self.hass.bus.events, [])
