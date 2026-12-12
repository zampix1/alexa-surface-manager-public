"""ASM-004/005: refuse stale or ambiguous HA area suggestions."""

from __future__ import annotations

from copy import deepcopy
from collections import UserDict
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from test_c3_confirm_gating import DictRegistry, FakeCall, FakeClient, FakeHass, fa
from test_room_sync_membership_safety import complete_offline


class UpdatingRegistry(DictRegistry):
    def __init__(self, **attrs):
        super().__init__(**attrs)
        self.updates = []
        self.after_update = None
        self.ignore_update = False

    def async_get(self, entity_id):
        return self.entities.get(entity_id)

    def async_update_entity(self, entity_id, *, area_id):
        entry = self.entities[entity_id]
        # HA Core 2026.10.2 rejects a device's unnamed main entity having an
        # explicit area. This guard must run before the fake mutates anything.
        name = next((entry.get(key) for key in ("name", "original_name_unprefixed", "original_name")
                     if entry.get(key) is not None), "")
        if area_id is not None and entry.get("device_id") and not name:
            raise ValueError("An entity without its own name must use its device area")
        self.updates.append((entity_id, area_id))
        if not self.ignore_update:
            self.entities[entity_id]["area_id"] = area_id
        if self.after_update:
            self.after_update()


class UpdatingDeviceRegistry(DictRegistry):
    def __init__(self, **attrs):
        super().__init__(**attrs)
        self.updates = []
        self.ignore_update = False
        self.child_devices = UserDict()
        self.composite_ids = set()

    def async_get(self, device_id, *, include_child_devices=True, include_composite_devices=True):
        if device_id in self.composite_ids and not include_composite_devices:
            return None
        if device_id in self.child_devices:
            return self.child_devices[device_id] if include_child_devices else None
        return self.devices.get(device_id)

    def async_update_device(self, device_id, *, area_id):
        if device_id in self.composite_ids or device_id in self.child_devices:
            raise AssertionError("Unsupported device must never reach mutation")
        self.updates.append((device_id, area_id))
        if not self.ignore_update:
            self.devices[device_id]["area_id"] = area_id


