"""Use generated repair plans against a synthetic mutable room inventory."""

from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_c3_confirm_gating import FakeCall, fa
import test_ha_area_suggestion_safety as suggestions
from test_room_sync_membership_safety import complete_offline


class RoomRepairSafetyTest(unittest.TestCase):
    def setUp(self):
        self.hass, self.client = suggestions.HaAreaSuggestionSafetyTest().fixture(entity_area="old")
        self.states = {}
        self.hass.states = SimpleNamespace(get=self.states.get)
        self.inventory = self.client.inventory
        self.inventory.update(counts={}, query_status={})
        self.inventory["endpoints"][0]["endpoint_id_masked"] = "masked-example"
        self.inventory["groups"][0]["group_id_masked"] = "masked-source"
        self.inventory["groups"].append({
            "group_id": "group-old", "name": "Old Room", "group_id_masked": "masked-destination",
        })
        self.commit_add = True

        async def change(group, endpoint, operation, *, execute, allow_multiple_endpoints):
            self.assertTrue(execute)
            self.assertFalse(allow_multiple_endpoints)
            self.assertEqual(endpoint["endpoint_id"], "endpoint-0")
            self.client.membership_calls.append((operation, group["group_id"]))
            member = {"group_id": group["group_id"], "member_id": endpoint["endpoint_id"]}
            if operation == "ADD" and self.commit_add:
                self.inventory["members"].append(member)
            if operation == "REMOVE":
                self.inventory["members"].remove(member)
            return {"rows": [{"ok": True}]}

        self.client.async_update_group_membership = change
        self.plan = self.build()

    def build(self):
        complete_offline(self.hass.services.handlers[fa.SERVICE_BUILD_REPAIR_PLAN](FakeCall({})))
        return deepcopy(self.hass.data[fa.DOMAIN]["last_repair_plan"])

    def apply(self, *sections, execute=True, **kwargs):
        with patch.object(fa, "_read_apply_source", return_value=(deepcopy(self.plan), {})):
            complete_offline(self.hass.services.handlers[fa.SERVICE_APPLY_REPAIR_PLAN](FakeCall({
                "report_path": "synthetic.json", "sections": list(sections),
                "execute": execute, "confirm": execute, **kwargs,
            })))
        return self.hass.data[fa.DOMAIN]["last_apply_repair_plan"]

    def test_selecting_opposite_directions_blocks_before_first_mutation(self):
        for sections in [(), ("room_membership", "ha_area_suggestions")]:
            with self.subTest(sections=sections):
                preview = self.apply(*sections, execute=False)
                self.assertTrue(preview["results"])
                self.assertTrue(all(row["reason"] == "conflicting_repair_directions" for row in preview["results"]))
                with self.assertRaisesRegex(fa.ServiceValidationError, "room_membership"):
                    self.apply(*sections, max_actions=1)
                self.assertEqual(self.hass._entity_registry.updates, [])
                self.assertEqual(self.client.membership_calls, [])

    def test_explicit_alexa_direction_only_removes_after_membership_is_visible(self):
        report = self.apply("room_membership")
        self.assertEqual(report["counts"]["applied"], 2)
        self.assertEqual(self.client.membership_calls, [("ADD", "group-old"), ("REMOVE", "group-target")])
        self.assertEqual(self.hass._entity_registry.updates, [])
        self.assertEqual(self.apply("room_membership")["counts"]["applied"], 0)

    def test_conflicting_directions_never_reach_autofix_even_with_manual_review(self):
        with patch("alexa_surface_manager.service_handlers_planning._read_json_path", return_value=self.plan):
            complete_offline(self.hass.services.handlers[fa.SERVICE_BUILD_AUTOFIX_PLAN](
                FakeCall({"report_path": "synthetic.json"})
            ))
        plan = self.hass.data[fa.DOMAIN]["last_autofix_plan"]
        self.assertEqual(plan["safe_actions"], [])
        self.assertEqual(plan["manual_review_actions"], [])
        self.assertEqual(sum(row["blocked_reason"] == "conflicting_repair_directions"
                             for row in plan["blocked_actions"]), 3)

    def test_timeout_after_add_preserves_old_membership(self):
        change = self.client.async_update_group_membership

        async def timeout(*args, **kwargs):
            await change(*args, **kwargs)
            raise TimeoutError("synthetic")

        self.client.async_update_group_membership = timeout
        with self.assertRaises(fa.HomeAssistantError):
            self.apply("room_membership")
        self.assertEqual(self.client.membership_calls, [("ADD", "group-old")])

    def test_acknowledged_but_uncommitted_add_preserves_old_room(self):
        self.commit_add = False
        report = self.apply("room_membership")
        self.assertEqual(self.client.membership_calls, [("ADD", "group-old")])
        self.assertEqual(report["results"][1]["reason"], "target_group_membership_not_verified")

    def test_replaced_cloud_destination_blocks_both_operations(self):
        self.inventory["groups"][1].update(group_id="replacement", group_id_masked="new-mask")
        report = self.apply("room_membership")
        self.assertEqual(report["counts"]["applied"], 0)
        self.assertEqual(self.client.membership_calls, [])

    def test_changed_ha_area_blocks_stale_plan_in_both_directions(self):
        self.hass._entity_registry.entities["light.example_0"]["area_id"] = "target"
        for section in ("room_membership", "ha_area_suggestions"):
            self.assertEqual(self.apply(section)["counts"]["applied"], 0)
        self.assertEqual(self.client.membership_calls, [])
        self.assertEqual(self.hass._entity_registry.updates, [])

    def test_explicit_ha_direction_preserves_inherited_area_for_rollback(self):
        self.hass._entity_registry.entities["light.example_0"]["area_id"] = None
        self.hass._device_registry.devices["device-one"]["area_id"] = "old"
        self.plan = self.build()
        report = self.apply("ha_area_suggestions")
        self.assertEqual(self.hass._entity_registry.updates, [("light.example_0", "target")])
        self.assertEqual(self.client.membership_calls, [])
        row = report["results"][0]
        self.assertIsNone(row["rollback_action"]["data"]["area_id"])
        self.assertEqual(row["current_area_preconditions"]["device_area_id"], "old")
        rollback = suggestions.HaAreaSuggestionSafetyTest().rollback
        self.assertEqual(rollback(self.hass, report)["counts"]["applied"], 1)
        self.assertIsNone(self.hass._entity_registry.entities["light.example_0"]["area_id"])
        self.assertEqual(rollback(self.hass, report)["counts"]["applied"], 0)

    def test_changed_alexa_membership_blocks_stale_ha_suggestion(self):
        self.inventory["members"].clear()
        self.assertEqual(self.apply("ha_area_suggestions")["counts"]["applied"], 0)
        self.assertEqual(self.hass._entity_registry.updates, [])

    def test_reappearing_state_blocks_previously_reviewed_orphan_deletion(self):
        self.hass._entity_registry.entities.clear()
        self.plan = self.build()
        self.states["light.example_0"] = SimpleNamespace(state="off")
        report = self.apply("orphan_home_assistant_endpoints", allow_delete=True)
        self.assertEqual(report["results"][0]["reason"], "ha_entity_present")
        self.assertEqual(self.client.deleted_endpoints, [])


if __name__ == "__main__":
    unittest.main()
