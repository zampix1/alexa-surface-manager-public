"""N6-C1 simplified Panoramica contracts.

Structural + terminology contracts on the panel sources, plus a node-guarded
behavioural check of the pure overview-derivation functions across fixture
states. No backend/service change is asserted here.
"""

import json
import shutil
import subprocess
import tempfile
import unittest
from importlib import util
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1]
_FIX = _PKG / "tests" / "fixtures" / "overview_states.json"


def _panel_js():
    spec = util.spec_from_file_location("_n6c1_js", _PKG / "panel_js.py")
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PANEL_JS


class OverviewStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = _panel_js()
        cls.tpl = (_PKG / "panel_template.py").read_text(encoding="utf-8")

    def test_overview_is_only_dashboard_section(self):
        # exactly one section is shown on the Panoramica (dashboard) view
        self.assertEqual(self.tpl.count('data-views="dashboard"'), 1)
        self.assertIn('id="overview"', self.tpl)
        for cid in ("overview-hero", "overview-recs", "overview-metrics"):
            self.assertIn(f'id="{cid}"', self.tpl)

    def test_old_dense_sections_off_dashboard(self):
        for sec in (
            '<section id="task-landing" class="task-landing" data-views="all">',
            '<section id="voice-ready-overview" class="voice-overview" data-views="all">',
            '<section id="dashboard-focus" class="dashboard-focus" data-views="all">',
            '<section id="metrics" class="metrics" data-views="all">',
        ):
            self.assertIn(sec, self.tpl, sec)

    def test_help_collapsed_present(self):
        self.assertIn("Come funziona e cosa può modificare", self.tpl)
        self.assertIn('class="overview-help"', self.tpl)

    def test_derivation_functions_present(self):
        for fn in ("function deriveOverviewStatus(", "function buildOverviewRecommendations(",
                   "function buildOverviewMetrics(", "function renderOverview(",
                   "function overviewIssueCount("):
            self.assertIn(fn, self.js, fn)

    def test_guided_path_keeps_execution_in_existing_queue(self):
        start = self.js.index("function renderGuidedWorklist()")
        end = self.js.index("function renderFunctionalEvidence()", start)
        block = self.js[start:end]
        self.assertIn("guidedActionAvailability(row, state.data)", block)
        self.assertIn("row.executeAllowed", block)
        self.assertIn("openQueueReview()", block)
        review = self.js.split("function openQueueReview()", 1)[1].split("function cell(", 1)[0]
        self.assertIn('setView("actions")', review)
        for marker in ("detail-plans", "execute-controls", "queue-confirm"):
            self.assertIn(marker, review)
        self.assertNotIn("selectedActions.clear", block)
        self.assertNotIn("runQueuedActions", review)
        self.assertNotIn("execute: true", block)
        self.assertNotIn("confirm_execute", block)

    def test_overview_caps_objects_and_discloses_metrics(self):
        self.assertIn("items.slice(0, 8)", self.js)
        self.assertIn("m.slice(0, 4)", self.js)
        self.assertIn('class="overview-count-details"', self.tpl)

    def test_overview_has_operational_steps_and_evidence(self):
        for text in ("1. Aggiorna l'analisi", "2. Scegli un oggetto", "3. Leggi l'effetto", "4. Rivedi e conferma"):
            self.assertIn(text, self.tpl)
        self.assertIn('id="functional-evidence"', self.tpl)
        self.assertIn("Ultimo tentativo fallito", self.js)
        self.assertIn("Adozione non verificata", self.js)

    def test_plain_italian_explains_counts_and_no_live_command_claim(self):
        self.assertIn("non sono un conteggio di dispositivi guasti", self.js)
        self.assertIn("Nessuna modifica disponibile per questo rilievo", self.js)
        self.assertIn("Nessuna modifica applicata", self.js)
        self.assertIn("non azioni autorizzate", self.tpl)
        self.assertNotIn('"Sicure"', self.js)


class OverviewDerivationBehaviour(unittest.TestCase):
    """Behavioural check of the pure functions via node (skipped if absent)."""

    def setUp(self):
        if not shutil.which("node"):
            self.skipTest("node not available")
        self.js = _panel_js()
        self.fix = json.loads(_FIX.read_text(encoding="utf-8"))

    def _run(self, data):
        for report in data.get("reports", {}).values():
            if report.get("available"):
                report["generated_at"] = "2026-10-20T12:00:00Z"
        if data.get("summary", {}).get("alexa_session_status") == "error":
            data["reports"]["check_alexa_session"] = {"available": True, "generated_at": "2026-10-20T12:00:00Z", "observation": {"status": "error", "has_errors": True}}
        # Overview now consults the canonical attention reader before its
        # compatibility path; include that real helper in this isolated block.
        start = self.js.index("function canonicalAttention(")
        end = self.js.index("function renderOverview()")
        constants = self.js[self.js.index("const executableServices = "):self.js.index("const RESOLVE_GROUP_LIMIT")]
        block = constants + self.js[start:end]
        stub = (
            "const document={getElementById:()=>null,createElement:()=>({append(){},"
            "appendChild(){},addEventListener(){},replaceChildren(){},classList:{toggle(){}},"
            "set className(v){},set textContent(v){},dataset:{}}),querySelectorAll:()=>[]};"
            "const state={data:null,view:'dashboard',mode:'panoramica'};"
            "function formatShortDate(x){return x;}function setStatus(){}function setView(){}"
            "function setMode(){}function runAction(){return Promise.resolve();}"
        )
        script = (
            stub + block +
            "const d=JSON.parse(process.argv[2]);"
            "process.stdout.write(JSON.stringify({"
            "status:deriveOverviewStatus(d, Date.parse('2026-10-20T13:00:00Z')),"
            "recs:buildOverviewRecommendations(d),"
            "metrics:buildOverviewMetrics(d)}));"
        )
        # A file avoids the Windows command-line length limit as helpers grow.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "overview.js"
            path.write_text(script, encoding="utf-8")
            out = subprocess.run(["node", str(path), json.dumps(data)],
                                 capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_healthy_is_ok_no_recs(self):
        r = self._run(self.fix["healthy"])
        self.assertEqual(r["status"]["level"], "ok")
        self.assertEqual(len(r["recs"]), 0)
        self.assertLessEqual(len(r["metrics"]), 4)

    def test_critical_voice_first(self):
        r = self._run(self.fix["critical"])
        self.assertEqual(r["status"]["level"], "attenzione")
        self.assertEqual(r["recs"][0]["view"], "actions")
        self.assertGreater(len(r["recs"]), 3)  # overflow -> "Altri N"

    def test_session_error_is_critico(self):
        r = self._run(self.fix["session_error"])
        self.assertEqual(r["status"]["level"], "critico")
        self.assertIn("sessione", r["status"]["title"])

    def test_stale_handled_gracefully(self):
        r = self._run(self.fix["stale"])
        self.assertEqual(r["status"]["level"], "stale")
        self.assertEqual(len(r["metrics"]), 0)
        self.assertNotIn("undefined", json.dumps(r))

    def test_warning_caps_three_shown(self):
        r = self._run(self.fix["warning"])
        self.assertEqual(r["status"]["level"], "attenzione")
        self.assertGreaterEqual(len(r["recs"]), 3)
        self.assertLessEqual(len(r["metrics"]), 4)


if __name__ == "__main__":
    unittest.main()
