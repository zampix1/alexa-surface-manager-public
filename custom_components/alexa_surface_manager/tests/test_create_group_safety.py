"""Empty group creation is explicit, fresh, verified and never retried."""
from copy import deepcopy
import asyncio
import json
import unittest

from test_mutation_selectors import client_module as cm, complete


class GroupClient(cm.AlexaCloudClient):
    def __init__(self):
        self.calls = []
        self.before = {"endpoints": [{"endpoint_id": "endpoint-example", "name": "Example light"}],
                       "groups": [{"group_id": "group-existing", "name": "Existing room",
                                   "member_count": 1, "child_group_count": 0, "child_group_ids": []}],
                       "members": [{"group_id": "group-existing", "member_id": "endpoint-example"}],
                       "query_status": {
                           "endpoints": {"ok": True, "status": 200, "errors": None},
                           "device_groups": {"ok": True, "status": 200, "errors": None},
                           "device_groups_complete": True, "device_groups_next_token_present": False,
                       }}
        self.after = deepcopy(self.before)
        self.after["groups"].append({"group_id": "group-new", "group_id_masked": cm.stable_mask("group-new"),
            "name": "Upper floor", "member_count": 0, "child_group_count": 0, "child_group_ids": []})
        self.response = {"ok": True, "status": 200, "body": {"data": {"createDeviceGroup": {
            "deviceGroup": {"id": "group-new", "friendlyName": {"value": {"text": "Upper floor"}}}}}}}
        self.reads = 0
        self.error = None

    async def async_fetch_inventory(self):
        self.calls.append("inventory")
        self.reads += 1
        if self.reads == 2 and isinstance(self.after, Exception):
            raise self.after
        return deepcopy(self.before if self.reads == 1 else self.after)

    async def _async_login(self):
        self.calls.append("login")
        owner = self
        class Login:
            async def close(self):
                owner.calls.append("close")
        return Login()

    async def _async_gql(self, login, document, variables, *, retry_safe):
        self.calls.append({"document": document, "variables": variables, "retry_safe": retry_safe})
        if self.error:
            raise self.error
        return deepcopy(self.response)


