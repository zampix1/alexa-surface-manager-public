"""Nested Alexa rooms and unavailable HA groups preserve complete report evidence."""

import unittest

import test_voice_command_group_evidence as group_evidence


class VoiceRoomHierarchyTest(unittest.TestCase):
    def fixture(self):
        fixture = group_evidence.VoiceCommandGroupEvidenceTest()
        hass, inventory = fixture.fixture()
        inventory["groups"].append({
            "group_id": "test-zone", "group_id_masked": "masked-zone", "name": "Test Zone",
            "child_group_ids": ["test-room"], "child_group_count": 1, "member_count": 0,
        })
        return fixture, hass, inventory

    def report(self, fixture, hass, inventory, commands=None, rooms=None):
        from test_c3_confirm_gating import fa
        return fa._voice_command_report(
            hass, inventory, commands=commands or {"lights_power"},
            rooms=rooms or set(), include_external=True,
        )

    def zone(self, report):
        return next(row for row in report["rows"] if row["room"] == "Test Zone")

    def test_zone_inherits_child_targets_expected_areas_and_group_coverage(self):
        fixture, hass, inventory = self.fixture()
        row = self.zone(self.report(fixture, hass, inventory))
        self.assertEqual(row["status"], "ok")
        self.assertEqual((row["matched_count"], row["expected_ha_count"]), (1, 1))
        self.assertEqual(row["missing_expected_count"], 0)
        self.assertEqual(set(row["included_rooms"]), {"Test Room", "Test Zone"})
        self.assertEqual(len(row["covered_ha_group_members"]), 2)
        self.assertIn("alexa_room_includes_child_groups", row["notes"])

    def test_nested_zone_propagates_unavailable_instead_of_not_applicable(self):
        fixture, hass, inventory = self.fixture()
        inventory["groups"].append({
            "group_id": "test-floor", "name": "Test Floor", "child_group_ids": ["test-zone"]
        })
        fixture.states["light.example_left"].state = "unavailable"
        report = self.report(fixture, hass, inventory)
        row = next(row for row in report["rows"] if row["room"] == "Test Floor")
        self.assertEqual(row["status"], "warning")
        self.assertIn("ha_voice_target_unavailable", row["warnings"])
        self.assertEqual(row["unavailable_ha_targets"][0]["entity_id"], "light.example_left")

    def test_shared_descendant_and_direct_membership_do_not_duplicate_targets(self):
        fixture, hass, inventory = self.fixture()
        inventory["groups"].append({
            "group_id": "other-zone", "name": "Other Zone", "child_group_ids": ["test-room"]
        })
        inventory["groups"][1]["child_group_ids"].append("other-zone")
        inventory["groups"][1]["child_group_count"] = 2
        inventory["groups"][1]["member_count"] = 1
        inventory["members"].append({
            "group_id": "test-zone", "group_name": "Test Zone", "member_id": "test-endpoint-0"
        })
        row = self.zone(self.report(fixture, hass, inventory))
        self.assertEqual(row["matched_count"], 1)
        self.assertEqual(row["warnings"], [])

    def test_cycle_remains_warning_even_when_command_has_no_known_targets(self):
        fixture, hass, inventory = self.fixture()
        inventory["groups"][0]["child_group_ids"] = ["test-zone"]
        for row in self.report(fixture, hass, inventory, {"color"})["rows"]:
            self.assertEqual(row["status"], "warning")
            self.assertIn("alexa_room_hierarchy_cycle", row["warnings"])
            self.assertFalse(row["scope_complete"])
            self.assertEqual(row["suggested_actions"], [])

    def test_missing_child_is_incomplete_not_non_applicable(self):
        fixture, hass, inventory = self.fixture()
        inventory["groups"][1]["child_group_ids"] = ["missing-child"]
        row = self.zone(self.report(fixture, hass, inventory))
        self.assertEqual(row["status"], "warning")
        self.assertIn("alexa_room_hierarchy_incomplete", row["warnings"])
        self.assertIn("child_group_not_found", row["hierarchy_issues"])

    def test_child_count_without_child_identity_is_incomplete(self):
        fixture, hass, inventory = self.fixture()
        inventory["groups"][1]["child_group_ids"] = []
        row = self.zone(self.report(fixture, hass, inventory))
        self.assertEqual(row["status"], "warning")
        self.assertIn("child_group_count_mismatch", row["hierarchy_issues"])

    def test_unresolved_member_is_warning_for_room_and_ancestor(self):
        fixture, hass, inventory = self.fixture()
        inventory["members"][0]["member_id"] = "missing-endpoint"
        for row in self.report(fixture, hass, inventory, {"color"})["rows"]:
            self.assertEqual(row["status"], "warning")
            self.assertIn("member_endpoint_not_found", row["hierarchy_issues"])

    def test_duplicate_room_names_do_not_merge_distinct_group_identities(self):
        fixture, hass, inventory = self.fixture()
        inventory["groups"][0]["group_id_masked"] = "masked-room"
        inventory["groups"].append({
            "group_id": "other-room", "group_id_masked": "masked-other", "name": "Test Room"
        })
        report = self.report(fixture, hass, inventory)
        rows = [row for row in report["rows"] if row["room"] == "Test Room"]
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["group"]["group_id_masked"] for row in rows}, {"masked-room", "masked-other"})
        self.assertEqual(sorted(row["matched_count"] for row in rows), [0, 1])
        self.assertTrue(all("alexa_room_identity_ambiguous" in row["warnings"] for row in rows))
        self.assertTrue(all(not row["suggested_actions"] for row in rows))

    def test_selected_parent_still_includes_unselected_child_room(self):
        fixture, hass, inventory = self.fixture()
        report = self.report(fixture, hass, inventory, rooms={"Test Zone"})
        self.assertEqual(len(report["rows"]), 1)
        self.assertEqual(self.zone(report)["matched_count"], 1)

    def test_child_membership_actions_are_not_attributed_to_parent(self):
        fixture, hass, inventory = self.fixture()
        inventory["members"].append({
            "group_id": "test-room", "group_name": "Test Room", "member_id": "test-endpoint-1"
        })
        report = self.report(fixture, hass, inventory)
        child = next(row for row in report["rows"] if row["room"] == "Test Room")
        self.assertEqual(child["suggested_actions"][0]["data"]["group_name"], "Test Room")
        parent = self.zone(report)
        self.assertNotIn("group_and_individual_light_targets_overlap", parent["warnings"])
        self.assertIn("aggregate_light_paths_overlap", parent["notes"])
        self.assertIn("group_and_individual_light_targets_overlap", child["warnings"])
        self.assertEqual(parent["status"], "ok")
        self.assertTrue(parent["covered_ha_group_members"])
        self.assertEqual(parent["suggested_actions"], [])

    def test_parent_inherits_expected_endpoint_missing_in_child_room(self):
        fixture, hass, inventory = self.fixture()
        inventory["members"] = []
        row = self.zone(self.report(fixture, hass, inventory))
        self.assertEqual(row["missing_expected_count"], 3)
        self.assertIn("ha_expected_endpoint_missing_from_alexa_room", row["warnings"])

    def test_offline_registered_group_coverage_agrees_across_audit_and_triage(self):
        from test_c3_confirm_gating import fa
        fixture, hass, inventory = self.fixture()
        for state in fixture.states.values():
            state.state = "unavailable"
            state.attributes = {}
        audit = fa._alexa_to_ha_audit_report(
            hass, inventory, hass._entity_registry, hass._device_registry, hass._area_registry,
            domains={"light"}, manufacturer="Home Assistant", include_external=False, ignore_policy={},
        )
        triage = fa._homeless_triage_report(
            hass, inventory, hass._entity_registry, hass._device_registry, hass._area_registry,
            ignore_policy={}, include_external=False,
        )
        self.assertEqual(audit["homeless_endpoints"], [])
        self.assertEqual(len(audit["ignored_homeless_endpoints"]), 2)
        self.assertEqual(triage["counts"]["suggested_actions"], 0)
        self.assertEqual(len(triage["rows"]), 2)
        self.assertTrue(all(row["reason"] == "covered_by_ha_group_endpoint_in_alexa_room"
                            for row in triage["rows"]))
        row = self.zone(self.report(fixture, hass, inventory))
        self.assertIn("ha_voice_target_unavailable", row["warnings"])
        self.assertEqual(row["missing_expected_count"], 0)


if __name__ == "__main__":
    unittest.main()
