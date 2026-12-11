"""N6-C2 guided resolution contracts.

Structural + terminology contracts for the Risolvi redesign, plus node-guarded
behavioural checks of the pure display/grouping functions across synthetic
fixtures. No backend/service change is asserted here.
"""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from importlib import util
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1]
_FIX = _PKG / "tests" / "fixtures" / "resolve_states.json"


def _panel_js():
    spec = util.spec_from_file_location("_n6c2_js", _PKG / "panel_js.py")
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PANEL_JS


class ResolveStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = _panel_js()
        cls.tpl = (_PKG / "panel_template.py").read_text(encoding="utf-8")

    def test_resolve_groups_section_on_risolvi_views(self):
        self.assertIn(
            '<section id="resolve-groups" class="resolve-groups" '
            'data-views="actions rooms yaml native"></section>', self.tpl)
        # the old master-detail workbench is regated off the Risolvi views
        self.assertIn('<section id="workbench" class="workbench" data-views="all">', self.tpl)

    def test_four_groups_defined(self):
        for title in ("Comandi vocali", "Stanze e dispositivi",
                      "Dispositivi esposti ad Alexa", "Configurazione avanzata"):
            self.assertIn(f'title: "{title}"', self.js, title)
        for copy in ("Frasi teoriche da verificare",
                     "associati alla stanza sbagliata",
                     "Differenze tra i dispositivi configurati",
                     "verifica tecnica o una modifica esplicita"):
            self.assertIn(copy, self.js, copy)

    def test_display_functions_present(self):
        for fn in ("function readableActionName(", "function readableStatus(",
                   "function readableReason(", "function readableRisk(",
                   "function readableAffectedObject(", "function resolveGroupForPlanRow(",
                   "function buildResolveGroupItems(", "function renderResolveGroups(",
                   "function resolveGroupMissingMessage(", "function techDetailsRow("):
            self.assertIn(fn, self.js, fn)

    def test_five_row_cap_and_show_all(self):
        self.assertIn("const RESOLVE_GROUP_LIMIT = 5;", self.js)
        self.assertIn("items.slice(0, RESOLVE_GROUP_LIMIT)", self.js)
        self.assertIn("groupRows.slice(0, RESOLVE_GROUP_LIMIT)", self.js)
        self.assertIn('"Mostra tutti ("', self.js)
        self.assertIn('"Mostra meno"', self.js)

    def test_plan_rows_grouped_and_humanized(self):
        start = self.js.index("function renderPlanRows()")
        end = self.js.index("function riskBadgeCell(")
        block = self.js[start:end]
        self.assertIn("resolveGroupForPlanRow(row)", block)
        self.assertIn("plan-group-heading", block)
        # raw service id is no longer a visible cell in the queue table
        self.assertNotIn("codeCell(row.service)", block)
        self.assertNotIn("codeCell(row.entity)", block)
        self.assertIn('readableActionName(row.service) || "Operazione tecnica', block)
        self.assertIn("readableAffectedObject(row)", block)
        self.assertIn("readableRisk(row)", block)
        self.assertIn("readableReason(row.reason)", block)

    def test_raw_ids_kept_in_technical_details(self):
        start = self.js.index("function appendPlanRow(")
        end = self.js.index("function riskBadgeCell(")
        block = self.js[start:end]
        for pair in ('["Servizio", row.service]', '["Piano", row.reportKey]',
                     '["Entità", row.entity]', '["Report", row.reportPath]',
                     '["Categoria interna", row.bucket]', '["Motivo interno", row.reason]'):
            self.assertIn(pair, block, pair)
        self.assertIn('"Dettagli tecnici"', self.js)

    def test_selection_and_bindings_preserved(self):
        # queue selection, preview binding and EXECUTE gating stay intact
        self.assertIn("queueCell(row)", self.js)
        self.assertIn("state.selectedActions.set(row.id, queuePayload(row))", self.js)
        self.assertIn("runAction(runService, action.data, {planKey: action.executeAllowed ? action.planKey : null})", self.js)
        self.assertIn("function confirmQueueExecute", self.js)
        self.assertIn('"EXECUTE"', self.js)
        for cid in ("queue-select-visible", "queue-clear", "queue-dry-run",
                    "queue-confirm", "queue-execute", "queue-execute-dialog",
                    "queue-build-approved-yaml-plan", "queue-build-approved-policy-plan"):
            self.assertIn(f'id="{cid}"', self.tpl, cid)

    def test_execute_controls_progressively_disclosed(self):
        # the confirm input + execute button live inside a collapsed details
        exec_block = self.tpl[self.tpl.index('id="execute-controls"'):self.tpl.index('id="queue-status"')]
        self.assertIn('id="queue-confirm"', exec_block)
        self.assertIn('id="queue-execute"', exec_block)
        self.assertNotIn("<details open", exec_block)
        self.assertIn("Applica le modifiche in coda", exec_block)
        # plans panel stays a collapsed <details>, flow explained in plain Italian
        self.assertIn('<details id="detail-plans" class="report-detail"', self.tpl)
        self.assertNotIn('<details id="detail-plans" class="report-detail" open', self.tpl)
        self.assertIn("Prima verrà mostrata un'anteprima. Nessuna modifica sarà applicata "
                      "finché non confermi esplicitamente.", self.tpl)

    def test_guide_hash_literal_behind_technical_details(self):
        # N6-C2 live finding: the raw report-field name must not be visible in
        # the normal-mode apply guide; it stays inside a collapsed details.
        guide = self.tpl[self.tpl.index('id="safe-apply-guide"'):self.tpl.index('id="voice-ready-overview"')]
        idx = guide.index("recommended_expected_source_hash")
        head = guide[max(0, idx - 220):idx]
        self.assertIn("tech-details", head)
        self.assertIn('id="guide-hash"', guide)
        self.assertNotIn("dry-run", guide)

    def test_report_filenames_behind_technical_details(self):
        for fid in ("audit-file", "insight-file", "sync-file", "plan-file", "apply-file"):
            idx = self.tpl.index(f'id="{fid}"')
            head = self.tpl[max(0, idx - 220):idx]
            self.assertIn("tech-details", head, fid)
        # queue JSON payload and source hash too
        self.assertGreater(self.tpl.index('id="queue-preview"'), self.tpl.index('id="plan-file"'))
        idx = self.tpl.index('id="apply-source-hash"')
        self.assertIn("tech-details", self.tpl[max(0, idx - 320):idx])

    def test_risk_badges_italian(self):
        for badge in ('"SOLA LETTURA"', '"ANTEPRIMA"', '"MODIFICA"'):
            self.assertIn(badge, self.js, badge)

    def test_status_map_italian(self):
        for key, label in (("critical", "Critico"), ("warning", "Avviso"),
                           ("review", "Da verificare"), ("blocked", "Bloccata"),
                           ("ready", "Pronta"), ("skipped", "Saltata"),
                           ("failed", "Non riuscita"), ("applied", "Applicata")):
            self.assertIn(f'{key}: "{label}"', self.js, key)

    def test_no_jargon_in_display_map_values(self):
        # every serviceActionNames value must be plain Italian (no snake_case)
        start = self.js.index("const serviceActionNames = {")
        end = self.js.index("};", start)
        values = re.findall(r':\s*"([^"]+)"', self.js[start:end])
        self.assertGreater(len(values), 30)
        for value in values:
            self.assertNotRegex(value, r"[a-z]_[a-z]", value)
            self.assertNotIn("Homeless", value)
            self.assertNotIn("Autofix", value)
        for phrase in ("Analizza i dispositivi senza stanza",
                       "Rimuovi una configurazione non più valida",
                       "Prepara una ricerca Alexa",
                       "Aggiungi manualmente la configurazione suggerita",
                       "Prepara un piano di correzione",
                       "Applica il piano di correzione",
                       "Prepara le correzioni automatiche",
                       "Applica le correzioni selezionate",
                       "Allinea le stanze con Home Assistant",
                       "Rinomina il dispositivo Alexa",
                       "Rimuovi il dispositivo da Alexa"):
            self.assertIn(phrase, self.js, phrase)

    def test_empty_and_failure_states(self):
        for msg in ("Non risultano problemi in questa sezione.",
                    "Prima prepara un piano di correzione.",
                    "Analisi non disponibile. Esegui prima una verifica completa.",
                    "Dati non disponibili al momento. Riprova tra poco.",
                    "Non risultano azioni in questa sezione."):
            self.assertIn(msg, self.js, msg)


