"""ASM-026. Advisor, plan, single-use queue and readback with synthetic groups."""

import asyncio
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from asm_test_paths import COMPONENT
from test_c3_confirm_gating import FakeCall, FakeHass, fa
from test_configured_ignore_paths import SchemaAwareServices
from test_panel_bound_preview import Request, View, panel


class GroupRenameFlow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.hass = FakeHass(tmp.name)
        self.hass.services = SchemaAwareServices()
        client = self.client = fa.AlexaCloudClient(self.hass)
        self.hass.data[fa.DOMAIN].update({
            panel.DATA_CLIENT: client, panel.CONF_OUTPUT_DIR: ".", panel.DATA_PANEL_REGISTERED: True,
        })
        self.names = {"id-first": "Room A", "id-second": "Room B"}
        self.mask = panel.stable_mask("id-first")
        self.request = {"name": "Room A", "new_name": "Studio", "group_id_masked": self.mask}
        self.complete = True
        client.async_account_identity = AsyncMock(return_value="account")
        client._async_fetch_inventory_from_cloud = AsyncMock(side_effect=self.inventory)
        client._async_login = AsyncMock(return_value=SimpleNamespace(close=AsyncMock()))
        client._async_gql = AsyncMock(side_effect=self.update)
        fa._async_register_services(self.hass)

        async def route(domain, service, data, blocking):
            self.assertTrue(blocking)
            validated = self.hass.services.schemas[service](data)
            await asyncio.create_task(self.hass.services.handlers[service](FakeCall(validated)))

        self.hass.services.async_call = route

    def inventory(self):
        groups = [{"group_id": gid, "name": name, "group_id_masked": panel.stable_mask(gid)}
                  for gid, name in self.names.items()]
        return {
            "generated_at": datetime.now().astimezone().isoformat(),
            "query_status": {"device_groups": {"ok": True, "status": 200, "errors": []},
                             "device_groups_complete": self.complete, "device_groups_next_token_present": False},
            "endpoints": [], "groups": groups, "members": [], "counts": {"groups": len(groups)},
        }

    def update(self, login, query, variables):
        args = variables["input"]
        self.assertEqual(args["deviceGroupId"], "id-first")
        self.names["id-first"] = args["friendlyName"]
        group = {"friendlyName": {"value": {"text": args["friendlyName"]}}}
        return {"ok": True, "status": 200, "body": {"data": {"updateDeviceGroup": {"deviceGroup": group}}}}

    async def call(self, service="build_rename_advisor", data=None, **extra):
        request = Request(hass_user=SimpleNamespace(id="admin", is_admin=True, is_active=True))
        request.app = {"hass": self.hass}
        request.payload = dict(service=service, data=data or {}, **extra)
        return await View().post(request)

    async def propose(self):
        status, response = await self.call(group_rename=self.request)
        self.assertEqual(status, 200, response)
        report = panel._load_panel_data(self.directory, {})["reports"]["build_rename_advisor"]
        self.assertNotIn("id-first", json.dumps(report))
        self.assertEqual(report["revision"], response["report_revision"])
        row, = report["data"]["group_rows"]
        action, = row["suggested_actions"]
        self.assertEqual(action["status"], "manual_review")
        self.assertEqual(action["data"]["expected_current_name"], self.request["name"])
        self.assertEqual(action["data"]["new_name"], self.request["new_name"])
        self.action = dict(service=action["service"], data=action["data"],
                           plan_key=dict(report_key="build_rename_advisor",
                                         file=report["file"], revision=report["revision"]))

    async def preview(self):
        status, response = await self.call(**self.action)
        self.assertEqual(status, 200, response)
        self.client._async_gql.assert_not_awaited()
        return dict(**self.action, execute=True, preview_token=response["preview_token"], confirm_execute="EXECUTE")

    async def test_explicit_rename_through_schema_plan_and_one_use_preview(self):
        await self.propose()
        self.assertEqual((await self.call(**self.action, execute=True, confirm_execute="EXECUTE"))[0], 409)
        confirmed = await self.preview()
        self.assertEqual((await self.call(**{**confirmed, "confirm_execute": ""}))[0], 400)
        status, result = await self.call(**confirmed)
        self.assertEqual(status, 200)
        report = json.loads((self.directory / result["report_file"]).read_text(encoding="utf-8"))
        self.assertEqual(report["rows"][0]["response_name"], "Studio")
        self.assertEqual(self.names, {"id-first": "Studio", "id-second": "Room B"})
        self.assertEqual((await self.call(**confirmed))[0], 409)
        self.client._async_gql.assert_awaited_once()

    async def test_panel_exposes_completeness_without_exporting_query_errors(self):
        for complete in (True, False):
            self.complete = complete
            self.assertEqual((await self.call(service="refresh_inventory"))[0], 200)
            report = panel._load_panel_data(self.directory, {})["reports"]["inventory"]
            self.assertEqual(report["groups_complete"], complete)
            self.assertNotIn("query_status", report["data"])

    async def test_automatic_advice_only_for_an_unambiguous_available_name(self):
        self.names["id-first"] = "Example_room"
        for other, expected in (("Room B", 1), ("Example Room", 0), ("EXAMPLE_ROOM", 0)):
            self.names["id-second"] = other
            result = fa._rename_advisor_report(self.inventory(), manufacturer="", include_external=False)
            self.assertEqual(result["counts"]["suggested_actions"], expected)
            if expected:
                action, = result["group_rows"][0]["suggested_actions"]
                self.assertEqual(action["data"]["new_name"], "Example Room")
        self.client._async_gql.assert_not_awaited()

    async def test_missing_ambiguous_stale_or_invalid_input_never_creates_a_proposal(self):
        for changes in ({"new_name": value} for value in ("", None, " Room", "Room\nB", 3, "ROOM  A", "Ｒoom b")):
            self.assertEqual((await self.call(group_rename={**self.request, **changes}))[0], 409)
        for changes in ({"group_id_masked": "wrong"}, {"execute": True}, {"name": "Unknown"}):
            self.assertEqual((await self.call(group_rename={**self.request, **changes}))[0], 409)
        self.assertEqual((await self.call(group_rename=self.request, data={"output_dir": "elsewhere"}))[0], 409)
        self.names["id-third"] = "ROOM a"
        self.assertEqual((await self.call(group_rename=self.request))[0], 409)
        self.assertFalse(list(self.directory.iterdir()))
        self.client._async_gql.assert_not_awaited()

    async def test_replaced_group_before_preview_and_after_preview_are_both_rejected(self):
        await self.propose()
        self.names["replacement"] = self.names.pop("id-first")
        self.assertEqual((await self.call(**self.action))[0], 409)
        self.names["id-first"] = self.names.pop("replacement")
        confirmed = await self.preview()
        self.names["replacement"] = self.names.pop("id-first")
        self.assertEqual((await self.call(**confirmed))[0], 409)
        self.client._async_gql.assert_not_awaited()

    async def test_changed_name_collision_partial_inventory_or_changed_plan_block_execution(self):
        await self.propose()
        altered = deepcopy(self.action)
        altered["data"]["new_name"] = "Other"
        self.assertEqual((await self.call(**altered))[0], 409)
        confirmed = await self.preview()
        self.names["id-second"] = "STUDIO"
        self.assertEqual((await self.call(**confirmed))[0], 409)
        self.names["id-second"] = "Room B"
        confirmed = await self.preview()
        self.complete = False
        self.assertEqual((await self.call(**confirmed))[0], 409)
        self.complete = True
        confirmed = await self.preview()
        self.request["new_name"] = "Other"
        await self.propose()
        self.assertEqual((await self.call(**confirmed))[0], 409)
        self.client._async_gql.assert_not_awaited()

    async def test_duplicate_or_revoked_advice_never_gets_a_ticket(self):
        await self.propose()
        path = self.directory / self.action["plan_key"]["file"]
        original = json.loads(path.read_text(encoding="utf-8"))
        for case in ("revoked", "duplicate", "wrong_source"):
            report = deepcopy(original)
            row, = report["group_rows"]
            if case == "revoked":
                row["status"] = "revoked"
            elif case == "duplicate":
                report["endpoint_rows"].append(row)
            else:
                report["endpoint_rows"].append(report["group_rows"].pop())
            path.write_text(json.dumps(report), encoding="utf-8")
            self.action["plan_key"]["revision"] = panel.revision(report)
            self.assertEqual((await self.call(**self.action))[0], 409)
        self.client._async_gql.assert_not_awaited()


