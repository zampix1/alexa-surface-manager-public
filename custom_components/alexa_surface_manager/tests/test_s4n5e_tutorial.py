"""S4-N5e: guided tutorial mode markers in the panel template.

Static-only checks on panel_template.py: the tutorial/guided-mode shell exists,
all six safe-workflow steps are present, the safety warnings and the source-hash
explanation are present, and the tutorial/guided initial actions never carry
execute=true or confirm=true. No Home Assistant or Alexa call is made.
"""

from __future__ import annotations

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "panel_template.py").read_text(encoding="utf-8")


class TutorialGuidedModeTest(unittest.TestCase):
    def test_tutorial_and_guided_markers(self):
        for marker in ('Come funziona', 'id="guided-mode"', 'Modalità guidata',
                       'class="tutorial"', 'class="guided-steps"'):
            self.assertIn(marker, TEMPLATE, marker)

    def test_six_steps(self):
        for step in ("1. Controlla stato", "2. Scegli una proposta",
                     "3. Rivedi il risultato", "4. Esposizione e regole",
                     "5. Conferma in coda", "6. Verifica il risultato"):
            self.assertIn(step, TEMPLATE, step)

    def test_safety_copy(self):
        self.assertIn("digita <code>EXECUTE</code> e conferma", TEMPLATE)
        self.assertIn("Se differiscono, genera una nuova anteprima.", TEMPLATE)
        self.assertIn("recommended_expected_source_hash", TEMPLATE)
        self.assertIn("private/non ufficiali", TEMPLATE)

    def test_no_execute_or_confirm_in_guided_block(self):
        m = re.search(r'<details class="tutorial".*?</details>', TEMPLATE, re.S)
        self.assertIsNotNone(m)
        block = m.group(0)
        self.assertNotIn("execute=true", block)
        self.assertNotIn("execute-true", block)
        self.assertNotIn("confirm=true", block)
        self.assertNotIn('data-execute', block)

    def test_expert_and_public_name_preserved(self):
        self.assertIn('id="command-menu"', TEMPLATE)
        self.assertIn("Apri il catalogo degli strumenti", TEMPLATE)
        self.assertIn("Alexa Surface Manager", TEMPLATE)


if __name__ == "__main__":
    unittest.main()
