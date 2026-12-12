"""Pure tests for sanitized Alexa inventory diffs."""

from __future__ import annotations

import json
import importlib.util
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "alexa_surface_manager_inventory_diff",
    REPO_ROOT / "custom_components" / "alexa_surface_manager" / "inventory_diff.py",
)
assert SPEC and SPEC.loader
inventory_diff = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inventory_diff)
diff_inventory_reports = inventory_diff.diff_inventory_reports


FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class InventoryDiffTest(unittest.TestCase):
    """Validate inventory diff semantics on sanitized snapshots."""

    def test_inventory_diff_counts_endpoint_group_and_membership_changes(self) -> None:
        diff = diff_inventory_reports(
            _load_fixture("inventory_before.json"),
            _load_fixture("inventory_after.json"),
        )

        self.assertEqual(
            diff["counts"],
            {
                "endpoints_added": 1,
                "endpoints_removed": 1,
                "endpoints_renamed": 1,
                "endpoints_changed": 1,
                "groups_added": 1,
                "groups_removed": 1,
                "groups_renamed": 1,
                "groups_changed": 1,
                "memberships_added": 2,
                "memberships_removed": 2,
                "endpoint_room_changes": 4,
            },
        )

    def test_inventory_diff_reports_stable_details(self) -> None:
        diff = diff_inventory_reports(
            _load_fixture("inventory_before.json"),
            _load_fixture("inventory_after.json"),
        )

        self.assertEqual(diff["endpoints_added"][0]["entity_id"], "light.nuova_striscia")
        self.assertEqual(diff["endpoints_removed"][0]["entity_id"], "light.vecchia_luce")
        self.assertEqual(diff["endpoints_renamed"][0]["key"], "light.fixture_desk")
        self.assertEqual(diff["groups_renamed"][0]["key"], "sha1:room-salotto")
        self.assertIn("capabilities", diff["endpoints_changed"][0]["changed_fields"])

        room_changes = {row["endpoint_key"]: row for row in diff["endpoint_room_changes"]}
        self.assertEqual(room_changes["light.fixture_desk"]["before_groups"], ["Salotto"])
        self.assertEqual(room_changes["light.fixture_desk"]["after_groups"], ["Soggiorno"])
        self.assertEqual(room_changes["sha1:endpoint-faretti"]["before_groups"], ["Salotto"])
        self.assertEqual(room_changes["sha1:endpoint-faretti"]["after_groups"], ["Cucina"])

    def test_group_telemetry_and_child_order_do_not_change_structure(self) -> None:
        before = {
            "group_id_masked": "parent",
            "child_group_ids_masked": ["a", "b"],
            "power_state": "OFF",
            "devices_on": 0,
            "devices_off": 2,
            "devices_unknown": 0,
        }
        after = {
            **before,
            "child_group_ids_masked": ["b", "a"],
            "power_state": "ON",
            "devices_on": 1,
            "devices_off": 0,
            "devices_unknown": 1,
        }
        diff = diff_inventory_reports({"groups": [before]}, {"groups": [after]})
        self.assertFalse(any(diff["counts"].values()))
        self.assertEqual(diff["groups_changed"], [])
        (change,) = diff["group_state_changes"]
        self.assertEqual(change["key"], "parent")
        self.assertCountEqual(change["changed_fields"], ["power_state", "devices_on", "devices_off", "devices_unknown"])
        self.assertEqual(change["before"]["devices_on"], 0)
        self.assertEqual(change["after"]["devices_on"], 1)

    def test_group_structure_and_telemetry_are_reported_separately(self) -> None:
        before = {"name": "Parent", "child_group_count": 2, "child_group_ids_masked": ["a", "b"], "devices_on": 0}
        for field, value in (("child_group_ids_masked", ["a", "c"]), ("member_count", 1), ("child_group_count", 3)):
            with self.subTest(field=field):
                after = {**before, field: value, "devices_on": 1}
                diff = diff_inventory_reports({"groups": [before]}, {"groups": [after]})
                self.assertEqual(diff["counts"]["groups_changed"], 1)
                self.assertEqual(diff["groups_changed"][0]["changed_fields"], [field])
                self.assertEqual(diff["group_state_changes"][0]["changed_fields"], ["devices_on"])
                self.assertEqual(inventory_diff.structural_diff_counts(diff)["groups_changed"], 1)

    def test_legacy_diff_excludes_only_demonstrable_power_changes(self) -> None:
        report = {
            "counts": {"groups_changed": 4, "memberships_added": 2},
            "groups_changed": [
                {"changed_fields": ["devices_off", "power_state"]},
                {"changed_fields": ["member_count", "devices_on"]},
                {"changed_fields": ["unknown_field"]},
                {
                    "changed_fields": ["devices_on"],
                    "before": {"child_group_ids_masked": ["a"]},
                    "after": {"child_group_ids_masked": ["b"]},
                },
            ],
        }
        counts = inventory_diff.structural_diff_counts(report)
        self.assertEqual(counts, {"groups_changed": 3, "memberships_added": 2})
        self.assertEqual(report["counts"]["groups_changed"], 4)

    def test_legacy_diff_keeps_counts_for_inconclusive_details(self) -> None:
        counts = {"groups_changed": 1}
        for rows in (None, [], [{}], [None], [{"changed_fields": []}], [{"changed_fields": "power_state"}],
                     [{"changed_fields": ["devices_on"]}, {"changed_fields": ["devices_off"]}]):
            with self.subTest(rows=rows):
                report = {"counts": counts, "groups_changed": rows}
                self.assertEqual(inventory_diff.structural_diff_counts(report), counts)


if __name__ == "__main__":
    unittest.main()