class ResolveBehaviour(unittest.TestCase):
    """Behavioural checks of the pure functions via node (skipped if absent)."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not available")
        js = _panel_js()
        # Define the complete bundle without installing DOM event bindings.
        # Resolve uses the same date/provenance helpers as the overview.
        cls.script_prefix = js[:js.index('    document.querySelectorAll("[data-open-expert]")')]
        cls.fix = json.loads(_FIX.read_text(encoding="utf-8"))

    def _run(self, expr, fixture_key="normal"):
        # script goes through a temp file: node -e would exceed the Windows
        # command-line length limit as the panel source grows (N6-C3).
        script = (
            self.script_prefix
            + "const src = JSON.parse(process.argv[2]);"
            + "process.stdout.write(JSON.stringify(" + expr + "));"
        )
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8") as handle:
            handle.write(script)
            path = handle.name
        try:
            out = subprocess.run(["node", path, json.dumps(self.fix[fixture_key])],
                                 capture_output=True, text=True, encoding="utf-8", timeout=30)
            self.assertEqual(out.returncode, 0, out.stderr)
            return json.loads(out.stdout)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_grouping_normal_state(self):
        groups = self._run("buildResolveGroupItems(src)")
        self.assertEqual(sorted(groups), ["advanced", "exposure", "rooms", "voice"])
        # Native preview state is not a voice failure.
        # yaml audit + safe yaml plan -> exposure;
        # audit + sync + safe room plan -> rooms; review/blocked/apply-error -> advanced
        self.assertEqual(len(groups["voice"]), 0)
        self.assertEqual(len(groups["exposure"]), 2)
        self.assertEqual(len(groups["rooms"]), 3)
        self.assertEqual(len(groups["advanced"]), 3)

    def test_no_snake_case_in_visible_fields(self):
        groups = self._run("buildResolveGroupItems(src)")
        for items in groups.values():
            for item in items:
                for field in ("title", "object", "desc", "action"):
                    self.assertNotRegex(item[field], r"[a-z0-9]_[a-z0-9]",
                                        f"{field}: {item[field]!r}")
                self.assertIn(item["risk"]["label"], ("SOLA LETTURA", "ANTEPRIMA", "MODIFICA"))

    def test_raw_ids_in_tech_details(self):
        groups = self._run("buildResolveGroupItems(src)")
        flat = json.dumps(groups)
        self.assertIn("yaml_remove_include_entity", flat)
        self.assertIn("remove_endpoint_from_group", flat)
        techs = [dict(item["tech"]) for items in groups.values() for item in items]
        services = [t.get("Servizio") for t in techs if t.get("Servizio")]
        self.assertIn("yaml_remove_include_entity", services)

    def test_friendly_name_preferred_and_fallback(self):
        groups = self._run("buildResolveGroupItems(src)")
        rooms = groups["rooms"]
        self.assertTrue(any(i["object"] == "Lampada Studio" for i in rooms))
        fall = self._run("buildResolveGroupItems(src)", "fallbacks")
        objects = [i["object"] for i in fall["rooms"]]
        self.assertIn("Bagno", objects)                       # room before entity_id
        self.assertIn("Dispositivo non identificato", objects)  # nothing available

    def test_affected_object_never_a_raw_identifier(self):
        # N6-C2 live finding: a voice_ready ERROR row carried a service id as
        # its name; the object must skip snake_case identifiers and fall back.
        out = self._run(
            "[readableAffectedObject({name: 'build_homeless_triage', entity: 'sensor.cucina_temp'}),"
            " readableAffectedObject({name: 'build_homeless_triage'}),"
            " readableAffectedObject({target: 'yaml_cleanup_plan', room: 'Bagno'}),"
            " readableAffectedObject({name: 'Lampada Studio'})]")
        self.assertEqual(out[0], "sensor.cucina_temp")
        self.assertEqual(out[1], "Dispositivo non identificato")
        self.assertEqual(out[2], "Bagno")
        self.assertEqual(out[3], "Lampada Studio")

    def test_risk_badges(self):
        risks = self._run(
            "[readableRisk(src.planRows[0]), readableRisk(src.planRows[1]),"
            " readableRisk({service: 'audit_alexa_to_ha'})]")
        self.assertEqual(risks[0]["label"], "MODIFICA")
        self.assertEqual(risks[1]["label"], "ANTEPRIMA")
        self.assertEqual(risks[2]["label"], "SOLA LETTURA")

    def test_blocked_and_review_rows_go_to_advanced(self):
        keys = self._run("src.planRows.map(resolveGroupForPlanRow)")
        self.assertEqual(keys, ["rooms", "advanced", "exposure", "advanced"])

    def test_more_than_five_rows_counted_not_truncated(self):
        groups = self._run("buildResolveGroupItems(src)", "many")
        self.assertEqual(len(groups["rooms"]), 7)  # renderer caps at 5, data keeps all

    def test_empty_groups_and_missing_prerequisite(self):
        groups = self._run("buildResolveGroupItems(src)", "empty")
        self.assertTrue(all(len(v) == 0 for v in groups.values()))
        msgs = self._run(
            "[resolveGroupMissingMessage('exposure', {}),"
            " resolveGroupMissingMessage('advanced', {}),"
            " resolveGroupMissingMessage('exposure', {audit_alexa_yaml: {available: true}})]")
        self.assertEqual(msgs[0], "Analisi non disponibile. Esegui prima una verifica completa.")
        self.assertEqual(msgs[1], "Prima prepara un piano di correzione.")
        self.assertEqual(msgs[2], "")

    def test_readable_status_and_reason(self):
        out = self._run(
            "[readableStatus('critical'), readableStatus('blocked'),"
            " readableStatus(''), readableStatus(null), readableStatus('some_unknown_state'),"
            " readableReason('entity_not_in_state_machine'), readableReason('odd_unknown_reason'),"
            " readableReason('')]")
        self.assertEqual(out[0], "Critico")
        self.assertEqual(out[1], "Bloccata")
        self.assertEqual(out[2], "-")
        self.assertEqual(out[3], "-")
        self.assertEqual(out[4], "some unknown state")
        self.assertEqual(out[5], "L'entità non è presente in Home Assistant.")
        self.assertEqual(out[6], "Richiede una verifica tecnica (vedi dettagli tecnici).")
        self.assertEqual(out[7], "")
        self.assertNotIn("undefined", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
