"""S4-N5fix: section navigation view mapping is correct.

Static-only. panel_js.py is a pure constant module (no imports) so it loads
without Home Assistant. Verifies the data-views split regex splits on
whitespace and that every landing/nav data-view maps to a real view key.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


JS = _load("panel_js").PANEL_JS
TEMPLATE = (ROOT / "panel_template.py").read_text(encoding="utf-8")

VIEW_KEYS = {"dashboard", "actions", "rooms", "yaml", "native",
             "inventory", "tools", "history", "all"}


class SectionNavigationTest(unittest.TestCase):
    def test_data_views_split_on_whitespace(self):
        # value must contain /\s+/ (single backslash), never /\\s+/ (double).
        self.assertIn("split(/\\s+/)", JS)
        self.assertNotIn("split(/\\\\s+/)", JS)

    def test_view_tabs_keys_present(self):
        for key in VIEW_KEYS:
            self.assertIn(f'"{key}"', JS)

    def test_landing_and_nav_data_view_map_to_known_keys(self):
        for key in re.findall(r'data-view="([^"]+)"', TEMPLATE):
            self.assertIn(key, VIEW_KEYS, f"unknown data-view {key!r}")

    def test_no_execute_or_confirm_in_landing(self):
        landing = TEMPLATE.split('id="task-landing"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("execute=true", landing)
        self.assertNotIn("confirm=true", landing)


if __name__ == "__main__":
    unittest.main()
