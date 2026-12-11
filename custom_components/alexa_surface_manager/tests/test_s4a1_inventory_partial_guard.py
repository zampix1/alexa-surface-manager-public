"""S4-A1: a partial Alexa group inventory must not be treated as complete.

Loads client.py in isolation (stubs for yarl/alexapy/homeassistant) and drives
async_fetch_inventory / async_delete_endpoint with a fake GraphQL layer. No real
Home Assistant or Alexa call is made. Asserts the post-fix contract: any
group-level or member-level partial-result signal raises HomeAssistantError
instead of returning a truncated inventory as complete.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _install(name: str, **attrs: object) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


class _StubHomeAssistantError(Exception):
    pass


def _load_client():
    _install("yarl", URL=type("URL", (), {}))
    _install("alexapy", AlexaAPI=type("AlexaAPI", (), {}), AlexaLogin=type("AlexaLogin", (), {}))
    _install("homeassistant")
    _install("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}))
    _install("homeassistant.exceptions", HomeAssistantError=_StubHomeAssistantError)
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_client_a1", ROOT / "client.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cm = _load_client()
HAError = cm.HomeAssistantError


def _ok_endpoints(items):
    return {"ok": True, "status": 200, "body": {"data": {"endpoints": {"items": items}}}}


def _groups(groups, *, complete=True, next_token=None):
    payload = {"deviceGroups": groups, "completeResult": complete}
    payload["paginationInfo"] = {"nextToken": next_token} if next_token else {}
    return {"ok": True, "status": 200, "body": {"data": {"listDeviceGroups": payload}}}


def _group_with_partial_members():
    return {
        "id": "group-1",
        "friendlyName": {"value": {"text": "Salotto"}},
        "childDeviceGroups": [],
        "memberDevices": {"paginationInfo": {"nextToken": "MORE"}, "items": [{"id": "endpoint-1"}]},
    }


class _FakeLogin:
    async def close(self):
        return None


class FakeClient(cm.AlexaCloudClient):
    def __init__(self, endpoints_result, groups_result):
        self.account = None
        self._er = endpoints_result
        self._gr = groups_result

    async def _async_login(self):
        return _FakeLogin()

    async def _async_gql(self, login, query, variables=None, *, retry_safe=False):
        return self._er if query == cm.ENDPOINTS_QUERY else self._gr


class InventoryPartialGuardTest(unittest.TestCase):
    def test_complete_result_false_raises(self):
        client = FakeClient(_ok_endpoints([]), _groups([], complete=False))
        with self.assertRaises(HAError):
            asyncio.run(client.async_fetch_inventory())

    def test_groups_next_token_raises(self):
        client = FakeClient(_ok_endpoints([]), _groups([], complete=True, next_token="MORE"))
        with self.assertRaises(HAError):
            asyncio.run(client.async_fetch_inventory())

    def test_member_next_token_raises(self):
        client = FakeClient(_ok_endpoints([]), _groups([_group_with_partial_members()]))
        with self.assertRaises(HAError):
            asyncio.run(client.async_fetch_inventory())

    def test_partial_message_is_bounded(self):
        client = FakeClient(_ok_endpoints([]), _groups([], complete=False))
        try:
            asyncio.run(client.async_fetch_inventory())
            self.fail("expected HomeAssistantError")
        except HAError as err:
            msg = str(err)
            self.assertIn("partial", msg.lower())
            self.assertNotIn("nextToken", msg)  # no raw token value echoed

    def test_true_complete_empty_still_returns(self):
        client = FakeClient(_ok_endpoints([]), _groups([], complete=True))
        inv = asyncio.run(client.async_fetch_inventory())
        self.assertEqual(inv["counts"]["groups"], 0)
        self.assertEqual(inv["counts"]["endpoints"], 0)

    def test_true_complete_populated_still_returns(self):
        endpoint = {"id": "endpoint-1", "friendlyName": "Lampada", "legacyAppliance": {"applianceId": "AAA#light.x"}}
        group = {"id": "group-1", "friendlyName": {"value": {"text": "Salotto"}},
                 "childDeviceGroups": [],
                 "memberDevices": {"paginationInfo": {}, "items": [{"id": "endpoint-1"}]}}
        client = FakeClient(_ok_endpoints([endpoint]), _groups([group], complete=True))
        inv = asyncio.run(client.async_fetch_inventory())
        self.assertEqual(inv["counts"]["endpoints"], 1)
        self.assertEqual(inv["counts"]["groups"], 1)


class DeleteOnPartialInventoryTest(unittest.TestCase):
    def test_delete_does_not_proceed_on_partial_inventory(self):
        calls = []

        async def _fake_static_request(method, login, path, *a, **k):
            calls.append((method, path))
            return None

        cm.AlexaAPI._static_request = _fake_static_request
        endpoint = {"id": "endpoint-1", "friendlyName": "Lampada", "legacyAppliance": {"applianceId": "AAA#light.x"}}
        client = FakeClient(_ok_endpoints([endpoint]), _groups([], complete=False))
        with self.assertRaises(HAError):
            asyncio.run(client.async_delete_endpoint(
                {"name": "Lampada"},
                expected_current_name="Lampada",
                confirm=True,
                execute=True,
                allow_multiple=False,
            ))
        self.assertEqual(calls, [], "a delete request was issued despite a partial inventory")


if __name__ == "__main__":
    unittest.main()
