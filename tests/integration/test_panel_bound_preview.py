"""Exercise the actual panel HTTP handler with synthetic plans and cloud IDs."""

import asyncio
from datetime import datetime, timedelta
import importlib
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from test_c3_confirm_gating import FakeCall, FakeHass, fa
from test_configured_ignore_paths import SchemaAwareServices

panel = importlib.import_module("alexa_surface_manager.panel")
proof = importlib.import_module("alexa_surface_manager.panel_evidence")


class Request(dict):
    async def json(self):
        return self.payload


class View(panel.AlexaSurfaceManagerPanelActionView):
    def json(self, body, status_code=200):
        return status_code, body


class BoundPreview(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.directory = Path(root.name)
        self.account = "first"
        self.endpoint = {"endpoint_id": "id-one", "name": "Original"}
        self.action = {"service": "rename_endpoint", "data": {"name": "Original", "new_name": "Next"}}
        self.plan = {"generated_at": datetime.now().isoformat(), "safe_actions": [self.action]}
        self.file = self.directory / "build_room_sync_plan_20261201_120000.json"
        self.report_count = 1
        self.row_status = "DRY_RUN"
        self.calls = []
        self.writes = []
        self.data = {panel.DATA_CLIENT: self, panel.CONF_OUTPUT_DIR: ".", panel.DATA_PANEL_REGISTERED: True}
        self.hass = SimpleNamespace(services=self, data={fa.DOMAIN: self.data}, config=SimpleNamespace(
            path=lambda: str(self.directory)), async_add_executor_job=self.job)
        self.user = SimpleNamespace(id="admin", is_admin=True, is_active=True)
        self.write_plan()

    def write_plan(self):
        self.file.write_text(json.dumps(self.plan), encoding="utf-8")
        self.key = {"report_key": "build_room_sync_plan", "file": self.file.name,
                    "revision": proof.revision(self.plan)}

    async def job(self, func, *args):
        return func(*args)

    async def async_account_identity(self):
        return self.account

    async def async_call(self, domain, service, data, blocking):
        self.calls.append(service)
        proof.guard_panel_account(self.account)
        proof.guard_panel_target(service, endpoint=self.endpoint)
        if data.get("execute"):
            self.writes.append(data)
        for i in range(self.report_count):
            payload = {"execute": data["execute"], "matched": 1,
                       "rows": [{"ok": data["execute"], "status": 200 if data["execute"] else self.row_status}]}
            proof.record_panel_report(service, f"{service}_{i}.json", payload)

    async def call(self, token=None, **changes):
        request = Request(hass_user=self.user)
        request.app = {"hass": self.hass}
        request.payload = {**self.action, "plan_key": self.key, "execute": token is not None,
                           "confirm_execute": "EXECUTE", "preview_token": token, **changes}
        return await View().post(request)

    async def preview(self):
        status, response = await self.call()
        self.assertEqual(status, 200)
        self.assertEqual(response["report_file"], "rename_endpoint_0.json")
        self.assertNotIn("id-one", str(response))
        return response["preview_token"]

    async def test_empty_yaml_selection_stops_before_service_dispatch(self):
        for data in ({}, {"actions": []}, {"actions": [None]}):
            with self.subTest(data=data):
                result = await self.call(service="build_approved_yaml_plan", data=data, plan_key=None)
                self.assertEqual(result, (409, {"ok": False, "error": "yaml_selection_required"}))
        self.assertEqual(self.calls, [])

    async def test_selection_validation_returns_a_panel_error_without_a_preview(self):
        invalid = panel.ServiceValidationError("Rebuild the editor.")
        with patch.object(self, "async_call", side_effect=invalid):
            result = await self.call(
                service="build_approved_policy_plan", plan_key=None,
                data={"entries": [{"key": "homeless_names", "value": "Fixture"}]},
            )
        self.assertEqual(result, (400, {"ok": False, "error": "Rebuild the editor."}))
        self.assertFalse(self.writes)

    async def test_observed_preview_permits_exactly_one_write(self):
        token = await self.preview()
        self.assertFalse(self.writes)
        self.assertEqual((await self.call(token))[0], 200)
        self.assertEqual((await self.call(token))[0], 409)
        self.assertEqual(len(self.writes), 1)

    async def test_missing_other_failed_and_duplicate_reports_issue_no_ticket(self):
        for self.report_count, self.row_status in [(0, "DRY_RUN"), (2, "DRY_RUN"), (1, "BLOCKED")]:
            response = (await self.call())[1]
            self.assertNotIn("preview_token", response)
        self.assertNotIn("preview_token", (await self.call(plan_key=None))[1])
        self.assertEqual((await self.call("invented"))[0], 409)
        self.assertFalse(self.writes)

    async def test_change_in_user_account_action_or_resolved_cloud_target_stops_execute(self):
        token = await self.preview()
        self.user.id = "other"
        self.assertEqual((await self.call(token))[0], 409)
        token = await self.preview()
        self.account = "second"
        self.assertEqual((await self.call(token))[0], 409)
        token = await self.preview()
        self.assertEqual((await self.call(token, data={**self.action["data"], "new_name": "Different"}))[0], 409)
        token = await self.preview()
        self.endpoint["endpoint_id"] = "id-two"
        self.assertEqual((await self.call(token))[0], 409)
        self.assertFalse(self.writes)
        with proof.capture_panel_report("rename_endpoint", "account"):
            with self.assertRaises(proof.PanelRejected):
                proof.guard_panel_account("another")
        proof.guard_panel_account("direct service")

    async def test_removed_changed_or_superseded_plan_cannot_be_executed(self):
        token = await self.preview()
        self.file.unlink()
        self.assertEqual((await self.call(token))[0], 409)
        self.write_plan()
        token = await self.preview()
        self.file.write_text("{}", encoding="utf-8")
        self.assertEqual((await self.call(token))[0], 409)
        self.write_plan()
        token = await self.preview()
        self.file.with_name("build_room_sync_plan_20261201_120001.json").write_text("{}", encoding="utf-8")
        self.assertEqual((await self.call(token))[0], 409)
        self.assertFalse(self.writes)
        self.assertEqual(len(self.calls), 3)

    async def test_duplicate_blocked_undated_and_stale_plans_fail_before_dispatch(self):
        for changes in ({"blocked_actions": [self.action]}, {"safe_actions": []},
                        {"safe_actions": [self.action, self.action]}, {"generated_at": None},
                        {"generated_at": (datetime.now() - timedelta(days=2)).isoformat()},
                        {"safe_actions": [{**self.action, "execute_allowed": False}]},
                        {"safe_actions": [{**self.action, "risk_level": "blocked"}]}):
            original = self.plan
            self.plan = {**self.plan, **changes}
            self.write_plan()
            self.assertEqual((await self.call())[0], 409)
            self.plan = original
        self.assertFalse(self.calls)

    async def test_expired_ticket_fails_without_cloud_call(self):
        with patch.object(panel, "time", SimpleNamespace(time=time.time, monotonic=lambda: 0)):
            token = await self.preview()
        with patch.object(panel, "time", SimpleNamespace(time=time.time, monotonic=lambda: 300)):
            self.assertEqual((await self.call(token))[0], 409)
        self.assertFalse(self.writes)

    async def test_new_workflow_quarantines_previous_optional_plan(self):
        token = await self.preview()
        workflow = self.directory / "run_voice_ready_check_20261202_120000.json"
        workflow.write_text(json.dumps({"results": [
            {"service": "build_room_sync_plan", "status": "SKIPPED"},
            {"service": "audit_alexa_yaml", "status": "OPTIONAL_UNAVAILABLE"},
        ]}), encoding="utf-8")
        reports = panel._load_panel_data(self.directory, {})["reports"]
        self.assertFalse(reports["build_room_sync_plan"]["available"])
        self.assertNotIn("data", reports["build_room_sync_plan"])
        self.assertEqual((await self.call(token))[0], 409)
        self.assertFalse(self.writes)

    async def test_rollback_requires_explicit_recoverable_history(self):
        path = self.directory / "apply_repair_plan_20261201_120000.json"
        row = {"section": "rooms", "ok": True, "status": "EXECUTED",
               "rollback_action": {"service": "rename_endpoint", "data": {"new_name": "Original"}}}
        for execute, ok, count in [(False, True, 0), (True, False, 0), (True, True, 1)]:
            payload = {"execute": execute, "results": [{**row, "ok": ok}]}
            path.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(panel._report_history(self.directory, "apply_repair_plan")[0]["recoverable"], count)
            if not count:
                with self.assertRaises(proof.PanelRejected):
                    panel._check_rollback_path(self.directory, {"report_path": str(path)})
        panel._check_rollback_path(self.directory, {"report_path": str(path)})
        for data in ({}, {"report_path": str(self.file)}, {"report_path": str(path), "plan_path": str(self.file)}):
            with self.assertRaises(proof.PanelRejected):
                panel._check_rollback_path(self.directory, data)
        self.assertEqual((await self.call(service="rollback_apply_report", plan_key=None, data={}))[0], 409)
        self.assertFalse(self.calls)

    async def test_masked_identity_keeps_action_data_unchanged(self):
        data = {"endpoint_id": "opaque", "new_name": "Next"}
        row = panel._limit_section({"service": "rename_endpoint", "data": data})
        self.assertEqual(row["data"], data)
        self.assertEqual(row["endpoint_id_masked"], panel.stable_mask("opaque"))

    async def test_all_four_through_schemas_handlers_and_disk_reports(self):
        hass = self.hass = FakeHass(str(self.directory))
        hass.services = SchemaAwareServices()
        client = fa.AlexaCloudClient(hass)
        hass.data[fa.DOMAIN].update({
            panel.DATA_CLIENT: client, panel.CONF_OUTPUT_DIR: ".", panel.DATA_PANEL_REGISTERED: True,
        })
        inventory = {"generated_at": self.plan["generated_at"], "endpoints": [self.endpoint],
                     "groups": [{"name": "Room", "group_id": "g"}], "members": [], "counts": {}}
        client.async_account_identity = AsyncMock(return_value="account")
        client.async_fetch_inventory = AsyncMock(return_value=inventory)
        client.async_fetch_inventory_fresh = AsyncMock(return_value=inventory)
        client._async_login = AsyncMock(return_value=SimpleNamespace(close=AsyncMock()))
        client._async_gql = AsyncMock(return_value={"ok": True, "status": 200, "body": {"data": {}}})
        fa._async_register_services(hass)

        async def route(domain, service, data, blocking):
            self.assertTrue(blocking)
            validated = hass.services.schemas[service](data)
            await asyncio.create_task(hass.services.handlers[service](FakeCall(validated)))

        hass.services.async_call = route
        for index, (service, data) in enumerate((
            ("rename_endpoint", {"name": "Original", "new_name": "Next"}),
            ("rename_group", {"group_name": "Room", "new_name": "Next room"}),
            ("add_endpoint_to_group", {"group_name": "Room", "name": "Original"}),
            ("remove_endpoint_from_group", {"group_name": "Room", "name": "Original"}),
        )):
            with self.subTest(service=service):
                self.action = {"service": service, "data": data}
                self.plan["safe_actions"] = [self.action]
                self.write_plan()
                status, dry = await self.call()
                self.assertEqual(status, 200)
                self.assertIn("preview_token", dry)
                self.assertEqual(client._async_gql.await_count, index)
                status, result = await self.call(dry["preview_token"])
                self.assertEqual(status, 200)
                self.assertEqual(client._async_gql.await_count, index + 1)
                self.assertNotEqual(dry["report_file"], result["report_file"])
                disk = json.loads((self.directory / result["report_file"]).read_text(encoding="utf-8"))
                self.assertEqual(result["report_revision"], proof.revision(disk))
                self.assertTrue(disk["execute"])
                self.assertTrue(disk["rows"][0]["ok"])
                self.assertEqual((await self.call(dry["preview_token"]))[0], 409)

    async def test_interleaved_requests_do_not_borrow_reports(self):
        async def sample(number):
            with proof.capture_panel_report("inventory") as evidence:
                await asyncio.sleep(0)
                proof.record_panel_report("inventory", f"{number}.json", {})
                proof.record_panel_report("other", "unrelated.json", {})
                return evidence.file
        self.assertEqual(await asyncio.gather(sample(1), sample(2)), ["1.json", "2.json"])
