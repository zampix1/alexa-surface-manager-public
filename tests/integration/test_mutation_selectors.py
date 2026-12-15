"""ASM-003: malformed mutation targets must never become wildcard selectors."""

from __future__ import annotations

import importlib
import unittest

import voluptuous as vol

from test_c3_confirm_gating import fa

client_module = importlib.import_module("alexa_surface_manager.client")
schemas = importlib.import_module("alexa_surface_manager.service_schemas")


def complete(coroutine):
    """Fake client awaits finish inline; any pending I/O is a test failure."""
    try:
        yielded = coroutine.send(None)
    except StopIteration as finished:
        return finished.value
    coroutine.close()
    raise AssertionError(f"Unexpected asynchronous I/O: {type(yielded).__name__}")


class RecordingClient(client_module.AlexaCloudClient):
    def __init__(self):
        self.calls = []
        self.inventory = {
            "endpoints": [
                {"endpoint_id": "opaque-one", "ha_endpoint_id": "light#example", "name": "Old", "appliance_id": "appliance-one"},
                {"endpoint_id": "opaque-two", "ha_endpoint_id": "switch#example", "name": "Other", "appliance_id": "appliance-two"},
            ],
            "groups": [{"group_id": "group-one", "name": "Room", "member_count": 0, "child_group_count": 0}],
        }

    async def async_fetch_inventory(self):
        self.calls.append("inventory")
        return self.inventory

    async def _async_login(self):
        self.calls.append("login")
        client = self

        class Login:
            async def close(self):
                client.calls.append("close")

        return Login()

    async def _async_gql(self, login, query, variables=None, **kwargs):
        self.calls.append(("mutation", variables))
        return {"ok": True, "status": 200, "body": {"data": {}}}

    async def _request_with_retry(self, login, method, path, **kwargs):
        self.calls.append(("request", method))

        class Response:
            status = 200

            async def text(self):
                return ""

        return Response()


