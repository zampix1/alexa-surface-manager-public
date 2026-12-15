"""Resolve counts observed conditions without calling simulations real faults."""

import json
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from asm_test_paths import COMPONENT as PKG


class ResolveEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not available")
        js = runpy.run_path(str(PKG / "panel_js.py"))["PANEL_JS"]
        cls.bundle = js[:js.index('    document.querySelectorAll("[data-open-expert]")')]

    def run_js(self, body):
        dom = """
        class Element {
          constructor(tag) {this.tagName=tag;this.children=[];this.events={};this.attrs={};this.dataset={};this.textContent='';this.disabled=false;this.classList={toggle(){}};}
          append(...nodes) {this.children.push(...nodes);}
          appendChild(node) {this.children.push(node);return node;}
          replaceChildren(...nodes) {this.children=[...nodes];}
          setAttribute(name,value) {this.attrs[name]=value;}
          addEventListener(event,fn) {this.events[event]=fn;}
          scrollIntoView() {}
        }
        const elements=new Map();
        const document={getElementById:id=>{if(!elements.has(id)) elements.set(id,new Element('div'));return elements.get(id);},createElement:tag=>new Element(tag)};
        const flatten=el=>[el,...el.children.flatMap(child=>typeof child==='object'?flatten(child):[])];
        const requestAnimationFrame=fn=>fn();
        const now=Date.parse('2026-10-20T13:00:00Z');Date.now=()=>now;
        const report=data=>({available:true,file:'synthetic_20261020_125000.json',generated_at:'2026-10-20T12:50:00Z',data});
        """
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "resolve-evidence.js"
            target.write_text(dom + self.bundle + "\n(async()=>{\n" + body
                              + "\n})().catch(err=>{console.error(err);process.exitCode=1;});",
                              encoding="utf-8")
            result = subprocess.run(["node", str(target)], capture_output=True,
                                    text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])
        return json.loads(result.stdout)

    def test_report_rows_are_not_a_count_of_broken_devices(self):
        result = self.run_js("""
          const phrases=Array.from({length:100},(_,i)=>({phrase:'Frase '+i,command:'command'+i,room:'Stanza test',
            status:i<55?'command_not_applicable':i<97?'ok':'warning',
            warnings:i<97?[]:['ha_expected_endpoint_missing_from_alexa_room']}));
          const source={data:{reports:{build_voice_command_report:report({rows:phrases,room_summaries:[
            {room:'Stanza test',warnings:['ha_expected_endpoint_missing_from_alexa_room']}]})}},
            insightRows:[...Array.from({length:126},(_,i)=>({category:'native',status:'state_provider_needed',name:'Proprietà '+i})),
              ...Array.from({length:122},(_,i)=>({category:'native',status:'ready_to_implement',name:'Fixture '+i})),
              ...Array.from({length:17},(_,i)=>({category:'voice',status:'room_surface',name:'Stanza '+i})),
              {category:'voice_ready',status:'ha_entity_missing',name:'Alexa YAML',entity:'count=4'},
              {category:'voice',status:'voice_room_warning',name:'Stanza test'}]};
          const voice=buildResolveGroupItems(source).voice;
          process.stdout.write(JSON.stringify(voice));
        """)
        self.assertEqual(len(result), 3)
        self.assertTrue(all(item["kind"] == "simulation" for item in result))
        self.assertTrue(all(item["risk"]["label"] == "SIMULAZIONE" for item in result))
        self.assertTrue(all("non una prova vocale eseguita" in item["desc"] for item in result))

    def test_canonical_report_overrides_stale_flattened_rows(self):
        result = self.run_js("""
          const source={data:{reports:{build_voice_command_report:report({rows:[]}),
            build_post_discovery_drift:report({rows:[{status:'post_discovery_no_drift'}]})}},
            insightRows:[{category:'voice',status:'voice_warning',name:'Vecchia frase'},
              {category:'voice_ready',status:'post_discovery_failed',name:'Old aggregate'}]};
          process.stdout.write(JSON.stringify(buildResolveGroupItems(source).voice));
        """)
        self.assertEqual(result, [])

    def test_missing_or_dry_run_discovery_is_not_a_failure(self):
        result = self.run_js("""
          process.stdout.write(JSON.stringify(['no_discovery_report','discovery_not_executed','post_discovery_no_drift'].map(status=>
            buildResolveGroupItems({data:{reports:{build_post_discovery_drift:report({rows:[{status}]})}}}).voice)));
        """)
        self.assertEqual(result, [[], [], []])

    def test_historical_failure_keeps_attempt_and_analysis_dates_separate(self):
        result = self.run_js("""
          const drift=report({rows:[{status:'discovery_failed',discovery_path:'/config/reports/start_discovery_20261019_091300.json'}]});
          const source={data:{reports:{build_post_discovery_drift:drift}},
            insightRows:[{category:'voice_ready',status:'post_discovery_failed',name:'Post-discovery drift'}]};
          process.stdout.write(JSON.stringify(buildResolveGroupItems(source).voice));
        """)
        self.assertEqual(len(result), 1)
        item = result[0]
        self.assertEqual(item["kind"], "operation")
        self.assertEqual(item["object"], "Ricerca dispositivi in Alexa")
        self.assertEqual(item["risk"]["label"], "SOLA LETTURA")
        self.assertIn("esito storico", item["desc"])
        self.assertIn("19/10/2026", item["evidence"])
        self.assertIn("20/10/2026", item["evidence"])
        self.assertNotIn(".json", item["evidence"])
        self.assertNotIn("compatibilità", item["title"])

    def test_inventory_difference_is_an_observation_not_a_simulation(self):
        result = self.run_js("""
          process.stdout.write(JSON.stringify(resolveDiscoveryItem({status:'post_discovery_drift',drift_total:2},report({}))));
        """)
        self.assertEqual(result["kind"], "operation")
        self.assertEqual(result["title"], "Inventario cambiato dopo la ricerca")
        self.assertIn("non è di per sé un guasto", result["desc"])

    def test_phrase_explains_missing_target_without_saying_unsupported(self):
        result = self.run_js("""
          process.stdout.write(JSON.stringify(resolveVoiceCommandItem({phrase:'Accendi stanza test',
            room:'Stanza test',warnings:['ha_expected_endpoint_missing_from_alexa_room'],
            missing_expected_ha_endpoints:[{name:'Lampada test'}]},report({}))));
        """)
        self.assertIn("Lampada test", result["desc"])
        self.assertIn("non risultano nella stanza Alexa", result["desc"])
        self.assertNotIn("compatibil", result["desc"])

    def test_cta_opens_selected_report_category(self):
        result = self.run_js("""
          render=()=>{};setView=view=>{state.view=view;};state.view='native';
          const item=resolveDiscoveryItem({status:'discovery_failed'},report({}));
          openResolveItem(item);
          const drift={view:state.view,filter:state.insightFilter,open:elements.get('detail-insights').open};
          openResolveItem(resolveVoiceCommandItem({phrase:'Frase test'},report({})));
          state.insightRows=[{category:'voice',status:'voice_warning',name:'Frase test'},
            {category:'voice',status:'room_surface',name:'Stanza test'},{category:'native',status:'warning'}];
          process.stdout.write(JSON.stringify({drift,phraseFilter:state.insightFilter,phraseRows:insightRowsForFilter()}));
        """)
        self.assertEqual(result["drift"], {"view": "inventory", "filter": "post_discovery", "open": True})
        self.assertEqual(result["phraseFilter"], "voice_command_checks")
        self.assertEqual(len(result["phraseRows"]), 1)

    def test_recalculate_button_can_only_request_read_only_report(self):
        result = self.run_js("""
          const calls=[];runAction=async(...args)=>{calls.push(args);};openResolveItem=()=>{};
          const item=resolveDiscoveryItem({status:'discovery_failed'},report({}));
          const nodes=flatten(resolveRowNode(item));
          await nodes.find(node=>node.tagName==='button'&&node.textContent==='Ricalcola esito dai report').events.click();
          const forged=flatten(resolveRowNode({...item,readService:'start_discovery'}));
          process.stdout.write(JSON.stringify({calls,forged:forged.filter(node=>node.tagName==='button').length}));
        """)
        self.assertEqual(result["calls"], [["build_post_discovery_drift", {}]])
        self.assertEqual(result["forged"], 2)  # focused detail + optional technical report

    def test_recalculation_success_does_not_claim_discovery_success_or_service_failure(self):
        result = self.run_js("""
          state.data={reports:{build_post_discovery_drift:{available:true,path:'/old.json'}}};
          authFetch=async()=>({ok:true});readJson=async()=>({ok:true,report_file:'new.json'});
          loadData=async()=>{state.data={reports:{build_post_discovery_drift:{available:true,file:'new.json',path:'/new.json',
            observation:{status:'critical',has_errors:false},counts:{discovery_failed:1}}}};};
          const result=await runAction('build_post_discovery_drift',{});
          process.stdout.write(JSON.stringify({result,message:elements.get('status').textContent,cls:elements.get('status').className}));
        """)
        self.assertIsNone(result["result"]["operation_ok"])
        self.assertIn("Ricalcolo completato", result["message"])
        self.assertIn("resta fallito", result["message"])
        self.assertNotIn("bad", result["cls"])

    def test_runner_failure_is_not_a_broken_device(self):
        result = self.run_js("""
          const source={data:{reports:{run_voice_ready_check:report({results:[{service:'check_alexa_session',status:'ERROR'}]})}}};
          process.stdout.write(JSON.stringify(buildResolveGroupItems(source).voice));
        """)
        self.assertEqual(result[0]["kind"], "operation")
        self.assertIn("analisi", result[0]["title"])
        self.assertNotIn("Dispositivo", result[0]["object"])

    def test_malformed_optional_sections_do_not_break_resolution(self):
        result = self.run_js("""
          const source={data:{reports:{
            run_voice_ready_check:report({results:{unexpected:'shape'}}),
            build_voice_command_report:report({rows:[null,{phrase:'Test',warnings:['duplicate_endpoint_names'],
              missing_expected_ha_endpoints:{unexpected:'shape'}}]})}}};
          process.stdout.write(JSON.stringify(buildResolveGroupItems(source).voice));
        """)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["object"], "Test")

    def test_render_count_distinguishes_phrases_and_operation_history(self):
        result = self.run_js("""
          state.mode='risolvi';state.data={reports:{
            build_post_discovery_drift:report({rows:[{status:'discovery_failed'}]}),
            build_voice_command_report:report({rows:[{phrase:'Test',status:'warning',warnings:['duplicate_endpoint_names']}]})}};
          renderResolveGroups();
          process.stdout.write(JSON.stringify(flatten(elements.get('resolve-groups')).map(node=>node.textContent).join(' ')));
        """)
        self.assertIn("1 frase simulata da verificare", result)
        self.assertIn("1 esito operativo da esaminare", result)
        self.assertNotIn("problemi attivi", result)

    def test_voice_plan_remains_reviewable_and_has_a_separate_count(self):
        result = self.run_js("""
          state.mode='risolvi';state.data={reports:{}};
          state.planRows=[{reportKey:'build_voice_command_report',bucket:'safe_actions',
            service:'remove_endpoint_from_group',runService:'remove_endpoint_from_group',
            target:'Lampada test',entity:'light.test',queueable:true}];
          renderResolveGroups();
          process.stdout.write(JSON.stringify({count:buildResolveGroupItems(state).voice.length,
            text:flatten(elements.get('resolve-groups')).map(node=>node.textContent).join(' ')}));
        """)
        self.assertEqual(result["count"], 1)
        self.assertIn("1 proposta da rivedere", result["text"])
        self.assertIn("Togli il dispositivo dalla stanza", result["text"])

    def test_primary_cta_opens_only_the_selected_inline_detail(self):
        result = self.run_js("""
          let navigations=0;openResolveItem=()=>{navigations++;};
          state.view='actions';
          const item=resolveDiscoveryItem({status:'discovery_failed',
            discovery_path:'/config/reports/start_discovery_20261019_091300.json'},report({}));
          const nodes=flatten(resolveRowNode(item));
          nodes.find(node=>node.tagName==='button'&&node.textContent==='Apri esito della ricerca').events.click();
          const detail=nodes.find(node=>node.className==='resolve-focused');
          process.stdout.write(JSON.stringify({navigations,view:state.view,open:detail.open,
            selected:state.resolveFocusedKey,text:flatten(detail).map(node=>node.textContent).join(' ')}));
        """)
        self.assertEqual(result["navigations"], 0)
        self.assertEqual(result["view"], "actions")
        self.assertTrue(result["open"])
        self.assertEqual(result["selected"], "discovery-result")
        self.assertIn("non invia comandi", result["text"])
        self.assertIn("19/10/2026", result["text"])

    def test_phrase_inline_detail_distinguishes_missing_and_unavailable_targets(self):
        result = self.run_js("""
          const item=resolveVoiceCommandItem({phrase:'Accendi luci test',room:'Stanza test',
            warnings:['ha_voice_target_unavailable'],matched_endpoints:[{name:'Gruppo test'}],
            unavailable_ha_targets:[{name:'Gruppo test',ha_state:'unavailable'}],
            covered_ha_group_members:[{entity_id:'light.component',group_entity_id:'light.group'}]},report({}));
          const nodes=flatten(resolveRowNode(item));
          process.stdout.write(JSON.stringify({item,text:nodes.map(node=>node.textContent).join(' ')}));
        """)
        self.assertEqual(result["item"]["title"], "Disponibilità in Home Assistant da verificare")
        self.assertIn("prima di modificare le stanze", result["item"]["action"])
        self.assertIn("Indisponibili in HA: Gruppo test", result["item"]["desc"])
        self.assertNotIn("non risultano nella stanza", result["item"]["desc"])
        self.assertIn("non occorre aggiungerli singolarmente", result["text"])

    def test_session_business_error_survives_successful_workflow_transport(self):
        result = self.run_js("""
          const session=report({errors:[{extensions:{errorCode:'UNOFFICIAL_CLIENT_TOO_MANY_REQUESTS'}}]});
          session.observation={status:'error',ok:false,has_errors:true};session.counts={errors:1};
          const source={data:{reports:{check_alexa_session:session,
            run_voice_ready_check:report({results:[{service:'check_alexa_session',status:'ok'}]})}}};
          process.stdout.write(JSON.stringify(buildResolveGroupItems(source).voice));
        """)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["kind"], "operation")
        self.assertEqual(result[0]["title"], "Ultimo controllo limitato da Amazon")
        self.assertIn("non la prova che la sessione sia scaduta", result[0]["desc"])
        self.assertEqual(result[0]["insightFilter"], "session")

    def test_session_failure_is_not_duplicated_by_runner_failure(self):
        result = self.run_js("""
          const session=report({});session.observation={status:'error',ok:false,has_errors:true};
          const source={data:{reports:{check_alexa_session:session,
            run_voice_ready_check:report({results:[{service:'check_alexa_session',status:'ERROR'}]})}}};
          process.stdout.write(JSON.stringify(buildResolveGroupItems(source).voice));
        """)
        self.assertEqual(len(result), 1)

    def test_session_report_without_outcome_never_claims_success(self):
        result = self.run_js("""
          state.data={reports:{check_alexa_session:report({})}};
          buildSessionRows();
          process.stdout.write(JSON.stringify(state.insightRows));
        """)
        self.assertEqual(result[0]["status"], "review")
        self.assertEqual(result[0]["name"], "Esito della verifica non determinabile")

    def test_missing_partial_and_stale_analysis_never_claim_all_clear(self):
        result = self.run_js("""
          const cases=[
            {build_post_discovery_drift:report({rows:[]})},
            {build_voice_command_report:{...report({rows:Array.from({length:250},()=>({status:'ok',warnings:[]}))}),
              counts:{rows:300,rows_with_warnings:7}}},
            {build_voice_command_report:{...report({rows:[]}),generated_at:'2026-01-01T00:00:00Z'}}
          ];
          const text=cases.map(reports=>{state.mode='risolvi';state.data={reports};renderResolveGroups();
            const voice=elements.get('resolve-groups').children[1];return flatten(voice).map(node=>node.textContent).join(' ');});
          process.stdout.write(JSON.stringify(text));
        """)
        self.assertIn("Analisi delle frasi non disponibile", result[0])
        self.assertIn("Frasi non ancora verificate", result[0])
        self.assertNotIn("0 frasi simulate", result[0])
        self.assertIn("Dati parziali", result[1])
        self.assertIn("7 frasi con avvisi", result[1])
        self.assertIn("Analisi delle frasi da aggiornare", result[2])
        self.assertTrue(all("Nessun avviso" not in text for text in result))


if __name__ == "__main__":
    unittest.main()
