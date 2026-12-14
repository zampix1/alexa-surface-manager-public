"""Drive the panel queue end to end against an in-memory Alexa inventory."""

import runpy
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "node not available")
class EndpointQueue(unittest.TestCase):
    def run_scenario(self, mode):
        source = runpy.run_path(str(Path(__file__).resolve().parents[1] / "panel_js.py"))["PANEL_JS"]
        js = source[:source.index('    document.querySelectorAll("[data-open-expert]")')]
        harness = r"""
        const assert = require("node:assert/strict");
        const missing = process.argv[2] === "missing";
        const control = {value:""};
        const document = {getElementById:id=>id === "queue-confirm" ? control : null};
        const window = {confirm:()=>true};
        render = setStatus = ()=>{};
        const rename = "rename_endpoint", add = "add_endpoint_to_group", remove = "remove_endpoint_from_group";
        const original = "Synthetic Lamp", changed = "Test Lamp";
        const selector = {entity_id:"light.synthetic_lamp", manufacturer:"Home Assistant"};
        const endpoint = {...selector, name:original, endpoint_id_masked:"masked-lamp"};
        const groups = ["Room A", "Room B"].map(name=>({name, group_id_masked:"masked-"+name}));
        const [a,b] = groups.map(group=>group.name);
        const reports = {}, memberships = new Set(), tickets = new Map(), calls = [];
        let serial = 0;
        function report(data, extra={}) {
          return {available:true, generated_at:new Date().toISOString(), file:++serial+".json",
            revision:serial.toString(16).padStart(64,"0"), data, ...extra};
        }
        function inventory() {
          const members = groups.filter(g=>memberships.has(g.name)).map(g=>({
            group_id_masked:g.group_id_masked, member_id_masked:endpoint.endpoint_id_masked
          }));
          return report({endpoints:[{...endpoint}], groups, members},
            {groups_complete:true, counts:{endpoints:1, groups:2, members:members.length}});
        }
        const response = body=>({ok:true, text:async()=>JSON.stringify(body)});
        authFetch = async (path, options)=>{
          if (path.endsWith("/panel-data")) return response({reports});
          assert.ok(path.endsWith("/action"));
          const {service, data, plan_key, preview_token, execute=false, confirm_execute} = JSON.parse(options.body);
          let result, token;
          if (service === "refresh_inventory") {
            calls.push("read");
            reports.inventory = result = inventory();
          } else {
            const plan = reports.build_autofix_plan;
            assert.deepEqual(plan_key, {report_key:"build_autofix_plan", file:plan.file, revision:plan.revision});
            assert.equal(data.entity_id, endpoint.entity_id);
            assert.equal(data.manufacturer, endpoint.manufacturer);
            const request = {service, data, plan_key};
            const group = groups.find(g=>g.name === data.group_name);
            const row = {status:execute ? 200 : "DRY_RUN", ok:execute, errors:[]};
            if (service === rename) {
              assert.equal(data.expected_current_name, endpoint.name);
              Object.assign(row, endpoint, {new_name:data.new_name});
            } else {
              assert.ok(group && [add,remove].includes(service));
              Object.assign(row, {operation:service === add ? "ADD" : "REMOVE", endpoint:{...endpoint}, group});
            }
            if (!execute) {
              token = "preview-"+serial;
              tickets.set(token, request);
            } else {
              assert.equal(confirm_execute, "EXECUTE");
              assert.deepEqual(tickets.get(preview_token), request);
              tickets.delete(preview_token);
              calls.push(service);
              if (service === rename) endpoint.name = row.response_name = data.new_name;
              else if (service === remove) memberships.delete(group.name);
              // Simulate an acknowledged ADD that never appears in the new inventory.
              else if (!missing || group.name !== b) memberships.add(group.name);
            }
            reports[service] = result = report({rows:[row]}, {observation:{execute, matched:1}});
          }
          return response({ok:true, report_file:result.file, report_revision:result.revision, preview_token:token});
        };
        async function queue(...actions) {
          state.selectedActions.clear();
          reports.build_autofix_plan = report({manual_review_actions:actions});
          await loadData();
          for (const item of currentQueueRows().values()) state.selectedActions.set(item.id, item);
          assert.deepEqual([...state.selectedActions.values()].map(item=>item.service), actions.map(a=>a.service));
          calls.length = 0;
          await runQueuedActions(false);
          assert.deepEqual(state.lastQueueResult.results.map(r=>r.ok), actions.map(()=>true));
          assert.deepEqual(calls, []);
          control.value = "EXECUTE";
          await runQueuedActions(true);
          return state.lastQueueResult.results;
        }
        async function check(name, rooms) {
          const result = await runAction("refresh_inventory");
          assert.ok(result.observed && result.operation_ok);
          const data = state.data.reports.inventory.data;
          assert.equal(data.endpoints[0].name, name);
          assert.deepEqual(data.members.map(m=>m.group_id_masked), rooms.map(room=>"masked-"+room));
        }
        const change = (name,new_name)=>({service:rename, data:{...selector,name,expected_current_name:name,new_name}});
        const member = (service,group_name)=>({service, data:{...selector,group_name}});
        (async()=>{
          await check(original, []);
          assert.ok((await queue(change(original,changed)))[0].ok);
          await check(changed, []);
          assert.ok((await queue(member(add,a)))[0].ok);
          await check(changed, [a]);
          // Deliberately select REMOVE first. Only the queue may reorder the operations.
          const move = await queue(member(remove,a), member(add,b));
          assert.deepEqual(calls, missing ? [add,"read"] : [add,"read",remove]);
          assert.deepEqual(move.map(row=>row.ok), [true,!missing]);
          if (missing) {
            assert.ok(move[1].skipped);
            assert.equal(move[1].error, "target_group_membership_not_verified");
            return check(changed, [a]);
          }
          await check(changed, [b]);
          assert.ok((await queue(member(remove,b)))[0].ok);
          await check(changed, []);
          assert.ok((await queue(change(changed,original)))[0].ok);
          await check(original, []);
          assert.equal(tickets.size, 0);
        })().then(()=>console.log("done")).catch(error=>{console.error(error);process.exitCode=1;});
        """
        result = subprocess.run(["node", "-", mode], input=js + harness, capture_output=True,
                                text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-2500:])
        self.assertEqual(result.stdout.strip(), "done")

    def test_rename_add_move_remove_and_restore(self):
        self.run_scenario("success")

    def test_unobserved_add_keeps_original_membership(self):
        self.run_scenario("missing")