@unittest.skipUnless(shutil.which("node"), "node not available")
class GroupRenameQueue(unittest.TestCase):
    def test_queue_requires_fresh_readback_of_the_same_group(self):
        source = runpy.run_path(str(COMPONENT / "panel_js.py"))["PANEL_JS"]
        js = source[:source.index('    document.querySelectorAll("[data-open-expert]")')]
        harness = r"""
        const assert = require("node:assert/strict");
        const old = "Room A", next = "Studio", mask = "masked";
        const group = {name:old,group_id_masked:mask};
        const action = {service:"rename_group", data:{group_name:old,expected_current_name:old,new_name:next}};
        const report = data=>({available:true, generated_at:new Date().toISOString(),
          file:"test.json",revision:"a".repeat(64),counts:{groups:1},data});
        const advisor=report({group_rows:[{group,suggested_actions:[action]}]});
        const row = {group, response_name:next, new_name:next};
        const result = {observed:true,outcome:"executed",report_revision:advisor.revision};
        state.data={reports:{build_rename_advisor:advisor,rename_group:report({rows:[row]})}};
        buildPlanRows();
        const [item] = currentQueueRows().values();
        assert.equal(item.target, "Room A → Studio");
        assert.ok(item.executeAllowed);
        const snapshot={...report({groups:[{...group,name:next}]}),groups_complete:true};
        state.data.reports.inventory=snapshot;
        let observed=true;
        runAction=async service=>{assert.equal(service,"refresh_inventory");return {observed,operation_ok:true}};
        (async()=>{
          const verify=()=>verifyRenamedGroup(item,result);
          assert.equal(await verify(),true);
          snapshot.groups_complete=false;
          assert.equal(await verify(),false);
          snapshot.groups_complete=true;
          observed=false;
          assert.equal(await verify(),false);
          observed=true;
          snapshot.counts.groups=2;
          assert.equal(await verify(),false);
          snapshot.counts.groups=1;
          snapshot.data.groups[0].group_id_masked="changed";
          assert.equal(await verify(),false);
          snapshot.data.groups[0]=group;
          assert.equal(await verify(),false);
          advisor.data.group_rows[0].blocked=true;
          buildPlanRows();
          assert.equal(currentQueueRows().size,0);
        })().catch(error=>{console.error(error);process.exitCode=1});
        """
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "rename.js"
            file.write_text(js + harness, encoding="utf-8")
            result = subprocess.run(["node", str(file)], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-1000:])
