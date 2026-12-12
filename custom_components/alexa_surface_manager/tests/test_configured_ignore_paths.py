"""Policy services use the configured data directory, independent of report staging."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import unittest

import yaml

from test_c3_confirm_gating import FakeCall, FakeClient, FakeServices, _make, fa


class SchemaAwareServices(FakeServices):
    def __init__(self):
        super().__init__()
        self.schemas = {}

    def async_register(self, domain, name, handler, schema=None):
        super().async_register(domain, name, handler, schema=schema)
        self.schemas[name] = schema


class ReportClient(FakeClient):
    def __init__(self, hass):
        super().__init__(hass)
        self.inventory = {
            "generated_at": "2026-10-12T12:00:00",
            "endpoints": [], "groups": [], "members": [], "counts": {},
        }
        self.reports = {}

    async def async_write_report(self, prefix, payload, output_dir):
        self.reports[prefix] = (payload, output_dir)
        return "report.json"


class ConfiguredIgnorePathsTest(unittest.TestCase):
    def make_handlers(self, data_dir=None):
        hass, _client, config_dir, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        if data_dir is not None:
            hass.data[fa.DOMAIN][fa.CONF_OUTPUT_DIR] = data_dir
        client = ReportClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        hass.services = SchemaAwareServices()
        fa._async_register_services(hass)
        return hass, client, Path(config_dir), hass.services.handlers

    def run_service(self, hass, handlers, service, data):
        validated = hass.services.schemas[service](data)
        return asyncio.run(handlers[service](FakeCall(validated)))

    def policy(self, config_dir, relative_path, value):
        path = config_dir / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"homeless_names:\n  - {value}\n", encoding="utf-8")
        return path.resolve()

    def test_policy_builders_read_existing_legacy_data_not_report_staging(self):
        hass, client, config_dir, handlers = self.make_handlers("legacy_data")
        existing = self.policy(config_dir, "legacy_data/ignore.yaml", "Existing Device")
        wrong_default = self.policy(config_dir, f"{fa.DEFAULT_OUTPUT_DIR}/ignore.yaml", "Other Device")
        snapshots = {path: path.read_bytes() for path in (existing, wrong_default)}
        entries = [{"key": "homeless_names", "value": "Another Device"}]
        triage = config_dir / "triage.json"
        triage.write_text(json.dumps({"suggested_ignore_entries": entries}), encoding="utf-8")
        calls = (
            (fa.SERVICE_VALIDATE_POLICY, {}),
            (fa.SERVICE_BUILD_POLICY_EDITOR, {"triage_report_path": str(triage)}),
            (fa.SERVICE_RENDER_POLICY, {"include_suggestions": False}),
            (fa.SERVICE_BUILD_APPROVED_POLICY_PLAN, {"entries": entries}),
        )
        for service, data in calls:
            with self.subTest(service=service):
                self.run_service(hass, handlers, service, {**data, "output_dir": "staging/reports"})
                report, output_dir = client.reports[service]
                self.assertEqual(Path(report["policy"]["path"]), existing)
                self.assertTrue(report["policy"]["exists"])
                self.assertEqual(output_dir, "staging/reports")
                if service == fa.SERVICE_BUILD_POLICY_EDITOR:
                    editor = config_dir / output_dir / f"{service}_sample.json"
                    editor.parent.mkdir(parents=True)
                    editor.write_text(json.dumps(report), encoding="utf-8")
        validation = client.reports[fa.SERVICE_VALIDATE_POLICY][0]
        self.assertEqual(validation["stale_entries"][0]["value"], "Existing Device")
        for path, original in snapshots.items():
            self.assertEqual(path.read_bytes(), original)

    def test_audits_share_configured_ignore_policy(self):
        hass, client, config_dir, handlers = self.make_handlers("legacy_data")
        existing = self.policy(config_dir, "legacy_data/ignore.yaml", "Existing Device")
        self.policy(config_dir, f"{fa.DEFAULT_OUTPUT_DIR}/ignore.yaml", "Other Device")
        client.inventory["endpoints"] = [{
            "endpoint_id": "endpoint-one", "name": "Existing Device",
            "entity_id": "light.example", "manufacturer": "Home Assistant",
        }]
        for service in (fa.SERVICE_AUDIT_ALEXA_TO_HA, fa.SERVICE_BUILD_ROOM_SYNC_PLAN,
                        fa.SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR, fa.SERVICE_BUILD_HOMELESS_TRIAGE):
            with self.subTest(service=service):
                self.run_service(hass, handlers, service, {"output_dir": "staging/reports"})
                report = client.reports[service][0]
                if service in (fa.SERVICE_BUILD_ROOM_SYNC_PLAN, fa.SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR):
                    self.assertEqual(report["audit_counts"]["ignored_homeless_endpoints"], 1)
                else:
                    self.assertEqual(Path(report["ignore_policy"]["path"]), existing)
                    self.assertTrue(report["ignore_policy"]["exists"])
                    if service == fa.SERVICE_BUILD_HOMELESS_TRIAGE:
                        self.assertEqual(report["counts"]["by_classification"]["ignored"], 1)
                    else:
                        self.assertEqual(report["counts"]["ignored_homeless_endpoints"], 1)

    def test_new_install_default_and_reloaded_configuration(self):
        hass, client, config_dir, handlers = self.make_handlers()
        default = self.policy(config_dir, f"{fa.DEFAULT_OUTPUT_DIR}/ignore.yaml", "New Device")
        legacy = self.policy(config_dir, "legacy_data/ignore.yaml", "Existing Device")
        service = handlers[fa.SERVICE_VALIDATE_POLICY]
        asyncio.run(service(FakeCall({})))
        self.assertEqual(Path(client.reports[fa.SERVICE_VALIDATE_POLICY][0]["policy"]["path"]), default)
        hass.data[fa.DOMAIN][fa.CONF_OUTPUT_DIR] = "legacy_data"
        asyncio.run(service(FakeCall({})))
        self.assertEqual(Path(client.reports[fa.SERVICE_VALIDATE_POLICY][0]["policy"]["path"]), legacy)

    def test_explicit_override_takes_precedence(self):
        _hass, client, config_dir, handlers = self.make_handlers("legacy_data")
        override = self.policy(config_dir, "custom/policy.yaml", "Explicit Device")
        self.policy(config_dir, "legacy_data/ignore.yaml", "Existing Device")
        asyncio.run(handlers[fa.SERVICE_VALIDATE_POLICY](FakeCall({"ignore_path": str(override)})))
        report = client.reports[fa.SERVICE_VALIDATE_POLICY][0]
        self.assertEqual(Path(report["policy"]["path"]), override)
        self.assertEqual(report["stale_entries"][0]["value"], "Explicit Device")

    def test_apply_dry_run_selects_legacy_policy_without_writing(self):
        _hass, client, config_dir, handlers = self.make_handlers("legacy_data")
        target = self.policy(config_dir, "legacy_data/ignore.yaml", "Existing Device")
        wrong_default = self.policy(config_dir, f"{fa.DEFAULT_OUTPUT_DIR}/ignore.yaml", "Other Device")
        render = config_dir / "render.json"
        render.write_text(json.dumps({"rendered_yaml": "homeless_names:\n  - Changed Device\n"}), encoding="utf-8")
        snapshots = {path: path.read_bytes() for path in (target, wrong_default)}
        asyncio.run(handlers[fa.SERVICE_APPLY_POLICY](FakeCall({
            "report_path": str(render), "output_dir": "staging/reports", "execute": False,
        })))
        report = client.reports[fa.SERVICE_APPLY_POLICY][0]
        self.assertEqual(Path(report["ignore_path"]), target)
        self.assertEqual(report["status"], "DRY_RUN")
        self.assertEqual(report["counts"]["applied"], 0)
        for path, original in snapshots.items():
            self.assertEqual(path.read_bytes(), original)

    def test_form_metadata_and_registered_schemas_do_not_inject_ignore_path(self):
        hass, _client, _config_dir, _handlers = self.make_handlers("legacy_data")
        metadata = yaml.safe_load((Path(fa.__file__).parent / "services.yaml").read_text(encoding="utf-8"))
        expected_services = {
            fa.SERVICE_AUDIT_ALEXA_TO_HA, fa.SERVICE_BUILD_ROOM_SYNC_PLAN,
            fa.SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR, fa.SERVICE_BUILD_HOMELESS_TRIAGE,
            fa.SERVICE_VALIDATE_POLICY, fa.SERVICE_BUILD_POLICY_EDITOR,
            fa.SERVICE_RENDER_POLICY, fa.SERVICE_BUILD_APPROVED_POLICY_PLAN,
            fa.SERVICE_APPLY_POLICY,
        }
        actual_services = {name for name, service in metadata.items()
                           if "ignore_path" in service.get("fields", {})}
        self.assertEqual(actual_services, expected_services)
        for service in expected_services:
            with self.subTest(service=service):
                field = metadata[service]["fields"]["ignore_path"]
                self.assertNotIn("default", field)
                self.assertIn("configured data directory", field["description"])
                self.assertIn("output_dir affects reports only", field["description"])
                required = {"entries": []} if service == fa.SERVICE_BUILD_APPROVED_POLICY_PLAN else {}
                self.assertNotIn("ignore_path", hass.services.schemas[service](required))

    def test_apply_writes_configured_policy_and_redirects_reports_only(self):
        hass, client, config_dir, handlers = self.make_handlers("legacy_data")
        target = self.policy(config_dir, "legacy_data/ignore.yaml", "Existing Device")
        public = self.policy(config_dir, f"{fa.DEFAULT_OUTPUT_DIR}/ignore.yaml", "Other Device")
        staging = self.policy(config_dir, "staging/reports/ignore.yaml", "Staging Device")
        original = target.read_bytes()
        untouched = {path: path.read_bytes() for path in (public, staging)}
        render = config_dir / "render.json"
        render.write_text(json.dumps({"rendered_yaml": "homeless_names:\n  - Changed Device\n"}), encoding="utf-8")
        data = {"report_path": str(render), "output_dir": "staging/reports", "execute": True}
        self.run_service(hass, handlers, fa.SERVICE_APPLY_POLICY, data)
        self.assertEqual(client.reports[fa.SERVICE_APPLY_POLICY][0]["status"], "BLOCKED")
        self.assertEqual(target.read_bytes(), original)
        self.run_service(hass, handlers, fa.SERVICE_APPLY_POLICY, {**data, "confirm": True})
        applied, output_dir = client.reports[fa.SERVICE_APPLY_POLICY]
        self.assertEqual(applied["status"], "EXECUTED")
        self.assertEqual(Path(applied["ignore_path"]), target)
        self.assertEqual(output_dir, "staging/reports")
        self.assertEqual(yaml.safe_load(target.read_text(encoding="utf-8")), {"homeless_names": ["Changed Device"]})
        self.assertEqual(Path(applied["backup_path"]).read_bytes(), original)
        self.assertEqual(Path(applied["backup_path"]).parent, target.parent)
        for path, previous in untouched.items():
            self.assertEqual(path.read_bytes(), previous)
        self.run_service(hass, handlers, fa.SERVICE_VALIDATE_POLICY, {"output_dir": "staging/reports"})
        self.assertEqual(Path(client.reports[fa.SERVICE_VALIDATE_POLICY][0]["policy"]["path"]), target)
        self.assertEqual(client.membership_calls, [])

    def test_apply_explicit_target_overrides_configured_policy_and_report_directory(self):
        hass, client, config_dir, handlers = self.make_handlers("legacy_data")
        configured = self.policy(config_dir, "legacy_data/ignore.yaml", "Configured Device")
        public = self.policy(config_dir, f"{fa.DEFAULT_OUTPUT_DIR}/ignore.yaml", "Public Device")
        staging = self.policy(config_dir, "staging/reports/ignore.yaml", "Staging Device")
        override = self.policy(config_dir, "custom/policy.yaml", "Explicit Device")
        original = override.read_bytes()
        untouched = {path: path.read_bytes() for path in (configured, public, staging)}
        render = config_dir / "render.json"
        render.write_text(json.dumps({"rendered_yaml": "homeless_names:\n  - Explicit Change\n"}), encoding="utf-8")
        data = {"report_path": str(render), "ignore_path": "custom/policy.yaml",
                "output_dir": "staging/reports", "execute": True, "confirm": True}
        self.run_service(hass, handlers, fa.SERVICE_APPLY_POLICY, data)
        applied, output_dir = client.reports[fa.SERVICE_APPLY_POLICY]
        self.assertEqual(applied["status"], "EXECUTED")
        self.assertEqual(Path(applied["ignore_path"]), override)
        self.assertEqual(output_dir, "staging/reports")
        self.assertEqual(yaml.safe_load(override.read_text(encoding="utf-8")), {"homeless_names": ["Explicit Change"]})
        self.assertEqual(Path(applied["backup_path"]).read_bytes(), original)
        for path, previous in untouched.items():
            self.assertEqual(path.read_bytes(), previous)
        self.run_service(hass, handlers, fa.SERVICE_VALIDATE_POLICY,
                         {"ignore_path": "custom/policy.yaml", "output_dir": "staging/reports"})
        self.assertEqual(Path(client.reports[fa.SERVICE_VALIDATE_POLICY][0]["policy"]["path"]), override)
        self.assertEqual(client.membership_calls, [])

    def test_apply_explicit_escape_is_rejected_without_changing_policies(self):
        hass, client, config_dir, handlers = self.make_handlers("legacy_data")
        target = self.policy(config_dir, "legacy_data/ignore.yaml", "Configured Device")
        original = target.read_bytes()
        render = config_dir / "render.json"
        render.write_text(json.dumps({"rendered_yaml": "homeless_names:\n  - Rejected Device\n"}), encoding="utf-8")
        with self.assertRaises(fa.HomeAssistantError):
            self.run_service(hass, handlers, fa.SERVICE_APPLY_POLICY, {
                "report_path": str(render), "ignore_path": "../outside/ignore.yaml",
                "output_dir": "staging/reports", "execute": True, "confirm": True,
            })
        self.assertEqual(target.read_bytes(), original)
        self.assertFalse((config_dir.parent / "outside").exists())
        self.assertNotIn(fa.SERVICE_APPLY_POLICY, client.reports)

    def test_invalid_configured_or_explicit_paths_fail_closed(self):
        hass, client, config_dir, handlers = self.make_handlers("../outside")
        asyncio.run(handlers[fa.SERVICE_VALIDATE_POLICY](FakeCall({})))
        report = client.reports[fa.SERVICE_VALIDATE_POLICY][0]
        self.assertFalse(report["ok"])
        self.assertEqual(report["errors"][0]["status"], "invalid_path")
        with self.assertRaises(fa.HomeAssistantError):
            asyncio.run(handlers[fa.SERVICE_AUDIT_ALEXA_TO_HA](FakeCall({})))
        hass.data[fa.DOMAIN][fa.CONF_OUTPUT_DIR] = "legacy_data"
        for raw_path in ("../outside/ignore.yaml", str(config_dir.parent / "outside/ignore.yaml")):
            with self.subTest(raw_path=raw_path):
                asyncio.run(handlers[fa.SERVICE_VALIDATE_POLICY](FakeCall({"ignore_path": raw_path})))
                self.assertFalse(client.reports[fa.SERVICE_VALIDATE_POLICY][0]["ok"])


if __name__ == "__main__":
    unittest.main()
