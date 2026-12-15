"""ASM-016. Only explicit selections from the policy editor may produce a plan."""

import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

import voluptuous as vol
import yaml

from test_c3_confirm_gating import FakeCall, _make, fa
from test_configured_ignore_paths import SchemaAwareServices
from alexa_surface_manager import panel
from alexa_surface_manager.report_helpers import ServiceValidationError

SERVICE = fa.SERVICE_BUILD_APPROVED_POLICY_PLAN
FIRST = {"key": "homeless_names", "value": "First"}
SECOND = {"key": "homeless_names", "value": "Second"}


class ApprovedPolicySelectionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass, self.client, root, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.hass.services = SchemaAwareServices()
        fa._async_register_services(self.hass)
        self.schema = self.hass.services.schemas[SERVICE]
        self.handler = self.hass.services.handlers[SERVICE]
        self.client.async_write_report = AsyncMock(return_value="approved.json")
        self.policy = Path(root) / "ignore.yaml"
        self.policy.write_text("homeless_names: [Existing]\n", encoding="utf-8")
        self.editor = Path(root) / "editor.json"
        self.source = fa._policy_editor_report(
            self.client.inventory,
            {"path": str(self.policy.resolve()), "exists": True, "homeless_names": ["Existing"]},
            [],
            {"suggested_ignore_entries": [
                {**FIRST, "reason": "review", "name": "Fixture"}, SECOND,
                {"key": "homeless_names", "value": "Existing"},
            ]},
        )
        self.editor.write_text(json.dumps(self.source), encoding="utf-8")
        self.paths = {"ignore_path": self.policy.name, "report_path": self.editor.name}

    async def reject(self, data):
        original = self.policy.read_bytes()
        with self.assertRaises(ServiceValidationError):
            await self.handler(FakeCall(self.schema(data)))
        self.client.async_write_report.assert_not_awaited()
        self.assertNotIn("last_approved_policy_plan", self.hass.data[fa.DOMAIN])
        self.assertEqual(self.hass.bus.events, [])
        self.assertEqual(self.client.fetch_calls, 0)
        self.assertEqual(self.policy.read_bytes(), original)

    async def test_empty_or_missing_never_means_all(self):
        with self.assertRaises(vol.Invalid):
            self.schema(self.paths)
        with self.assertRaises(ServiceValidationError):
            await self.handler(FakeCall(self.paths))
        await self.reject({**self.paths, "entries": []})

    async def test_panel_queue_selects_only_one_and_preserves_existing_rules(self):
        entry = {
            **FIRST, "canonical_key": FIRST["key"], "reason": "review",
            "source_name": "Fixture", "source_entity_id": "", "source_manufacturer": "",
            "source_bucket": "manual_review_actions", "approval_context": {"target": "First"},
        }
        data = panel._clean_action(SERVICE, {**self.paths, "entries": [entry]})
        panel._validate_plan_input(SERVICE, data)
        await self.handler(FakeCall(self.schema(data)))
        report = self.hass.data[fa.DOMAIN]["last_approved_policy_plan"]
        self.assertEqual(report["counts"]["selected_entries"], 1)
        self.assertEqual(report["selected_entries"][0]["name"], "Fixture")
        self.assertEqual(report["source_policy_editor_path"], str(self.editor.resolve()))
        self.assertEqual(yaml.safe_load(report["rendered_yaml"]), {"homeless_names": ["Existing", "First"]})
        self.assertEqual(self.policy.read_text(encoding="utf-8"), "homeless_names: [Existing]\n")
        self.client.async_write_report.assert_awaited_once()

    async def test_direct_caller_can_explicitly_choose_both_with_plan_path_alias(self):
        await self.handler(FakeCall(self.schema({
            "ignore_path": self.policy.name, "plan_path": self.editor.name,
            "entries": [{"canonical_key": SECOND["key"], "value": SECOND["value"]},
                        {"key": "ignored_names", "value": FIRST["value"]}],
        })))
        report = self.hass.data[fa.DOMAIN]["last_approved_policy_plan"]
        self.assertEqual(report["counts"]["selected_entries"], 2)
        self.assertEqual([row["value"] for row in report["selected_entries"]], ["Second", "First"])

    async def test_one_unapproved_entry_rejects_the_whole_selection(self):
        for invalid in (
            {}, FIRST, {**SECOND, "value": "Foreign"}, {**SECOND, "value": "second"},
            {**SECOND, "value": "Existing"}, {**SECOND, "value": 1}, {**SECOND, "value": "  "},
            {**SECOND, "key": "homeless_domains"}, {**SECOND, "canonical_key": "homeless_domains"},
            {**SECOND, "source_name": "Forged"}, {**SECOND, "execute": True},
            {**SECOND, "status": "already_present"},
        ):
            with self.subTest(invalid=invalid):
                await self.reject({**self.paths, "entries": [FIRST, invalid]})

    async def test_missing_ambiguous_stale_or_invalid_sources(self):
        data = {**self.paths, "entries": [FIRST]}
        await self.reject({"entries": [FIRST]})
        await self.reject({**data, "ignore_path": "different.yaml"})
        await self.reject({**data, "plan_path": self.editor.name, "report_path": "different.json"})
        await self.reject({**data, "report_path": "../outside.json"})
        self.editor.write_text("bad JSON", encoding="utf-8")
        await self.reject(data)
        row = {**FIRST, "status": "suggested"}
        for source in (
            [], {}, {"suggested_entries": []}, {"suggested_entries": [FIRST]},
            {"suggested_entries": [row, row]}, {**self.source, "errors": ["read failure"]},
            {**self.source, "status": "blocked"}, {**self.source, "complete": False},
            {"suggested_entries": [{**row, "blocked": True}]},
        ):
            with self.subTest(source=source):
                self.editor.write_text(json.dumps(source), encoding="utf-8")
                await self.reject(data)
        self.editor.write_text(json.dumps(self.source), encoding="utf-8")
        self.policy.write_text("homeless_names: [Existing, FIRST]\n", encoding="utf-8")
        await self.reject(data)
