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
from unittest.mock import patch

from test_c3_confirm_gating import fa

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
        self.data = {panel.DATA_CLIENT: self, panel.CONF_OUTPUT_DIR: "."}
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

    async def test_interleaved_requests_do_not_borrow_reports(self):
        async def sample(number):
            with proof.capture_panel_report("inventory") as evidence:
                await asyncio.sleep(0)
                proof.record_panel_report("inventory", f"{number}.json", {})
                proof.record_panel_report("other", "unrelated.json", {})
                return evidence.file
        self.assertEqual(await asyncio.gather(sample(1), sample(2)), ["1.json", "2.json"])
