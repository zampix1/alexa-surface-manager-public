"""Canonical findings drive UI counts without conflating history or information."""

import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

from asm_test_paths import COMPONENT as PKG


class CanonicalAttentionPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not available")
        js = runpy.run_path(str(PKG / "panel_js.py"))["PANEL_JS"]
        cls.bundle = js[:js.index('    document.querySelectorAll("[data-open-expert]")')]

    def run_js(self, code):
        setup = """
        class Element {
          constructor(tag){this.tagName=tag;this.children=[];this.events={};this.attrs={};this.dataset={};this.textContent='';this.classList={toggle(){}};}
          append(...items){this.children.push(...items);}
          appendChild(item){this.children.push(item);return item;}
          replaceChildren(...items){this.children=[...items];}
          setAttribute(key,value){this.attrs[key]=value;}
          addEventListener(key,fn){this.events[key]=fn;}
          scrollIntoView(){}
        }
        const elements=new Map();
        const document={createElement:tag=>new Element(tag),getElementById:id=>{
          if(!elements.has(id))elements.set(id,new Element('div'));return elements.get(id);
        }};
        const flatten=node=>[node,...node.children.flatMap(child=>typeof child==='object'?flatten(child):[])];
        const content=node=>flatten(node).map(item=>item.textContent).join(' ');
        Date.now=()=>Date.parse('2026-10-20T13:00:00Z');
        const report=(data={},counts={},extra={})=>({available:true,generated_at:'2026-10-20T12:50:00Z',
          file:'synthetic_20261020_125000.json',data,counts,...extra});
        const finding=(id,category='exposure',scope='current',extra={})=>({id,category,scope,cause:'name_mismatch',
          severity:scope==='current'?'warning':'info',object:{entity_id:'light.'+id,name:'Synthetic '+id},
          observed_at:'2026-10-20T12:45:00Z',count:1,detail:'Nome da verificare nella configurazione.',
          source_refs:[{report_key:'audit_alexa_yaml',file:'audit_alexa_yaml_20261020_124500.json',generated_at:'2026-10-20T12:45:00Z'}],...extra});
        const canonical=(findings,extra={},counts={})=>report({schema_version:2,canonical:true,complete:true,
          findings,rows:findings.filter(row=>row.scope==='current'),history:findings.filter(row=>row.scope==='history'),
          information:findings.filter(row=>row.scope==='information'),missing_sources:[],stale_sources:[],partial_sources:[],...extra},
          {current_total:findings.filter(row=>row.scope==='current').length,
           critical:findings.filter(row=>row.scope==='current'&&row.severity==='critical').length,
           warnings:findings.filter(row=>row.scope==='current'&&row.severity==='warning').length,
           historical_total:findings.filter(row=>row.scope==='history').length,
           informational_total:findings.filter(row=>row.scope==='information').length,
           actionable_ha_roomless:0,external_roomless:findings.filter(row=>row.cause==='external_roomless').length,...counts});
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "canonical-panel.js"
            path.write_text(setup + self.bundle + "\n(async()=>{\n" + code
                            + "\n})().catch(error=>{console.error(error);process.exitCode=1;});", encoding="utf-8")
            result = subprocess.run(["node", str(path)], capture_output=True, text=True,
                                    encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-5000:])
        return json.loads(result.stdout)

    def test_ambiguous_names_and_masked_ids_stay_distinct(self):
        actual = self.run_js("""
          const items = [
            finding("one","rooms","current",{object:{room:"Studio",group_id_masked:"sha1:1"}}),
            finding("two","rooms","current",{object:{room:"Studio",group_id_masked:"sha1:2"}}),
            finding("three","rooms","current",{object:{name:"Studio",endpoint_id_masked:"sha1:1"}}),
            finding("four","rooms","current",{object:{name:"Other",entity_id:"light.shared",endpoint_id_masked:"sha1:3"}}),
            finding("five","rooms","current",{object:{name:"Other",entity_id:"light.shared",endpoint_id_masked:"sha1:4"}}),
          ];
          const existing = new Map([
            ["group:sha1:1",{plans:[{id:"rename-room"}]}], ["entity:light.shared",{plans:[{id:"ambiguous"}]}],
          ]);
          const result = canonicalGuidedItems(existing,{current:items},{});
          process.stdout.write(JSON.stringify(result.map(item=>[item.id,item.plans.map(row=>row.id),
            item.object,item.findingIds,item.sourceLinks[0].report_key])));
        """)
        self.assertEqual(len(actual), 5)
        self.assertEqual(len({row[2] for row in actual}), 5)
        self.assertEqual([row[0] for row in actual if row[1]], ["group:sha1:1"])
        self.assertTrue(all(len(row[3]) == 1 and row[4] == "audit_alexa_yaml" for row in actual))

    def test_guides_open_context_instead_of_running_unrelated_policy(self):
        template = (PKG / "panel_template.py").read_text(encoding="utf-8")
        guides = template[template.index('id="guided-mode"'):template.index('id="voice-ready-overview"')]
        self.assertEqual(guides.count("data-open-proposals"), 2)
        self.assertEqual(guides.count("data-open-results"), 2)
        self.assertEqual(guides.count("data-open-queue"), 2)
        self.assertNotIn('data-service="apply_policy"', guides)
        self.assertNotIn("incolla l'hash", guides)
        self.assertIn("apply_alexa_yaml_plan", guides)
        self.assertIn("expected_source_hash", guides)

    def test_contextual_links_filter_the_actual_plan_without_selecting_queue_actions(self):
        result = self.run_js("""
          render=()=>{};globalThis.requestAnimationFrame=fn=>fn();
          state.data={reports:{build_policy_editor:report({}),build_rename_advisor:report({})}};
          const policy=normalizePlanRow('build_policy_editor','Policy','manual_review_actions',
            {service:'policy_add_ignore_entry',data:{key:'example',value:'light.a'}},0);
          const rename=normalizePlanRow('build_rename_advisor','Names','manual_review_actions',
            {id:'one',service:'rename_endpoint',data:{entity_id:'light.a',new_name:'New'}},0);
          const other=normalizePlanRow('build_rename_advisor','Names','manual_review_actions',
            {id:'two',service:'rename_endpoint',data:{entity_id:'light.b',new_name:'New'}},1);
          state.planRows=[policy,rename,other];
          const capture=()=>[state.view,state.planFilter,planRowsForFilter().map(row=>row.id)];
          openResolveItem(canonicalSourceTarget({report_key:'build_policy_editor'}));
          const policyView=capture();
          openResolveItem(canonicalSourceTarget({report_key:'build_rename_advisor'}));
          const renameView=capture();
          const row=finding('name','rooms','current',{source_refs:[{report_key:'build_rename_advisor',
            file:'synthetic_20261020_125000.json'}],actions:[{service:'rename_endpoint',data:{new_name:'New',entity_id:'light.a'}}]});
          const item=canonicalResolveItem(row,{report:report({})});
          const details=resolveFocusedDetail(item);
          flatten(details).find(node=>node.textContent==='Apri le proposte collegate').events.click();
          process.stdout.write(JSON.stringify({policyView,renameView,linked:capture(),findingIds:state.linkedFindingIds,
            queue:state.selectedActions.size,open:elements.get('detail-plans').open,expected:rename.id}));
        """)
        self.assertEqual(result["policyView"][:2], ["yaml", "build_policy_editor"])
        self.assertEqual(len(result["policyView"][2]), 1)
        self.assertEqual(result["renameView"][:2], ["rooms", "build_rename_advisor"])
        self.assertEqual(len(result["renameView"][2]), 2)
        self.assertEqual(result["linked"], ["rooms", "linked", [result["expected"]]])
        self.assertEqual(result["findingIds"], ["name"])
        self.assertTrue(result["open"])
        self.assertEqual(result["queue"], 0)

    def test_replaced_source_needs_explicit_navigation(self):
        result = self.run_js("""
          state.view='dashboard';render=()=>{};globalThis.requestAnimationFrame=fn=>fn();
          let prompts=0; globalThis.window={confirm:()=>++prompts===2};
          state.data={reports:{build_rename_advisor:report({})}};
          const target=canonicalSourceTarget({report_key:'build_rename_advisor',file:'old.json'});
          openResolveItem(target);const first=state.view;openResolveItem(target);
          process.stdout.write(JSON.stringify({first,second:state.view,prompts}));
        """)
        self.assertEqual(result, {"first": "dashboard", "second": "rooms", "prompts": 2})

    def test_export_and_rollback_only_show_the_selected_artifacts(self):
        result = self.run_js("""
          render=()=>{};const requests=[];
          const records=[{file:'recoverable.json',path:'a',recoverable:1},{file:'empty.json',path:'b',recoverable:0}];
          state.data={reports:{apply_repair_plan:report({}, {}, {history:records}),
            apply_autofix_plan:report({}, {}, {history:[{file:'unsupported.json',path:'c',recoverable:1}]})}};
          buildHistoryRows();renderHistoryActions();
          const select=elements.get('rollback-report');
          const choices=select.children.map(option=>option.value);
          authFetch=async(url,request)=>{requests.push(JSON.parse(request.body));return {ok:true};};
          readJson=async()=>({ok:true,report_file:'result.json'});
          loadData=async()=>{state.data.reports[requests.at(-1).service]=report(
            {results:[{service:'rename_group',data:{group_name:'Example'},status:'DRY_RUN'}],
            artifact_name:'summary.csv',format:'csv'}, {rows:1},
            {file:'result.json',observation:requests.at(-1).service==='export_report'?{}:{execute:false}});};
          await runAction('rollback_apply_report'); await previewRollback();
          select.value='c';await previewRollback();
          const initial=requests.length;
          select.value='a';await previewRollback();
          const rollback=content(elements.get('rollback-status'));
          const artifact=await runAction('export_report',{format:'csv'});renderHistoryActions();
          process.stdout.write(JSON.stringify({choices,initial,requests,rollback,artifact:artifact.message,
            history:elements.get('export-artifact').textContent}));
        """)
        self.assertEqual(result["choices"], ["", "a"])
        self.assertEqual(result["initial"], 0)
        self.assertEqual(result["requests"][0], {"service": "rollback_apply_report", "data": {"report_path": "a"}})
        self.assertIn("recoverable.json", result["rollback"])
        self.assertIn("Example", result["rollback"])
        self.assertIn("summary.csv", result["artifact"])
        self.assertIn("summary.csv", result["history"])

    def test_deletion_capabilities_distinguish_ha_only_and_preview(self):
        result = self.run_js("""
          const cards=['delete_group','delete_endpoint'].map(service=>{
            const entry=toolCatalog.find(row=>row.service===service);
            const row=normalizePlanRow('build_room_sync_plan','Plan','manual_review_actions',
              {service,data:{name:'Example',group_name:'Room'}},0);
            return {availability:entry.availability,buttons:flatten(planActionCell(row)).filter(n=>n.tagName==='button').length,
              effect:guidedActionEffect(row),execute:row.executeAllowed};
          });
          process.stdout.write(JSON.stringify(cards));
        """)
        group, device = result
        self.assertIn("Solo anteprima", group["availability"])
        self.assertIn("Room", group["effect"])
        self.assertEqual(group["buttons"], 1)
        self.assertIn("Solo servizio HA", device["availability"])
        self.assertIn("Example", device["effect"])
        self.assertEqual(device["buttons"], 0)
        self.assertFalse(any(row["execute"] for row in result))

    def test_four_yaml_findings_are_not_multiplied_by_audit_plan_and_editor(self):
        result = self.run_js("""
          const findings=Array.from({length:4},(_,i)=>finding('yaml_'+i));
          state.data={reports:{build_attention_report:canonical(findings),
            build_voice_ready_report:report({}, {critical:1,warnings:33}),
            audit_alexa_to_ha:report({}, {homeless_endpoints:20}),
            audit_alexa_yaml:report({}, {entity_config_missing:4,alexa_endpoint_missing:4})}};
          state.insightRows=Array.from({length:12},()=>({category:'yaml',status:'warning'}));
          state.planRows=Array.from({length:12},()=>({reportKey:'build_yaml_editor',bucket:'manual_review_actions'}));
          process.stdout.write(JSON.stringify({count:overviewIssueCount(state.data),yaml:overviewYamlIssues(state.data),
            exposure:buildResolveGroupItems(state).exposure.length,metrics:buildOverviewMetrics(state.data)}));
        """)
        self.assertEqual((result["count"], result["yaml"], result["exposure"]), (4, 4, 4))
        self.assertEqual(result["metrics"][0]["value"], 4)

    def test_discovery_history_and_external_roomless_do_not_raise_current_severity(self):
        result = self.run_js("""
          const rows=[finding('discovery','analysis','history',{cause:'discovery_failed',severity:'critical',
            observed_at:'2026-10-19T08:00:00Z',source_refs:[{report_key:'start_discovery',file:'start_discovery_20261019_080000.json'}]}),
            finding('outside','rooms','information',{cause:'external_roomless'})];
          state.data={reports:{build_attention_report:canonical(rows),build_voice_ready_report:report({}, {critical:1,warnings:20})}};
          state.mode='risolvi';renderResolveGroups();renderAttentionBanner();
          process.stdout.write(JSON.stringify({status:deriveOverviewStatus(state.data),groups:buildResolveGroupItems(state),
            count:overviewIssueCount(state.data),roomless:overviewHomeless(state.data),
            text:content(elements.get('resolve-groups')),banner:elements.get('attention-banner').className}));
        """)
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["roomless"], 0)
        self.assertEqual(result["status"]["level"], "ok")
        self.assertEqual(len(result["groups"]["history"]), 1)
        self.assertEqual(len(result["groups"]["information"]), 1)
        self.assertFalse(result["groups"]["voice"])
        self.assertIn("Storico delle operazioni", result["text"])
        self.assertIn("19/10", result["text"])
        self.assertNotIn("bad", result["banner"])

    def test_one_device_cause_keeps_all_affected_phrases_and_sources(self):
        result = self.run_js("""
          const row=finding('offline','voice','current',{cause:'ha_target_unavailable',
            affected_phrases:[{phrase:'accendi luci Synthetic room'},{phrase:'accendi Synthetic floor'}],
            source_refs:[{report_key:'build_voice_command_report',file:'voice_20261020_124500.json'},
                         {report_key:'audit_alexa_yaml',file:'yaml_20261020_124600.json'}]});
          const attention=canonicalAttention({reports:{build_attention_report:canonical([row])}});
          const item=canonicalResolveGroups(attention).voice[0];
          const opened=[];openResolveItem=item=>opened.push(item);runAction=()=>{throw new Error('No service may execute');};
          const detail=resolveFocusedDetail(item);
          for(const button of flatten(detail).filter(node=>node.textContent.startsWith('Apri fonte:')))await button.events.click();
          process.stdout.write(JSON.stringify({item,opened}));
        """)
        self.assertEqual(len(result["item"]["sourceLinks"]), 2)
        self.assertIn("accendi Synthetic floor", dict(result["item"]["focus"])["Frasi coinvolte"])
        self.assertEqual([row["insightFilter"] for row in result["opened"]], ["voice_command_checks", "yaml"])

    def test_session_business_error_remains_visible_beyond_stale_zero_aggregate(self):
        result = self.run_js("""
          const data={reports:{build_attention_report:canonical([]),
            check_alexa_session:report({}, {}, {observation:{status:'error',ok:false,has_errors:true}})}};
          process.stdout.write(JSON.stringify({status:deriveOverviewStatus(data),attention:canonicalAttention(data)}));
        """)
        self.assertEqual(result["status"]["level"], "critico")
        self.assertEqual(result["attention"]["totals"]["current"], 1)
        self.assertEqual(result["attention"]["current"][0]["cause"], "alexa_session_error")

    def test_current_runner_failure_is_not_hidden_as_operation_history(self):
        result = self.run_js("""
          const data={reports:{build_attention_report:canonical([]),
            run_voice_ready_check:report({results:[{service:'refresh_inventory',status:'ERROR'}]})}};
          process.stdout.write(JSON.stringify(canonicalAttention(data)));
        """)
        self.assertEqual(result["totals"]["current"], 1)
        self.assertEqual(result["current"][0]["scope"], "current")
        self.assertEqual(result["current"][0]["category"], "analysis")

    def test_missing_stale_partial_and_adapter_truncated_sources_never_show_all_clear(self):
        result = self.run_js("""
          const cases=[canonical([],{complete:false,missing_sources:['inventory']}),
            canonical([],{stale_sources:['audit_alexa_yaml']}),
            canonical([],{partial_sources:['build_voice_command_report']}),
            {...canonical([]),truncated_sections:['findings']},
            {...canonical([]),generated_at:'2026-01-01T00:00:00Z'},
            canonical([],{findings:undefined,rows:undefined})];
          process.stdout.write(JSON.stringify(cases.map(value=>deriveOverviewStatus({reports:{build_attention_report:value}}))));
        """)
        self.assertTrue(all(row["level"] != "ok" for row in result))
        self.assertTrue(all("incompleta" in row["title"].lower() or "aggiornare" in row["title"].lower() for row in result))

    def test_truncated_rows_keep_totals_and_partial_notice(self):
        result = self.run_js("""
          state.data={reports:{build_attention_report:{...canonical([finding('visible')],{},
            {current_total:300,current_by_category:{exposure:300},warnings:300}),truncated_sections:['findings','rows']}}};
          state.mode='risolvi';renderResolveGroups();
          process.stdout.write(JSON.stringify({count:overviewIssueCount(state.data),yaml:overviewYamlIssues(state.data),
            text:content(elements.get('resolve-groups')),status:deriveOverviewStatus(state.data)}));
        """)
        self.assertEqual((result["count"], result["yaml"]), (300, 300))
        self.assertIn("Elenco parziale", result["text"])
        self.assertNotEqual(result["status"]["level"], "ok")

    def test_informational_parent_overlap_does_not_enter_guided_problem_list(self):
        result = self.run_js("""
          const data={reports:{build_attention_report:canonical([
            finding('parent','voice','information',{cause:'group_and_individual_light_targets_overlap'}),
            finding('actual','exposure')])}};
          const source={rows:[],insightRows:[],planRows:[]};
          process.stdout.write(JSON.stringify(buildGuidedItems(source,data)));
        """)
        self.assertEqual([row["entity"] for row in result], ["light.actual"])

    def test_history_recalculation_preserves_read_only_contract(self):
        result = self.run_js("""
          state.data={reports:{build_attention_report:canonical([finding('discovery','analysis','history',
            {cause:'discovery_failed',observed_at:'2026-10-19T08:00:00Z'})])}};
          const item=buildResolveGroupItems(state).history[0],node=resolveRowNode(item),calls=[];
          runAction=async(...args)=>calls.push(args);
          const button=flatten(node).find(row=>row.textContent==='Ricalcola esito dai report');
          await button.events.click();
          process.stdout.write(JSON.stringify(calls));
        """)
        self.assertEqual(result, [["build_post_discovery_drift", {}]])

    def test_existing_plan_is_preserved_without_bypassing_confirmation_gates(self):
        result = self.run_js("""
          const row=normalizePlanRow('build_alexa_yaml_plan','Synthetic','manual_review_actions',
            {service:'yaml_include_add',data:{entity_id:'light.target'}},0);
          const data={reports:{build_attention_report:canonical([finding('target')])}};
          const items=buildGuidedItems({rows:[],insightRows:[],planRows:[row]},data);
          process.stdout.write(JSON.stringify(items));
        """)
        self.assertEqual(len(result[0]["plans"]), 1)
        self.assertFalse(result[0]["plans"][0]["executeAllowed"])

    def test_malformed_optional_references_and_missing_counts_remain_uncertain(self):
        result = self.run_js("""
          state.data={reports:{build_attention_report:{...canonical([
            finding('broken','analysis','current',{source_refs:{wrong:true}}),
            finding('null_refs','exposure','current',{source_refs:[null,{report_key:'audit_alexa_yaml'}]})
          ]),counts:{}},check_alexa_session:report({}, {}, {observation:{status:'error',has_errors:true}})}};
          state.mode='risolvi';renderResolveGroups();buildGuidedItems({rows:[],planRows:[],insightRows:[]},state.data);
          process.stdout.write(JSON.stringify({status:deriveOverviewStatus(state.data),text:content(elements.get('resolve-groups'))}));
        """)
        self.assertNotEqual(result["status"]["level"], "ok")
        self.assertIn("contatori del riepilogo non sono completi", result["text"])

    def test_reported_workflow_failure_is_not_counted_twice(self):
        result = self.run_js("""
          const row=finding('failure','analysis','current',{cause:'analysis_step_failed',severity:'critical',
            object:{key:'refresh_inventory',name:'Rileggi inventario'},failure_details:{service:'refresh_inventory'},
            source_refs:[{report_key:'run_voice_ready_check'}]});
          const data={reports:{build_attention_report:canonical([row]),
            run_voice_ready_check:report({results:[{service:'refresh_inventory',status:'ERROR'}]})}};
          process.stdout.write(JSON.stringify(canonicalAttention(data).totals));
        """)
        self.assertEqual(result["current"], 1)


if __name__ == "__main__":
    unittest.main()
