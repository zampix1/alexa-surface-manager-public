"""N6-C3 advanced tools contracts.

Structural + terminology contracts for the Strumenti avanzati redesign
(tool catalog, search/category/risk filters, metric regrouping, history
humanization, advanced table caps). Behavioural checks of the pure catalog
functions run via node (skipped if absent). No backend/service change is
asserted here.
"""

import ast
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from importlib import util
from pathlib import Path

from asm_test_paths import COMPONENT as _PKG


def _panel_js():
    spec = util.spec_from_file_location("_n6c3_js", _PKG / "panel_js.py")
    mod = util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PANEL_JS


def _services_yaml_names():
    text = (_PKG / "services.yaml").read_text(encoding="utf-8")
    return sorted(re.findall(r"^([a-z0-9_]+):", text, re.M))


class AdvancedToolsStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = _panel_js()
        cls.tpl = (_PKG / "panel_template.py").read_text(encoding="utf-8")
        cls.css = (_PKG / "panel_css.py").read_text(encoding="utf-8")

    def test_advanced_landing_section(self):
        for marker in (
            '<section id="advanced-tools" class="advanced-tools" data-views="tools all">',
            "<h2>Strumenti avanzati</h2>",
            "Funzioni tecniche, diagnostica e operazioni manuali. "
            "Le modifiche richiedono sempre una conferma esplicita.",
            'id="tool-search"',
            'placeholder="Cerca servizio o funzione"',
            'id="tool-category-filters"',
            'id="tool-risk-filters"',
            'id="tool-count"',
            'id="tool-cards"',
        ):
            self.assertIn(marker, self.tpl, marker)

    def test_tools_view_is_advanced_default(self):
        self.assertIn(
            '["avanzati", "Strumenti avanzati", ["tools", "inventory", "history", "all"]]',
            self.js)

    def test_catalog_and_filter_functions_present(self):
        for fn in ("const toolCatalog = [", "const toolCategories = [",
                   "function servicePayloadFor(", "function toolEntryMatches(",
                   "function visibleToolEntries(", "function renderToolControls(",
                   "function renderToolCards(", "function toolCardEl("):
            self.assertIn(fn, self.js, fn)

    def test_categories_and_risk_filters(self):
        for label in ("Diagnostica", "Inventario", "Comandi vocali", "Stanze",
                      "Dispositivi esposti", "Regole", "Compatibilità Alexa",
                      "Report", "Modifiche"):
            self.assertIn(f'"{label}"', self.js, label)
        for label in ('"Sola lettura"', '"Anteprima"', '"Modifica"'):
            self.assertIn(label, self.js, label)
        self.assertIn("new Set(entries.map(entry => entry.service)).size", self.js)
        self.assertIn('entries.length + " varianti"', self.js)

    def test_card_shows_title_before_technical_name(self):
        fn = self.js.split("function toolCardEl(", 1)[1].split("\n    function ", 1)[0]
        self.assertLess(fn.index("tool-card-title"), fn.index("tool-card-meta"))
        self.assertIn('document.createElement("code")', fn)
        self.assertIn("risk-badge", fn)

    def test_no_generic_action_labels(self):
        catalog = self.js.split("const toolCatalog = [", 1)[1].split("];", 1)[0]
        for gone in ('action: "Run"', 'action: "Execute"', 'action: "Start"',
                     'action: "Go"', 'action: "Action"', 'action: "Esegui"'):
            self.assertNotIn(gone, catalog, gone)

    def test_menu_and_cards_share_payload_builder(self):
        # both the contextual shortcuts and the card button use the
        # extracted payload builder — one contract, one implementation.
        self.assertEqual(self.js.count("servicePayloadFor(service, button.dataset.preset"), 1)
        self.assertEqual(self.js.count(
            "servicePayloadFor(entry.service, entry.preset, entry.format)"), 1)

    def test_empty_states(self):
        for message in (
            "Nessuno strumento corrisponde ai filtri selezionati.",
            "Non sono ancora disponibili report.",
            "I dati tecnici non sono disponibili. Aggiorna l'analisi.",
        ):
            self.assertIn(message, self.js, message)

    def test_metrics_regrouped_with_technical_disclosure(self):
        self.assertIn("Mostra metriche tecniche", self.js)
        self.assertIn("metrics-grid", self.js)
        self.assertIn("metrics-stacked", self.js)
        for label in ("Dispositivi allineati", "Stanza non allineata",
                      "Dispositivi esterni nelle stanze", "Ignorati dalle verifiche"):
            self.assertIn(f'"{label}"', self.js, label)

    def test_history_report_names_italian(self):
        block = self.js.split("const reportNames = {", 1)[1].split("};", 1)[0]
        for gone in ('"Voice ready"', '"Repair apply"', '"Native preview"',
                     '"Native fixtures"', '"Approved policy"', '"Next actions"',
                     '"Session check"', '"Prune report"', '"Post-discovery"'):
            self.assertNotIn(gone, block, f"stale English report name: {gone}")
        for present in ('"Stato comandi vocali"', '"Applicazione piano di correzione"',
                        '"Prossime azioni consigliate"', '"Differenze nei dispositivi Alexa"',
                        '"Differenze dopo l\'aggiornamento dispositivi"'):
            self.assertIn(present, block, present)

    def test_history_rows_capped_with_toggle_and_details(self):
        fn = self.js.split("function renderHistoryRows(", 1)[1].split("\n    function ", 1)[0]
        self.assertIn("rows.slice(0, RESOLVE_GROUP_LIMIT)", fn)
        self.assertIn("state.historyExpanded", fn)
        self.assertIn('"Mostra tutti ("', fn)
        self.assertIn("techDetailsRow(actionTd", fn)
        for tech in ('["File", row.file]', '["Percorso", row.path]',
                     '["Report interno", row.reportKey]'):
            self.assertIn(tech, fn, tech)
        # raw filename column removed from the visible row
        self.assertNotIn("codeCell(row.file)", fn)

    def test_advanced_tables_capped_only_in_advanced_mode(self):
        self.assertIn("function advancedVisibleRows(rows, key)", self.js)
        self.assertIn('state.mode !== "avanzati"', self.js)
        for use in ('advancedVisibleRows(rows, "audit")',
                    'advancedVisibleRows(rows, "insights")',
                    'advancedVisibleRows(rows, "sync")',
                    'advancedVisibleRows(state.applyRows, "apply")'):
            self.assertIn(use, self.js, use)

    def test_responsive_grid_capped_five_columns(self):
        metrics_rule = self.css.split(".metrics {", 1)[1].split("}", 1)[0]
        self.assertIn("repeat(5, minmax(0, 1fr))", metrics_rule)
        self.assertNotIn("auto-fit", metrics_rule)
        self.assertIn("@media (max-width: 1100px)", self.css)
        self.assertIn(".tool-cards", self.css)

    def test_single_catalogue_and_safety_bindings(self):
        self.assertNotIn('class="command-groups"', self.tpl)
        self.assertEqual(self.tpl.count('id="command-menu"'), 1)
        self.assertIn('service: "prune_reports"', self.js)
        self.assertIn('document.createElement("details")', self.js.split("function toolCardEl(", 1)[1].split("function renderToolCards", 1)[0])
        # queue/execute safety surface untouched
        for marker in ('id="queue-select-visible"', 'id="queue-clear"',
                       'id="queue-dry-run"', 'id="queue-execute"',
                       'id="queue-confirm"', 'id="queue-execute-dialog"'):
            self.assertIn(marker, self.tpl, marker)
        for marker in ('QUEUE_STORAGE_KEY = "alexaSurfaceManager.actionQueue.v1"',
                       'QUEUE_RESULT_STORAGE_KEY = "alexaSurfaceManager.actionQueueResult.v1"',
                       "function queuePayload(", "function approvalStateFromActions(",
                       "recommended_expected_source_hash"):
            self.assertIn(marker, self.js, marker)

    def test_cards_never_execute(self):
        catalog = self.js.split("const toolCatalog = [", 1)[1].split("];", 1)[0]
        for gone in ("execute: true", '"execute": true', "confirm: true",
                     '"confirm": true'):
            self.assertNotIn(gone, catalog, gone)
        fn = self.js.split("function servicePayloadFor(", 1)[1].split("\n    function ", 1)[0]
        self.assertNotIn("execute", fn)
        self.assertNotIn("confirm", fn)

    def test_runtime_controller_is_excluded_from_panel_mutation_surfaces(self):
        tree = ast.parse((_PKG / "panel.py").read_text(encoding="utf-8"))
        for name in ("PANEL_ACTION_SERVICES", "PANEL_EXECUTE_SERVICES", "FORCE_DRY_RUN_SERVICES"):
            assignment = next(node for node in tree.body
                              if isinstance(node, ast.Assign)
                              and any(isinstance(target, ast.Name) and target.id == name
                                      for target in node.targets))
            with self.subTest(surface=name):
                self.assertNotIn("SERVICE_CONTROL_MASTER_LIGHT",
                                 {node.id for node in ast.walk(assignment.value) if isinstance(node, ast.Name)})
                self.assertNotIn("control_master_light",
                                 {node.value for node in ast.walk(assignment.value)
                                  if isinstance(node, ast.Constant) and isinstance(node.value, str)})
        for name in ("dryRunServices", "executableServices"):
            entries = self.js.split(f"const {name} = new Set([", 1)[1].split("]);", 1)[0]
            with self.subTest(surface=name):
                self.assertNotIn('"control_master_light"', entries)