class CreateGroupSafetyTest(unittest.TestCase):
    def create(self, client, execute=True, name="Upper floor"):
        return complete(client.async_create_group(name, execute=execute))

    def mutations(self, client):
        return [call for call in client.calls if isinstance(call, dict)]

    def test_preview_reads_fresh_inventory_without_mutation(self):
        client = GroupClient()
        result = self.create(client, execute=False)
        self.assertEqual(result["status"], "DRY_RUN")
        self.assertFalse(result["created"])
        self.assertEqual(client.calls, ["inventory"])

    def test_verified_creation_uses_observed_contract_and_only_empty_group(self):
        client = GroupClient()
        result = self.create(client)
        self.assertEqual(result["status"], "EXECUTED")
        self.assertTrue(result["ok"] and result["created"] and result["postconditions_verified"])
        call = self.mutations(client)[0]
        self.assertIn("createDeviceGroup(createDeviceGroupInput: $input)", call["document"])
        self.assertEqual(call["variables"], {"input": {"friendlyName": "Upper floor", "memberDeviceIds": [], "childDeviceGroupIds": []}})
        self.assertIs(call["retry_safe"], False)
        self.assertEqual(client.reads, 2)
        self.assertNotIn("group-new", json.dumps(result))

    def test_existing_normalized_group_prevents_creation(self):
        for name in ("UPPER FLOOR", "Upper   floor", "Ｕｐｐｅｒ floor"):
            with self.subTest(name=name):
                client = GroupClient()
                client.before["groups"][0]["name"] = name
                result = self.create(client)
                self.assertEqual(result["reason"], "group_already_exists")
                self.assertFalse(result["created"])
                self.assertEqual(self.mutations(client), [])

    def test_ambiguous_existing_names_block_before_write(self):
        client = GroupClient()
        client.before["groups"] = [{"name": "Upper floor"}, {"name": "UPPER FLOOR"}]
        with self.assertRaises(cm.HomeAssistantError):
            self.create(client)
        self.assertEqual(self.mutations(client), [])

    def test_invalid_name_blocks_before_inventory(self):
        for name in (None, "", " ", " Upper floor", "Upper floor ", "Upper\nfloor", "Upper\x00floor"):
            with self.subTest(name=name):
                client = GroupClient()
                with self.assertRaises(cm.HomeAssistantError):
                    self.create(client, name=name)
                self.assertEqual(client.calls, [])

    def test_http_success_business_error_is_not_success_or_retried(self):
        client = GroupClient()
        client.response["body"]["errors"] = [{"message": "synthetic failure"}]
        result = self.create(client)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["outcome"], "unverified_do_not_retry")
        self.assertFalse(result["ok"] or result["created"])
        self.assertEqual(len(self.mutations(client)), 1)

    def test_transport_timeout_closes_login_without_retry(self):
        client = GroupClient()
        client.error = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.create(client)
        self.assertEqual(len(self.mutations(client)), 1)
        self.assertEqual(client.calls[-1], "close")

    def test_missing_or_wrong_response_identity_remains_unverified(self):
        for change in ("missing", "wrong_name"):
            with self.subTest(change=change):
                client = GroupClient()
                item = client.response["body"]["data"]["createDeviceGroup"]["deviceGroup"]
                if change == "missing":
                    del item["id"]
                else:
                    item["friendlyName"]["value"]["text"] = "Different room"
                result = self.create(client)
                self.assertEqual(result["status"], "ERROR")
                self.assertFalse(result["created"])
                self.assertEqual(client.reads, 1)

    def test_failed_post_inventory_cannot_report_creation_verified(self):
        client = GroupClient()
        client.after = cm.HomeAssistantError("synthetic incomplete inventory")
        result = self.create(client)
        self.assertEqual(result["outcome"], "unverified_do_not_retry")
        self.assertFalse(result["created"])
        self.assertEqual(len(self.mutations(client)), 1)

    def test_creation_must_be_visible_in_complete_post_inventory(self):
        client = GroupClient()
        client.after = deepcopy(client.before)
        result = self.create(client)
        self.assertEqual(result["status"], "ERROR")
        self.assertFalse(result["ok"])

    def test_nonempty_or_child_group_is_rejected_after_creation(self):
        for field in ("member_count", "child_group_count"):
            with self.subTest(field=field):
                client = GroupClient()
                client.after["groups"][-1][field] = 1
                self.assertEqual(self.create(client)["status"], "ERROR")

    def test_unrelated_group_endpoint_or_membership_change_is_not_verified(self):
        for change in ("group", "endpoint", "membership", "extra_group"):
            with self.subTest(change=change):
                client = GroupClient()
                if change == "group":
                    client.after["groups"][0]["name"] = "Other name"
                elif change == "endpoint":
                    client.after["endpoints"][0]["name"] = "Other light"
                elif change == "membership":
                    client.after["members"] = []
                else:
                    client.after["groups"].append({"group_id": "unexpected", "name": "Unexpected"})
                result = self.create(client)
                self.assertEqual(result["status"], "ERROR")
                self.assertFalse(result["created"])

    def test_existing_parent_child_change_cannot_be_reported_as_empty_group_only(self):
        client = GroupClient()
        client.after["groups"][0].update(child_group_ids=["group-new"], child_group_count=1)
        result = self.create(client)
        self.assertEqual(result["status"], "ERROR")
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], "unverified_do_not_retry")

    def test_incomplete_pre_inventory_blocks_before_mutation(self):
        for change in ("no_status", "complete_missing", "complete_false", "next_page",
                       "business_error", "query_not_ok", "list_missing", "identity_missing", "hierarchy_missing"):
            with self.subTest(change=change):
                client = GroupClient()
                if change == "no_status":
                    del client.before["query_status"]
                elif change == "complete_missing":
                    del client.before["query_status"]["device_groups_complete"]
                elif change == "complete_false":
                    client.before["query_status"]["device_groups_complete"] = False
                elif change == "next_page":
                    client.before["query_status"]["device_groups_next_token_present"] = True
                elif change == "business_error":
                    client.before["query_status"]["endpoints"]["errors"] = [{"message": "fixture failure"}]
                elif change == "query_not_ok":
                    client.before["query_status"]["device_groups"]["ok"] = False
                elif change == "list_missing":
                    del client.before["members"]
                elif change == "identity_missing":
                    del client.before["groups"][0]["group_id"]
                else:
                    del client.before["groups"][0]["child_group_ids"]
                with self.assertRaises(cm.HomeAssistantError):
                    self.create(client)
                self.assertEqual(self.mutations(client), [])

    def test_incomplete_post_inventory_cannot_verify_creation_or_retry(self):
        client = GroupClient()
        del client.after["query_status"]["device_groups_complete"]
        result = self.create(client)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["outcome"], "unverified_do_not_retry")
        self.assertFalse(result["ok"] or result["created"])
        self.assertEqual(len(self.mutations(client)), 1)

    def test_unobserved_existing_group_name_blocks_absence_claim(self):
        for name in ("", "  ", None):
            with self.subTest(name=name):
                client = GroupClient()
                client.before["groups"][0]["name"] = name
                with self.assertRaisesRegex(cm.HomeAssistantError, "nonempty names"):
                    self.create(client)
                self.assertEqual(self.mutations(client), [])

    def test_raw_group_relationship_fields_are_required_before_and_after_creation(self):
        for phase in ("before", "after"):
            for missing in ("children", "members", "child_entry", "member_entry"):
                with self.subTest(phase=phase, missing=missing):
                    class RawGroupClient(GroupClient):
                        async def async_fetch_inventory(self):
                            self.reads += 1
                            return await self._async_fetch_inventory_from_cloud()

                        async def _async_gql(self, login, document, variables=None, *, retry_safe):
                            if document == cm.CREATE_DEVICE_GROUP_MUTATION:
                                return await super()._async_gql(login, document, variables, retry_safe=retry_safe)
                            if document == cm.ENDPOINTS_QUERY:
                                data = {"endpoints": {"items": []}}
                            else:
                                groups = []
                                if phase == "before" or self.reads > 1:
                                    group = {"id": "group-new", "friendlyName": {"value": {"text": "Upper floor"}},
                                             "childDeviceGroups": [], "memberDevices": {"items": []}}
                                    if missing == "children":
                                        del group["childDeviceGroups"]
                                    elif missing == "members":
                                        del group["memberDevices"]["items"]
                                    elif missing == "child_entry":
                                        group["childDeviceGroups"] = [None]
                                    else:
                                        group["memberDevices"]["items"] = [None]
                                    groups = [group]
                                data = {"listDeviceGroups": {"completeResult": True, "deviceGroups": groups}}
                            return {"ok": True, "status": 200, "body": {"data": data}}
                    client = RawGroupClient()
                    if phase == "before":
                        with self.assertRaisesRegex(cm.HomeAssistantError, "explicit child or member lists"):
                            asyncio.run(client.async_create_group("Upper floor", execute=True))
                        self.assertEqual(self.mutations(client), [])
                    else:
                        result = asyncio.run(client.async_create_group("Upper floor", execute=True))
                        self.assertEqual(result["status"], "ERROR")
                        self.assertFalse(result["ok"])
                        self.assertEqual(result["outcome"], "unverified_do_not_retry")
                        self.assertEqual(len(self.mutations(client)), 1)

    def test_missing_raw_inventory_lists_are_not_converted_to_empty_account(self):
        for missing in ("endpoints", "groups"):
            with self.subTest(missing=missing):
                class MalformedReadClient(GroupClient):
                    async def async_fetch_inventory(self):
                        return await self._async_fetch_inventory_from_cloud()

                    async def _async_gql(self, login, document, variables=None, *, retry_safe):
                        if document == cm.CREATE_DEVICE_GROUP_MUTATION:
                            raise AssertionError("Malformed reads must never reach a mutation")
                        self.calls.append("read_query")
                        if document == cm.ENDPOINTS_QUERY:
                            data = {"endpoints": {} if missing == "endpoints" else {"items": []}}
                        else:
                            data = {"listDeviceGroups": {"completeResult": True}}
                            if missing != "groups":
                                data["listDeviceGroups"]["deviceGroups"] = []
                        return {"ok": True, "status": 200, "body": {"data": data}}
                client = MalformedReadClient()
                with self.assertRaisesRegex(cm.HomeAssistantError, "missing endpoint or group lists"):
                    asyncio.run(client.async_create_group("Upper floor", execute=True))
                self.assertEqual(client.calls.count("read_query"), 2)
                self.assertEqual(self.mutations(client), [])


if __name__ == "__main__":
    unittest.main()
