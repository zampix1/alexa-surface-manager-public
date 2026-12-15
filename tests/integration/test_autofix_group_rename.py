"""ASM-026. Group renames need a reviewed panel action, never an automatic fix."""

import unittest
from unittest.mock import AsyncMock

from test_c3_confirm_gating import FakeCall, _handlers, _make, _write_plan, fa
from test_mutation_selectors import complete


class AutofixGroupRenameTest(unittest.TestCase):
    def setUp(self):
        hass, self.client, self.root, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.handlers = _handlers(hass)
        self.client.async_write_report = AsyncMock(return_value="report.json")
        self.client.async_rename_group = AsyncMock()
        self.data = {"group_name": "Room A", "expected_current_name": "Room A", "new_name": "Room B"}

    def plan(self, data, *, action=None, row=None, report=None, service=fa.SERVICE_RENAME_GROUP):
        proposal = {"service": service, "data": data, **(action or {})}
        finding = {"reason": "explicit_rename", "suggested_actions": [proposal], **(row or {})}
        source = {"findings": {"rooms": [finding]}, **(report or {})}
        path = _write_plan(self.root, "build_repair_plan_fixture.json", source)
        complete(self.handlers[fa.SERVICE_BUILD_AUTOFIX_PLAN](FakeCall({"report_path": path})))
        return self.client.async_write_report.await_args.args[1]

    def test_strong_selectors_still_require_review(self):
        for selector in ({"group_name": "Room A"}, {"group_id": "group-a", "execute": False}):
            with self.subTest(selector=selector):
                data = {**selector, "expected_current_name": "Room A", "new_name": "Room B"}
                plan = self.plan(data)
                self.assertEqual(plan["safe_actions"], [])
                self.assertEqual(plan["blocked_actions"], [])
                (item,) = plan["manual_review_actions"]
                self.assertEqual(item["data"], data)
                self.assertEqual(item["direction"], "alexa")
                self.assertEqual(item["review_reason"], "rename_group_requires_manual_review")
                path = _write_plan(self.root, "build_autofix_plan_fixture.json", plan)
                apply = self.handlers[fa.SERVICE_APPLY_AUTOFIX_PLAN]
                options = {"report_path": path, "execute": True, "confirm": True}
                complete(apply(FakeCall(options)))
                self.assertEqual(self.client.async_write_report.await_args.args[1]["results"], [])
                complete(apply(FakeCall({**options, "include_manual_review": True})))
                (result,) = self.client.async_write_report.await_args.args[1]["results"]
                self.assertEqual(result["status"], "SKIPPED")
        self.client.async_rename_group.assert_not_awaited()

    def test_missing_ambiguous_or_malformed_fields_are_blocked(self):
        for data in (
            ["invalid"],
            {"expected_current_name": "Room A", "new_name": "Room B"},
            {"group_name": "Room A", "new_name": "Room B"},
            {**self.data, "group_id": " "},
            {**self.data, "group_name": "Other"},
            {**self.data, "new_name": ""},
            {**self.data, "new_name": 5},
            {**self.data, "new_name": "room   a"},
            {**self.data, "execute": True},
            {**self.data, "execute": 0},
            {**self.data, "output_dir": "other"},
            {**self.data, "allow_multiple": True},
        ):
            with self.subTest(data=data):
                plan = self.plan(data)
                self.assertEqual(plan["safe_actions"], [])
                self.assertEqual(plan["manual_review_actions"], [])
                (blocked,) = plan["blocked_actions"]
                self.assertEqual(blocked["blocked_reason"], "invalid_group_rename")
                self.assertEqual(blocked["risk_level"], "blocked")

    def test_source_veto_is_preserved_including_parent_rows(self):
        for veto in (
            {"report": {"blocked": True}}, {"row": {"blocked_reason": "test"}},
            {"action": {"status": "revoked"}}, {"action": {"execute_allowed": False}},
            {"action": {"risk_level": "blocked"}},
        ):
            with self.subTest(veto=veto):
                plan = self.plan(self.data, **veto)
                self.assertEqual(plan["safe_actions"], [])
                self.assertEqual(plan["manual_review_actions"], [])
                (blocked,) = plan["blocked_actions"]
                self.assertEqual(blocked["data"], self.data)
                self.assertEqual(blocked["blocked_reason"], "rename_group_source_blocked")

    def test_unrelated_unsupported_action_keeps_the_fallback(self):
        (item,) = self.plan(self.data, service="unknown_service")["manual_review_actions"]
        self.assertEqual(item["review_reason"], "unsupported_or_not_implemented")
