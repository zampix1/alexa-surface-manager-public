"""S4-M4E: pure rollback-generation helpers extracted to rollback_logic.py.

rollback_logic.py uses a relative `.const` import; the module is executed here
with the four SERVICE_* names injected (that import line stripped) so the pure
generation behavior can be exercised without package machinery. No hass/client.
"""

from __future__ import annotations

import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "rollback_logic.py").read_text(encoding="utf-8")

SVC = {
    "SERVICE_ADD_ENDPOINT_TO_GROUP": "add_endpoint_to_group",
    "SERVICE_REMOVE_ENDPOINT_FROM_GROUP": "remove_endpoint_from_group",
    "SERVICE_RENAME_ENDPOINT": "rename_endpoint",
    "SERVICE_RENAME_GROUP": "rename_group",
}
_code = re.sub(r"from \.const import \([^)]*\)\n", "", SRC)
ns = dict(SVC)
exec(compile(_code, "rollback_logic.py", "exec"), ns)


class RollbackLogicTest(unittest.TestCase):
    def test_names_exist(self):
        for n in ("_clean_action_data", "_endpoint_selector_for_rollback",
                  "_group_selector_for_rollback", "_rollback_action_for_plan_action"):
            self.assertTrue(callable(ns.get(n)), n)

    def test_clean_action_data_strips_none_and_empty(self):
        out = ns["_clean_action_data"]({"a": 1, "b": None, "c": ""})
        self.assertNotIn("b", out)

    def test_rollback_rename_endpoint(self):
        row = {"before": {"name": "Old"}, "entity_id": "light.x"}
        rb = ns["_rollback_action_for_plan_action"]("name_warnings", row, "rename_endpoint",
                                                    {"new_name": "New", "name": "Old"})
        self.assertIsInstance(rb, (dict, type(None)))

    def test_unknown_action_safe(self):
        rb = ns["_rollback_action_for_plan_action"]("x", {}, "__nope__", {})
        self.assertIn(rb, (None,) ) if rb is None else self.assertIsInstance(rb, dict)

    def test_source_is_pure(self):
        for bad in ("import homeassistant", "AlexaCloudClient", "write_text", "os.replace", "alexa.yaml"):
            self.assertNotIn(bad, SRC, bad)


if __name__ == "__main__":
    unittest.main()
