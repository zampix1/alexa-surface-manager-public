"""S4-M4C: atomic write primitive extracted to write_helpers.py.

write_helpers.py is stdlib-only, so it imports directly (no HA stub needed).
"""

from __future__ import annotations

import importlib.util
import tempfile
from pathlib import Path
import unittest

from asm_test_paths import COMPONENT as ROOT

spec = importlib.util.spec_from_file_location("fa_write_helpers", ROOT / "write_helpers.py")
wh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wh)


class AtomicWriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)

    def test_writes_content(self):
        p = self.d / "a.txt"
        wh._atomic_write_text(p, "hello")
        self.assertEqual(p.read_text(encoding="utf-8"), "hello")

    def test_replaces_existing(self):
        p = self.d / "b.txt"
        p.write_text("old", encoding="utf-8")
        wh._atomic_write_text(p, "new")
        self.assertEqual(p.read_text(encoding="utf-8"), "new")

    def test_no_leftover_temp(self):
        p = self.d / "c.txt"
        wh._atomic_write_text(p, "x")
        leftovers = [f.name for f in self.d.iterdir() if f.name != "c.txt"]
        self.assertEqual(leftovers, [])

    def test_source_is_pure(self):
        src = (ROOT / "write_helpers.py").read_text(encoding="utf-8")
        for bad in ("import homeassistant", "AlexaCloudClient", "alexa.yaml", "ignore.yaml", "semantic_devices.yaml"):
            self.assertNotIn(bad, src, bad)


if __name__ == "__main__":
    unittest.main()
