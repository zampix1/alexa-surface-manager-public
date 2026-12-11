"""Operational panel behaviour with synthetic reports and an offline DOM.

No Home Assistant, Alexa account, browser session or cloud request is used.
"""

from __future__ import annotations

import ast
import json
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
FIXTURES = json.loads((PKG / "tests/fixtures/guided_panel_states.json").read_text(encoding="utf-8"))
NOW = "Date.parse('2026-10-20T13:00:00Z')"


class GuidedPanelBehaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not available")
        js = runpy.run_path(str(PKG / "panel_js.py"))["PANEL_JS"]
        cls.bundle = js[:js.index('    document.querySelectorAll("[data-open-expert]")')]

    def run_js(self, body):
        dom = """
        class Element {
          constructor(tag) {this.tagName=tag; this.children=[]; this.events={}; this.attrs={}; this.disabled=false; this.dataset={}; this.textContent='';}
          append(...nodes) {this.children.push(...nodes);}
          appendChild(node) {this.children.push(node); return node;}
          replaceChildren(...nodes) {this.children=[...nodes];}
          setAttribute(name,value) {this.attrs[name]=value;}
          addEventListener(event,fn) {this.events[event]=fn;}
          scrollIntoView() {}
        }
        const elements = new Map();
        const document={getElementById:id=>{if(!elements.has(id)) elements.set(id,new Element('div'));return elements.get(id);},createElement:tag=>new Element(tag)};
        const flatten = el => [el,...el.children.flatMap(child=>typeof child==='object'?flatten(child):[])];
        const fixture = JSON.parse(process.argv[2]);
        const now = Date.parse('2026-10-20T13:00:00Z'); Date.now = () => now;
        """
        script = dom + self.bundle + "\n(async()=>{\n" + body + "\n})().catch(err=>{console.error(err);process.exitCode=1;});"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "guided-panel.js"
            target.write_text(script, encoding="utf-8")
            result = subprocess.run(["node", str(target), json.dumps(FIXTURES)], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])
        return json.loads(result.stdout)

    def test_fresh_stale_missing_and_failed_observations(self):
        result = self.run_js("""
          process.stdout.write(JSON.stringify({
            fresh:functionalEvidence(fixture.fresh,'inventory',now),
            stale:functionalEvidence(fixture.stale,'inventory',now),
            missing:functionalEvidence(fixture.missing,'inventory',now),
            failed:functionalEvidence(fixture.failure,'start_discovery',now),
            membership:functionalEvidence(fixture.failure,'sync_rooms_from_ha_areas',now)
          }));
        """)
        self.assertEqual(result["fresh"]["label"], "Fotografia disponibile")
        self.assertEqual(result["stale"]["kind"], "stale")
        self.assertEqual(result["missing"]["label"], "Non verificata")
        self.assertEqual(result["failed"]["label"], "Ultimo tentativo fallito")
        self.assertEqual(result["membership"]["kind"], "failed")
        self.assertIn("non dimostra lo stato attuale", result["failed"]["detail"])

    def test_discovery_request_or_dry_run_never_proves_adoption(self):
        result = self.run_js("""
          const report={available:true,generated_at:'2026-10-20T12:00:00Z',observation:{execute:true,ok:true},counts:{endpoints:10}};
          const data={reports:{start_discovery:report}};
          const sent=functionalEvidence(data,'start_discovery',now);
          report.observation.execute=false;
          const preview=functionalEvidence(data,'start_discovery',now);
          process.stdout.write(JSON.stringify({sent,preview}));
        """)
        for evidence in result.values():
            self.assertEqual(evidence["label"], "Adozione non verificata")

    def test_filename_timestamp_is_explicit_and_bad_or_future_dates_fail_closed(self):
        result = self.run_js("""
          const report={available:true,file:'start_discovery_20261020_120000_2.json'};
          const date=reportTimestamp(report);
          const source=functionalEvidence({reports:{start_discovery:report}},'start_discovery',new Date(2026,9,20,13).getTime()).timestampSource;
          process.stdout.write(JSON.stringify({date,source,undated:reportFreshness({available:true},now).kind,future:reportFreshness({available:true,generated_at:'2026-10-21T12:00:00Z'},now).kind}));
        """)
        self.assertEqual(result["date"], "2026-10-20T12:00:00")
        self.assertEqual(result["source"], "Data dal nome del report")
        self.assertEqual(result["undated"], "undated")
        self.assertEqual(result["future"], "stale")

    def test_one_device_merges_reports_and_ignores_native_aggregate_rows(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildRows(); buildPlanRows(); state.insightRows=[
            {category:'native',entity:'light.fixture_lamp',name:'Alexa.BrightnessController',status:'unsupported'},
            {category:'native',entity:'',name:'Alexa.EndpointHealth',status:'warning'},
            {category:'voice',entity:'matched=3 expected_ha=4',name:'Accendi test',status:'warning'},
            {category:'yaml',area:'YAML',entity:'light.fixture_lamp',name:'Lampada test',status:'yaml_warning',detail:'issues: ha_entity_missing, alexa_endpoint_missing'}
          ];
          state.data.reports.audit_alexa_yaml={available:true,generated_at:'2026-10-20T12:00:01Z',data:{rows:[
            {entity_id:'light.fixture_lamp',yaml_name:'Lampada test',ha_state:null,issues:['ha_entity_missing','alexa_endpoint_missing']}
          ]}};
          const items=buildGuidedItems(state,state.data);
          process.stdout.write(JSON.stringify(items));
        """)
        self.assertEqual(len(result), 1)
        item = result[0]
        self.assertEqual(item["object"], "Lampada test")
        self.assertEqual(item["primaryCause"], "Entità non trovata in Home Assistant")
        self.assertEqual(len(item["plans"]), 1)
        self.assertNotIn("Alexa.BrightnessController", json.dumps(item))

    def test_plan_availability_rejects_missing_stale_failed_and_newer_sources(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildPlanRows(); const row=state.planRows[0];
          const fresh=guidedActionAvailability(row,fixture.fresh,now);
          const stale=guidedActionAvailability(row,fixture.stale,now);
          const missing=guidedActionAvailability(row,fixture.missing,now);
          const newer=structuredClone(fixture.fresh); newer.reports.inventory.generated_at='2026-10-20T12:30:00Z';
          const failed=structuredClone(fixture.fresh); failed.reports.build_room_sync_plan.observation={has_errors:true};
          process.stdout.write(JSON.stringify({fresh,stale,missing,newer:guidedActionAvailability(row,newer,now),failed:guidedActionAvailability(row,failed,now)}));
        """)
        self.assertTrue(result.pop("fresh")["available"])
        self.assertTrue(all(not case["available"] for case in result.values()))

    def test_selected_object_shows_effect_and_requires_observed_preview(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildRows(); buildPlanRows();
          state.guidedSelection=buildGuidedItems(state,state.data)[0].id;
          renderGuidedWorklist();
          let nodes=flatten(elements.get('overview-recs'));
          const before=nodes.find(el=>el.tagName==='button'&&el.textContent.startsWith('4 ·'));
          const text=nodes.map(el=>el.textContent).join(' ');
          const calls=[]; runAction=async(...args)=>{calls.push(args);return {operation_ok:true};};
          await nodes.find(el=>el.tagName==='button'&&el.textContent.startsWith('Vedi anteprima')).events.click();
          nodes=flatten(elements.get('overview-recs'));
          const after=nodes.find(el=>el.tagName==='button'&&el.textContent.startsWith('4 ·'));
          process.stdout.write(JSON.stringify({before:before.disabled,after:after.disabled,text,calls}));
        """)
        self.assertTrue(result["before"])
        self.assertFalse(result["after"])
        self.assertIn("Stanza test", result["text"])
        self.assertIn("Aggiungerebbe", result["text"])
        self.assertEqual(result["calls"][0][0], "add_endpoint_to_group")
        self.assertEqual(len(result["calls"][0]), 2)  # no execute/confirm options

    def test_missing_ha_entity_blocks_preview_even_with_a_plan(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildRows(); buildPlanRows();
          state.insightRows=[{category:'yaml',area:'YAML',entity:'light.fixture_lamp',name:'Lampada test',status:'yaml_warning',detail:'issues: ha_entity_missing'}];
          state.data.reports.audit_alexa_yaml={available:true,generated_at:'2026-10-20T12:00:01Z',data:{rows:[
            {entity_id:'light.fixture_lamp',yaml_name:'Lampada test',ha_state:null,issues:['ha_entity_missing']}
          ]}};
          state.guidedSelection=buildGuidedItems(state,state.data)[0].id; renderGuidedWorklist();
          const nodes=flatten(elements.get('overview-recs'));
          process.stdout.write(JSON.stringify({disabled:nodes.find(el=>el.tagName==='button'&&el.textContent.startsWith('Vedi anteprima')).disabled,text:nodes.map(el=>el.textContent).join(' ')}));
        """)
        self.assertTrue(result["disabled"])
        self.assertIn("Prima risolvi l'entità mancante", result["text"])

    def test_search_filters_names_without_becoming_an_action_count(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildRows(); buildPlanRows(); state.guidedSearch='nessun_risultato'; renderGuidedWorklist();
          process.stdout.write(JSON.stringify(flatten(elements.get('overview-recs')).map(el=>el.textContent).join(' ')));
        """)
        self.assertIn("Nessun oggetto corrisponde alla ricerca", result)

    def test_http_ok_without_report_change_is_not_functional_success(self):
        result = self.run_js("""
          state.data=fixture.fresh; authFetch=async()=>({ok:true});readJson=async()=>({ok:true});loadData=async()=>{};
          const result=await runAction('start_discovery');
          process.stdout.write(JSON.stringify({result,text:elements.get('status').textContent}));
        """)
        self.assertIsNone(result["result"]["operation_ok"])
        self.assertIn("non verificato", result["text"])

    def test_current_audit_overrides_stale_render_and_plan_missing_ha_claims(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildRows(); buildPlanRows();
          state.data.reports.audit_alexa_yaml={available:true,generated_at:'2026-10-20T12:01:00Z',data:{rows:[
            {entity_id:'light.fixture_lamp',yaml_name:'Lampada test',ha_state:'unknown',issues:['alexa_endpoint_missing']}
          ]}};
          state.data.reports.render_alexa_yaml={available:true,generated_at:'2026-07-05T00:00:00Z'};
          state.insightRows=[{category:'yaml',area:'YAML preview',entity:'light.fixture_lamp',name:'Lampada test',status:'yaml_blocked',detail:'ha_entity_missing'}];
          state.planRows[0].reason='ha_entity_missing';
          const item=buildGuidedItems(state,state.data)[0];
          process.stdout.write(JSON.stringify(item));
        """)
        self.assertEqual(result["primaryCause"], "Dispositivo non presente nell'inventario Alexa")
        self.assertNotIn("Entità non trovata", json.dumps(result["causes"]))
        self.assertEqual(len(result["plans"]), 1)  # keep proposal, never adopt its diagnosis

    def test_missing_ha_missing_alexa_and_unsupported_preview_have_separate_meanings(self):
        result = self.run_js("""
          const data={reports:{
            audit_alexa_yaml:{available:true,generated_at:'2026-10-20T12:00:00Z',data:{rows:[
              {entity_id:'light.missing_fixture',yaml_name:'Assente test',ha_state:null,issues:['ha_entity_missing','alexa_endpoint_missing']},
              {entity_id:'select.fixture_choice',yaml_name:'Scelta test',ha_state:'unknown',issues:['alexa_endpoint_missing']}
            ]}},
            build_native_discovery_preview:{available:true,generated_at:'2026-10-20T12:00:01Z',data:{rows:[
              {entity_id:'select.fixture_choice',warnings:['unsupported_domain_for_native_preview']}
            ]}}
          }};
          process.stdout.write(JSON.stringify(buildGuidedItems({},data)));
        """)
        by_entity = {item["entity"]: item for item in result}
        self.assertEqual(by_entity["light.missing_fixture"]["primaryCause"], "Entità non trovata in Home Assistant")
        existing = by_entity["select.fixture_choice"]
        self.assertEqual(existing["primaryCause"], "Dispositivo non presente nell'inventario Alexa")
        self.assertIn("anteprima nativa non supporta", existing["compatibility"])
        self.assertIn("skill effettivo non è verificato", existing["compatibility"])
        self.assertNotIn("Entità non trovata", json.dumps(existing["causes"]))

    def test_malformed_report_sections_cannot_crash_the_overview(self):
        result = self.run_js("""
          process.stdout.write(JSON.stringify(reportHasFailure({available:true,data:{rows:{bad:'shape'},results:null}})));
        """)
        self.assertFalse(result)

    def test_semantically_identical_old_and_new_proposals_keep_the_newest(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildRows(); buildPlanRows();
          const current=state.planRows[0];
          const old={...current,id:'old-proposal',reportKey:'build_autofix_plan',
            actionData:{group_name:'Stanza test',entity_id:'light.fixture_lamp',execute:true,confirm:true}};
          const fresh={...current,id:'fresh-proposal',actionData:{entity_id:'light.fixture_lamp',group_name:'Stanza test'}};
          state.data.reports.build_autofix_plan={available:true,file:'build_autofix_plan_20260710_120000.json'};
          const source={rows:state.rows,planRows:[old,fresh]};
          const first=buildGuidedItems(source,state.data)[0];
          source.planRows.reverse(); const reversed=buildGuidedItems(source,state.data)[0];
          process.stdout.write(JSON.stringify({ids:first.plans.map(row=>row.id),reversed:reversed.plans.map(row=>row.id),sources:first.diagnosticSources}));
        """)
        self.assertEqual(result["ids"], ["fresh-proposal"])
        self.assertEqual(result["reversed"], ["fresh-proposal"])
        self.assertEqual(result["sources"], ["audit_alexa_to_ha"])

    def test_distinct_destinations_group_ids_and_operations_are_not_merged(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildRows(); buildPlanRows(); const row=state.planRows[0];
          const make=(id,service,data)=>({...row,id,service,actionData:{entity_id:'light.fixture_lamp',...data}});
          const source={rows:state.rows,planRows:[
            make('one','add_endpoint_to_group',{group_name:'Stanza uno'}),
            make('two','add_endpoint_to_group',{group_name:'Stanza due'}),
            make('remove','remove_endpoint_from_group',{group_name:'Stanza uno'}),
            make('group-a','add_endpoint_to_group',{group_name:'Nome condiviso',group_id:'synthetic-group-a'}),
            make('group-b','add_endpoint_to_group',{group_name:'Nome condiviso',group_id:'synthetic-group-b'})
          ]};
          process.stdout.write(JSON.stringify(buildGuidedItems(source,state.data)[0].plans.map(row=>row.id)));
        """)
        self.assertEqual(result, ["one", "two", "remove", "group-a", "group-b"])

    def test_membership_errors_counter_is_a_failed_attempt_even_with_applied_rows(self):
        result = self.run_js("""
          const report={available:true,generated_at:'2026-10-20T12:00:00Z',observation:{execute:true},counts:{applied:1,failed:0,errors:1,skipped:1},data:{rows:[]}};
          const after={reports:{sync_rooms_from_ha_areas:report}};
          const evidence=functionalEvidence(after,'sync_rooms_from_ha_areas',now);
          state.data=fixture.missing; authFetch=async()=>({ok:true}); readJson=async()=>({ok:true}); loadData=async()=>{state.data=after;};
          const result=await runAction('sync_rooms_from_ha_areas',{}, {execute:true,confirmExecute:'EXECUTE'});
          process.stdout.write(JSON.stringify({evidence,result,text:elements.get('status').textContent}));
        """)
        self.assertEqual(result["evidence"]["label"], "Ultimo tentativo fallito")
        self.assertFalse(result["result"]["operation_ok"])
        self.assertIn("Ultimo tentativo fallito", result["text"])

    def test_newer_room_audit_does_not_disprove_canonical_missing_ha_observation(self):
        result = self.run_js("""
          state.data=fixture.fresh; state.data.reports.audit_alexa_to_ha.generated_at='2026-10-20T12:30:00Z';
          state.data.reports.build_room_sync_plan.generated_at='2026-10-20T12:31:00Z';
          state.data.reports.audit_alexa_yaml={available:true,generated_at:'2026-10-20T12:29:00Z',data:{rows:[
            {entity_id:'light.fixture_lamp',yaml_name:'Lampada test',ha_state:null,issues:['ha_entity_missing','alexa_endpoint_missing']}
          ]}};
          buildRows(); buildPlanRows(); const item=buildGuidedItems(state,state.data)[0]; state.guidedSelection=item.id;
          renderGuidedWorklist(); const buttons=flatten(elements.get('overview-recs')).filter(el=>el.tagName==='button');
          const blocked=buttons.find(el=>el.textContent.startsWith('Vedi anteprima')).disabled;
          state.data.reports.audit_alexa_yaml={available:true,generated_at:'2026-10-20T12:32:00Z',data:{rows:[
            {entity_id:'light.fixture_lamp',yaml_name:'Lampada test',ha_state:'on',issues:['alexa_endpoint_missing']}
          ]}};
          const recovered=buildGuidedItems(state,state.data)[0];
          process.stdout.write(JSON.stringify({cause:item.primaryCause,rank:item.primaryRank,blocked,recovered:recovered.primaryCause}));
        """)
        self.assertEqual(result["cause"], "Entità non trovata in Home Assistant")
        self.assertEqual(result["rank"], 0)
        self.assertTrue(result["blocked"])
        self.assertEqual(result["recovered"], "Dispositivo non presente nell'inventario Alexa")

    def test_yaml_orphan_cleanup_preview_is_available_but_add_requires_ha(self):
        result = self.run_js("""
          state.data=fixture.fresh;
          state.data.reports.audit_alexa_yaml={available:true,generated_at:'2026-10-20T12:20:00Z',data:{rows:[
            {entity_id:'light.fixture_lamp',yaml_name:'Lampada test',ha_state:null,issues:['ha_entity_missing','alexa_endpoint_missing']}
          ]}};
          state.data.reports.build_alexa_yaml_plan={available:true,generated_at:'2026-10-20T12:21:00Z'};
          buildRows(); buildPlanRows(); const baseline=state.planRows[0];
          const make=service=>({...baseline,id:service,reportKey:'build_alexa_yaml_plan',service,runService:'apply_alexa_yaml_plan',queueable:true,executeAllowed:false,yamlPlanAction:true,actionData:{entity_id:'light.fixture_lamp'}});
          const remove=make('yaml_remove_include_entity'); state.planRows=[remove];
          state.guidedSelection=buildGuidedItems(state,state.data)[0].id; renderGuidedWorklist();
          const preview=flatten(elements.get('overview-recs')).find(el=>el.tagName==='button'&&el.textContent.startsWith('Vedi anteprima'));
          process.stdout.write(JSON.stringify({cleanupDisabled:preview.disabled,
            removeConfig:guidedActionAvailability(make('yaml_remove_entity_config'),state.data,now),
            addConfig:guidedActionAvailability(make('yaml_add_entity_config'),state.data,now),
            addInclude:guidedActionAvailability(make('yaml_add_include_entity'),state.data,now),
            renameRequiresHa:guidedActionRequiresHa({...baseline,service:'rename_endpoint'})}));
        """)
        self.assertFalse(result["cleanupDisabled"])
        self.assertTrue(result["removeConfig"]["available"])
        self.assertFalse(result["addConfig"]["available"])
        self.assertFalse(result["addInclude"]["available"])
        self.assertFalse(result["renameRequiresHa"])

    def test_yaml_preview_requires_fresh_audit_not_newer_than_the_plan(self):
        result = self.run_js("""
          state.data=fixture.fresh; buildPlanRows(); const baseline=state.planRows[0];
          const row={...baseline,reportKey:'build_alexa_yaml_plan',service:'yaml_remove_include_entity',yamlPlanAction:true};
          state.data.reports.build_alexa_yaml_plan={available:true,generated_at:'2026-10-20T12:10:00Z'};
          const missing=guidedActionAvailability(row,state.data,now);
          state.data.reports.audit_alexa_yaml={available:true,generated_at:'2026-10-18T12:00:00Z'};
          const stale=guidedActionAvailability(row,state.data,now);
          state.data.reports.audit_alexa_yaml.generated_at='2026-10-20T12:30:00Z';
          const newer=guidedActionAvailability(row,state.data,now);
          state.data.reports.build_alexa_yaml_plan.generated_at='2026-10-20T12:31:00Z';
          const regenerated=guidedActionAvailability(row,state.data,now);
          process.stdout.write(JSON.stringify({missing,stale,newer,regenerated}));
        """)
        self.assertFalse(result["missing"]["available"])
        self.assertFalse(result["stale"]["available"])
        self.assertFalse(result["newer"]["available"])
        self.assertIn("audit YAML", result["newer"]["reason"])
        self.assertTrue(result["regenerated"]["available"])

    def test_http_ok_with_new_failed_report_is_failed(self):
        result = self.run_js("""
          state.data=fixture.missing; authFetch=async()=>({ok:true});readJson=async()=>({ok:true});loadData=async()=>{state.data=fixture.failure;};
          const result=await runAction('start_discovery');
          process.stdout.write(JSON.stringify({result,text:elements.get('status').textContent}));
        """)
        self.assertFalse(result["result"]["operation_ok"])
        self.assertIn("Ultimo tentativo fallito", result["text"])


