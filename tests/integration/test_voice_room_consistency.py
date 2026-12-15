"""Synthetic evidence across the room audit, repair planner and voice simulation."""

import unittest

from test_c3_confirm_gating import FakeCall, FakeClient, fa
from test_room_sync_membership_safety import complete_offline
import test_voice_command_group_evidence as evidence


class VoiceRoomConsistencyTest(unittest.TestCase):
    def setUp(self):
        self.fixture = evidence.VoiceCommandGroupEvidenceTest()
        self.hass, self.inventory = self.fixture.fixture()
        self.inventory.update(generated_at="offline", counts={}, query_status={})
        self.client = FakeClient(self.hass)
        self.client.inventory = self.inventory
        self.hass.data[fa.DOMAIN][fa.DATA_CLIENT] = self.client
        fa._async_register_services(self.hass)

    def call(self, service, key, **data):
        complete_offline(self.hass.services.handlers[service](FakeCall(data)))
        return self.hass.data[fa.DOMAIN][key]

    def audit(self):
        return self.call(fa.SERVICE_AUDIT_ALEXA_TO_HA, "last_alexa_to_ha_audit")

    def repair(self):
        return self.call(fa.SERVICE_BUILD_REPAIR_PLAN, "last_repair_plan")["findings"]

    def triage(self):
        return self.call(fa.SERVICE_BUILD_HOMELESS_TRIAGE, "last_homeless_triage")["rows"]

    def voice(self, **filters):
        return self.call(fa.SERVICE_BUILD_VOICE_COMMAND_REPORT, "last_voice_command_report",
                         commands=["lights_power"], **filters)

    def test_external_device_with_ha_like_id_obeys_source_not_ha_domain_filter(self):
        self.inventory["endpoints"][0].update(manufacturer="Example vendor")
        for include_external, domains, count in [(False, ["light"], 0), (True, ["fan"], 1)]:
            with self.subTest(include_external=include_external):
                surface = self.call(fa.SERVICE_BUILD_VOICE_SURFACE_REPORT, "last_voice_surface",
                                    include_external=include_external, domains=domains)
                self.assertEqual(len(surface["rows"]), count)
                self.assertEqual(self.voice(include_external=include_external)["rows"][0]["external_count"], count)

    def test_group_membership_uses_identity_when_optional_room_label_is_missing(self):
        del self.inventory["members"][0]["group_name"]
        surface = self.call(fa.SERVICE_BUILD_VOICE_SURFACE_REPORT, "last_voice_surface")
        self.assertEqual(surface["rooms"], [{"room": "Test Room", "member_count": 1}])
        self.assertTrue(all(row["classification"] == "ignored" for row in self.triage()))
        self.assertEqual(len(self.audit()["ignored_homeless_endpoints"]), 2)

    def test_echo_outside_smart_home_catalog_is_unresolved_and_never_actionable(self):
        self.inventory["members"].append({
            "group_id": "test-room", "member_id": "example-speaker",
            "member_name": "Example Echo", "device_type": "sample",
        })
        self.inventory["groups"].append({"group_id": "zone", "name": "Zone", "child_group_ids": ["test-room"]})
        audit = self.audit()
        self.assertEqual(len(audit["unknown_members"]), 1)
        self.assertEqual(audit["unknown_members"][0]["suggested_actions"], [])
        self.assertEqual(audit["counts"]["meta_groups"], 1)
        self.assertEqual(audit["empty_groups"], [])
        report = self.voice()
        self.assertFalse(report["physical_commands_executed"])
        self.assertFalse(report["echo_context_verified"])
        self.assertEqual(len(report["rows"]), 2)
        for row in report["rows"]:
            self.assertEqual(row["matched_count"], 1)
            self.assertIn("member_endpoint_not_found", row["hierarchy_issues"])
            self.assertFalse(row["scope_complete"])
            self.assertEqual(row["suggested_actions"], [])

    def test_cover_category_alone_does_not_prove_open_close_support(self):
        endpoint = self.inventory["endpoints"][0]
        endpoint.update(entity_id="cover.sample", display_categories=["INTERIOR_BLIND"])
        self.fixture.states["cover.sample"] = self.fixture.states["light.example_left"]
        for capabilities, count in [
            (None, 0), ([], 0), (["Alexa.EndpointHealth"], 0),
            (["Alexa.RangeController"], 1), (["Alexa.ModeController"], 1),
        ]:
            with self.subTest(capabilities=capabilities):
                endpoint["capabilities"] = capabilities
                report = self.fixture.report(self.hass, self.inventory, {"covers"})
                row = report["rows"][0]
                self.assertEqual(row["matched_count"], count)
                self.assertEqual(row["status"], "ok" if count else "warning")
                if not count:
                    self.assertIn("cover_controller_unverified", row["warnings"])
                    self.assertEqual(row["suggested_actions"], [])

    def test_normalized_name_preserves_missing_targets_in_filtered_room(self):
        self.hass.data[fa.DOMAIN][fa.CONF_ROOM_NAME_MAP] = {"Test Room": " TEST  room "}
        self.inventory["members"] = []
        report = self.voice(rooms=[" test   ROOM "])
        self.assertEqual(len(report["rows"]), 1)
        self.assertEqual(report["rows"][0]["missing_expected_count"], 3)
        self.assertEqual(self.triage()[0]["suggested_actions"][0]["data"]["group_name"], "Test Room")
        self.assertEqual(self.repair()["missing_alexa_groups"], [])

    def test_ambiguous_alexa_names_never_generate_assignment_or_sync(self):
        self.inventory["groups"].append({"group_id": "other", "name": " TEST   room "})
        self.inventory["members"] = []
        report = self.voice()
        self.assertTrue(all("alexa_room_identity_ambiguous" in row["warnings"] for row in report["rows"]))
        self.assertTrue(all(not row["suggested_actions"] for row in self.triage()))
        self.assertTrue(all(not row["suggested_actions"] for row in self.repair()["room_membership"]))
        for execute in (False, True):
            sync = self.call(fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS, "last_room_sync",
                             execute=execute, confirm=execute, remove_wrong_groups=True)
            self.assertEqual(sync["counts"]["planned_adds"], 0)
            self.assertTrue(all(row["reason"] == "duplicate_matching_alexa_group" for row in sync["rows"]))
            self.assertEqual(self.client.membership_calls, [])

    def test_duplicate_membership_preserves_target_once_but_invalidates_scope(self):
        self.inventory["members"].append(dict(self.inventory["members"][0]))
        row = self.voice()["rows"][0]
        self.assertEqual(row["matched_count"], 1)
        self.assertEqual(row["status"], "warning")
        self.assertIn("duplicate_membership", row["hierarchy_issues"])
        self.assertEqual(row["suggested_actions"], [])

    def test_ambiguous_ha_mapping_never_selects_last_area_in_any_plan(self):
        self.fixture.entities["light.example_group"]["area_id"] = None
        self.hass._area_registry.areas["other"] = {"name": "Other", "area_id": "other"}
        self.hass.data[fa.DOMAIN][fa.CONF_ROOM_NAME_MAP] = {"Other": "test room"}
        audit = self.audit()
        self.assertEqual(audit["ha_area_missing"][0]["suggested_actions"], [])
        self.assertIsNone(audit["rooms"][0]["ha_area_for_group"])
        self.assertEqual(self.repair()["ha_area_suggestions"], [])
        suggestions = self.call(fa.SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA, "last_ha_area_suggestions")
        row = next(row for row in suggestions["rows"] if row["entity_id"] == "light.example_group")
        self.assertEqual(row["action"], "skipped")
        self.assertEqual(set(row["matching_ha_area_ids"]), {"test_room", "other"})

    def test_registered_area_and_missing_destination_never_leave_removal_only(self):
        self.inventory["groups"][0]["name"] = "Source"
        self.inventory["members"][0]["group_name"] = "Source"
        audit = self.audit()
        self.assertEqual(audit["ha_area_mismatches"][0]["suggested_actions"], [])
        self.assertEqual(len(self.repair()["missing_alexa_groups"]), 3)

    def test_unregistered_live_entity_never_offered_for_deletion_or_area_write(self):
        del self.fixture.entities["light.example_group"]
        self.assertEqual(self.audit()["rows"][0]["status"], "ok")
        self.assertEqual(self.repair()["orphan_home_assistant_endpoints"], [])
        del self.fixture.states["light.example_group"]
        row = self.audit()["ha_entity_missing"][0]
        self.assertEqual(row["suggested_actions"], [])
        self.assertEqual(len(self.repair()["orphan_home_assistant_endpoints"]), 1)

    def test_retired_helper_is_reported_before_any_ignore_suggestion(self):
        self.inventory["endpoints"].append({
            "entity_id": "input_boolean.retired", "name": "Retired helper",
            "endpoint_id": "retired-helper", "manufacturer": "Home Assistant",
        })
        row = next(row for row in self.triage() if row["entity_id"] == "input_boolean.retired")
        self.assertEqual(row["classification"], "ha_entity_missing")
        self.assertIsNone(row["suggested_ignore"])
        self.assertEqual(row["suggested_actions"], [])


if __name__ == "__main__":
    unittest.main()
