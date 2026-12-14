"""Exercise direct editor selections and the panel's post-write inventory checks."""

import runpy
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "node not available")
class DeviceEditorPanel(unittest.TestCase):
    def run_panel(self, scenario):
        source = runpy.run_path(str(Path(__file__).resolve().parents[1] / "panel_js.py"))["PANEL_JS"]
        js = source[:source.index('    document.querySelectorAll("[data-open-expert]")')]
        harness = r"""
        const assert = require("node:assert/strict");
        const document = {getElementById:id=>id==="queue-confirm" ? {value:""} : null};
        render = setStatus = ()=>{};
        const endpoint = {name:"Test Lamp", endpoint_id_masked:"masked-device"};
        const source = {name:"Room A", group_id_masked:"masked-a"};
        const destination = {name:"Room B", group_id_masked:"masked-b"};
        const move = {operation:"move", endpoint, source, destination};
        const rename = {operation:"rename", endpoint, new_name:"New Lamp"};
        let serial = 0;
        function report(data) {
          return {available:true, generated_at:new Date().toISOString(), data,
            file:++serial+".json", revision:serial.toString(16).padStart(64,"0")};
        }
        """
        script = js + harness + "\n(async()=>{\n" + scenario + """
        })().then(()=>console.log("done")).catch(error=>{console.error(error);process.exitCode=1;});
        """
        result = subprocess.run(["node", "-"], input=script, capture_output=True,
                                text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-2500:])
        self.assertEqual(result.stdout.strip(), "done")

    def test_move_preview_requires_both_actions_for_one_selection(self):
        self.run_panel(r"""
        function row(service, room) {
          return {endpoint, device_change:move, suggested_actions:[
            {service, data:{name:endpoint.name, group_name:room.name}}]};
        }
        const rows = [row("add_endpoint_to_group",destination), row("remove_endpoint_from_group",source)];
        const advisor = {endpoint, device_change:rename, suggested_actions:[{service:"rename_endpoint",
          data:{name:endpoint.name, expected_current_name:endpoint.name, new_name:rename.new_name}}]};
        state.data = {reports:{build_room_membership_editor:report({rows}),
          build_rename_advisor:report({endpoint_rows:[advisor]})}};
        loadData = async()=>buildPlanRows();
        await loadData();
        const actions = [...currentQueueRows().values()];
        const [add,remove] = actions.filter(a=>a.deviceChange?.operation==="move");
        const other = actions.find(a=>a.deviceChange?.operation==="rename");
        assert.ok(deviceActionsMatch([other],rename));
        assert.ok(deviceActionsMatch([add,remove],move));
        let previews = 0;
        runAction = async()=>({operation_ok:true, observed:true, outcome:"preview", preview_token:String(++previews)});
        for (const selection of [[add],[remove],[add,other],[add,remove,other]]) {
          state.selectedActions = new Map(selection.map(a=>[a.id,a]));
          await runQueuedActions(false);
          assert.equal(previews,0);
          assert.ok(state.lastQueueResult.results.every(r=>r.skipped && !r.ok));
        }
        state.selectedActions = new Map([add,remove].map(a=>[a.id,a]));
        await runQueuedActions(false);
        assert.equal(previews,2);
        assert.ok(state.lastQueueResult.results.every(r=>r.ok));
        """)

    def test_verify_requires_fresh_identity_and_final_memberships(self):
        self.run_panel(r"""
        function inventory(rooms, device=endpoint) {
          const members = rooms.map(g=>({member_id_masked:device.endpoint_id_masked, group_id_masked:g.group_id_masked}));
          return {...report({endpoints:[device], groups:[source,destination], members}),
            endpoints_complete:true, groups_complete:true, counts:{endpoints:1,groups:2,members:members.length}};
        }
        let snapshot;
        const response = data=>({ok:true, text:async()=>JSON.stringify(data)});
        authFetch = async(path,options)=>{
          if (path.endsWith("/panel-data")) return response({reports:{inventory:snapshot}});
          assert.deepEqual(JSON.parse(options.body),{service:"refresh_inventory",data:{}});
          return response({ok:true,report_file:snapshot.file,report_revision:snapshot.revision});
        };
        async function verify(change, next, expected) {
          snapshot = next;
          assert.equal(await verifyDeviceChange(change),expected);
        }
        await verify(rename,inventory([], {...endpoint,name:rename.new_name}),true);
        await verify(rename,inventory([]),false);
        await verify({operation:"add",endpoint,destination},inventory([destination]),true);
        await verify({operation:"remove",endpoint,source},inventory([]),true);
        await verify(move,inventory([destination]),true);
        await verify(move,snapshot,false);  // Replayed notification, same file and revision.
        await verify(move,{...inventory([destination]),generated_at:new Date(0).toISOString()},false);
        await verify(move,{...inventory([destination]),groups_complete:false},false);
        await verify(move,{...inventory([destination]),endpoints_complete:false},false);
        await verify(move,inventory([destination],{name:endpoint.name}),false);
        await verify(move,inventory([destination],{...endpoint,endpoint_id_masked:"another-device"}),false);
        const replacement = {...destination,group_id_masked:"another-room"};
        const wrongRoom = inventory([replacement]);
        wrongRoom.data.groups[1] = replacement;
        await verify(move,wrongRoom,false);
        await verify(move,inventory([source,destination]),false);
        await verify(move,inventory([]),false);
        """)