class PanelObservationMetadata(unittest.TestCase):
    def test_panel_preserves_observation_without_exporting_response_bodies(self):
        source = ast.parse((PKG / "panel.py").read_text(encoding="utf-8"))
        functions = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in {"_load_panel_data", "_latest_report", "_read_json", "_limit_section"}]
        ns = {"Path": Path, "Any": object, "json": json, "MAX_PANEL_ROWS": 250, "PANEL_REPORTS": {"start_discovery": ()}, "_report_history": lambda *_: []}
        exec(compile(ast.Module(body=functions, type_ignores=[]), "panel-observation", "exec"), ns)
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "start_discovery_20261020_120000.json").write_text(json.dumps({"status": "failed", "execute": True, "ok": False, "errors": ["synthetic failure"], "response_body": "do not export"}), encoding="utf-8")
            report = ns["_load_panel_data"](Path(tmp), {})["reports"]["start_discovery"]
        self.assertEqual(report["observation"], {"status": "failed", "execute": True, "dry_run": None, "ok": False, "has_errors": True})
        self.assertNotIn("response_body", json.dumps(report))

    def test_header_does_not_cover_scrolled_content(self):
        css = runpy.run_path(str(PKG / "panel_css.py"))["PANEL_CSS"]
        header = css.split("header {", 1)[1].split("}", 1)[0]
        self.assertIn("position: static", header)
        self.assertNotIn("sticky", header)


if __name__ == "__main__":
    unittest.main()
