"""S4-M4B: pure YAML text-plan helpers extracted to yaml_logic.py.

Loads yaml_logic.py in isolation (HA stub) and checks representative behavior.
No hass/client/Alexa; no file writes.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class _StubHAError(Exception):
    pass


def _load():
    exc = types.ModuleType("homeassistant.exceptions")
    exc.HomeAssistantError = _StubHAError
    sys.modules.setdefault("homeassistant", types.ModuleType("homeassistant"))
    sys.modules["homeassistant.exceptions"] = exc
    spec = importlib.util.spec_from_file_location("fa_yaml_logic", ROOT / "yaml_logic.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


yl = _load()

MOVED = [
    "_selected_yaml_actions", "_apply_alexa_yaml_plan_to_text",
    "_entity_config_from_payload", "_filter_entities_from_payload",
    "_insert_entity_config_block", "_insert_filter_list_item",
    "_remove_entity_config_block", "_remove_filter_list_item",
    "_smart_home_from_payload", "_filter_from_payload",
    "_yaml_string_list", "_yaml_indent", "_yaml_scalar_text",
]


class YamlLogicTest(unittest.TestCase):
    def test_all_names_exist(self):
        for n in MOVED:
            self.assertTrue(callable(getattr(yl, n, None)), n)

    def test_yaml_helpers(self):
        self.assertEqual(yl._yaml_indent("    x"), 4)
        self.assertEqual(yl._yaml_string_list(["a", "", "b"]), ["a", "b"])
        self.assertEqual(yl._yaml_scalar_text(True), "true")

    def test_selected_yaml_actions_filters(self):
        out = yl._selected_yaml_actions([{"service": "yaml_x"}, {"service": "other"}, 3])
        self.assertEqual([a["service"] for a in out], ["yaml_x"])

    def test_apply_plan_no_change_when_empty(self):
        text = "alexa:\n  smart_home:\n    entity_config:\n"
        updated, results = yl._apply_alexa_yaml_plan_to_text(text, {"safe_actions": []}, max_actions=5)
        self.assertEqual(updated, text)
        self.assertEqual(results, [])

    def test_no_file_writes_in_source(self):
        src = (ROOT / "yaml_logic.py").read_text(encoding="utf-8")
        for bad in ("write_text", "_atomic_write_text", "os.replace", "open("):
            self.assertNotIn(bad, src, bad)


if __name__ == "__main__":
    unittest.main()
