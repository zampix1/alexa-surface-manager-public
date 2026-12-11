"""S4-A2: the Alexa endpoints inventory exposes no completeness signal.

A live read-only GraphQL probe on 2026-07-07 requested completeResult /
paginationInfo on the ``endpoints`` result type (the same fields
``listDeviceGroups`` exposes and that S4-A1 guards). The API answered HTTP 200
but with GraphQL errors and a null data payload:

    accepted=false has_errors=true has_complete_result_field=false
    has_pagination_info_field=false probe_item_count=0

while the real inventory (99 endpoints) fetched normally. Conclusion: the
endpoints type does not support completeResult/paginationInfo, so there is no
safe partial-result signal to guard on. We deliberately do NOT force unsupported
fields into the production ENDPOINTS_QUERY. These tests lock that decision in:
the endpoints query stays completeness-field-free, endpoint inventory is not
partial-guarded, and the S4-A1 group guard is preserved.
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
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_client_a2", ROOT / "client.py")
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


class EndpointCompletenessProbeTest(unittest.TestCase):
    def test_endpoints_query_has_no_completeness_fields(self):
        # Probe (2026-07-07) confirmed the endpoints type rejects these fields;
        # keep them out of the production query so a fetch never fails on them.
        self.assertNotIn("completeResult", cm.ENDPOINTS_QUERY)
        self.assertNotIn("paginationInfo", cm.ENDPOINTS_QUERY)

    def test_populated_endpoints_return_without_endpoint_partial_guard(self):
        # No completeness signal for endpoints -> a large endpoint set with a
        # complete group inventory returns normally (endpoints are not guarded).
        endpoints = [{"id": f"endpoint-{i}", "friendlyName": f"E{i}",
                      "legacyAppliance": {"applianceId": f"AAA#light.x{i}"}} for i in range(99)]
        client = FakeClient(_ok_endpoints(endpoints), _groups([], complete=True))
        inv = asyncio.run(client.async_fetch_inventory())
        self.assertEqual(inv["counts"]["endpoints"], 99)

    def test_group_partial_guard_still_active(self):
        # S4-A1 is preserved: a partial group inventory still raises.
        client = FakeClient(_ok_endpoints([]), _groups([], complete=False))
        with self.assertRaises(HAError):
            asyncio.run(client.async_fetch_inventory())


if __name__ == "__main__":
    unittest.main()
