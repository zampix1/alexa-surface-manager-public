"""Operator-selected device proposals, single-use previews and fresh cloud guards."""

import asyncio
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from test_c3_confirm_gating import FakeCall, FakeHass, fa
from test_configured_ignore_paths import SchemaAwareServices
from test_panel_bound_preview import Request, View, panel


ADVISOR = "build_rename_advisor"
EDITOR = "build_room_membership_editor"
ADD, REMOVE = "add_endpoint_to_group", "remove_endpoint_from_group"


class DeviceChangeFlow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.hass = FakeHass(tmp.name)
        self.hass.services = SchemaAwareServices()
        client = self.client = fa.AlexaCloudClient(self.hass)
        self.hass.data[fa.DOMAIN].update({
            panel.DATA_CLIENT: client, panel.CONF_OUTPUT_DIR: ".", panel.DATA_PANEL_REGISTERED: True,
        })
        self.endpoint = {"name": "Example Lamp", "endpoint_id_masked": panel.stable_mask("raw-lamp")}
        self.a = {"name": "Room A", "group_id_masked": panel.stable_mask("raw-a")}
        self.b = {"name": "Room B", "group_id_masked": panel.stable_mask("raw-b")}
        self.rename = {"operation": "rename", "endpoint": self.endpoint, "new_name": "Studio Lamp"}
        self.move = {"operation": "move", "endpoint": self.endpoint, "source": self.a, "destination": self.b}
        self.items = [{**self.endpoint, "endpoint_id": "raw-lamp", "appliance_id": "raw-appliance",
                       "manufacturer": "Home Assistant", "entity_id": "light.example", "ha_endpoint_id": "light#example"}]
        self.rooms = {"raw-a": self.a, "raw-b": self.b}
        self.members = {"raw-a"}
        client.async_account_identity = AsyncMock(return_value="test-account")
        client._async_fetch_inventory_from_cloud = AsyncMock(side_effect=self.inventory)
        client._async_login = AsyncMock(return_value=SimpleNamespace(close=AsyncMock()))
        client._async_gql = AsyncMock(side_effect=self.write)
        fa._async_register_services(self.hass)

        async def route(domain, service, data, blocking):
            self.assertTrue(blocking)
            validated = self.hass.services.schemas[service](data)
            await asyncio.create_task(self.hass.services.handlers[service](FakeCall(validated)))

        self.hass.services.async_call = route

    def inventory(self):
        groups = [{**room, "group_id": gid, "member_count": int(gid in self.members),
                   "child_group_count": 0, "child_group_ids": []} for gid, room in self.rooms.items()]
        members = [{"member_id": "raw-lamp", "member_id_masked": panel.stable_mask("raw-lamp"),
                    "group_id": gid, "group_id_masked": panel.stable_mask(gid)} for gid in self.members]
        return {
            "generated_at": datetime.now().astimezone().isoformat(),
            "query_status": {"endpoints": {"ok": True, "status": 200}, "device_groups": {"ok": True, "status": 200},
                             "device_groups_complete": True, "device_groups_next_token_present": False},
            "endpoints": deepcopy(self.items), "groups": groups, "members": members,
            "counts": {"endpoints": len(self.items), "groups": len(groups), "members": len(members)},
        }

    def write(self, login, query, variables):
        args = variables["input"]
        if "friendlyName" in args:
            self.assertEqual(args["endpointId"], "raw-lamp")
            self.items[0]["name"] = args["friendlyName"]
        else:
            self.assertEqual(args["memberDeviceIds"], ["raw-lamp"])
            method = {"ADD": self.members.add, "REMOVE": self.members.remove}[args["memberDeviceIdsUpdateOperation"]]
            method(args["deviceGroupId"])
        return {"ok": True, "status": 200, "body": {}}

    async def call(self, service, data=None, **extra):
        request = Request(hass_user=SimpleNamespace(id="admin", is_admin=True, is_active=True))
        request.app = {"hass": self.hass}
        request.payload = dict(service=service, data=data or {}, **extra)
        return await View().post(request)

    async def propose(self, change):
        service = ADVISOR if change["operation"] == "rename" else EDITOR
        status, response = await self.call(service, device_change=change)
        self.assertEqual(status, 200, response)
        report = panel._load_panel_data(self.directory, {})["reports"][service]
        self.assertNotIn("raw-", json.dumps(report))
        self.assertEqual(response["report_revision"], report["revision"])
        rows = report["data"]["endpoint_rows" if service == ADVISOR else "rows"]
        actions = []
        for row in rows:
            self.assertEqual(row["device_change"], change)
            action, = row["suggested_actions"]
            self.assertEqual(action["status"], "manual_review")
            actions.append(dict(service=action["service"], data=action["data"],
                                plan_key=dict(report_key=service, file=report["file"], revision=report["revision"])))
        return actions

    async def preview(self, action):
        status, response = await self.call(**action)
        self.assertEqual(status, 200, response)
        return dict(**action, execute=True, preview_token=response["preview_token"], confirm_execute="EXECUTE")

    async def test_targeted_rename_and_external_membership_without_entity_id(self):
        action, = await self.propose(self.rename)
        self.assertEqual(action["data"], {"name": "Example Lamp", "manufacturer": "Home Assistant",
                                         "entity_id": "light.example", "expected_current_name": "Example Lamp",
                                         "new_name": "Studio Lamp"})
        confirmed = await self.preview(action)
        self.client._async_gql.assert_not_awaited()
        self.assertEqual((await self.call(**confirmed))[0], 200)
        self.assertEqual(self.items[0]["name"], "Studio Lamp")
        self.assertEqual((await self.call(**confirmed))[0], 409)
        self.items[0].update(entity_id="", ha_endpoint_id=None, manufacturer="Example")
        endpoint = {**self.endpoint, "name": "Studio Lamp"}
        for op, key in (("add", "destination"), ("remove", "source")):
            action, = await self.propose({"operation": op, "endpoint": endpoint, key: self.b})
            self.assertEqual(action["data"], {"name": "Studio Lamp", "manufacturer": "Example", "group_name": "Room B"})
            self.assertEqual((await self.call(**await self.preview(action)))[0], 200)
            self.assertEqual("raw-b" in self.members, op == "add")

    async def test_move_remove_requires_both_rooms_even_if_called_alone(self):
        add, remove = await self.propose(self.move)
        self.assertEqual([add["service"], remove["service"]], [ADD, REMOVE])
        blocked = await self.call(**await self.preview(remove))
        self.assertEqual(blocked, (409, {"ok": False, "error": "device_destination_unverified"}))
        add_ticket = await self.preview(add)
        remove_ticket = await self.preview(remove)
        self.client._async_gql.assert_not_awaited()
        self.assertEqual((await self.call(**add_ticket))[0], 200)
        self.assertEqual(self.members, {"raw-a", "raw-b"})
        self.assertEqual((await self.call(**remove_ticket))[0], 200)
        self.assertEqual(self.members, {"raw-b"})
        self.assertEqual(self.client._async_gql.await_count, 2)

    async def test_move_checks_source_after_add_and_before_preview(self):
        add, remove = await self.propose(self.move)
        ticket = await self.preview(remove)
        self.members = {"raw-b"}
        for action in (ticket, add, remove):
            self.assertEqual((await self.call(**action))[0], 409)
        self.client._async_gql.assert_not_awaited()

    async def test_replacements_and_ambiguous_aliases_do_not_match(self):
        action, = await self.propose(self.rename)
        ticket = await self.preview(action)
        self.items.append({**self.items[0], "name": "Another", "legacy_name": "Example Lamp",
                           "endpoint_id": "raw-other", "endpoint_id_masked": panel.stable_mask("raw-other")})
        self.assertEqual((await self.call(**action))[0], 409)
        self.items.pop()
        self.items[0].update(endpoint_id="raw-replacement", endpoint_id_masked=panel.stable_mask("raw-replacement"))
        for request in (action, ticket):
            self.assertEqual((await self.call(**request))[0], 409)
        self.client._async_gql.assert_not_awaited()

    async def test_changed_room_before_preview_or_execution_is_rejected(self):
        add, remove = await self.propose(self.move)
        ticket = await self.preview(add)
        self.rooms.pop("raw-b")
        self.rooms["raw-change"] = {**self.b, "group_id_masked": panel.stable_mask("raw-change")}
        for request in (add, remove, ticket):
            self.assertEqual((await self.call(**request))[0], 409)
        self.client._async_gql.assert_not_awaited()

    async def test_incomplete_inventory_or_missing_member_list_fails_closed(self):
        action, = await self.propose(self.rename)
        ticket = await self.preview(action)
        for key in ("endpoints", "groups", "members", "query_status", "counts"):
            inventory = self.inventory()
            del inventory[key]
            self.client._async_fetch_inventory_from_cloud = AsyncMock(return_value=inventory)
            self.assertEqual((await self.call(**action))[0], 409)
        inventory = self.inventory()
        inventory["groups"][0]["member_count"] = 0
        self.client._async_fetch_inventory_from_cloud = AsyncMock(return_value=inventory)
        self.assertEqual((await self.call(**ticket))[0], 409)
        inventory["query_status"]["endpoints"]["errors"] = ["raw-query-error"]
        self.assertEqual((await self.call("refresh_inventory"))[0], 200)
        report = panel._load_panel_data(self.directory, {})["reports"]["inventory"]
        self.assertFalse(report["endpoints_complete"])
        self.assertNotIn("raw-query-error", json.dumps(report))
        self.client._async_gql.assert_not_awaited()

    async def test_noops_malformed_requests_and_name_conflicts(self):
        for change in (None, {}, {**self.rename, "operation": []}, {**self.rename, "new_name": "Example  Lamp"},
                       {**self.rename, "new_name": "Room Ａ"}, {**self.rename, "new_name": "Bad\nname"},
                       {**self.rename, "endpoint": {**self.endpoint, "endpoint_id": "raw-lamp"}}, self.move):
            self.assertEqual((await self.call(ADVISOR, device_change=change))[0], 409)
        for extra in ({"data": {"other": True}}, {"group_rename": {}}, {"plan_key": {}}):
            self.assertEqual((await self.call(ADVISOR, device_change=self.rename, **extra))[0], 409)
        for change in ({**self.move, "destination": self.a},
                       {"operation": "add", "endpoint": self.endpoint, "destination": self.a},
                       {"operation": "remove", "endpoint": self.endpoint, "source": self.b}):
            self.assertEqual((await self.call(EDITOR, device_change=change))[0], 409)
        self.assertFalse(list(self.directory.iterdir()))
        action, = await self.propose(self.rename)
        ticket = await self.preview(action)
        self.items.append({"endpoint_id": "raw-other", "endpoint_id_masked": panel.stable_mask("raw-other"),
                           "name": "Other", "legacy_name": "Studio  LAMP"})
        for request in (action, ticket):
            self.assertEqual((await self.call(**request))[1]["error"], "device_name_collision")
        self.client._async_gql.assert_not_awaited()

    async def test_partial_or_failed_cloud_read_never_yields_a_ticket(self):
        self.assertEqual((await self.call("refresh_inventory"))[0], 200)
        report = panel._load_panel_data(self.directory, {})["reports"]["inventory"]
        self.assertTrue(report["endpoints_complete"])
        add, _ = await self.propose(self.move)
        for key in ("endpoints", "device_groups"):
            inventory = self.inventory()
            inventory["query_status"][key]["status"] = 206
            self.client._async_fetch_inventory_from_cloud = AsyncMock(return_value=inventory)
            self.assertEqual((await self.call(**add))[1]["error"], "device_inventory_incomplete")
        self.client._async_fetch_inventory_from_cloud = AsyncMock(side_effect=TimeoutError("unavailable"))
        for request in (add, {"service": EDITOR, "device_change": self.move}):
            self.assertEqual(await self.call(**request), (409, {"ok": False, "error": "device_inventory_incomplete"}))
        self.client._async_gql.assert_not_awaited()
