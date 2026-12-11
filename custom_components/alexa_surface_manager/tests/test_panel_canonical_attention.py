"""Canonical findings drive UI counts without conflating history or information."""

import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

PKG = Path(__file__).resolve().parents[1]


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
