"""Policy location must stay consistent across semantic services and voice checks.

Registered handlers and real YAML readers/writers run against an isolated config
directory, with Home Assistant and Alexa stubbed by the C3 test bootstrap.
"""

from __future__ import annotations

import asyncio
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import yaml

from test_c3_confirm_gating import FakeCall, _make, fa

schemas = importlib.import_module("alexa_surface_manager.service_schemas")

SEMANTIC_SCHEMAS = {
    fa.SERVICE_VALIDATE_SEMANTIC_POLICY: schemas.VALIDATE_SEMANTIC_POLICY_SCHEMA,
    fa.SERVICE_BUILD_SEMANTIC_DEVICE_MODEL: schemas.BUILD_SEMANTIC_DEVICE_MODEL_SCHEMA,
    fa.SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN: schemas.BUILD_MASTER_FEATURE_CREATE_PLAN_SCHEMA,
    fa.SERVICE_APPLY_SEMANTIC_POLICY: schemas.APPLY_SEMANTIC_POLICY_SCHEMA,
}


class SemanticPolicyPathTest(unittest.TestCase):
    def setUp(self) -> None:
        self.hass, self.client, config_dir, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.config_path = Path(config_dir).resolve()
        self.hass.data[fa.DOMAIN][fa.CONF_OUTPUT_DIR] = "previous_storage"
        self.hass.states = SimpleNamespace(get=lambda _entity_id: None)
        self.client.inventory["generated_at"] = "2026-10-12T12:00:00"
        self.client.inventory["counts"] = {}
        (self.config_path / "alexa.yaml").write_text("entity_config: {}\n", encoding="utf-8")
        (self.config_path / "scripts.yaml").write_text("{}\n", encoding="utf-8")
        self.configured_policy = self._write_policy("previous_storage/semantic_devices.yaml", "light.previous_master")
        self.public_policy = self._write_policy("alexa_surface_manager/semantic_devices.yaml", "light.public_master")
        self.render_path = self.config_path / "render_semantic.json"
        self.render_path.write_text(json.dumps({"rendered_yaml": "semantic_devices: {}\n"}), encoding="utf-8")
        fa._async_register_services(self.hass)
        self.handlers = self.hass.services.handlers

    def _write_policy(self, relative_path: str, master: str) -> Path:
        path = self.config_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump({"semantic_devices": {"test_light": {"name": "Test light", "master_entity": master}}}), encoding="utf-8")
        return path.resolve()

    def _run(self, service: str, **data) -> None:
        schema = SEMANTIC_SCHEMAS.get(service)
        validated = schema(data) if schema else data
        asyncio.run(self.handlers[service](FakeCall(validated)))

    def _model(self, **data) -> dict:
        self._run(fa.SERVICE_BUILD_SEMANTIC_DEVICE_MODEL, **data)
        return self.hass.data[fa.DOMAIN]["last_semantic_device_model"]

    def test_extra_packages_require_an_explicit_path(self) -> None:
        packages = self.config_path / "packages"
        packages.mkdir(exist_ok=True)
        default = packages / "matter_shelly_master_lights.yaml"
        extra = packages / "example_fixture.yaml"
        for path in (default, extra):
            path.write_text("{}\n", encoding="utf-8")
        self.assertEqual(self._model()["package_paths"], [str(default)])
        self.assertEqual(
            self._model(package_paths=["packages/example_fixture.yaml"])["package_paths"],
            [str(extra)],
        )

    def test_schemas_do_not_inject_a_policy_override(self) -> None:
        for name, schema in SEMANTIC_SCHEMAS.items():
            with self.subTest(service=name):
                self.assertNotIn("semantic_policy_path", schema({}))
                self.assertEqual(schema({"semantic_policy_path": "custom/semantic.yaml"})["semantic_policy_path"], "custom/semantic.yaml")

    def test_missing_custom_scripts_and_package_are_read_errors(self) -> None:
        model = self._model(scripts_path="custom/scripts.yaml", package_paths=["packages/custom.yaml"])
        self.assertEqual(model["missing_optional_files"], [])
        self.assertEqual(len(model["read_errors"]), 2)

    def test_verified_matter_light_preview_detects_cct_without_inventing_rgb(self) -> None:
        feature = SimpleNamespace(attributes={"supported_color_modes": ["color_temp"], "rgb_color": [255, 227, 162]})
        self.hass.states = SimpleNamespace(get=lambda entity: feature if entity == "light.bulb" else None)
        args = dict(master_entity="light.fixture_master", power_entity="switch.relay",
                    feature_entity="light.bulb", verified_matter=True)
        for platform, expected in (("matter", "preview"), ("other", "blocked")):
            with self.subTest(platform=platform):
                self.hass._entity_registry = SimpleNamespace(async_get=lambda _: SimpleNamespace(platform=platform))
                self._run(fa.SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN, **args)
                report = self.hass.data[fa.DOMAIN]["last_master_feature_create_plan"]
                self.assertEqual(report["status"], expected)
                row = report["rows"][0]
                self.assertEqual(row["inferred_supported_features"], ["brightness", "color_temperature"])
                self.assertEqual(row["supported_features"], row["inferred_supported_features"])
                self.assertEqual(bool(row["snippets"]), platform == "matter")
                self.assertEqual(self.client.fetch_calls, 0)

    def test_feature_inference_respects_declared_modes_and_legacy_attributes(self):
        infer = fa._supported_features_from_light_attrs
        self.assertEqual(infer({"supported_color_modes": ["onoff"], "brightness": 22}), [])
        self.assertEqual(infer({"rgb_color": [1, 2, 3], "brightness": 22}), ["brightness", "color"])
        self.assertEqual(infer({"supported_color_modes": ["xy", "color_temp"]}),
                         ["brightness", "color_temperature", "color"])

    def test_script_plan_reports_only_selected_missing_services_without_calling_them(self):
        seen = []
        def has_service(domain, service):
            seen.append((domain, service))
            return service != "matter_shelly_master_set_level"
        self.hass.services.has_service = has_service
        self.hass.states = SimpleNamespace(get=lambda entity: SimpleNamespace(attributes={}))
        args = dict(master_entity="light.fixture_master", power_entity="switch.relay",
                    feature_entity="light.bulb", supported_features=["brightness"])
        self._run(fa.SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN, **args)
        report = self.hass.data[fa.DOMAIN]["last_master_feature_create_plan"]
        row = report["rows"][0]
        self.assertEqual(report["status"], "preview")
        self.assertEqual(seen, [tuple(name.split(".")) for name in row["required_scripts"]])
        self.assertEqual(report["counts"]["warnings"], 1)
        self.assertIn("script.matter_shelly_master_set_level", row["warnings"][0])
        seen.clear()
        self.hass._entity_registry = SimpleNamespace(async_get=lambda _: SimpleNamespace(platform="matter"))
        self._run(fa.SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN, verified_matter=True, **args)
        self.assertEqual(seen, [])
        self.assertEqual(self.hass.data[fa.DOMAIN]["last_master_feature_create_plan"]["counts"]["warnings"], 0)
        self.assertEqual(self.client.fetch_calls, 0)

    def test_service_form_does_not_prepopulate_a_policy_override(self) -> None:
        metadata = yaml.safe_load((Path(fa.__file__).parent / "services.yaml").read_text(encoding="utf-8"))
        for service in SEMANTIC_SCHEMAS:
            with self.subTest(service=service):
                self.assertNotIn("default", metadata[service]["fields"]["semantic_policy_path"])

    def test_validation_uses_configured_policy_when_reports_are_redirected(self) -> None:
        self._run(fa.SERVICE_VALIDATE_SEMANTIC_POLICY, output_dir="temporary_reports")
        report = self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]
        self.assertEqual(report["policy"]["path"], str(self.configured_policy))
        self.assertEqual(report["counts"]["policy_exists"], 1)

    def test_model_reads_configured_policy_and_create_plan_targets_it(self) -> None:
        model = self._model(output_dir="temporary_reports", package_paths=["packages/absent.yaml"])
        self.assertEqual(model["semantic_policy_path"], str(self.configured_policy))
        self.assertTrue(model["semantic_policy_exists"])
        self.assertEqual([row["master_entity"] for row in model["rows"]], ["light.previous_master"])
        self._run(fa.SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN, output_dir="temporary_reports")
        plan = self.hass.data[fa.DOMAIN]["last_master_feature_create_plan"]
        self.assertEqual(plan["source_semantic_policy_path"], str(Path("previous_storage") / "semantic_devices.yaml"))
        self.assertEqual(plan["rows"][0]["semantic_policy_path"], plan["source_semantic_policy_path"])

    def test_explicit_path_is_respected_for_reads_and_create_plan(self) -> None:
        override = "alexa_surface_manager/semantic_devices.yaml"
        self._run(fa.SERVICE_VALIDATE_SEMANTIC_POLICY, semantic_policy_path=override)
        self.assertEqual(self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]["policy"]["path"], str(self.public_policy))
        model = self._model(semantic_policy_path=override)
        self.assertEqual([row["master_entity"] for row in model["rows"]], ["light.public_master"])
        self._run(fa.SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN, semantic_policy_path=override)
        plan = self.hass.data[fa.DOMAIN]["last_master_feature_create_plan"]
        self.assertEqual(plan["source_semantic_policy_path"], override)
        self.assertEqual(plan["rows"][0]["semantic_policy_path"], override)

    def test_new_install_uses_public_default(self) -> None:
        del self.hass.data[fa.DOMAIN][fa.CONF_OUTPUT_DIR]
        self._run(fa.SERVICE_VALIDATE_SEMANTIC_POLICY)
        self.assertEqual(self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]["policy"]["path"], str(self.public_policy))
        self.assertEqual(self._model()["semantic_policy_path"], str(self.public_policy))

    def test_default_tracks_changed_configuration_without_reregistering(self) -> None:
        changed_policy = self._write_policy("changed_storage/semantic_devices.yaml", "light.changed_master")
        self.hass.data[fa.DOMAIN][fa.CONF_OUTPUT_DIR] = "changed_storage"
        self.assertEqual(self._model()["semantic_policy_path"], str(changed_policy))

    def test_missing_configured_policy_does_not_fall_back_to_another_directory(self) -> None:
        self.configured_policy.unlink()
        self._run(fa.SERVICE_VALIDATE_SEMANTIC_POLICY)
        validation = self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]
        self.assertEqual(validation["policy"]["path"], str(self.configured_policy))
        self.assertEqual(validation["counts"]["policy_exists"], 0)
        model = self._model()
        self.assertFalse(model["semantic_policy_exists"])
        self.assertEqual(model["rows"], [])

    def test_apply_writes_the_same_target_used_by_default_readers(self) -> None:
        public_before = self.public_policy.read_bytes()
        self._run(fa.SERVICE_APPLY_SEMANTIC_POLICY, report_path=str(self.render_path), execute=True, confirm=True, output_dir="temporary_reports")
        applied = self.hass.data[fa.DOMAIN]["last_apply_semantic_policy"]
        self.assertEqual(applied["semantic_policy_path"], str(self.configured_policy))
        self.assertEqual(applied["status"], "EXECUTED")
        self.assertEqual(yaml.safe_load(self.configured_policy.read_text(encoding="utf-8")), {"semantic_devices": {}})
        self.assertEqual(self.public_policy.read_bytes(), public_before)
        self._run(fa.SERVICE_VALIDATE_SEMANTIC_POLICY)
        self.assertEqual(self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]["policy"]["path"], applied["semantic_policy_path"])

    def test_apply_respects_explicit_override_and_confirm_gate(self) -> None:
        original = self.public_policy.read_bytes()
        configured_before = self.configured_policy.read_bytes()
        args = {"report_path": str(self.render_path), "semantic_policy_path": str(self.public_policy), "execute": True}
        self._run(fa.SERVICE_APPLY_SEMANTIC_POLICY, **args)
        self.assertEqual(self.hass.data[fa.DOMAIN]["last_apply_semantic_policy"]["status"], "BLOCKED")
        self.assertEqual(self.public_policy.read_bytes(), original)
        self._run(fa.SERVICE_APPLY_SEMANTIC_POLICY, **args, confirm=True)
        self.assertEqual(self.hass.data[fa.DOMAIN]["last_apply_semantic_policy"]["semantic_policy_path"], str(self.public_policy))
        self.assertNotEqual(self.public_policy.read_bytes(), original)
        self.assertEqual(self.configured_policy.read_bytes(), configured_before)

    def test_outside_path_is_rejected_for_reads_and_writes(self) -> None:
        public_before, configured_before = self.public_policy.read_bytes(), self.configured_policy.read_bytes()
        for configured_escape in (False, True):
            with self.subTest(configured_escape=configured_escape):
                data = {"semantic_policy_path": "../outside/semantic_devices.yaml"}
                if configured_escape:
                    self.hass.data[fa.DOMAIN][fa.CONF_OUTPUT_DIR] = "../outside"
                    data = {"output_dir": "temporary_reports"}
                self._run(fa.SERVICE_VALIDATE_SEMANTIC_POLICY, **data)
                validation = self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]
                self.assertFalse(validation["ok"])
                self.assertEqual(validation["errors"][0]["status"], "invalid_path")
                with self.assertRaises(fa.HomeAssistantError):
                    self._model(**data)
                with self.assertRaises(fa.HomeAssistantError):
                    self._run(fa.SERVICE_APPLY_SEMANTIC_POLICY, report_path=str(self.render_path), execute=True, confirm=True, **data)
        self.assertEqual(self.public_policy.read_bytes(), public_before)
        self.assertEqual(self.configured_policy.read_bytes(), configured_before)
        self.assertFalse((self.config_path.parent / "outside").exists())

    def test_invalid_configured_yaml_is_reported_without_using_public_policy(self) -> None:
        self.configured_policy.write_text("semantic_devices: [invalid\n", encoding="utf-8")
        self._run(fa.SERVICE_VALIDATE_SEMANTIC_POLICY)
        report = self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]
        self.assertFalse(report["ok"])
        self.assertEqual(report["policy"]["path"], str(self.configured_policy))
        self.assertGreater(report["counts"]["errors"], 0)

    def test_voice_runner_inherits_policy_defaults_while_redirecting_reports(self) -> None:
        dispatched = []

        async def dispatch(domain, service, data, *, blocking):
            dispatched.append((domain, service, dict(data)))
            if service in (fa.SERVICE_VALIDATE_SEMANTIC_POLICY, fa.SERVICE_BUILD_SEMANTIC_DEVICE_MODEL):
                await self.handlers[service](FakeCall(SEMANTIC_SCHEMAS[service](data)))

        self.hass.services.async_call = dispatch
        self._run(fa.SERVICE_RUN_VOICE_READY_CHECK, output_dir="temporary_reports")
        validation = self.hass.data[fa.DOMAIN]["last_semantic_policy_validation"]
        model = self.hass.data[fa.DOMAIN]["last_semantic_device_model"]
        self.assertEqual(validation["policy"]["path"], str(self.configured_policy))
        self.assertEqual(model["semantic_policy_path"], str(self.configured_policy))
        self.assertEqual(self.hass.data[fa.DOMAIN]["last_run_voice_ready_check"]["counts"]["errors"], 0)
        for _domain, _service, data in dispatched:
            self.assertEqual(data, {fa.CONF_OUTPUT_DIR: "temporary_reports"})
        self.assertEqual(self.client.deleted_endpoints, [])
        self.assertEqual(self.client.membership_calls, [])


if __name__ == "__main__":
    unittest.main()