class AdvancedToolsBehaviour(unittest.TestCase):
    """Behavioural checks of the pure catalog functions via node."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node not available")
        js = _panel_js()
        sam_start = js.index("const serviceActionNames = {")
        sam_end = js.index("};", sam_start) + 2
        cat_start = js.index("const toolCategories = [")
        cat_end = js.index("function toolFilterChip(")
        cls.script_prefix = (
            'const state = {toolSearch: "", toolCategory: "all", toolRisk: "all"};\n'
            + js[sam_start:sam_end] + "\n" + js[cat_start:cat_end]
        )

    def _run(self, body):
        script = self.script_prefix + "\n" + body
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", delete=False, encoding="utf-8") as handle:
            handle.write(script)
            path = handle.name
        try:
            out = subprocess.run(["node", path], capture_output=True, text=True,
                                 encoding="utf-8", timeout=30)
            self.assertEqual(out.returncode, 0, out.stderr)
            return json.loads(out.stdout)
        finally:
            Path(path).unlink(missing_ok=True)

    def test_every_service_in_catalog(self):
        services = self._run(
            "process.stdout.write(JSON.stringify("
            "[...new Set(toolCatalog.map(e => e.service))].sort()));")
        # The bound runtime controller belongs only in generated templates.
        # Keep complete coverage of the original 59 tools without adding a card.
        self.assertNotIn("control_master_light", services)
        expected = set(_services_yaml_names()) - {"control_master_light"}
        self.assertEqual(len(expected), 59)
        self.assertEqual(services, sorted(expected))

    def test_entries_complete(self):
        bad = self._run(
            "process.stdout.write(JSON.stringify(toolCatalog.filter(e =>"
            " !e.title || !e.description || !e.category || !e.risk"
            " || !(e.action || e.availability)"
            " || !Array.isArray(e.keywords) || !e.keywords.length"
            ").map(e => e.service)));")
        self.assertEqual(bad, [])

    def test_categories_and_risks_valid(self):
        result = self._run(
            "const keys = new Set(toolCategories.map(c => c[0]));"
            "const risks = new Set(['ro', 'dry', 'mut']);"
            "process.stdout.write(JSON.stringify(toolCatalog.filter(e =>"
            " !keys.has(e.category) || !risks.has(e.risk)).map(e => e.service)));")
        self.assertEqual(result, [])

    def test_search_matches_title_service_and_alias(self):
        result = self._run(
            "const probe = q => {"
            " state.toolSearch = q; state.toolCategory = 'all'; state.toolRisk = 'all';"
            " return visibleToolEntries().map(e => e.service); };"
            "process.stdout.write(JSON.stringify({"
            " alias: probe('Homeless triage'),"
            " service: probe('prune_reports'),"
            " title: probe('piano di correzione'),"
            " none: probe('zzz_no_match')}));")
        self.assertEqual(result["alias"], ["build_homeless_triage"])
        self.assertEqual(result["service"], ["prune_reports"])
        self.assertIn("build_repair_plan", result["title"])
        self.assertIn("apply_repair_plan", result["title"])
        self.assertEqual(result["none"], [])

    def test_category_and_risk_filters_combine(self):
        result = self._run(
            "state.toolSearch = ''; state.toolCategory = 'modifiche'; state.toolRisk = 'all';"
            "const cat = visibleToolEntries().length;"
            "state.toolRisk = 'mut';"
            "const combo = visibleToolEntries().map(e => e.risk);"
            "state.toolCategory = 'all'; state.toolRisk = 'ro';"
            "const ro = visibleToolEntries().map(e => e.risk);"
            "process.stdout.write(JSON.stringify({cat, combo, ro}));")
        self.assertGreater(result["cat"], len(result["combo"]) - 1)
        self.assertTrue(all(risk == "mut" for risk in result["combo"]))
        self.assertTrue(result["ro"] and all(risk == "ro" for risk in result["ro"]))

    def test_filters_partition_catalog(self):
        result = self._run(
            "state.toolSearch = ''; state.toolRisk = 'all';"
            "let total = 0;"
            "for (const [key] of toolCategories) {"
            " state.toolCategory = key; total += visibleToolEntries().length; }"
            "state.toolCategory = 'all';"
            "process.stdout.write(JSON.stringify("
            "{total, all: visibleToolEntries().length}));")
        self.assertEqual(result["total"], result["all"])

    def test_plan_only_mutations_have_no_direct_button(self):
        result = self._run(
            "process.stdout.write(JSON.stringify(toolCatalog.filter(e =>"
            " e.availability).map(e => e.service).sort()));")
        self.assertEqual(result, sorted([
            "build_approved_yaml_plan", "rename_endpoint", "rename_group",
            "delete_endpoint", "delete_group", "add_endpoint_to_group",
            "remove_endpoint_from_group",
        ]))

    def test_payloads_match_legacy_menu(self):
        result = self._run(
            "process.stdout.write(JSON.stringify({"
            " ha: servicePayloadFor('audit_alexa_to_ha', 'ha'),"
            " ext: servicePayloadFor('build_room_sync_plan', 'external'),"
            " csv: servicePayloadFor('export_report', undefined, 'csv'),"
            " sync: servicePayloadFor('sync_rooms_from_ha_areas'),"
            " plain: servicePayloadFor('check_alexa_session')}));")
        self.assertEqual(result["ha"],
                         {"manufacturer": "Home Assistant", "include_external": False})
        self.assertEqual(result["ext"],
                         {"include_external": True, "include_empty_groups": False})
        self.assertEqual(result["csv"],
                         {"report_prefix": "audit_alexa_to_ha", "format": "csv"})
        self.assertEqual(result["sync"],
                         {"manufacturer": "Home Assistant", "remove_wrong_groups": False})
        self.assertEqual(result["plain"], {})


if __name__ == "__main__":
    unittest.main()
