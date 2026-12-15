"""S4-M3: read-only report helpers extracted to report_helpers.py.

Loads report_helpers.py in isolation with Home Assistant stubs and exercises the
moved helpers against temp fixtures. No hass/client/Alexa; no protected writes.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import types
from pathlib import Path
import unittest

from asm_test_paths import COMPONENT as ROOT


class _StubHAError(Exception):
    pass


def _load():
    core = types.ModuleType("homeassistant.core")
    core.ServiceCall = type("ServiceCall", (), {})
    exc = types.ModuleType("homeassistant.exceptions")
    exc.HomeAssistantError = _StubHAError
    sys.modules.setdefault("homeassistant", types.ModuleType("homeassistant"))
    sys.modules["homeassistant.core"] = core
    sys.modules["homeassistant.exceptions"] = exc
    spec = importlib.util.spec_from_file_location("fa_report_helpers", ROOT / "report_helpers.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


rh = _load()


class ReportHelpersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def test_names_exist(self):
        for n in ("_read_json_path", "_latest_report_paths", "_config_child_path", "_source_report_fingerprint"):
            self.assertTrue(callable(getattr(rh, n, None)), n)

    def test_read_json_path(self):
        p = self.base / "r.json"
        p.write_text(json.dumps({"a": 1}), encoding="utf-8")
        self.assertEqual(rh._read_json_path(p), {"a": 1})

    def test_latest_report_paths_picks_newest(self):
        d = self.base / "alexa_surface_manager"
        d.mkdir()
        import os, time
        a = d / "build_repair_plan_1.json"; a.write_text("{}", encoding="utf-8")
        b = d / "build_repair_plan_2.json"; b.write_text("{}", encoding="utf-8")
        os.utime(a, (1, 1)); os.utime(b, (2, 2))
        got = rh._latest_report_paths(self.base, "alexa_surface_manager", "build_repair_plan", 1)
        self.assertEqual([p.name for p in got], ["build_repair_plan_2.json"])

    def test_config_child_path_rejects_escape(self):
        with self.assertRaises(_StubHAError):
            rh._config_child_path(self.base.resolve(), "../evil.yaml", default_name="x.yaml", label="X")

    def test_source_hash_stable(self):
        p = self.base / "plan.json"; p.write_text('{"x": 1}', encoding="utf-8")
        call = type("C", (), {"data": {}})()
        f1 = rh._source_report_fingerprint(p, call)
        f2 = rh._source_report_fingerprint(p, call)
        self.assertEqual(f1["sha256"], f2["sha256"])


if __name__ == "__main__":
    unittest.main()
