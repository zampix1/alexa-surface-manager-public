"""S4-M5A: no duplicate top-level helper definitions in __init__.py."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class InitCleanupTest(unittest.TestCase):
    def test_no_duplicate_top_level_defs(self):
        tree = ast.parse((ROOT / "__init__.py").read_text(encoding="utf-8"))
        names = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
        dups = [k for k, v in Counter(names).items() if v > 1]
        self.assertEqual(dups, [], f"duplicate top-level defs: {dups}")


if __name__ == "__main__":
    unittest.main()
