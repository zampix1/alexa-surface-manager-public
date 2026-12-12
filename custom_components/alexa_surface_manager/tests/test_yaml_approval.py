"""YAML selections through the real service handlers, isolated files and offline panel."""

import asyncio
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import AsyncMock

from test_c3_confirm_gating import FakeCall, _handlers, _make, fa

from alexa_surface_manager import panel
from alexa_surface_manager.panel_js import PANEL_JS


class YamlSelectionTest(unittest.TestCase):
    def setUp(self):
        hass, self.client, root, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.root = Path(root)
        self.yaml = self.root / "example.yaml"
        self.original = (
            "smart_home:\n  filter:\n    include_entities:\n      - light.old\n    exclude_entities: []\n"
            "  entity_config:\n    light.old:\n      name: Old\n"
        )
        self.yaml.write_text(self.original, encoding="utf-8")
        self.handlers = _handlers(hass)
        self.client.async_write_report = AsyncMock(return_value="report.json")
        self.action = {
            "service": "yaml_add_exclude_entity", "reason": "original",
            "data": {"entity_id": "switch.relay", "covered_by_master": "light.master"},
        }
        self.review = {"service": "yaml_add_include_entity", "data": {"entity_id": "light.master"}}
        self.config = {
            "service": "yaml_add_entity_config",
            "data": {"entity_id": "light.master", "entity_config": {"name": "Example", "display_categories": "LIGHT"}},
        }
        self.model = {
            "yaml_path": self.yaml.name, "rows": [{"master_entity": "light.master"}],
            "suggested_actions": [self.action, self.review, self.config],
        }
        self.model["path"] = self.write("build_semantic_device_model", self.model)
        self.plan = fa._build_semantic_yaml_plan_report(self.model)
        self.path = self.write("build_semantic_yaml_plan", self.plan)

    def write(self, name, payload):
        path = self.root / f"{name}_fixture.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return str(path)

    def call(self, service, **data):
        asyncio.run(self.handlers[service](FakeCall(data)))
        return self.client.async_write_report.await_args.args[1]

    def assert_rejected(self, path, actions):
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        for service, options in [
            ("build_approved_yaml_plan", {}),
            ("apply_alexa_yaml_plan", {"execute": False}),
            ("apply_alexa_yaml_plan", {"execute": True, "confirm": True}),
        ]:
            if service == "apply_alexa_yaml_plan":
                options["expected_source_hash"] = digest
            with self.subTest(service=service, options=options):
                with self.assertRaises(fa.ServiceValidationError):
                    self.call(service, report_path=path, actions=actions, **options)
                self.client.async_write_report.assert_not_awaited()
                self.assertEqual(self.yaml.read_text(encoding="utf-8"), self.original)
                self.assertFalse(list(self.root.glob("*.bak*")))

    def test_explicit_selection_must_match_exactly_and_atomically(self):
        for actions in [
            [{}], [{"service": "other"}], [self.action, self.action],
            [{**self.action, "service": "yaml_add_include_entity"}],
            [{**self.action, "data": {"entity_id": "switch.relay"}}],
            [{**self.action, "data": {**self.action["data"], "covered_by_master": "light.other"}}],
            [{**self.action, "data": {**self.action["data"], "extra": True}}],
            [self.action, {**self.action, "data": {**self.action["data"], "entity_id": "switch.other"}}],
            [{**self.config, "data": {"entity_id": "light.master", "entity_config": {"name": "Edited"}}}],
        ]:
            with self.subTest(actions=actions):
                self.assert_rejected(self.path, actions)
        with self.assertRaises(fa.ServiceValidationError):
            self.call("build_approved_yaml_plan", plan_path=self.path, actions=[])
        self.client.async_write_report.assert_not_awaited()

    def test_blocked_duplicate_and_revoked_proposals_cannot_be_promoted(self):
        for source in [
            {"blocked_actions": [self.action]}, {**self.plan, "blocked_actions": [self.action]},
            {"manual_review_actions": [{**self.action, "blocked_reason": "blocked"}]},
            {"safe_actions": [{**self.action, "execute_allowed": False}]},
            {"safe_actions": [{**self.action, "status": "revoked"}]},
            {"source_semantic_path": self.model["path"], "rows": [{"blocked": True, "next_actions": [self.action]}]},
            {"rows": [{"suggested_actions": [self.action]}]},
        ]:
            with self.subTest(source=source):
                self.assert_rejected(self.write("source", source), [{**self.action, "source_bucket": "safe_actions"}])

    def test_manual_review_requires_approval_before_execution(self):
        selection = [{**self.review, "source_bucket": "safe_actions", "reason": "not from source"}]
        with self.assertRaisesRegex(fa.ServiceValidationError, "Approve"):
            self.call("apply_alexa_yaml_plan", report_path=self.path, actions=selection, execute=True, confirm=True)
        self.client.async_write_report.assert_not_awaited()
        approved = self.call("build_approved_yaml_plan", report_path=self.path, actions=selection)
        authorized = approved["safe_actions"][0]
        self.assertEqual(authorized["source_bucket"], "manual_review_actions")
        self.assertIsNone(authorized["reason"])
        self.assertEqual(authorized["data"], self.review["data"])
        path = self.write("build_approved_yaml_plan", approved)
        self.client.async_write_report.reset_mock()
        self.assert_rejected(path, [self.action])  # In the original plan but outside this approval.
        preview = self.call("apply_alexa_yaml_plan", plan_path=path, actions=[authorized])
        self.assertEqual(preview["counts"]["planned"], 1)
        result = self.call("apply_alexa_yaml_plan", plan_path=path, actions=[authorized],
                           expected_source_hash=preview["recommended_expected_source_hash"], execute=True, confirm=True)
        self.assertEqual(result["counts"]["applied"], 1)
        self.assertIn("light.master", self.yaml.read_text(encoding="utf-8"))
        self.assertEqual(Path(result["backup_path"]).read_text(encoding="utf-8"), self.original)

    def test_default_apply_selects_safe_actions_only(self):
        source = self.write("source", {**self.plan, "safe_actions": [self.action]})
        for kwargs in ({}, {"actions": []}):
            preview = self.call("apply_alexa_yaml_plan", report_path=source, **kwargs)
            self.assertEqual([row["data"] for row in preview["results"]], [self.action["data"]])
        self.assertEqual(self.yaml.read_text(encoding="utf-8"), self.original)

    def test_cleanup_rejects_audit_semantic_malformed_and_accepts_empty_plan(self):
        audit = {"path": "audit.json", "yaml_path": self.yaml.name, "rows": []}
        plan = fa._build_alexa_yaml_plan_report(audit)
        for wrong in (audit, self.plan, [], {**plan, "counts": {}}, {**plan, "manual_review_actions": None}):
            path = self.write("build_alexa_yaml_plan", wrong)
            with self.assertRaisesRegex(fa.ServiceValidationError, "build_alexa_yaml_plan"):
                self.call("build_yaml_cleanup_plan", report_path=path)
        Path(path).write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(fa.ServiceValidationError, "build_alexa_yaml_plan"):
            self.call("build_yaml_cleanup_plan", output_dir=".")
        self.client.async_write_report.assert_not_awaited()
        valid = self.write("build_alexa_yaml_plan", plan)
        self.assertEqual(self.call("build_yaml_cleanup_plan", plan_path=valid)["counts"]["actions"], 0)

    @unittest.skipUnless(shutil.which("node"), "node unavailable")
    def test_offline_panel_preview_and_queue_use_real_source_payloads(self):
        audit = {"path": "audit.json", "yaml_path": self.yaml.name,
                 "rows": [{"entity_id": "light.old", "issues": ["ha_entity_missing"]}]}
        plan = fa._build_alexa_yaml_plan_report(audit)
        plan["path"] = self.write("build_alexa_yaml_plan", plan)
        self.write("build_yaml_editor", fa._yaml_editor_report(audit, plan))
        self.write("build_yaml_cleanup_plan", fa._build_yaml_cleanup_plan_report(plan))
        self.write("build_master_feature_wizard", fa._master_feature_wizard_report(self.model))
        self.write("build_master_feature_create_plan", fa._master_feature_create_plan_report(
            name="Example", master_entity="light.master", power_entity="switch.relay", feature_entity="light.bulb",
            area="", supported_features=["brightness"], inferred_supported_features=[], entity_exists={},
            package_path="package.yaml", yaml_path=self.yaml.name, semantic_policy_path="model.yaml", display_category="LIGHT",
        ))
        self.write("build_approved_yaml_plan", fa._build_approved_yaml_plan_report(
            self.plan, [self.action], approval_note="example",
        ))
        script = self.root / "panel.js"
        script.write_text(PANEL_JS[:PANEL_JS.index('    document.querySelectorAll("[data-open-expert]")')] + """
            (async () => {
              state.data = JSON.parse(require("fs").readFileSync(0, "utf8"));
              buildPlanRows();
              const results = [];
              for (const row of state.planRows.filter(r => r.yamlPlanAction && r.queueable)) {
                state.selectedActions = new Map([[row.id, queuePayload(row)]]);
                runAction = async (service, data) => results.push([row.reportKey, row.data, service, data]);
                await buildApprovedYamlPlanFromQueue();
              }
              process.stdout.write(JSON.stringify(results));
            })();
        """, encoding="utf-8")
        process = subprocess.run(["node", str(script)], input=json.dumps(panel._load_panel_data(self.root, {})),
                                 capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr[-1000:])
        results = json.loads(process.stdout)
        self.assertEqual({row[0] for row in results}, {
            "build_alexa_yaml_plan", "build_yaml_editor", "build_yaml_cleanup_plan", "build_semantic_yaml_plan",
            "build_semantic_device_model", "build_master_feature_wizard", "build_master_feature_create_plan",
            "build_approved_yaml_plan",
        })
        for source, preview, service, data in results:
            with self.subTest(source=source, service=service):
                if source == "build_yaml_editor":
                    self.assertEqual(preview["report_path"], plan["path"])
                apply = "apply_alexa_yaml_plan"
                result = self.call(apply, **panel._clean_action(apply, preview))
                self.assertEqual(result["status"], "DRY_RUN")
                self.assertEqual(result["selected_actions"], 1)
                approved = self.call(service, **panel._clean_action(service, data))
                self.assertEqual(approved["counts"]["safe_actions"], 1)
                self.assertEqual(approved["source_yaml_path"], self.yaml.name)
        self.assertEqual(self.yaml.read_text(encoding="utf-8"), self.original)
