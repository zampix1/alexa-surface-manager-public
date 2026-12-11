"""N6-B contract tests: P0 safety/hierarchy fixes on Panoramica.

Covers the two stop-condition items addressed in this slice:
- the three-mode bar is the first navigation element (above the alert);
- no mutating/apply control card is present on the Panoramica landing.
Deeper N6-B content redesign (status hero, <=3 actions, <=4 metrics, Risolvi
intent groups, advanced filters) is not yet implemented — see AI_HANDOFF.
"""

from __future__ import annotations

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_TEXT = (ROOT / "panel_template.py").read_text(encoding="utf-8")


class N6BOverviewSafetyTest(unittest.TestCase):
    def test_mode_bar_is_above_alert(self) -> None:
        i_mode = TEMPLATE_TEXT.index('id="mode-bar"')
        i_alert = TEMPLATE_TEXT.index('id="attention-banner"')
        self.assertLess(i_mode, i_alert, "mode bar must precede the attention alert")
        # and still precede the view tabs
        self.assertLess(i_mode, TEMPLATE_TEXT.index('id="view-tabs"'))
        # exactly one mode-bar element
        self.assertEqual(TEMPLATE_TEXT.count('id="mode-bar"'), 1)

    def test_no_mutating_card_in_task_landing(self) -> None:
        landing = TEMPLATE_TEXT.split('id="task-landing"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("risk-mut", landing)
        self.assertNotIn("Applica modifiche in sicurezza</h3>", landing)

    def test_apply_guide_not_on_panoramica(self) -> None:
        # the always-visible apply/EXECUTE guide must not render in the dashboard view
        head = TEMPLATE_TEXT.split('id="safe-apply-guide"', 1)[1].split(">", 1)[0]
        self.assertIn('data-views="actions"', head)
        self.assertNotIn("dashboard", head)

    def test_tutorial_collapsed(self) -> None:
        self.assertIn('id="guided-mode"', TEMPLATE_TEXT)
        self.assertNotIn('id="guided-mode" open', TEMPLATE_TEXT)

    def test_landing_cards_are_read_only_or_preview(self) -> None:
        landing = TEMPLATE_TEXT.split('id="task-landing"', 1)[1].split("</section>", 1)[0]
        cards = landing.count('class="task-card"')
        self.assertGreaterEqual(cards, 1)
        # every remaining card badge is read-only or dry-run (no mutating)
        self.assertEqual(landing.count("risk-mut"), 0)


if __name__ == "__main__":
    unittest.main()
