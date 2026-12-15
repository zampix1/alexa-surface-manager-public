"""Explicit physical plans cannot acquire writes through default repair calls."""
from datetime import datetime, timedelta, timezone
import importlib
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from test_c3_confirm_gating import fa, FakeCall, _make, _handlers, _write_plan
from test_mutation_selectors import complete

p = importlib.import_module("alexa_surface_manager.physical_plan")


class PhysicalPlanTest(unittest.TestCase):
    def make(self):
        calls = []
        async def create(name, *, execute):
            calls.append((name, execute))
            return {"status": "EXECUTED" if execute else "DRY_RUN", "ok": execute, "errors": []}
        return SimpleNamespace(async_create_group=create), calls

    def plan(self, names=("Example room",)):
        return {"physical_contract_version": 1,
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
                "physical_actions": [{"type": "create_alexa_group", "payload": {
                    "type": "create_alexa_group", "group_name": name, "scope": "area"}} for name in names]}

    def test_builder_and_preview_never_create(self):
        client, calls = self.make()
        plan = complete(p.build_physical_plan(None, client, [{"type": "create_alexa_group", "group_name": "Example room", "scope": "area"}]))
        report = complete(p.apply_physical_plan(None, client, plan, execute=False, max_actions=1))
        self.assertEqual(report["counts"]["applied"], 0)
        self.assertTrue(calls and all(not execute for _, execute in calls))

    def test_builder_rejects_duplicate_normalized_groups(self):
        client, calls = self.make()
        with self.assertRaises(p.HomeAssistantError):
            complete(p.build_physical_plan(None, client, [{"type": "create_alexa_group", "group_name": name, "scope": "area"} for name in ("Example", "ＥＸＡＭＰＬＥ")]))
        self.assertFalse(any(execute for _, execute in calls))

    def test_all_local_preconditions_checked_before_any_write(self):
        client, calls = self.make()
        plan = self.plan()
        plan["physical_actions"].insert(0, {"type": "set_device_area", "payload": {}})
        with patch.object(p, "apply_ha_action", return_value={"status": "ERROR", "ok": False}):
            with self.assertRaises(p.HomeAssistantError):
                complete(p.apply_physical_plan(None, client, plan, execute=True, max_actions=2))
        self.assertEqual(calls, [])

    def test_uncertain_creation_stops_remaining_writes(self):
        client, calls = self.make()
        original = client.async_create_group
        async def create(name, *, execute):
            if execute:
                calls.append((name, True))
                raise TimeoutError("private response")
            return await original(name, execute=False)
        client.async_create_group = create
        report = complete(p.apply_physical_plan(None, client, self.plan(("One", "Two")), execute=True, max_actions=2))
        self.assertEqual([name for name, write in calls if write], ["One"])
        self.assertEqual(report["counts"]["failed"], 1)
        self.assertEqual(report["counts"]["skipped"], 1)

    def test_expired_or_insufficient_budget_blocks_all_writes(self):
        for mode in ("expired", "budget"):
            client, calls = self.make()
            plan = self.plan()
            if mode == "expired":
                plan["expires_at"] = "2020-01-01T00:00:00+00:00"
            with self.assertRaises(p.HomeAssistantError):
                complete(p.apply_physical_plan(None, client, plan, execute=True, max_actions=0 if mode == "budget" else 1))
            self.assertEqual(calls, [])

    def test_registered_apply_requires_confirm_section_and_hash(self):
        for missing in ("confirm", "section", "hash"):
            hass, client, directory, keep = _make()
            self.addCleanup(keep["_tmp"].cleanup)
            filename = _write_plan(directory, "build_repair_plan_physical.json", self.plan())
            data = {"report_path": filename, "execute": True, "confirm": missing != "confirm"}
            if missing != "section":
                data["sections"] = ["physical_changes"]
            with patch.object(p, "apply_physical_plan", new=AsyncMock()) as apply:
                with self.assertRaises(fa.HomeAssistantError):
                    complete(_handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN](FakeCall(data)))
                apply.assert_not_awaited()