class HaAreaSuggestionSafetyTest(unittest.TestCase):
    def fixture(self, *, entity_area=None, device_area=None, count=1, own_name=True):
        hass = FakeHass(str(Path(__file__).resolve().parents[1]))
        client = FakeClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        hass._entity_registry = UpdatingRegistry(entities=UserDict({
            f"light.example_{index}": {
                "entity_id": f"light.example_{index}", "area_id": entity_area,
                "device_id": "device-one", "name": None,
                "original_name": "Example function" if own_name else None,
                "original_name_unprefixed": None,
            }
            for index in range(count)
        }))
        hass._device_registry = UpdatingDeviceRegistry(devices=UserDict({
            "device-one": {"id": "device-one", "area_id": device_area},
            "device-two": {"id": "device-two", "area_id": device_area},
        }))
        hass._area_registry = DictRegistry(areas={
            "target": {"area_id": "target", "name": "Living Room"},
            "old": {"area_id": "old", "name": "Old Room"},
        })
        client.inventory = {
            "generated_at": "2030-01-01T12:00:00",
            "endpoints": [
                {"endpoint_id": f"endpoint-{index}", "entity_id": f"light.example_{index}",
                 "name": f"Example {index}", "manufacturer": "Home Assistant"}
                for index in range(count)
            ],
            "groups": [{"group_id": "group-target", "name": "Living Room"}],
            "members": [
                {"group_id": "group-target", "member_id": f"endpoint-{index}"}
                for index in range(count)
            ],
        }
        fa._async_register_services(hass)
        return hass, client

    def suggest(self, hass):
        complete_offline(hass.services.handlers[fa.SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA](
            FakeCall({"domains": ["light"]})
        ))
        return deepcopy(hass.data[fa.DOMAIN]["last_ha_area_suggestions"])

    def apply(self, hass, source, **data):
        with patch.object(fa, "_read_json_path", return_value=deepcopy(source)):
            complete_offline(hass.services.handlers[fa.SERVICE_APPLY_HA_AREA_SUGGESTIONS](
                FakeCall({
                    "report_path": "synthetic-suggestions.json",
                    "execute": True, "confirm": True, **data,
                })
            ))
        return hass.data[fa.DOMAIN]["last_apply_ha_area_suggestions"]

    def assert_blocked(self, hass, report, reason):
        self.assertEqual(hass._entity_registry.updates, [])
        self.assertEqual(hass._device_registry.updates, [])
        self.assertEqual(report["results"][0]["reason"], reason)
        self.assertEqual(report["counts"]["blocked"], 1)
        self.assertEqual(report["counts"]["applied"], 0)
        self.assertEqual(report["status"], "error")

    def test_unique_current_suggestion_is_applied_and_verified(self):
        hass, client = self.fixture()
        source = self.suggest(hass)
        self.assertEqual(source["generated_at"], client.inventory["generated_at"])
        self.assertEqual(source["rows"][0]["action"], "suggest_set_area")
        report = self.apply(hass, source)
        self.assertEqual(hass._entity_registry.updates, [("light.example_0", "target")])
        self.assertEqual(report["results"][0]["status"], "EXECUTED")
        self.assertTrue(report["results"][0]["ok"])
        self.assertEqual(report["counts"]["applied"], 1)
        self.assertEqual(report["results"][0]["rollback_action"]["data"]["area_id"], None)
        self.assertEqual(client.fetch_calls, 1)  # apply only reads HA registries

    def test_case_and_whitespace_collisions_preserve_all_area_candidates(self):
        hass, _client = self.fixture()
        hass._area_registry.areas["duplicate"] = {"area_id": "duplicate", "name": " living   ROOM "}
        source = self.suggest(hass)
        row = source["rows"][0]
        self.assertEqual(row["action"], "skipped")
        self.assertEqual(row["reason"], "multiple_alexa_groups_match_ha_areas")
        self.assertEqual(row["matching_ha_area_ids"], ["duplicate", "target"])
        self.assertIsNone(row["suggested_area_id"])
        self.assertEqual(self.apply(hass, source)["counts"]["planned"], 0)
        self.assertEqual(hass._entity_registry.updates, [])

    def test_explicit_room_mapping_collision_does_not_pick_last_area(self):
        hass, _client = self.fixture()
        hass.data[fa.DOMAIN][fa.CONF_ROOM_NAME_MAP] = {"Old Room": "living room"}
        row = self.suggest(hass)["rows"][0]
        self.assertEqual(row["matching_ha_area_ids"], ["old", "target"])
        self.assertEqual(row["action"], "skipped")

    def test_same_area_reached_through_two_groups_is_deduplicated_by_area_id(self):
        hass, client = self.fixture()
        client.inventory["groups"].append({"group_id": "second", "name": "living ROOM"})
        client.inventory["members"].append({"group_id": "second", "member_id": "endpoint-0"})
        row = self.suggest(hass)["rows"][0]
        self.assertEqual(row["matching_ha_area_ids"], ["target"])
        self.assertEqual(row["action"], "suggest_set_area")

    def test_entity_absent_from_registry_has_no_write_proposal(self):
        hass, _client = self.fixture()
        hass._entity_registry.entities.clear()
        row = self.suggest(hass)["rows"][0]
        self.assertEqual(row["action"], "skipped")
        self.assertEqual(row["reason"], "ha_entity_not_in_registry")

    def test_changed_entity_area_blocks_stale_proposal(self):
        hass, _client = self.fixture()
        source = self.suggest(hass)
        hass._entity_registry.entities["light.example_0"]["area_id"] = "old"
        report = self.apply(hass, source)
        self.assert_blocked(hass, report, "stale_area_suggestion")
        self.assertEqual(report["results"][0]["current_area_id"], "old")
        self.assertIsNone(report["results"][0]["source_area_id"])
        self.assertNotIn("rollback_action", report["results"][0])

    def test_changed_inherited_area_blocks_stale_proposal(self):
        hass, _client = self.fixture()
        source = self.suggest(hass)
        hass._device_registry.devices["device-one"]["area_id"] = "old"
        self.assert_blocked(hass, self.apply(hass, source), "stale_area_suggestion")

    def test_changed_device_link_blocks_even_when_effective_area_is_unchanged(self):
        hass, _client = self.fixture()
        source = self.suggest(hass)
        hass._entity_registry.entities["light.example_0"]["device_id"] = "device-two"
        self.assert_blocked(hass, self.apply(hass, source), "stale_area_suggestion")

    def test_new_explicit_override_blocks_even_when_effective_area_is_unchanged(self):
        hass, _client = self.fixture(device_area="old")
        source = self.suggest(hass)
        hass._entity_registry.entities["light.example_0"]["area_id"] = "old"
        self.assert_blocked(
            hass, self.apply(hass, source, actions=["mismatch"]), "stale_area_suggestion"
        )

    def test_removed_entity_or_device_blocks_old_suggestion(self):
        for removed in ("entity", "device"):
            with self.subTest(removed=removed):
                hass, _client = self.fixture()
                source = self.suggest(hass)
                if removed == "entity":
                    hass._entity_registry.entities.clear()
                else:
                    hass._device_registry.devices.clear()
                self.assert_blocked(hass, self.apply(hass, source), "stale_area_suggestion")

    def test_legacy_or_incomplete_preconditions_require_regeneration(self):
        for incomplete in (None, {}, {"version": 1}):
            with self.subTest(incomplete=incomplete):
                hass, _client = self.fixture()
                source = self.suggest(hass)
                source["rows"][0]["area_preconditions"] = incomplete
                self.assert_blocked(
                    hass, self.apply(hass, source), "area_suggestion_preconditions_missing"
                )

    def test_mapping_becoming_ambiguous_after_preview_blocks_apply(self):
        hass, _client = self.fixture()
        source = self.suggest(hass)
        hass.data[fa.DOMAIN][fa.CONF_ROOM_NAME_MAP] = {"Old Room": "Living Room"}
        self.assert_blocked(hass, self.apply(hass, source), "ambiguous_ha_area_mapping")

    def test_deleted_or_renamed_destination_blocks_apply(self):
        for change in ("delete", "rename"):
            with self.subTest(change=change):
                hass, _client = self.fixture()
                source = self.suggest(hass)
                if change == "delete":
                    del hass._area_registry.areas["target"]
                else:
                    hass._area_registry.areas["target"]["name"] = "Different Room"
                expected = "suggested_ha_area_not_found" if change == "delete" else "ha_area_mapping_changed"
                self.assert_blocked(hass, self.apply(hass, source), expected)

    def test_inherited_area_rollback_restores_null_override(self):
        hass, _client = self.fixture(device_area="old")
        source = self.suggest(hass)
        report = self.apply(hass, source, actions=["mismatch"])
        row = report["results"][0]
        self.assertEqual(row["current_area_id"], "old")
        self.assertEqual(row["current_area_source"], "device_area")
        self.assertIsNone(row["rollback_action"]["data"]["area_id"])
        self.assertEqual(hass._device_registry.devices["device-one"]["area_id"], "old")
        self.assertTrue(row["ok"])

    def test_explicit_area_rollback_restores_original_override(self):
        hass, _client = self.fixture(entity_area="old")
        report = self.apply(hass, self.suggest(hass), actions=["mismatch"])
        self.assertEqual(report["results"][0]["rollback_action"]["data"]["area_id"], "old")
        self.assertTrue(report["results"][0]["ok"])

    def test_dry_run_checks_preconditions_but_never_writes(self):
        hass, _client = self.fixture()
        source = self.suggest(hass)
        report = self.apply(hass, source, execute=False)
        self.assertEqual(report["results"][0]["status"], "DRY_RUN")
        self.assertEqual(hass._entity_registry.updates, [])
        hass._device_registry.devices["device-one"]["area_id"] = "old"
        self.assert_blocked(hass, self.apply(hass, source, execute=False), "stale_area_suggestion")

    def test_execute_still_requires_confirm(self):
        hass, _client = self.fixture()
        report = self.apply(hass, self.suggest(hass), confirm=False)
        self.assertEqual(report["results"][0]["reason"], "execute_requires_confirm_true")
        self.assertEqual(hass._entity_registry.updates, [])

    def test_max_actions_still_limits_writes(self):
        hass, _client = self.fixture(count=2)
        report = self.apply(hass, self.suggest(hass), max_actions=1)
        self.assertEqual(len(hass._entity_registry.updates), 1)
        self.assertEqual(report["results"][1]["reason"], "max_actions_reached")

    def test_each_row_rechecks_current_registry_after_prior_write(self):
        hass, _client = self.fixture(count=2)
        source = self.suggest(hass)
        def change_second_entity():
            hass._entity_registry.entities["light.example_1"]["area_id"] = "old"
        hass._entity_registry.after_update = change_second_entity
        report = self.apply(hass, source)
        self.assertEqual(hass._entity_registry.updates, [("light.example_0", "target")])
        self.assertEqual(report["results"][1]["reason"], "stale_area_suggestion")
        self.assertEqual(report["counts"]["blocked"], 1)

    def test_no_false_success_if_registry_does_not_apply_update(self):
        hass, _client = self.fixture()
        source = self.suggest(hass)
        hass._entity_registry.ignore_update = True
        report = self.apply(hass, source)
        self.assertEqual(report["results"][0]["status"], "ERROR")
        self.assertFalse(report["results"][0]["ok"])
        self.assertEqual(report["counts"]["failed"], 1)
        self.assertEqual(report["counts"]["applied"], 0)

    def test_realistic_unnamed_entity_guard_rejects_old_entity_write(self):
        hass, _client = self.fixture(own_name=False)
        with self.assertRaises(ValueError):
            hass._entity_registry.async_update_entity("light.example_0", area_id="target")
        self.assertIsNone(hass._entity_registry.entities["light.example_0"]["area_id"])

    def test_unnamed_main_entity_proposes_and_updates_only_its_device(self):
        hass, _client = self.fixture(own_name=False)
        hass._entity_registry.entities["sensor.example_battery"] = {
            "entity_id": "sensor.example_battery", "device_id": "device-one",
            "area_id": None, "original_name": "Battery",
        }
        hass._entity_registry.entities["sensor.example_override"] = {
            "entity_id": "sensor.example_override", "device_id": "device-one",
            "area_id": "old", "original_name": "Separate sensor",
        }
        before_entities = deepcopy(hass._entity_registry.entities)
        source = self.suggest(hass)
        row = source["rows"][0]
        self.assertEqual(row["assignment_target"], "device")
        self.assertEqual(row["target_device_id"], "device-one")
        self.assertEqual(row["affected_entities"], ["light.example_0", "sensor.example_battery"])
        self.assertEqual(row["preserved_entity_area_overrides"], ["sensor.example_override"])
        preview = self.apply(hass, source, execute=False)
        self.assertEqual(preview["results"][0]["assignment_target"], "device")
        self.assertEqual(hass._device_registry.updates, [])
        result = self.apply(hass, source)["results"][0]
        self.assertTrue(result["ok"])
        self.assertEqual(hass._entity_registry.updates, [])
        self.assertEqual(hass._entity_registry.entities, before_entities)
        self.assertEqual(hass._device_registry.updates, [("device-one", "target")])
        self.assertIsNone(hass._device_registry.devices["device-two"]["area_id"])
        self.assertEqual(result["rollback_action"]["service"], "config/device_registry/update")
        self.assertEqual(result["rollback_action"]["data"], {"device_id": "device-one", "area_id": None})

    def test_empty_unprefixed_original_name_does_not_fall_back_to_device_name(self):
        hass, _client = self.fixture()
        entry = hass._entity_registry.entities["light.example_0"]
        entry["original_name"] = "Entire device name"
        entry["original_name_unprefixed"] = ""
        self.assertEqual(self.suggest(hass)["rows"][0]["assignment_target"], "device")
        entry["name"] = "Explicit independent name"
        self.assertEqual(self.suggest(hass)["rows"][0]["assignment_target"], "entity")

    def test_unlinked_unnamed_entity_can_still_receive_its_own_area(self):
        hass, _client = self.fixture(own_name=False)
        hass._entity_registry.entities["light.example_0"]["device_id"] = None
        source = self.suggest(hass)
        self.assertEqual(source["rows"][0]["assignment_target"], "entity")
        self.assertEqual(self.apply(hass, source)["counts"]["applied"], 1)
        self.assertEqual(hass._device_registry.updates, [])

    def test_renaming_entity_after_preview_blocks_assignment_scope_change(self):
        hass, _client = self.fixture(own_name=False)
        source = self.suggest(hass)
        hass._entity_registry.entities["light.example_0"]["name"] = "Own name added later"
        self.assert_blocked(hass, self.apply(hass, source), "stale_area_suggestion")

    def test_added_removed_or_reassigned_sibling_blocks_device_write(self):
        for change in ("add", "remove", "override", "reassign"):
            with self.subTest(change=change):
                hass, _client = self.fixture(own_name=False, count=2)
                source = self.suggest(hass)
                if change == "add":
                    hass._entity_registry.entities["sensor.new_sibling"] = {
                        "entity_id": "sensor.new_sibling", "device_id": "device-one", "area_id": None,
                    }
                elif change == "remove":
                    del hass._entity_registry.entities["light.example_1"]
                elif change == "override":
                    hass._entity_registry.entities["light.example_1"]["area_id"] = "old"
                else:
                    hass._entity_registry.entities["light.example_1"]["device_id"] = "device-two"
                self.assert_blocked(hass, self.apply(hass, source), "stale_device_area_suggestion")

    def test_preview_deduplicates_named_and_unnamed_siblings_for_one_device(self):
        hass, _client = self.fixture(own_name=False, count=2)
        hass._entity_registry.entities["light.example_1"]["original_name"] = "Second function"
        source = self.suggest(hass)
        writable = [row for row in source["rows"] if row["action"] == "suggest_set_area"]
        self.assertEqual(len(writable), 1)
        self.assertEqual(writable[0]["assignment_target"], "device")
        self.assertEqual(self.apply(hass, source)["counts"]["applied"], 1)
        self.assertEqual(hass._entity_registry.updates, [])
        self.assertEqual(hass._device_registry.updates, [("device-one", "target")])

    def test_exposed_siblings_in_different_rooms_produce_no_device_write(self):
        hass, client = self.fixture(own_name=False, count=2)
        client.inventory["groups"].append({"group_id": "group-old", "name": "Old Room"})
        client.inventory["members"][1]["group_id"] = "group-old"
        source = self.suggest(hass)
        self.assertTrue(all(row["action"] == "skipped" for row in source["rows"]))
        self.assertTrue(all(row["reason"] == "device_area_destinations_conflict" for row in source["rows"]))
        self.assertEqual(self.apply(hass, source)["counts"]["planned"], 0)
        self.assertEqual(hass._device_registry.updates, [])

    def test_ambiguous_sibling_destination_outside_requested_domains_blocks_device(self):
        hass, client = self.fixture(own_name=False)
        hass._entity_registry.entities["sensor.battery"] = {
            "entity_id": "sensor.battery", "device_id": "device-one", "area_id": None,
        }
        client.inventory["endpoints"].append({
            "entity_id": "sensor.battery", "endpoint_id": "sensor-endpoint",
        })
        client.inventory["groups"].append({"group_id": "group-old", "name": "Old Room"})
        client.inventory["members"].extend([
            {"member_id": "sensor-endpoint", "group_id": "group-old"},
            {"member_id": "sensor-endpoint", "group_id": "group-target"},
        ])
        row = self.suggest(hass)["rows"][0]
        self.assertEqual(row["action"], "skipped")
        self.assertEqual(row["reason"], "device_area_destinations_ambiguous")

    def test_composite_child_or_parent_of_child_device_is_not_mutated(self):
        for kind in ("composite", "child", "parent"):
            with self.subTest(kind=kind):
                hass, _client = self.fixture(own_name=False)
                if kind == "composite":
                    hass._device_registry.composite_ids.add("device-one")
                elif kind == "child":
                    hass._device_registry.child_devices["device-one"] = {
                        "id": "device-one", "parent_device_id": "device-two", "area_id": None,
                    }
                else:
                    hass._device_registry.child_devices["child"] = {
                        "id": "child", "parent_device_id": "device-one", "area_id": None,
                    }
                row = self.suggest(hass)["rows"][0]
                self.assertEqual(row["action"], "skipped")
                self.assertIn(row["reason"], {"device_area_assignment_unsupported", "device_area_has_child_devices"})
                self.assertEqual(hass._device_registry.updates, [])

    def test_new_child_device_after_preview_blocks_device_assignment(self):
        hass, _client = self.fixture(own_name=False)
        source = self.suggest(hass)
        hass._device_registry.child_devices["child"] = {
            "id": "child", "parent_device_id": "device-one", "area_id": None,
        }
        self.assert_blocked(hass, self.apply(hass, source), "stale_device_area_suggestion")

    def test_real_ha_child_values_view_blocks_parent_and_remains_live(self):
        hass, _client = self.fixture(own_name=False)
        backing = {}
        # HA 2026.10 exposes child_devices as _child_devices.values(), rather
        # than the mapping used by older lightweight test doubles.
        hass._device_registry.child_devices = backing.values()
        source = self.suggest(hass)
        self.assertEqual(source["rows"][0]["action"], "suggest_set_area")
        backing["child"] = {"id": "child", "parent_device_id": "device-one", "area_id": None}
        self.assert_blocked(hass, self.apply(hass, source), "stale_device_area_suggestion")
        fresh = self.suggest(hass)
        self.assertEqual(fresh["rows"][0]["reason"], "device_area_has_child_devices")
        self.assertEqual(fresh["rows"][0]["device_area_preconditions"]["child_device_ids"], ["child"])

    def test_device_effect_list_and_preconditions_cannot_be_omitted(self):
        for key in ("affected_entities", "preserved_entity_area_overrides",
                    "device_area_preconditions", "device_endpoint_rooms"):
            with self.subTest(key=key):
                hass, _client = self.fixture(own_name=False)
                source = self.suggest(hass)
                del source["rows"][0][key]
                report = self.apply(hass, source)
                self.assertEqual(report["counts"]["blocked"], 1)
                self.assertEqual(hass._device_registry.updates, [])

    def test_duplicate_device_rows_are_written_once_in_dry_run_and_execute(self):
        for execute in (False, True):
            with self.subTest(execute=execute):
                hass, _client = self.fixture(own_name=False)
                source = self.suggest(hass)
                source["rows"].append(deepcopy(source["rows"][0]))
                report = self.apply(hass, source, execute=execute)
                self.assertEqual(report["counts"]["planned"], 1)
                self.assertEqual(report["results"][1]["reason"], "device_area_already_processed")
                self.assertEqual(len(hass._device_registry.updates), int(execute))

    def test_conflicting_device_rows_in_apply_are_blocked_before_first_write(self):
        hass, _client = self.fixture(own_name=False)
        source = self.suggest(hass)
        conflict = deepcopy(source["rows"][0])
        conflict["suggested_area_id"] = "old"
        source["rows"].append(conflict)
        report = self.apply(hass, source)
        self.assertEqual(report["counts"]["applied"], 0)
        self.assertEqual(report["counts"]["blocked"], 2)
        self.assertEqual(hass._device_registry.updates, [])

    def test_device_update_must_be_verified(self):
        hass, _client = self.fixture(own_name=False)
        source = self.suggest(hass)
        hass._device_registry.ignore_update = True
        report = self.apply(hass, source)
        self.assertEqual(report["counts"]["failed"], 1)
        self.assertEqual(report["counts"]["applied"], 0)
        self.assertFalse(report["results"][0]["ok"])

    def rollback(self, hass, applied, *, execute=True):
        async def no_inventory(*args):
            return None
        with (
            patch.object(fa.Path, "read_text", return_value=json.dumps(applied)),
            patch.object(fa, "_fetch_inventory_before_execute", side_effect=no_inventory),
            patch.object(fa, "_inventory_change_after_execute", side_effect=no_inventory),
        ):
            complete_offline(hass.services.handlers[fa.SERVICE_ROLLBACK_APPLY_REPORT](
                FakeCall({"report_path": "synthetic-applied.json", "execute": execute})
            ))
        return hass.data[fa.DOMAIN]["last_rollback_apply_report"]

    def test_entity_rollback_restores_override_or_inheritance_and_rejects_replay(self):
        for prior in (None, "old"):
            with self.subTest(prior=prior):
                hass, _client = self.fixture(entity_area=prior)
                applied = self.apply(hass, self.suggest(hass), actions=["suggest_set_area", "mismatch"])
                self.assertEqual(self.rollback(hass, applied, execute=False)["results"][0]["status"], "DRY_RUN")
                self.assertEqual(self.rollback(hass, applied)["counts"]["applied"], 1)
                self.assertEqual(self.rollback(hass, applied)["results"][0]["reason"], "stale_entity_area_rollback")
                self.assertEqual(hass._entity_registry.updates, [("light.example_0", "target"), ("light.example_0", prior)])

    def test_entity_rollback_rejects_stale_inheritance_or_unverified_target(self):
        for change in ("device", "area", "missing", "target", "unverified"):
            with self.subTest(change=change):
                hass, _client = self.fixture()
                applied = self.apply(hass, self.suggest(hass))
                if change == "device":
                    hass._device_registry.devices["device-one"]["area_id"] = "old"
                elif change == "area":
                    hass._entity_registry.entities["light.example_0"]["area_id"] = "old"
                elif change == "missing":
                    applied["results"][0].pop("current_area_preconditions")
                elif change == "target":
                    applied["results"][0]["rollback_action"]["data"]["area_id"] = "old"
                else:
                    hass._entity_registry.ignore_update = True
                result = self.rollback(hass, applied)
                self.assertEqual(result["counts"]["applied"], 0)
                self.assertEqual(result["counts"]["failed" if change == "unverified" else "skipped"], 1)

    def test_native_device_rollback_restores_prior_area_without_entity_overrides(self):
        for prior in (None, "old"):
            with self.subTest(prior=prior):
                hass, _client = self.fixture(own_name=False, device_area=prior)
                applied = self.apply(hass, self.suggest(hass), actions=["suggest_set_area", "mismatch"])
                preview = self.rollback(hass, applied, execute=False)
                self.assertEqual(preview["results"][0]["status"], "DRY_RUN")
                self.assertEqual(hass._device_registry.devices["device-one"]["area_id"], "target")
                result = self.rollback(hass, applied)
                self.assertEqual(result["counts"]["applied"], 1)
                self.assertEqual(hass._device_registry.devices["device-one"]["area_id"], prior)
                self.assertEqual(hass._entity_registry.updates, [])

    def test_native_device_rollback_refuses_later_area_or_sibling_changes(self):
        for change in ("area", "sibling"):
            with self.subTest(change=change):
                hass, _client = self.fixture(own_name=False)
                applied = self.apply(hass, self.suggest(hass))
                if change == "area":
                    hass._device_registry.devices["device-one"]["area_id"] = "old"
                else:
                    hass._entity_registry.entities["sensor.new_sibling"] = {
                        "entity_id": "sensor.new_sibling", "device_id": "device-one", "area_id": None,
                    }
                result = self.rollback(hass, applied)
                self.assertEqual(result["results"][0]["reason"], "stale_device_area_rollback")
                self.assertEqual(result["counts"]["applied"], 0)
                self.assertEqual(len(hass._device_registry.updates), 1)

    def test_device_assignment_still_requires_confirm(self):
        hass, _client = self.fixture(own_name=False)
        self.apply(hass, self.suggest(hass), confirm=False)
        self.assertEqual(hass._device_registry.updates, [])


if __name__ == "__main__":
    unittest.main()
