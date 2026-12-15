"""Exercise the real queue with offline services and synthetic report evidence."""

import json
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from asm_test_paths import COMPONENT as PKG


class QueueMembershipSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not available")
        bundle = runpy.run_path(str(PKG / "panel_js.py"))["PANEL_JS"]
        cls.bundle = bundle[:bundle.index('    document.querySelectorAll("[data-open-expert]")')]

    def run_scenario(self, options=None, setup=""):
        harness = """
        const config=JSON.parse(process.argv[2]);
        const control={value:config.confirm===undefined?'EXECUTE':config.confirm};
        const document={getElementById:()=>control};
        const calls=[];
        Date.now=()=>Date.parse('2026-10-20T13:00:00Z');
        persistQueueState=()=>{};loadData=async()=>{};setStatus=()=>{};
        confirmQueueExecute=async()=>config.accept!==false;
        const endpoint={entity_id:'light.synthetic_lamp',name:'Synthetic lamp',manufacturer:'Home Assistant',endpoint_id_masked:'sha1:endpoint01'};
        const target={name:'New room',group_id_masked:'sha1:newgroup01'};
        const report=(key,data,extra={})=>({available:true,path:'/reports/'+key+'.json',file:key+'.json',
          generated_at:'2026-10-20T12:00:00Z',data,...extra});
        const action=(id,service,group,entity='light.synthetic_lamp')=>({id,service,executeAllowed:true,stale:false,
          data:{entity_id:entity,group_name:group}});
        const add=action('add','add_endpoint_to_group','New room');
        const remove=action('remove','remove_endpoint_from_group','Old room');
        state.data={reports:{inventory:report('before',{}),add_endpoint_to_group:report('before-add',{})}};
        let serial=0;
        runAction=async(service,data,options)=>{
          calls.push({service,data,options});
          if(service==='add_endpoint_to_group'){
            if(config.addThrow) throw new Error('Synthetic ADD timeout');
            if(!config.staleAdd){
              const currentEndpoint={...endpoint,...(config.wrongEndpoint?{entity_id:'light.other'}:{})};
              const currentGroup={...target,...(config.wrongGroup?{name:'Other room'}:{})};
              const row={operation:'ADD',endpoint:currentEndpoint,group:currentGroup,status:200,
                ok:config.addBusinessFailure?false:true,errors:config.addBusinessFailure?['Synthetic failure']:[]};
              if(config.missingAddOk)delete row.ok;
              state.data.reports.add_endpoint_to_group=report('addition-'+(++serial),{rows:[row]},
                {observation:{execute:!config.addPreview,ok:config.addBusinessFailure?false:true,has_errors:!!config.addBusinessFailure}});
            }
            return {ok:!config.addHttpFailure,operation_ok:!config.addBusinessFailure,observed:true,outcome:config.addBusinessFailure?"failed":"executed"};
          }
          if(service==='refresh_inventory'){
            if(config.inventoryThrow) throw new Error('Synthetic inventory timeout');
            if(!config.staleInventory){
              const members=config.noMembership?[]:[{member_id_masked:endpoint.endpoint_id_masked,group_id_masked:target.group_id_masked}];
              const groups=config.targetMissing?[]:[target,
                {name:'Old room',group_id_masked:'sha1:oldgroup01'},
                {name:'Second old room',group_id_masked:'sha1:oldgroup02'}];
              const endpoints=config.duplicateEndpoint?[endpoint,{...endpoint}]:[endpoint,...(config.extraEndpoints||[])];
              state.data.reports.inventory=report('inventory-'+(++serial),{endpoints,groups,members},
                {counts:{endpoints:config.truncatedInventory?2:endpoints.length,groups:groups.length,members:members.length}});
            }
            return {ok:!config.inventoryHttpFailure,operation_ok:true,observed:true,outcome:"executed"};
          }
          return {ok:true,operation_ok:true,observed:true,outcome:"executed"};
        };
        """
        body = """
        (async()=>{
          let selected=[remove,add];
        """ + setup + """
          state.data.reports.build_room_sync_plan=report("plan",{}, {revision:"a".repeat(64)});
          state.planRows=selected.map((item,actionIndex)=>({...item,actionIndex,queueable:true,
            reportKey:"build_room_sync_plan",bucket:"manual_review_actions"}));
          state.selectedActions=new Map(state.planRows.map(item=>[item.id,{...queuePayload(item),stale:item.stale}]));
          for(const item of state.selectedActions.values()) {
            queuePreviews.set(item.selection,{at:Date.now(),token:"ticket",fingerprint:JSON.stringify(item)});
          }
          await runQueuedActions(config.execute!==false);
          process.stdout.write(JSON.stringify({calls,result:state.lastQueueResult}));
        })().catch(error=>{console.error(error);process.exitCode=1;});
        """
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "queue-safety.js"
            target.write_text(self.bundle + harness + body, encoding="utf-8")
            output = subprocess.run(["node", str(target), json.dumps(options or {})],
                                    capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(output.returncode, 0, output.stderr[-4000:])
        return json.loads(output.stdout)

    def mutations(self, result):
        return [call["service"] for call in result["calls"] if call["service"] != "refresh_inventory"]

    def evaluate(self, code):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "display.js"
            target.write_text(self.bundle + code, encoding="utf-8")
            output = subprocess.run(["node", str(target)], capture_output=True,
                                    text=True, encoding="utf-8", timeout=30)
        self.assertEqual(output.returncode, 0, output.stderr[-4000:])
        return json.loads(output.stdout)

    def test_storage_restores_selection_only_and_drops_invalid_plans(self):
        results = self.evaluate("""
          const storage=new Map();
          const localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)};
          const report={available:true,generated_at:new Date().toISOString(),file:"plan.json",revision:"a".repeat(64),
            data:{safe_actions:[{service:"rename_endpoint",data:{name:"Sensitive",new_name:"Another"}}]}};
          state.data={reports:{build_room_sync_plan:report}}; buildPlanRows();
          const row=state.planRows[0],entry=queuePayload(row);
          state.selectedActions.set(entry.id,entry);
          storage.set(QUEUE_RESULT_STORAGE_KEY,"old");
          state.lastQueueResult={secret:"sensitive"};
          persistQueueState();const raw=storage.get(QUEUE_STORAGE_KEY);
          loadQueueState();reconcileQueueWithPlanRows();
          const restored=state.selectedActions.size;
          storage.set(QUEUE_STORAGE_KEY,JSON.stringify([entry]));
          loadQueueState();reconcileQueueWithPlanRows();
          const legacy=state.selectedActions.size;
          const sizes=[];
          for (const rows of [[],[row,row],[{...row,queueable:false}],[{...row,raw:{blocked:true}}]]) {
            state.planRows=rows; storage.set(QUEUE_STORAGE_KEY,raw);
            loadQueueState();reconcileQueueWithPlanRows();sizes.push(state.selectedActions.size);
          }
          process.stdout.write(JSON.stringify({raw,restored,legacy,sizes,results:storage.has(QUEUE_RESULT_STORAGE_KEY)}));
        """)
        self.assertEqual(results["restored"], 1)
        self.assertEqual(results["legacy"], 0)
        self.assertFalse(results["results"])
        self.assertNotIn("Sensitive", results["raw"])
        self.assertNotIn("rename_endpoint", results["raw"])
        self.assertEqual(results["sizes"], [0] * 4)

    def test_no_dispatch_on_revoked_expired_or_changed_proposals(self):
        result = self.evaluate("""
          const document={getElementById:()=>({value:"EXECUTE"})};
          (async()=>{
          let calls=0;runAction=async()=>{calls++;return {ok:true}};loadData=async()=>{};setStatus=()=>{};
          for (const kind of ["absent","unknown","revoked","expired","changed","dialog","revision","old"]) {
            const report={available:true,generated_at:new Date().toISOString(),file:"plan.json",revision:"a".repeat(64),
              data:{safe_actions:[{service:"rename_endpoint",data:{name:"Synthetic",new_name:"Changed"}}]}};
            state.data={reports:{build_room_sync_plan:report}}; buildPlanRows();
            const row=state.planRows[0],entry=queuePayload(row);
            state.selectedActions=new Map([[entry.id,entry]]);
            rememberPreview(entry,{observed:kind!=="unknown",operation_ok:true,outcome:"preview",preview_token:"test"});
            if(kind==="absent")state.planRows=[];
            if(kind==="revoked")row.executeAllowed=false;
            if(kind==="expired")queuePreviews.get(entry.selection).at-=300001;
            if(kind==="changed")row.data.new_name="Different";
            if(kind==="revision")report.revision="b".repeat(64);
            if(kind==="old")report.generated_at="2020-01-01T10:00:00Z";
            confirmQueueExecute=async()=>{if(kind==="dialog")state.planRows=[]; return true;};
            await runQueuedActions(true);
          }
          process.stdout.write(JSON.stringify({calls}));
                  })();
        """)
        self.assertEqual(result["calls"], 0)

    def test_homeless_rows_show_distinct_device_names_in_same_room(self):
        rows = self.evaluate("""
          const source = ['Synthetic motion A', 'Synthetic motion B'].map((name,index)=>({
            name,entity_id:'binary_sensor.synthetic_motion_'+index,manufacturer:'Synthetic vendor',
            suggested_actions:[{service:'add_endpoint_to_group',
              data:{entity_id:'binary_sensor.synthetic_motion_'+index,group_name:'Synthetic room'}}]
          }));
          state.data={reports:{build_homeless_triage:{path:'/synthetic/triage.json',data:{rows:source}}}};
          buildPlanRows();
          process.stdout.write(JSON.stringify(state.planRows.map(row=>({
            label:readableAffectedObject(row),data:row.data,endpoint:row.raw.source_endpoint
          }))));
        """)
        self.assertEqual([row["label"] for row in rows], [
            "Synthetic motion A → Synthetic room", "Synthetic motion B → Synthetic room"])
        self.assertEqual(rows[0]["data"], {
            "entity_id": "binary_sensor.synthetic_motion_0", "group_name": "Synthetic room"})
        self.assertEqual(rows[1]["endpoint"]["name"], "Synthetic motion B")

    def test_membership_display_falls_back_to_entity_without_changing_selector(self):
        row = self.evaluate("""
          const row=normalizePlanRow('synthetic','Synthetic','manual_review_actions',
            {service:'remove_endpoint_from_group',
             data:{entity_id:'light.synthetic_lamp',group_name:'Old room'}},0);
          process.stdout.write(JSON.stringify({label:readableAffectedObject(row),data:row.data}));
        """)
        self.assertEqual(row["label"], "light.synthetic_lamp → Old room")
        self.assertEqual(row["data"], {"entity_id": "light.synthetic_lamp", "group_name": "Old room"})

    def test_hierarchy_warnings_are_readable_and_preserve_incomplete_scope(self):
        rows = self.evaluate("""
          const codes=['alexa_room_hierarchy_incomplete','alexa_room_hierarchy_cycle','alexa_room_identity_ambiguous'];
          process.stdout.write(JSON.stringify(codes.map(code=>resolveVoiceCommandItem({
            room:'Synthetic floor',phrase:'Alexa, synthetic phrase',warnings:[code],
            included_rooms:['Synthetic floor','Synthetic room'],scope_complete:false,
            hierarchy_issues:['synthetic_missing_child']
          },{}))));
        """)
        for row in rows:
            self.assertEqual(row["title"], "Struttura dei gruppi Alexa da verificare")
            self.assertNotIn("condizione da verificare nei dettagli", row["desc"])
            self.assertEqual(dict(row["focus"])["Stanze incluse nell'analisi"],
                             "Synthetic floor, Synthetic room")
            self.assertIn("Dati incompleti", dict(row["focus"])["Completezza dei gruppi"])
            self.assertEqual(row["risk"]["label"], "SIMULAZIONE")

    def test_remove_first_selection_is_reordered_and_membership_is_reread(self):
        result = self.run_scenario()
        self.assertEqual([call["service"] for call in result["calls"]],
                         ["add_endpoint_to_group", "refresh_inventory", "remove_endpoint_from_group"])
        self.assertTrue(result["calls"][0]["options"]["reload"])
        self.assertTrue(all(row["ok"] for row in result["result"]["results"]))

    def test_failed_or_uncertain_add_never_removes_old_membership(self):
        for options in [
            {"addBusinessFailure": True}, {"addHttpFailure": True}, {"addThrow": True},
            {"missingAddOk": True}, {"addPreview": True}, {"staleAdd": True},
            {"wrongEndpoint": True}, {"wrongGroup": True},
        ]:
            with self.subTest(options=options):
                result = self.run_scenario(options)
                self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])
                self.assertFalse(any(call["service"] == "refresh_inventory" for call in result["calls"]))
                self.assertTrue(result["result"]["results"][-1]["skipped"])

    def test_missing_stale_failed_or_partial_membership_observation_blocks_remove(self):
        for options in [
            {"noMembership": True}, {"targetMissing": True}, {"inventoryThrow": True},
            {"staleInventory": True}, {"inventoryHttpFailure": True},
            {"truncatedInventory": True}, {"duplicateEndpoint": True},
        ]:
            with self.subTest(options=options):
                result = self.run_scenario(options)
                self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])
                self.assertTrue(result["result"]["results"][-1]["skipped"])

    def test_successful_http_without_changed_add_report_is_uncertain(self):
        result = self.run_scenario({"staleAdd": True})
        self.assertEqual(result["result"]["results"][-1]["error"], "target_group_add_result_not_fresh")

    def test_one_add_can_unlock_two_removes_but_each_has_a_fresh_read(self):
        result = self.run_scenario(setup="""
          selected=[remove,action('remove-second','remove_endpoint_from_group','Second old room'),add];
        """)
        self.assertEqual([call["service"] for call in result["calls"]],
                         ["add_endpoint_to_group", "refresh_inventory", "remove_endpoint_from_group",
                          "refresh_inventory", "remove_endpoint_from_group"])
        self.assertEqual(len(result["result"]["results"]), 3)

    def test_failed_add_does_not_block_independent_endpoint_action(self):
        result = self.run_scenario({"addBusinessFailure": True}, setup="""
          selected=[remove,add,action('independent','remove_endpoint_from_group','Other room','light.other')];
        """)
        self.assertEqual(self.mutations(result), ["add_endpoint_to_group", "remove_endpoint_from_group"])
        self.assertEqual(result["calls"][-1]["data"]["entity_id"], "light.other")

    def test_standalone_remove_keeps_its_existing_contract(self):
        result = self.run_scenario(setup="selected=[remove];")
        self.assertEqual([call["service"] for call in result["calls"]], ["remove_endpoint_from_group"])
        self.assertTrue(result["calls"][0]["options"]["execute"])

    def test_multiple_targets_and_unverifiable_cross_selector_pair_fail_closed(self):
        result = self.run_scenario(setup="""
          selected=[remove,add,action('add-second','add_endpoint_to_group','Second new room')];
        """)
        self.assertNotIn("remove_endpoint_from_group", self.mutations(result))
        result = self.run_scenario(setup="""
          delete remove.data.entity_id;remove.data.endpoint_id='raw-synthetic-id';
        """)
        self.assertNotIn("remove_endpoint_from_group", self.mutations(result))
        self.assertEqual(result["result"]["results"][0]["error"], "endpoint_dependency_uncertain")

    def test_raw_id_only_move_cannot_authorize_dependent_removal(self):
        result = self.run_scenario(setup="""
          for(const item of [add,remove]){delete item.data.entity_id;item.data.endpoint_id='raw-synthetic-id';}
        """)
        self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])
        self.assertEqual(result["result"]["results"][-1]["error"], "target_group_add_selector_unverifiable")

    def test_raw_selectors_cannot_be_ignored_when_entity_and_name_are_present(self):
        for setup in [
            "add.data.endpoint_id='rawA';remove.data.endpoint_id='rawB';",
            "remove.data.endpoint_id='rawB';",
            "add.data.group_id='raw-target';",
            "remove.data.group_id='raw-source';",
        ]:
            with self.subTest(setup=setup):
                result = self.run_scenario(setup=setup)
                self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])

    def test_add_optional_name_and_manufacturer_must_match_observation(self):
        for setup in [
            "add.data.manufacturer='Other vendor';",
            "add.data.name='Other lamp';",
        ]:
            with self.subTest(setup=setup):
                result = self.run_scenario(setup=setup)
                self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])
                self.assertEqual(result["result"]["results"][-1]["error"], "target_group_add_selector_mismatch")

    def test_remove_all_qualifiers_must_select_only_the_added_endpoint(self):
        for setup in [
            "remove.data.manufacturer='Other vendor';",
            "remove.data.name='Other lamp';",
        ]:
            with self.subTest(setup=setup):
                result = self.run_scenario(setup=setup)
                self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])
                self.assertEqual(result["result"]["results"][-1]["error"],
                                 "source_endpoint_selector_not_unique_or_mismatched")

    def test_broad_remove_even_allow_multiple_cannot_touch_another_endpoint(self):
        result = self.run_scenario({"extraEndpoints": [{
            "entity_id": "light.other", "name": "Synthetic lamp",
            "manufacturer": "Home Assistant", "endpoint_id_masked": "sha1:other"
        }]}, setup="""
          add.data.name='Synthetic lamp';
          delete remove.data.entity_id;remove.data.name='Synthetic lamp';remove.data.allow_multiple=true;
        """)
        self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])
        self.assertEqual(result["result"]["results"][-1]["error"],
                         "source_endpoint_selector_not_unique_or_mismatched")

    def test_distinct_name_aliases_are_not_assumed_to_be_distinct_devices(self):
        result = self.run_scenario(setup="""
          delete add.data.entity_id;delete remove.data.entity_id;
          add.data.name='Synthetic lamp';remove.data.name='Synthetic alias';
          endpoint.endpoint_name='Synthetic alias';
        """)
        self.assertNotIn("remove_endpoint_from_group", self.mutations(result))
        self.assertEqual(result["result"]["results"][0]["error"], "endpoint_dependency_uncertain")

    def test_name_selector_requires_matching_observed_endpoint(self):
        result = self.run_scenario(setup="""
          for(const item of [add,remove]){delete item.data.entity_id;item.data.name='Synthetic lamp';item.data.manufacturer='Home Assistant';}
        """)
        self.assertEqual(self.mutations(result), ["add_endpoint_to_group", "remove_endpoint_from_group"])

    def test_never_remove_the_same_group_just_added(self):
        result = self.run_scenario(setup="remove.data.group_name='New room';")
        self.assertEqual(self.mutations(result), ["add_endpoint_to_group"])
        self.assertEqual(result["result"]["results"][-1]["error"], "target_group_is_removal_target")

    def test_dry_run_preserves_order_and_does_not_add_cloud_reads(self):
        result = self.run_scenario({"execute": False})
        self.assertEqual([call["service"] for call in result["calls"]],
                         ["remove_endpoint_from_group", "add_endpoint_to_group"])
        self.assertTrue(all(not call["options"]["execute"] for call in result["calls"]))
        self.assertTrue(all(call["options"]["reload"] for call in result["calls"]))

    def test_confirmation_and_stale_gates_are_preserved(self):
        for options in [{"confirm": ""}, {"accept": False}]:
            with self.subTest(options=options):
                result = self.run_scenario(options)
                self.assertEqual(result["calls"], [])
        result = self.run_scenario(setup="add.stale=true;")
        self.assertEqual(result["calls"], [])
        self.assertTrue(all(row["skipped"] for row in result["result"]["results"]))

    def test_unapproved_add_cannot_unlock_remove(self):
        result = self.run_scenario(setup="add.executeAllowed=false;")
        self.assertEqual(result["calls"], [])
        self.assertTrue(all(row["skipped"] for row in result["result"]["results"]))


if __name__ == "__main__":
    unittest.main()
