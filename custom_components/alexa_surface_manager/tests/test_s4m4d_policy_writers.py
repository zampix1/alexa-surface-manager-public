"""S4-M4D: policy writer cluster extracted to policy_writers.py (static checks).

Text-based only (policy_writers.py uses relative imports and Home Assistant, so
it is not imported here). Behavior is covered end-to-end by the C3/C4/C5/C6
suites; this pins the mechanical extraction contract.
"""

from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PW = (ROOT / "policy_writers.py").read_text(encoding="utf-8")
INIT = (ROOT / "__init__.py").read_text(encoding="utf-8")


class PolicyWritersExtractionTest(unittest.TestCase):
    def test_symbols_defined_in_policy_writers(self):
        for sym in ("_POLICY_KEY_META = ", "def _apply_ignore_policy_report",
                    "def _apply_semantic_policy_report", "def _ignore_policy_path",
                    "def _policy_values_for_validation"):
            self.assertIn(sym, PW, sym)

    def test_init_imports_from_policy_writers(self):
        self.assertIn("from .policy_writers import", INIT)
        for sym in ("_POLICY_KEY_META", "_apply_ignore_policy_report",
                    "_apply_semantic_policy_report", "_ignore_policy_path",
                    "_policy_values_for_validation"):
            self.assertNotIn(f"\ndef {sym}", INIT)

    def test_no_hass_client_or_alexa_yaml(self):
        for bad in ("hass.", "AlexaCloudClient", '"alexa.yaml"', "'alexa.yaml'", "import homeassistant.core"):
            self.assertNotIn(bad, PW, bad)

    def test_target_write_uses_atomic_helper(self):
        # Target writes go through the atomic helper; only the timestamped
        # .bak backup uses a direct write (unchanged C4 design).
        self.assertIn("from .write_helpers import _atomic_write_text", PW)
        self.assertIn("_atomic_write_text(policy_path, updated_text)", PW)
        self.assertNotIn("os.replace", PW)


if __name__ == "__main__":
    unittest.main()
