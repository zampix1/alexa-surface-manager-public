"""C2: an Alexa inventory fetch failure must not look like an empty inventory.

Loads client.py in isolation (stubs for yarl/alexapy/homeassistant) and drives
async_fetch_inventory / async_delete_endpoint with a fake GraphQL layer. No real
Home Assistant or Alexa call is made.

Asserts the safe (post-fix) contract, so it fails (red) on the pre-fix code
(which returns an empty inventory on failure) and passes (green) after the fix.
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
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_client_c2", ROOT / "client.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cm = _load_client()
HAError = cm.HomeAssistantError


def _ok_endpoints(items):
    return {"ok": True, "status": 200, "body": {"data": {"endpoints": {"items": items}}}}


def _ok_groups(groups):
    return {"ok": True, "status": 200,
            "body": {"data": {"listDeviceGroups": {"deviceGroups": groups, "completeResult": True, "paginationInfo": {}}}}}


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


class InventoryFailureTest(unittest.TestCase):
    def test_http_failure_raises_not_empty(self):
        client = FakeClient({"ok": False, "status": 500, "body": None}, _ok_groups([]))
        with self.assertRaises(HAError):
            asyncio.run(client.async_fetch_inventory())

    def test_groups_failure_raises(self):
        client = FakeClient(_ok_endpoints([]), {"ok": False, "status": None, "body": None})
        with self.assertRaises(HAError):
            asyncio.run(client.async_fetch_inventory())

    def test_graphql_errors_raise(self):
        errored = {"ok": True, "status": 200, "body": {"errors": [{"message": "THROTTLED for user@example.com"}], "data": None}}
        client = FakeClient(errored, _ok_groups([]))
        with self.assertRaises(HAError):
            asyncio.run(client.async_fetch_inventory())

    def test_error_message_is_sanitized(self):
        errored = {"ok": True, "status": 200,
                   "body": {"errors": [{"message": "secret token abcd1234 for user@example.com endpoint AAA#light.x"}], "data": None}}
        client = FakeClient(errored, _ok_groups([]))
        try:
            asyncio.run(client.async_fetch_inventory())
            self.fail("expected HomeAssistantError")
        except HAError as err:
            msg = str(err)
            self.assertIn("unavailable", msg.lower())
            for leak in ("abcd1234", "user@example.com", "AAA#light.x", "THROTTLED"):
                self.assertNotIn(leak, msg, f"error message leaked {leak!r}")

    def test_true_empty_inventory_still_returned(self):
        client = FakeClient(_ok_endpoints([]), _ok_groups([]))
        inv = asyncio.run(client.async_fetch_inventory())
        self.assertEqual(inv["counts"]["endpoints"], 0)
        self.assertEqual(inv["counts"]["groups"], 0)
        self.assertEqual(inv["endpoints"], [])
        self.assertTrue(inv["query_status"]["endpoints"]["ok"])

    def test_successful_inventory_returns_data(self):
        endpoint = {"id": "endpoint-1", "friendlyName": "Lampada", "legacyAppliance": {"applianceId": "AAA#light.x"}}
        group = {"id": "group-1", "name": "Salotto", "childDeviceGroups": [],
                 "memberDevices": {"items": [{"id": "endpoint-1"}]}}
        client = FakeClient(_ok_endpoints([endpoint]), _ok_groups([group]))
        inv = asyncio.run(client.async_fetch_inventory())
        self.assertEqual(inv["counts"]["endpoints"], 1)
        self.assertEqual(inv["counts"]["groups"], 1)


class DeleteEndpointOnFailedInventoryTest(unittest.TestCase):
    def test_delete_does_not_treat_failure_as_missing_endpoint(self):
        calls = []

        async def _fake_static_request(method, login, path, *a, **k):
            calls.append((method, path))
            return None

        cm.AlexaAPI._static_request = _fake_static_request
        client = FakeClient({"ok": False, "status": 502, "body": None}, {"ok": False, "status": 502, "body": None})
        try:
            asyncio.run(client.async_delete_endpoint(
                {"name": "Lampada"},
                expected_current_name="Lampada",
                confirm=True,
                execute=True,
                allow_multiple=False,
            ))
            self.fail("expected HomeAssistantError")
        except HAError as err:
            self.assertIn("unavailable", str(err).lower(),
                          "delete misreported a failed fetch instead of inventory-unavailable")
        self.assertEqual(calls, [], "a delete request was issued despite an unavailable inventory")


if __name__ == "__main__":
    unittest.main()
