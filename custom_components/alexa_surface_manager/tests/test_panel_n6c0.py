"""N6-C0 user-facing terminology contracts.

Normal-mode display strings must be plain Italian; internal identifiers
(service ids, report keys, data-service attributes) must remain intact so the
backend contract is unchanged. Advanced-mode/technical-detail retention of raw
terms is allowed and not asserted against here.
"""

import re
import unittest
from importlib import util
from pathlib import Path

_PKG = Path(__file__).resolve().parents[1]


def _load(name):
    # panel_js.py has no relative imports; exec it in isolation for PANEL_JS.
    spec = util.spec_from_file_location(f"_n6c0_{name}", _PKG / f"{name}.py")
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TerminologyContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = _load("panel_js").PANEL_JS
        # panel_template.py uses relative imports; assert against its source text,
        # which contains the literal user-facing strings we care about.
        cls.html = (_PKG / "panel_template.py").read_text(encoding="utf-8")

    # --- display labels translated (values), keys/ids preserved ---
    def test_display_labels_translated(self):
        js = self.js
        for gone in (
            '["native", "Bridge nativo"]',
            'homeless_endpoints: "Homeless"',
            '["voice_ready", "Voice ready"]',
            '["homeless", "Homeless triage"]',
            '["native", "Native preview"]',
            '["apply_repair_plan", "Repair apply"]',
            'actionLabel: "Dry-run"',
        ):
            self.assertNotIn(gone, js, f"stale display label: {gone}")
        for present in (
            "Senza stanza",
            "Compatibilità Alexa",
            "Stato comandi vocali",
            "Correzioni proposte",
        ):
            self.assertIn(present, js, f"missing Italian label: {present}")

    def test_plan_label_callsites_translated(self):
        # normalizePlanRow 2nd arg is displayed in the Risolvi "Piano" column
        for gone in ('"Master wizard"', '"Homeless"', '"Voice commands"',
                     '"Policy device"', '"Room assignment"'):
            self.assertNotIn(gone, self.js, f"stale plan label: {gone}")

    def test_internal_identifiers_preserved(self):
        # service ids / report keys / data-service attrs unchanged
        for keep in ("homeless_endpoints", "build_homeless_triage",
                     "build_voice_ready_report", "apply_repair_plan",
                     "build_native_discovery_preview"):
            self.assertIn(keep, self.js, f"internal id lost: {keep}")
        for key in ("build_homeless_triage", "build_repair_plan", "run_voice_ready_check"):
            self.assertIn(f'service: "{key}"', self.js)
        self.assertIn('data-service="run_voice_ready_check"', self.html)

    # --- template normal-mode strings ---
    def test_risk_badges_italian(self):
        for gone in ('risk-ro">read-only<', 'risk-dry">dry-run<',
                     'risk-del">execute<'):
            self.assertNotIn(gone, self.html, f"raw risk badge: {gone}")
        for present in ('risk-ro">sola lettura<', 'risk-dry">anteprima<',
                        'risk-del">applica<'):
            self.assertIn(present, self.html, f"missing badge: {present}")

    def test_queue_and_headers_italian(self):
        for gone in (">Execute coda<", ">Dry-run coda<", ">Inventory<",
                     ">Reload<", ">Bucket<", "Apply / rollback", "Sync ambienti"):
            self.assertNotIn(gone, self.html, f"stale UI label: {gone}")
        for present in ("Applica modifiche", "Anteprima coda",
                        "Elenco dispositivi", "Ricarica", "Applica / ripristina"):
            self.assertIn(present, self.html, f"missing UI label: {present}")

    def test_service_count_attrs_present(self):
        # Every shortcut maps to an entry in the one searchable catalogue.
        catalog = self.js.split("const toolCatalog = [", 1)[1].split("];", 1)[0]
        ids = set(re.findall(r'service: "([a-z_]+)"', catalog))
        self.assertEqual(len(ids), 59)
        self.assertTrue(set(re.findall(r'data-service="([a-z_]+)"', self.html)) <= ids)
        self.assertNotIn('class="command-groups"', self.html)


if __name__ == "__main__":
    unittest.main()
