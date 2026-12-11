"""Voice-report coverage requires explicit HA membership and current state evidence."""

from pathlib import Path
from types import SimpleNamespace
import unittest

from test_c3_confirm_gating import DictRegistry, FakeHass, fa


class VoiceCommandGroupEvidenceTest(unittest.TestCase):
    def fixture(self):
        hass = FakeHass(str(Path(__file__).resolve().parents[1]))
        entity_ids = ["light.example_group", "light.example_left", "light.example_right"]
        self.states = {
            entity_id: SimpleNamespace(state="off", attributes={}) for entity_id in entity_ids
        }
        self.states[entity_ids[0]].attributes["entity_id"] = entity_ids[1:]
        hass.states = SimpleNamespace(get=self.states.get)
        self.entries = {
            "example-group-entry": SimpleNamespace(domain="group", options={"entities": entity_ids[1:]})
        }
        hass.config_entries = SimpleNamespace(async_get_entry=self.entries.get)
        self.entities = {
            entity_id: {"entity_id": entity_id, "area_id": "test_room", "device_id": None,
                        "platform": "group" if index == 0 else "test",
                        "config_entry_id": "example-group-entry" if index == 0 else None}
            for index, entity_id in enumerate(entity_ids)
        }
        hass._entity_registry = DictRegistry(entities=self.entities)
        hass._device_registry = DictRegistry(devices={})
        hass._area_registry = DictRegistry(areas={"test_room": {"name": "Test Room", "area_id": "test_room"}})
        inventory = {
            "endpoints": [
                {"endpoint_id": f"test-endpoint-{index}", "entity_id": entity_id,
                 "name": f"Example {index}", "manufacturer": "Home Assistant",
                 "model": "light", "description": "No group-name heuristic",
                 "display_categories": ["LIGHT"], "capabilities": ["Alexa.PowerController"]}
                for index, entity_id in enumerate(entity_ids)
            ],
            "groups": [{"group_id": "test-room", "name": "Test Room"}],
            "members": [{"group_id": "test-room", "group_name": "Test Room", "member_id": "test-endpoint-0"}],
        }
        return hass, inventory

    def report(self, hass, inventory, commands=None):
        return fa._voice_command_report(
            hass, inventory, commands=commands or {"lights_power"},
            rooms=set(), include_external=True,
        )

    def test_online_state_members_cover_children_without_name_heuristic(self):
        hass, inventory = self.fixture()
        report = self.report(hass, inventory)
        row = report["rows"][0]
        self.assertEqual(row["status"], "ok")
        self.assertEqual(row["expected_ha_count"], 1)
        self.assertEqual(row["missing_expected_count"], 0)
        self.assertEqual(len(row["covered_ha_group_members"]), 2)
        self.assertEqual(report["room_summaries"][0]["expected_ha_light_targets"], 1)
        self.assertEqual(report["analysis_kind"], "inventory_and_ha_state_simulation")
        self.assertIs(report["physical_commands_executed"], False)

    def test_unavailable_registered_group_uses_config_members_but_never_reports_ok(self):
        hass, inventory = self.fixture()
        for state in self.states.values():
            state.state = "unavailable"
            state.attributes = {}
        report = self.report(hass, inventory, {"lights_power", "room_power"})
        self.assertEqual(report["counts"]["unavailable_ha_targets"], 3)  # Unique, not repeated per command.
        for row in report["rows"]:
            self.assertEqual(row["status"], "warning")
            self.assertEqual(row["missing_expected_count"], 0)
            self.assertEqual(len(row["covered_ha_group_members"]), 2)
            self.assertEqual(row["warnings"], ["ha_voice_target_unavailable"])
            self.assertEqual(len(row["unavailable_ha_targets"]), 3)

    def test_unknown_or_missing_state_is_not_claimed_unavailable(self):
        for missing in [False, True]:
            with self.subTest(missing=missing):
                hass, inventory = self.fixture()
                if missing:
                    del self.states["light.example_group"]
                else:
                    self.states["light.example_group"].state = "unknown"
                report = self.report(hass, inventory)
                row = report["rows"][0]
                self.assertEqual(row["status"], "warning")
                self.assertEqual(row["warnings"], ["ha_voice_target_state_unknown"])
                self.assertEqual(row["unavailable_ha_targets"], [])
                self.assertEqual(row["unknown_ha_targets"][0]["ha_state"], "missing" if missing else "unknown")

    def test_group_like_name_alone_does_not_suppress_missing_members(self):
        hass, inventory = self.fixture()
        self.states["light.example_group"].attributes = {}
        self.entities["light.example_group"]["platform"] = "test"
        inventory["endpoints"][0].update(description="gruppo room", model="group")
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["missing_expected_count"], 2)
        self.assertEqual(row["covered_ha_group_members"], [])

    def test_saved_options_require_group_platform_and_group_config_entry(self):
        for change in ["platform", "entry_domain", "missing_entry"]:
            with self.subTest(change=change):
                hass, inventory = self.fixture()
                self.states["light.example_group"].attributes = {}
                if change == "platform":
                    self.entities["light.example_group"]["platform"] = "template"
                elif change == "entry_domain":
                    self.entries["example-group-entry"].domain = "template"
                else:
                    self.entries.clear()
                self.assertEqual(self.report(hass, inventory)["rows"][0]["missing_expected_count"], 2)

    def test_explicit_live_empty_membership_overrides_old_saved_options(self):
        hass, inventory = self.fixture()
        self.states["light.example_group"].attributes["entity_id"] = []
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["missing_expected_count"], 2)
        self.assertEqual(row["covered_ha_group_members"], [])

    def test_external_endpoint_cannot_cover_ha_members(self):
        hass, inventory = self.fixture()
        inventory["endpoints"][0]["manufacturer"] = "Example external source"
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["missing_expected_count"], 2)
        self.assertEqual(row["covered_ha_group_members"], [])

    def test_only_exact_member_identity_is_covered(self):
        hass, inventory = self.fixture()
        self.states["light.example_group"].attributes["entity_id"] = ["light.example_left"]
        inventory["endpoints"][2]["name"] = inventory["endpoints"][1]["name"]
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["missing_expected_count"], 1)
        self.assertEqual(row["missing_expected_ha_endpoints"][0]["entity_id"], "light.example_right")

    def test_group_outside_room_does_not_cover_members(self):
        hass, inventory = self.fixture()
        inventory["members"] = []
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["missing_expected_count"], 3)
        self.assertEqual(row["covered_ha_group_members"], [])

    def test_overlap_retains_manual_review_for_only_the_actual_individual(self):
        hass, inventory = self.fixture()
        inventory["members"].append({
            "group_id": "test-room", "group_name": "Test Room", "member_id": "test-endpoint-1"
        })
        row = self.report(hass, inventory)["rows"][0]
        self.assertIn("group_and_individual_light_targets_overlap", row["warnings"])
        self.assertEqual(len(row["suggested_actions"]), 1)
        self.assertEqual(row["suggested_actions"][0]["data"]["entity_id"], "light.example_left")
        self.assertEqual(row["suggested_actions"][0]["status"], "manual_review")

    def test_group_cannot_cover_command_it_does_not_support(self):
        hass, inventory = self.fixture()
        inventory["endpoints"][1]["capabilities"].append("Alexa.ColorController")
        row = self.report(hass, inventory, {"color"})["rows"][0]
        self.assertEqual(row["missing_expected_count"], 1)
        self.assertEqual(row["covered_ha_group_members"], [])

    def test_available_group_does_not_hide_unavailable_member(self):
        hass, inventory = self.fixture()
        self.states["light.example_left"].state = "unavailable"
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["status"], "warning")
        self.assertEqual(row["missing_expected_count"], 0)
        self.assertEqual(row["unavailable_ha_targets"], [
            {"entity_id": "light.example_left", "name": "Example 1", "ha_state": "unavailable"}
        ])

    def test_unexposed_group_member_unavailable_cannot_produce_ok(self):
        hass, inventory = self.fixture()
        inventory["endpoints"] = [
            endpoint for endpoint in inventory["endpoints"]
            if endpoint["entity_id"] != "light.example_left"
        ]
        self.states["light.example_left"].state = "unavailable"
        self.states["light.example_left"].attributes["friendly_name"] = "Unexposed example member"
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["status"], "warning")
        self.assertIn("ha_voice_target_unavailable", row["warnings"])
        self.assertEqual(row["missing_expected_count"], 0)
        self.assertEqual(row["unavailable_ha_targets"], [
            {"entity_id": "light.example_left", "name": "Unexposed example member", "ha_state": "unavailable"}
        ])

    def test_group_member_in_other_area_unavailable_cannot_produce_ok(self):
        hass, inventory = self.fixture()
        hass._area_registry.areas["other_room"] = {"name": "Other Room", "area_id": "other_room"}
        self.entities["light.example_left"]["area_id"] = "other_room"
        self.entities["light.example_left"]["original_name"] = "Example member in another area"
        self.states["light.example_left"].state = "unavailable"
        row = self.report(hass, inventory)["rows"][0]
        self.assertEqual(row["room"], "Test Room")
        self.assertEqual(row["status"], "warning")
        self.assertIn("ha_voice_target_unavailable", row["warnings"])
        self.assertEqual(row["missing_expected_count"], 0)
        self.assertEqual(row["unavailable_ha_targets"], [
            {"entity_id": "light.example_left", "name": "Example member in another area", "ha_state": "unavailable"}
        ])


if __name__ == "__main__":
    unittest.main()
