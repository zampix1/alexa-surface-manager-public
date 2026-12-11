"""S5-A: inventory/session read-only handlers extracted to a domain module.

Reuses the C3 test bootstrap (HA/alexapy/aiohttp stubs, fakes) and verifies
the extracted cluster is registered via functools.partial to module-level
functions, with unchanged behavior and no mutation.
"""

from __future__ import annotations

import asyncio
import functools
import importlib
import unittest
from pathlib import Path

from test_c3_confirm_gating import FakeCall, FakeClient, _make, fa

inv_mod = importlib.import_module("alexa_surface_manager.service_handlers_inventory")


class SessionClient(FakeClient):
    def __init__(self, hass, *, fail: bool = False) -> None:
        super().__init__(hass)
        self.inventory = {
            "generated_at": "2026-07-10T00:00:00",
            "query_status": {"endpoints": 200, "groups": 200},
            "counts": {"endpoints": 0, "groups": 0, "members": 0},
            "endpoints": [],
            "groups": [],
            "members": [],
        }
        self._fail = fail
        self.written: list = []

    async def async_check_session(self):
        if self._fail:
            raise RuntimeError("boom")
        return {"generated_at": "x", "status": "ok", "ok": True, "counts": {"endpoints": 0, "errors": 0}}

    async def async_write_report(self, prefix, payload, output_dir):
        self.written.append((prefix, payload, output_dir))
        return f"{prefix}.json"


def _register(hass):
    fa._async_register_services(hass)
    return hass.services.handlers


class S5AInventoryHandlerTest(unittest.TestCase):
    def test_module_imports_clean(self) -> None:
        self.assertTrue(callable(inv_mod.refresh_inventory))
        self.assertTrue(callable(inv_mod.check_alexa_session))

    def test_handlers_not_nested_in_init(self) -> None:
        src = (Path(fa.__file__)).read_text(encoding="utf-8")
        self.assertNotIn("    async def refresh_inventory(call", src)
        self.assertNotIn("    async def check_alexa_session(call", src)

    def test_registration_binds_partials_to_module_handlers(self) -> None:
        hass, _client, _cfg, keep = _make()
        handlers = _register(hass)
        self.assertEqual(len(handlers), 60)
        for name, fn in (
            (fa.SERVICE_REFRESH_INVENTORY, inv_mod.refresh_inventory),
            (fa.SERVICE_CHECK_ALEXA_SESSION, inv_mod.check_alexa_session),
        ):
            h = handlers[name].__wrapped__
            self.assertIsInstance(h, functools.partial)
            self.assertIs(h.func, fn)
            self.assertIs(h.args[0], hass)

    def test_refresh_inventory_output_preserved_no_mutation(self) -> None:
        hass, _c, _cfg, keep = _make()
        client = SessionClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        handler = _register(hass)[fa.SERVICE_REFRESH_INVENTORY]
        asyncio.run(handler(FakeCall({})))
        self.assertEqual(hass.data[fa.DOMAIN]["last_inventory"]["counts"], client.inventory["counts"])
        self.assertEqual(client.written[0][0], "inventory")
        self.assertEqual(hass.bus.events[-1][1]["service"], fa.SERVICE_REFRESH_INVENTORY)
        self.assertEqual(client.deleted_endpoints, [])
        self.assertEqual(client.deleted_groups, [])
        self.assertEqual(client.membership_calls, [])

    def test_check_session_success_and_failure(self) -> None:
        hass, _c, _cfg, keep = _make()
        ok = SessionClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = ok
        h = _register(hass)[fa.SERVICE_CHECK_ALEXA_SESSION]
        asyncio.run(h(FakeCall({})))
        self.assertEqual(ok.written[-1][0], fa.SERVICE_CHECK_ALEXA_SESSION)
        self.assertEqual(hass.data[fa.DOMAIN]["last_check_alexa_session"]["ok"], True)

        hass2, _c2, _cfg2, keep2 = _make()
        bad = SessionClient(hass2, fail=True)
        hass2.data[fa.DOMAIN][fa.DATA_CLIENT] = bad
        hb = _register(hass2)[fa.SERVICE_CHECK_ALEXA_SESSION]
        asyncio.run(hb(FakeCall({})))
        rep = hass2.data[fa.DOMAIN]["last_check_alexa_session"]
        self.assertEqual(rep["status"], "error")
        self.assertEqual(rep["ok"], False)
        self.assertEqual(rep["error"], "boom")


if __name__ == "__main__":
    unittest.main()
