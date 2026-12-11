"""S4-A3: every AlexaSurfaceManager cloud mutation depends on a reliable inventory.

Audit result (regression-locked here): the five inventory-resolving mutation
helpers each call async_fetch_inventory before touching the cloud, so C2 (failed
fetch) and A1 (partial group inventory) block them. The only direct-id helper,
async_update_group_membership_by_ids, intentionally takes raw ids and is guarded
one level up by its sole caller (sync_rooms_from_ha_areas), which fetches
inventory first.

These tests spy the GraphQL/Phoenix layer and assert no mutation request is
emitted once inventory is unavailable. No real Home Assistant or Alexa call is
made; no real ids/tokens/bodies are used.
"""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import sys
import tempfile
import types
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


# --- client.py in isolation (helper-level tests) ----------------------------

def _install_flat(name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[name] = m
    return m


class _StubHAError(Exception):
    pass


def _load_client():
    _install_flat("yarl", URL=type("URL", (), {}))
    _install_flat("alexapy", AlexaAPI=type("AlexaAPI", (), {}), AlexaLogin=type("AlexaLogin", (), {}))
    _install_flat("homeassistant")
    _install_flat("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}))
    _install_flat("homeassistant.exceptions", HomeAssistantError=_StubHAError)
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_client_a3", ROOT / "client.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cm = _load_client()
HAError = cm.HomeAssistantError


class _FakeLogin:
    async def close(self):
        return None


class InventoryDownClient(cm.AlexaCloudClient):
    """Inventory always raises (C2/A1); any cloud call is recorded as a leak."""

    def __init__(self):
        self.account = None
        self.cloud_calls: list = []

    async def async_fetch_inventory(self):
        raise HAError("Alexa inventory unavailable (simulated C2/A1)")

    async def _async_login(self):
        return _FakeLogin()

    async def _async_gql(self, login, query, variables=None, *, retry_safe=False):
        self.cloud_calls.append(("gql", query.split("\n", 2)[1].strip() if "\n" in query else query))
        return {"ok": True, "status": 200, "body": {"data": {}}}


class SelfFetchingHelperTest(unittest.TestCase):
    """Each inventory-resolving mutation helper must not touch cloud when the
    inventory is unavailable."""

    def setUp(self):
        self.calls: list = []
        async def _spy(method, login, path, *a, **k):
            self.calls.append((method, path))
            return None
        cm.AlexaAPI._static_request = _spy
        self.client = InventoryDownClient()

    def _assert_blocked(self, coro):
        with self.assertRaises(HAError):
            asyncio.run(coro)
        self.assertEqual(self.client.cloud_calls, [], "a GraphQL mutation was emitted on unavailable inventory")
        self.assertEqual(self.calls, [], "a Phoenix request was emitted on unavailable inventory")

    def test_rename_endpoint_blocked(self):
        self._assert_blocked(self.client.async_rename_endpoint(
            {"name": "Old"}, "New", expected_current_name="Old", execute=True, allow_multiple=False))

    def test_rename_group_blocked(self):
        self._assert_blocked(self.client.async_rename_group(
            {"group_name": "Salotto"}, "Soggiorno", expected_current_name="Salotto", execute=True))

    def test_delete_group_blocked(self):
        self._assert_blocked(self.client.async_delete_group(
            {"group_name": "Salotto"}, expected_current_name="Salotto", confirm=True, execute=True))

    def test_update_group_membership_blocked(self):
        self._assert_blocked(self.client.async_update_group_membership(
            {"group_name": "Salotto"}, {"name": "Lampada"}, "ADD", execute=True, allow_multiple_endpoints=False))

    def test_delete_endpoint_blocked(self):
        self._assert_blocked(self.client.async_delete_endpoint(
            {"name": "Lampada"}, expected_current_name="Lampada", confirm=True, execute=True, allow_multiple=False))


class DirectIdHelperTest(unittest.TestCase):
    """async_update_group_membership_by_ids is a direct-id mutation: it does not
    fetch inventory by design (its caller does). It stays gated on execute."""

    def test_dry_run_emits_no_cloud_call(self):
        client = InventoryDownClient()  # its fetch would raise, but by_ids never calls it
        res = asyncio.run(client.async_update_group_membership_by_ids("g1", ["e1"], "ADD", execute=False))
        self.assertEqual(res["status"], "DRY_RUN")
        self.assertEqual(client.cloud_calls, [], "dry-run emitted a GraphQL mutation")

    def test_empty_ids_skipped(self):
        client = InventoryDownClient()
        res = asyncio.run(client.async_update_group_membership_by_ids("g1", [], "ADD", execute=True))
        self.assertEqual(res["status"], "SKIPPED")
        self.assertEqual(client.cloud_calls, [])


# --- sync_rooms handler: caller-level guard for the direct-id helper --------

def _install_pkg(name, **attrs):
    module = sys.modules.get(name) or types.ModuleType(name)
    for k, v in attrs.items():
        setattr(module, k, v)
    sys.modules[name] = module
    if "." in name:
        parent, _, child = name.rpartition(".")
        if sys.modules.get(parent) is not None:
            setattr(sys.modules[parent], child, module)
    return module


def _load_package():
    _install_pkg("aiohttp", web=types.ModuleType("aiohttp.web"))
    web = sys.modules["aiohttp"].web
    for attr in ("Response", "Request", "Application", "json_response", "HTTPFound"):
        setattr(web, attr, type(attr, (), {}))
    sys.modules["aiohttp.web"] = web
    _install_pkg("homeassistant.config_entries", ConfigEntry=type("ConfigEntry", (), {}))
    _install_pkg("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}), ServiceCall=type("ServiceCall", (), {}))
    _install_pkg("homeassistant.exceptions", HomeAssistantError=HAError, Unauthorized=type("Unauthorized", (Exception,), {}))
    _install_pkg("homeassistant.components")
    _install_pkg("homeassistant.components.http", HomeAssistantView=type("HomeAssistantView", (), {}))
    _install_pkg("homeassistant.helpers")
    cv = types.ModuleType("homeassistant.helpers.config_validation")
    cv.boolean = bool; cv.string = str
    cv.entity_id = str
    cv.ensure_list = lambda v: v if isinstance(v, list) else ([] if v is None else [v])
    sys.modules["homeassistant.helpers.config_validation"] = cv
    setattr(sys.modules["homeassistant.helpers"], "config_validation", cv)
    _install_pkg("homeassistant.helpers.area_registry", async_get=lambda hass: getattr(hass, "_ar", None))
    _install_pkg("homeassistant.helpers.device_registry", async_get=lambda hass: getattr(hass, "_dr", None))
    _install_pkg("homeassistant.helpers.entity_registry", async_get=lambda hass: getattr(hass, "_er", None))
    _install_pkg("homeassistant.helpers.discovery", async_load_platform=lambda *a, **k: None)
    if str(ROOT.parent) not in sys.path:
        sys.path.insert(0, str(ROOT.parent))
    return importlib.import_module("alexa_surface_manager")


fa = _load_package()


class _Cfg:
    def __init__(self, base): self._b = base
    def path(self, *p): return str(Path(self._b, *p))


class _Bus:
    def __init__(self): self.events = []
    def async_fire(self, e, d=None): self.events.append((e, d))


class _Svcs:
    def __init__(self): self.handlers = {}
    def async_register(self, dom, name, h, schema=None): self.handlers[name] = h


class _Reg:
    def __init__(self, **a): self.__dict__.update(a)


class _Hass:
    def __init__(self, base):
        self.config = _Cfg(base); self.bus = _Bus(); self.services = _Svcs()
        self.data = {fa.DOMAIN: {}}; self._er = None; self._dr = None; self._ar = None
    async def async_add_executor_job(self, fn, *a): return fn(*a)


class _SyncClient(fa.AlexaCloudClient):
    def __init__(self, hass):
        super().__init__(hass)
        self.membership_calls = []
    async def async_fetch_inventory(self):
        raise HAError("Alexa inventory unavailable (simulated)")
    async def async_update_group_membership_by_ids(self, group_id, endpoint_ids, operation, *, execute):
        self.membership_calls.append((group_id, operation))
        return {"status": "EXECUTED", "ok": True}


class _Call:
    def __init__(self, data): self.data = data


class SyncRoomsCallerGuardTest(unittest.TestCase):
    def test_inventory_failure_blocks_bulk_membership(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        cfg = Path(tmp.name) / "config"; cfg.mkdir()
        hass = _Hass(str(cfg)); client = _SyncClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        hass._er = _Reg(entities={"light.a": {"area_id": "a1", "device_id": None}})
        hass._dr = _Reg(devices={}); hass._ar = _Reg(areas={"a1": {"area_id": "a1", "name": "Salotto"}})
        fa._async_register_services(hass)
        handler = hass.services.handlers[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS]
        with self.assertRaises(HAError):
            asyncio.run(handler(_Call({"execute": True, "confirm": True})))
        self.assertEqual(client.membership_calls, [], "bulk membership ran despite unavailable inventory")


if __name__ == "__main__":
    unittest.main()