class MutationSelectorsTest(unittest.TestCase):
    def endpoint_calls(self, client, selector, *, execute, allow_multiple):
        return (
            ("rename_endpoint", lambda: client.async_rename_endpoint(selector, "New", expected_current_name=None, execute=execute, allow_multiple=allow_multiple)),
            ("delete_endpoint", lambda: client.async_delete_endpoint(selector, expected_current_name="Old", confirm=True, execute=execute, allow_multiple=allow_multiple)),
            ("add_membership", lambda: client.async_update_group_membership({"group_name": "Room"}, selector, "ADD", execute=execute, allow_multiple_endpoints=allow_multiple)),
            ("remove_membership", lambda: client.async_update_group_membership({"group_name": "Room"}, selector, "REMOVE", execute=execute, allow_multiple_endpoints=allow_multiple)),
        )

    def group_calls(self, client, selector, *, execute):
        return (
            ("rename_group", lambda: client.async_rename_group(selector, "New Room", expected_current_name=None, execute=execute)),
            ("delete_group", lambda: client.async_delete_group(selector, expected_current_name="Room", confirm=True, execute=execute)),
            ("add_membership", lambda: client.async_update_group_membership(selector, {"name": "Old"}, "ADD", execute=execute, allow_multiple_endpoints=False)),
            ("remove_membership", lambda: client.async_update_group_membership(selector, {"name": "Old"}, "REMOVE", execute=execute, allow_multiple_endpoints=True)),
        )

    def test_malformed_entity_ids_block_every_endpoint_mutation_before_io(self):
        invalid_ids = ("example", "", " ", ".example", "light.", "light.example.extra", "light#example", " light.example", "light.example ", "Light.example", "light.example-name", 0, False, [])
        for entity_id in invalid_ids:
            for execute in (False, True):
                for allow_multiple in (False, True):
                    client = RecordingClient()
                    for name, invoke in self.endpoint_calls(client, {"entity_id": entity_id}, execute=execute, allow_multiple=allow_multiple):
                        with self.subTest(entity_id=entity_id, service=name, execute=execute, allow_multiple=allow_multiple):
                            with self.assertRaises(client_module.HomeAssistantError):
                                complete(invoke())
                            self.assertEqual(client.calls, [])

    def test_invalid_selector_is_not_ignored_next_to_valid_selector(self):
        for field, value in (("entity_id", "example"), ("endpoint_id", ""), ("name", " ")):
            client = RecordingClient()
            selector = {"name": "Old", "endpoint_id": "opaque-one", field: value}
            for name, invoke in self.endpoint_calls(client, selector, execute=True, allow_multiple=True):
                with self.subTest(field=field, service=name):
                    with self.assertRaises(client_module.HomeAssistantError):
                        complete(invoke())
                    self.assertEqual(client.calls, [])

    def test_empty_or_missing_endpoint_targets_block_before_io(self):
        for selector in ({}, {"manufacturer": "Home Assistant"}, {"entity_id": None}, {"endpoint_id": ""}, {"name": " \t"}, {"endpoint_id": False}, {"name": []}):
            for execute in (False, True):
                for allow_multiple in (False, True):
                    client = RecordingClient()
                    for name, invoke in self.endpoint_calls(client, selector, execute=execute, allow_multiple=allow_multiple):
                        with self.subTest(selector=selector, service=name, execute=execute, allow_multiple=allow_multiple):
                            with self.assertRaises(client_module.HomeAssistantError):
                                complete(invoke())
                            self.assertEqual(client.calls, [])

    def test_empty_or_missing_group_targets_block_before_io(self):
        for selector in ({}, {"group_name": None}, {"group_id": ""}, {"group_name": " \t"}, {"group_id": False}, {"group_name": []}, {"group_name": "Room", "group_id": ""}):
            for execute in (False, True):
                client = RecordingClient()
                for name, invoke in self.group_calls(client, selector, execute=execute):
                    with self.subTest(selector=selector, service=name, execute=execute):
                        with self.assertRaises(client_module.HomeAssistantError):
                            complete(invoke())
                        self.assertEqual(client.calls, [])

    def test_raw_id_membership_rejects_blank_ids_without_io(self):
        for group_id, endpoint_ids in (("", ["opaque-one"]), (" ", ["opaque-one"]), (None, ["opaque-one"]), ("group-one", [""]), ("group-one", ["opaque-one", " "]), ("group-one", [None])):
            for operation in ("ADD", "REMOVE"):
                for execute in (False, True):
                    with self.subTest(group_id=group_id, endpoint_ids=endpoint_ids, operation=operation, execute=execute):
                        client = RecordingClient()
                        with self.assertRaises(client_module.HomeAssistantError):
                            complete(client.async_update_group_membership_by_ids(group_id, endpoint_ids, operation, execute=execute))
                        self.assertEqual(client.calls, [])

    def test_empty_raw_id_list_keeps_intentional_skip(self):
        client = RecordingClient()
        result = complete(client.async_update_group_membership_by_ids("group-one", [], "ADD", execute=True))
        self.assertEqual(result["status"], "SKIPPED")
        self.assertEqual(client.calls, [])

    def test_valid_exact_selectors_and_internal_none_fields_keep_working(self):
        for selector in (
            {"entity_id": "light.example", "endpoint_id": None, "name": None, "manufacturer": ""},
            {"endpoint_id": "opaque-one", "entity_id": None, "name": None},
            {"name": "Old", "entity_id": None, "endpoint_id": None},
        ):
            client = RecordingClient()
            for name, invoke in self.endpoint_calls(client, selector, execute=True, allow_multiple=False):
                with self.subTest(selector=selector, service=name):
                    result = complete(invoke())
                    self.assertEqual(result["matched"], 1)
                    self.assertTrue(all(row["ok"] for row in result["rows"]))
            self.assertTrue(any(isinstance(call, tuple) and call[0] == "mutation" for call in client.calls))

    def test_group_none_fields_and_external_opaque_ids_are_preserved(self):
        client = RecordingClient()
        group_selector = {"group_id": None, "group_name": "Room"}
        for _name, invoke in self.group_calls(client, group_selector, execute=False):
            result = complete(invoke())
            self.assertEqual(result["matched"], 1)
        result = complete(client.async_update_group_membership_by_ids("group:external/one", ["vendor:external#opaque-id"], "ADD", execute=True))
        self.assertTrue(result["ok"])
        variables = [call[1] for call in client.calls if isinstance(call, tuple) and call[0] == "mutation"][-1]
        self.assertEqual(variables["input"]["memberDeviceIds"], ["vendor:external#opaque-id"])

    def test_allow_multiple_still_permits_an_explicit_shared_name(self):
        for allow_multiple in (False, True):
            client = RecordingClient()
            client.inventory["endpoints"][1]["name"] = "Old"
            operation = client.async_rename_endpoint({"name": "Old"}, "New", expected_current_name="Old", execute=True, allow_multiple=allow_multiple)
            if allow_multiple:
                result = complete(operation)
                self.assertEqual(result["matched"], 2)
                self.assertEqual(sum(isinstance(call, tuple) and call[0] == "mutation" for call in client.calls), 2)
            else:
                with self.assertRaises(client_module.HomeAssistantError):
                    complete(operation)
                self.assertEqual(client.calls, ["inventory"])

    def test_valid_unmatched_entity_id_does_not_fall_back_to_another_filter(self):
        for allow_multiple in (False, True):
            client = RecordingClient()
            with self.assertRaises(client_module.HomeAssistantError):
                complete(client.async_rename_endpoint({"entity_id": "light.absent", "name": "Old"}, "New", expected_current_name=None, execute=True, allow_multiple=allow_multiple))
            self.assertEqual(client.calls, ["inventory"])

    def test_matchers_fail_closed_instead_of_returning_all_rows(self):
        client = RecordingClient()
        for selector in ({"entity_id": "example"}, {"endpoint_id": ""}, {}):
            with self.subTest(selector=selector):
                with self.assertRaises(client_module.HomeAssistantError):
                    client._select_endpoints(client.inventory, selector)
        with self.assertRaises(client_module.HomeAssistantError):
            client._select_groups(client.inventory, {"group_name": ""})

    def test_read_only_inventory_parsers_are_not_tightened(self):
        self.assertEqual(client_module.entity_id_from_endpoint_id("vendor#opaque-id"), "vendor.opaque-id")
        self.assertEqual(client_module.endpoint_id_from_entity_id("vendor.opaque-id"), "vendor#opaque-id")
        client_module.validate_entity_id_selector("custom_domain.example")

    def test_endpoint_service_schemas_reject_bad_supplied_targets(self):
        service_schemas = (
            (schemas.RENAME_ENDPOINT_SCHEMA, {"new_name": "New"}),
            (schemas.DELETE_ENDPOINT_SCHEMA, {}),
            (schemas.ADD_ENDPOINT_TO_GROUP_SCHEMA, {"group_name": "Room"}),
            (schemas.REMOVE_ENDPOINT_FROM_GROUP_SCHEMA, {"group_name": "Room"}),
        )
        for schema, required in service_schemas:
            for invalid in ({"entity_id": "example"}, {"entity_id": "light."}, {"entity_id": " light.example"}, {"name": " "}, {"endpoint_id": ""}):
                with self.subTest(required=required, invalid=invalid):
                    with self.assertRaises(vol.Invalid):
                        schema({**required, **invalid})
            self.assertEqual(schema({**required, "entity_id": "light.example"})["entity_id"], "light.example")

    def test_group_service_schemas_reject_blank_supplied_targets(self):
        service_schemas = (
            (schemas.RENAME_GROUP_SCHEMA, {"new_name": "New"}),
            (schemas.DELETE_GROUP_SCHEMA, {}),
            (schemas.ADD_ENDPOINT_TO_GROUP_SCHEMA, {"entity_id": "light.example"}),
            (schemas.REMOVE_ENDPOINT_FROM_GROUP_SCHEMA, {"entity_id": "light.example"}),
        )
        for schema, required in service_schemas:
            for invalid in ({"group_id": ""}, {"group_name": " "}, {"group_name": "Room", "group_id": ""}):
                with self.subTest(required=required, invalid=invalid):
                    with self.assertRaises(vol.Invalid):
                        schema({**required, **invalid})
            self.assertEqual(schema({**required, "group_name": "Room"})["group_name"], "Room")


if __name__ == "__main__":
    unittest.main()
