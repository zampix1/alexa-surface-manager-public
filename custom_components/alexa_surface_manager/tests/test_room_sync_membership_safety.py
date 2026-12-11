"""ASM-002: preserve current rooms until the target membership is verified."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest

from test_c3_confirm_gating import DictRegistry, FakeCall, FakeClient, FakeHass, fa


def complete_offline(coroutine):
    """Run immediate fake awaits without starting network/event-loop resources."""
    try:
        yielded = coroutine.send(None)
    except StopIteration as finished:
        return finished.value
    coroutine.close()
    raise AssertionError(f"Unexpected asynchronous I/O in fake client: {yielded!r}")


class MembershipClient(FakeClient):
    def __init__(self, hass, endpoint_count=1, extra_old_room=False, already_in_target=False):
        super().__init__(hass)
        self.add_results = {}
        self.uncommitted_adds = set()
        self.commit_before_timeout = set()
        self.read_errors = {}
        self.trace = []
        self.reports = []
        self.inventory = {
            "generated_at": "offline",
            "endpoints": [
                {"entity_id": f"light.example_{index}", "endpoint_id": f"endpoint-{index}",
                 "name": f"Lamp {index}", "manufacturer": "Home Assistant"}
                for index in range(endpoint_count)
            ],
            "groups": [{"group_id": "target", "name": "New Room"},
                       {"group_id": "old", "name": "Old Room"},
                       {"group_id": "other-old", "name": "Other Old Room"}],
            "members": [{"member_id": f"endpoint-{index}", "group_id": "old"}
                        for index in range(endpoint_count)],
        }
        if extra_old_room:
            self.inventory["members"].append({"member_id": "endpoint-0", "group_id": "other-old"})
        if already_in_target:
            self.inventory["members"].append({"member_id": "endpoint-0", "group_id": "target"})

    async def async_fetch_inventory(self):
        self.fetch_calls += 1
        self.trace.append(("inventory", self.fetch_calls))
        if self.fetch_calls in self.read_errors:
            raise self.read_errors[self.fetch_calls]
        return deepcopy(self.inventory)

    async def async_update_group_membership_by_ids(self, group_id, endpoint_ids, operation, *, execute):
        endpoint_id = endpoint_ids[0]
        self.membership_calls.append((operation, endpoint_id, group_id))
        self.trace.append((operation, endpoint_id, group_id))
        result = self.add_results.get(endpoint_id, {"status": 200, "ok": True, "errors": []}) if operation == "ADD" else {
            "status": 200, "ok": True, "errors": [],
        }
        if isinstance(result, Exception):
            if endpoint_id in self.commit_before_timeout:
                self.inventory["members"].append({"member_id": endpoint_id, "group_id": group_id})
            raise result
        if result.get("ok") and not result.get("errors"):
            if operation == "ADD" and endpoint_id not in self.uncommitted_adds:
                self.inventory["members"].append({"member_id": endpoint_id, "group_id": group_id})
            elif operation == "REMOVE":
                self.inventory["members"] = [member for member in self.inventory["members"]
                                             if (member["member_id"], member["group_id"]) != (endpoint_id, group_id)]
        return deepcopy(result)

    async def async_write_report(self, prefix, payload, output_dir):
        self.reports.append(deepcopy(payload))
        return "offline-report.json"


class RoomSyncMembershipSafetyTest(unittest.TestCase):
    def fixture(self, **options):
        hass = FakeHass(str(Path(__file__).resolve().parents[1]))
        client = MembershipClient(hass, **options)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        hass._entity_registry = DictRegistry(entities={
            endpoint["entity_id"]: {"area_id": "new", "device_id": None}
            for endpoint in client.inventory["endpoints"]
        })
        hass._device_registry = DictRegistry(devices={})
        hass._area_registry = DictRegistry(areas={
            "new": {"area_id": "new", "name": "New Room"},
            "old": {"area_id": "old", "name": "Old Room"},
            "other-old": {"area_id": "other-old", "name": "Other Old Room"},
        })
        fa._async_register_services(hass)
        handler = hass.services.handlers[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS]
        return hass, client, handler

    def run_sync(self, handler, **data):
        return complete_offline(handler(FakeCall({
            "execute": True, "confirm": True, "remove_wrong_groups": True,
            "max_actions": 50, **data,
        })))

    def assert_old_room_preserved(self, client, endpoint_id="endpoint-0"):
        self.assertIn({"member_id": endpoint_id, "group_id": "old"}, client.inventory["members"])
        self.assertFalse(any(operation == "REMOVE" and endpoint == endpoint_id
                             for operation, endpoint, _group in client.membership_calls))

    def test_successful_add_is_verified_before_old_room_removal(self):
        hass, client, handler = self.fixture()
        self.run_sync(handler)
        self.assertEqual(client.trace[:4], [
            ("inventory", 1), ("ADD", "endpoint-0", "target"),
            ("inventory", 2), ("REMOVE", "endpoint-0", "old"),
        ])
        self.assertNotIn({"member_id": "endpoint-0", "group_id": "old"}, client.inventory["members"])
        report = hass.data[fa.DOMAIN]["last_room_sync"]
        self.assertTrue(report["rows"][0]["operations"][1]["target_membership_verified"])
        self.assertEqual((report["counts"]["applied"], report["counts"]["failed"]), (2, 0))
        self.assertEqual(client.fetch_calls, 3)  # initial, before REMOVE, final diff

    def test_failed_add_preserves_old_room_and_writes_failure_report(self):
        for reply in ({"status": 503, "ok": False, "errors": ["unavailable"]},
                      {"status": 200, "ok": False, "errors": ["business rejection"]},
                      {"status": 200, "ok": True, "errors": ["business rejection"]},
                      {"status": 200}):
            with self.subTest(reply=reply):
                hass, client, handler = self.fixture()
                client.add_results["endpoint-0"] = reply
                with self.assertRaises(fa.HomeAssistantError):
                    self.run_sync(handler)
                self.assert_old_room_preserved(client)
                report = hass.data[fa.DOMAIN]["last_room_sync"]
                self.assertEqual((report["counts"]["attempted"], report["counts"]["failed"],
                                  report["counts"]["skipped"]), (1, 1, 1))
                self.assertEqual(report["rows"][0]["operations"][1]["reason"],
                                 "target_group_add_failed_or_uncertain")
                self.assertEqual(client.fetch_calls, 2)

    def test_add_exception_or_timeout_preserves_old_room_even_if_add_committed(self):
        for error in (TimeoutError("simulated timeout"), fa.HomeAssistantError("request failed")):
            with self.subTest(error=type(error).__name__):
                hass, client, handler = self.fixture()
                client.add_results["endpoint-0"] = error
                client.commit_before_timeout.add("endpoint-0")
                with self.assertRaises(fa.HomeAssistantError):
                    self.run_sync(handler)
                self.assert_old_room_preserved(client)
                report = hass.data[fa.DOMAIN]["last_room_sync"]
                self.assertEqual(report["rows"][0]["operations"][0]["status"], "ERROR")
                self.assertEqual(report["counts"]["attempted"], 1)
                self.assertEqual(len(client.reports), 1)

    def assert_exception_payload_not_exposed(self, stage):
        hass, client, handler = self.fixture()
        sentinels = ("sentinel_token", "sentinel_cookie", "sentinel_endpoint")
        sensitive_message = "Authorization: Bearer " + sentinels[0] + "; Cookie=" + sentinels[1] + "; endpoint=" + sentinels[2]
        error = RuntimeError(sensitive_message)
        if stage == "ADD":
            client.add_results["endpoint-0"] = error
            expected_code = "group_membership_mutation_failed:RuntimeError"
            operation_index = 0
        else:
            client.read_errors[2] = error
            expected_code = "target_membership_verification_failed:RuntimeError"
            operation_index = 1
        service_error = ""
        with self.assertLogs(fa.__name__, level="WARNING") as captured:
            try:
                self.run_sync(handler)
            except fa.HomeAssistantError as err:
                service_error = str(err)
        cached_report = hass.data[fa.DOMAIN]["last_room_sync"]
        visible = json.dumps({
            "reports": client.reports,
            "cache": cached_report,
            "events": hass.bus.events,
            "logs": captured.output,
            "service_error": service_error,
        })
        for sentinel in sentinels:
            self.assertNotIn(sentinel, visible)
        self.assertEqual(cached_report["rows"][0]["operations"][operation_index]["errors"], [expected_code])
        self.assert_old_room_preserved(client)

    def test_add_exception_does_not_expose_sensitive_payload(self):
        self.assert_exception_payload_not_exposed("ADD")

    def test_verification_exception_does_not_expose_sensitive_payload(self):
        self.assert_exception_payload_not_exposed("verification")

    def test_acknowledged_add_without_inventory_membership_preserves_old_room(self):
        hass, client, handler = self.fixture()
        client.uncommitted_adds.add("endpoint-0")
        with self.assertLogs(fa.__name__, level="WARNING"):
            self.run_sync(handler)
        self.assert_old_room_preserved(client)
        report = hass.data[fa.DOMAIN]["last_room_sync"]
        self.assertEqual(report["counts"]["errors"], 1)
        self.assertEqual(report["rows"][0]["operations"][1]["reason"],
                         "target_group_membership_not_verified")

    def test_unavailable_or_partial_inventory_verification_preserves_old_room(self):
        for error in (TimeoutError("verification timeout"),
                      fa.HomeAssistantError("inventory is partial")):
            with self.subTest(error=str(error)):
                hass, client, handler = self.fixture()
                client.read_errors[2] = error
                with self.assertLogs(fa.__name__, level="WARNING"):
                    self.run_sync(handler)
                self.assert_old_room_preserved(client)
                report = hass.data[fa.DOMAIN]["last_room_sync"]
                self.assertFalse(report["rows"][0]["operations"][1]["target_membership_verified"])
                self.assertEqual(report["counts"]["errors"], 1)

    def test_multiple_old_rooms_share_one_target_verification(self):
        hass, client, handler = self.fixture(extra_old_room=True)
        self.run_sync(handler)
        self.assertEqual([operation for operation, _endpoint, _group in client.membership_calls],
                         ["ADD", "REMOVE", "REMOVE"])
        self.assertEqual(client.fetch_calls, 3)
        self.assertEqual(hass.data[fa.DOMAIN]["last_room_sync"]["counts"]["attempted"], 3)

    def test_failed_endpoint_does_not_block_independent_endpoint_or_spend_skipped_budget(self):
        hass, client, handler = self.fixture(endpoint_count=2)
        client.add_results["endpoint-0"] = {"status": 200, "ok": False, "errors": ["rejected"]}
        with self.assertLogs(fa.__name__, level="WARNING"):
            self.run_sync(handler, max_actions=3)
        self.assert_old_room_preserved(client)
        self.assertEqual(client.membership_calls, [
            ("ADD", "endpoint-0", "target"), ("ADD", "endpoint-1", "target"),
            ("REMOVE", "endpoint-1", "old"),
        ])
        self.assertEqual(hass.data[fa.DOMAIN]["last_room_sync"]["counts"]["skipped"], 1)

    def test_action_limit_can_leave_added_target_with_old_room_preserved(self):
        hass, client, handler = self.fixture()
        self.run_sync(handler, max_actions=1)
        self.assert_old_room_preserved(client)
        self.assertEqual(client.membership_calls, [("ADD", "endpoint-0", "target")])
        self.assertEqual(client.fetch_calls, 2)  # no verification when REMOVE exceeds budget
        report = hass.data[fa.DOMAIN]["last_room_sync"]
        self.assertEqual(report["rows"][0]["operations"][1]["reason"], "max_actions_reached")
        self.assertEqual((report["counts"]["attempted"], report["counts"]["failed"]), (1, 0))

    def test_limit_still_bounds_mutations_when_dependencies_are_skipped(self):
        hass, client, handler = self.fixture(endpoint_count=2)
        client.add_results["endpoint-0"] = {"status": 200, "ok": False, "errors": ["rejected"]}
        with self.assertLogs(fa.__name__, level="WARNING"):
            self.run_sync(handler, max_actions=2)
        self.assertEqual(len(client.membership_calls), 2)
        self.assert_old_room_preserved(client)
        self.assert_old_room_preserved(client, "endpoint-1")
        self.assertEqual(hass.data[fa.DOMAIN]["last_room_sync"]["counts"]["attempted"], 2)

    def test_already_present_target_is_rechecked_before_removal(self):
        hass, client, handler = self.fixture(already_in_target=True)
        client.read_errors[2] = fa.HomeAssistantError("verification unavailable")
        with self.assertRaises(fa.HomeAssistantError):
            self.run_sync(handler)
        self.assert_old_room_preserved(client)
        self.assertEqual(client.membership_calls, [])
        self.assertEqual(hass.data[fa.DOMAIN]["last_room_sync"]["counts"]["errors"], 1)

    def test_existing_target_allows_verified_cleanup_with_one_action_budget(self):
        hass, client, handler = self.fixture(already_in_target=True)
        self.run_sync(handler, max_actions=1)
        self.assertEqual(client.trace[:3], [
            ("inventory", 1), ("inventory", 2), ("REMOVE", "endpoint-0", "old"),
        ])
        self.assertEqual(client.membership_calls, [("REMOVE", "endpoint-0", "old")])
        self.assertIn({"member_id": "endpoint-0", "group_id": "target"}, client.inventory["members"])
        self.assertEqual(hass.data[fa.DOMAIN]["last_room_sync"]["counts"]["applied"], 1)

    def test_dry_run_keeps_add_and_remove_plan_without_mutations_or_verification(self):
        hass, client, handler = self.fixture()
        self.run_sync(handler, execute=False, confirm=False)
        report = hass.data[fa.DOMAIN]["last_room_sync"]
        self.assertEqual((report["counts"]["planned_adds"], report["counts"]["planned_removes"]), (1, 1))
        self.assertEqual([entry["status"] for entry in report["rows"][0]["operations"]],
                         ["DRY_RUN", "DRY_RUN"])
        self.assertEqual(client.membership_calls, [])
        self.assertEqual(client.fetch_calls, 1)


if __name__ == "__main__":
    unittest.main()
