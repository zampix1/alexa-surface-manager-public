"""N6-A contract tests: three-mode panel information architecture.

Static / DOM-structure contracts only (no browser). Verifies the Panoramica /
Risolvi / Strumenti avanzati navigation, default landing, advanced grouping,
and that backend/action contracts are untouched.
"""

from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_TEXT = (ROOT / "panel_template.py").read_text(encoding="utf-8")
CSS_TEXT = (ROOT / "panel_css.py").read_text(encoding="utf-8")
PANEL_TEXT = (ROOT / "panel.py").read_text(encoding="utf-8")

_ns: dict = {}
exec((ROOT / "panel_js.py").read_text(encoding="utf-8"), _ns)
JS = _ns["PANEL_JS"]


class N6AInfoArchitectureTest(unittest.TestCase):
    def test_template_has_mode_bar_before_view_tabs(self) -> None:
        self.assertIn('id="mode-bar"', TEMPLATE_TEXT)
        self.assertLess(TEMPLATE_TEXT.index('id="mode-bar"'), TEMPLATE_TEXT.index('id="view-tabs"'))
        self.assertIn(".mode-bar", CSS_TEXT)

    def test_three_modes_defined_with_plain_labels(self) -> None:
        self.assertIn("const viewModes = [", JS)
        for label in ('"Panoramica"', '"Risolvi"', '"Strumenti avanzati"'):
            self.assertIn(label, JS)

    def test_panoramica_is_default(self) -> None:
        self.assertIn('mode: "panoramica",', JS)
        self.assertIn('view: "dashboard",', JS)

    def test_mode_grouping(self) -> None:
        # Panoramica = dashboard only; advanced groups the expert/raw views
        self.assertIn('["panoramica", "Panoramica", ["dashboard"]]', JS)
        # N6-C3: tools first so advanced mode lands on the tool catalog
        self.assertIn('["avanzati", "Strumenti avanzati", ["tools", "inventory", "history", "all"]]', JS)
        self.assertIn('["risolvi", "Risolvi", ["actions", "rooms", "yaml", "native"]]', JS)

    def test_mode_bar_and_subtab_filtering_wired(self) -> None:
        self.assertIn("function renderModeBar()", JS)
        self.assertIn("function setMode(mode)", JS)
        self.assertIn("renderModeBar();\n      renderViewTabs();", JS)
        self.assertIn("if (!modeViews.includes(key)) continue;", JS)
        self.assertIn("state.mode = modeOfView(view);", JS)

    def test_tutorial_collapsed_by_default(self) -> None:
        self.assertIn('id="guided-mode"', TEMPLATE_TEXT)
        self.assertNotIn('id="guided-mode" open', TEMPLATE_TEXT)

    def test_backend_action_contracts_unchanged(self) -> None:
        # execute allowlist, force-dry-run, and the confirmation token are untouched
        self.assertIn('PANEL_EXECUTE_CONFIRMATION = "EXECUTE"', PANEL_TEXT)
        self.assertIn("FORCE_DRY_RUN_SERVICES", PANEL_TEXT)
        self.assertIn("PANEL_EXECUTE_SERVICES", PANEL_TEXT)
        # execute is still not a client-supplied action field
        self.assertNotIn('"execute",', PANEL_TEXT.split("PANEL_ACTION_FIELDS")[1].split("}")[0])


if __name__ == "__main__":
    unittest.main()
