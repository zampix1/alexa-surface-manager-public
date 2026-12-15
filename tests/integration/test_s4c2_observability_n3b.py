"""N3b: extend loud-failure observability to policy-apply and room-sync.

Directly unit-tests the generalized ``_observe_apply_result`` guard (which now
treats both ``failed`` and ``errors`` counts as failure) and drives the real
``sync_rooms_from_ha_areas`` handler through a total-failure execute to prove it
raises instead of returning a silent success. Stubs stand in for the Home
Assistant / alexapy import surface; no real HA or Alexa call is made.
"""

from __future__ import annotations

import asyncio
import importlib
import sys
import tempfile
import types
from pathlib import Path
import unittest

from asm_test_paths import COMPONENT as ROOT

PKG_PARENT = ROOT.parent


def _install(name: str, **attrs: object) -> types.ModuleType:
    module = sys.modules.get(name)
    if module is None:
        module = types.ModuleType(name)
        sys.modules[name] = module
    for key, value in attrs.items():
        setattr(module, key, value)
    if "." in name:
        parent_name, _, child = name.rpartition(".")
        parent = sys.modules.get(parent_name)
        if parent is not None:
            setattr(parent, child, module)
    return module


class _StubHomeAssistantError(Exception):
    pass


class _StubUnauthorized(Exception):
    pass


def _install_stubs() -> None:
    _install("yarl", URL=type("URL", (), {}))
    _install("alexapy", AlexaAPI=type("AlexaAPI", (), {}), AlexaLogin=type("AlexaLogin", (), {}))
    web = types.ModuleType("aiohttp.web")
    for attr in ("Response", "Request", "Application", "json_response", "HTTPFound"):
        setattr(web, attr, type(attr, (), {}))
    _install("aiohttp", web=web)
    sys.modules["aiohttp.web"] = web
    _install("homeassistant")
    _install("homeassistant.config_entries", ConfigEntry=type("ConfigEntry", (), {}))
    _install("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}), ServiceCall=type("ServiceCall", (), {}))
    _install("homeassistant.exceptions", HomeAssistantError=_StubHomeAssistantError, Unauthorized=_StubUnauthorized)
    _install("homeassistant.components")
    _install("homeassistant.components.http", HomeAssistantView=type("HomeAssistantView", (), {}))
    _install("homeassistant.helpers")
    cv = types.ModuleType("homeassistant.helpers.config_validation")
    cv.boolean = bool
    cv.string = str
    cv.entity_id = str
    cv.ensure_list = lambda value: value if isinstance(value, list) else ([] if value is None else [value])
    sys.modules["homeassistant.helpers.config_validation"] = cv
    setattr(sys.modules["homeassistant.helpers"], "config_validation", cv)
    _install("homeassistant.helpers.area_registry", async_get=lambda hass: getattr(hass, "_area_registry", None))
    _install("homeassistant.helpers.device_registry", async_get=lambda hass: getattr(hass, "_device_registry", None))
    _install("homeassistant.helpers.entity_registry", async_get=lambda hass: getattr(hass, "_entity_registry", None))
    _install("homeassistant.helpers.discovery", async_load_platform=lambda *a, **k: None)


_install_stubs()
if str(PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(PKG_PARENT))
fa = importlib.import_module("alexa_surface_manager")
HAError = fa.HomeAssistantError
LOGGER_NAME = fa.__name__


class ObserveApplyResultUnitTest(unittest.TestCase):
    """The generalized guard: failure = failed + errors, gated by execute+applied."""

    def _observe(self, **counts):
        fa._observe_apply_result("svc", counts.pop("execute", True), counts, "report.json")

    def test_errors_only_total_failure_raises(self):
        with self.assertRaises(HAError):
            self._observe(applied=0, errors=2)

    def test_failed_only_total_failure_raises(self):
        with self.assertRaises(HAError):
            self._observe(applied=0, failed=3)

    def test_partial_failure_warns_not_raises(self):
        with self.assertLogs(LOGGER_NAME, level="WARNING"):
            self._observe(applied=1, errors=1)  # must not raise

    def test_confirm_gate_shape_does_not_raise(self):
        # blocked-by-confirm: applied=0 but no failed/errors -> stays quiet
        self._observe(applied=0, blocked=1, errors=0, failed=0)

    def test_success_does_not_raise(self):
        self._observe(applied=1, errors=0, failed=0)

    def test_dry_run_never_raises(self):
        self._observe(execute=False, applied=0, errors=5)


# --- sync_rooms handler total-failure ---------------------------------------

class FakeConfig:
    def __init__(self, base): self._base = base
    def path(self, *parts): return str(Path(self._base, *parts))


class FakeBus:
    def __init__(self): self.events = []
    def async_fire(self, event, data=None): self.events.append((event, data))


class FakeServices:
    def __init__(self): self.handlers = {}
    def async_register(self, domain, name, handler, schema=None): self.handlers[name] = handler


class DictRegistry:
    def __init__(self, **attrs): self.__dict__.update(attrs)


class FakeHass:
    def __init__(self, base):
        self.config = FakeConfig(base)
        self.bus = FakeBus()
        self.services = FakeServices()
        self.data = {fa.DOMAIN: {}}
        self._entity_registry = None
        self._device_registry = None
        self._area_registry = None

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class FailingSyncClient(fa.AlexaCloudClient):
    def __init__(self, hass):
        super().__init__(hass)
        self.membership_calls = []
        self.inventory = {
            "endpoints": [
                {"entity_id": "light.a", "endpoint_id": "e1", "manufacturer": "", "name": "A"},
                {"entity_id": "light.b", "endpoint_id": "e2", "manufacturer": "", "name": "B"},
            ],
            "groups": [
                {"name": "Salotto", "group_id": "g1", "group_id_masked": "gm1"},
                {"name": "Cucina", "group_id": "g2", "group_id_masked": "gm2"},
            ],
            "members": [],
        }

    async def async_fetch_inventory(self):
        return self.inventory

    async def async_update_group_membership_by_ids(self, group_id, endpoint_ids, operation, *, execute):
        self.membership_calls.append({"group_id": group_id, "operation": operation})
        return {"status": "EXECUTED", "ok": False}  # every bulk op fails


class FakeCall:
    def __init__(self, data):
        self.data = data
        self.context = types.SimpleNamespace(user_id=None)


class SyncRoomsObservabilityTest(unittest.TestCase):
    def _make(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config_dir = Path(tmp.name) / "config"
        config_dir.mkdir()
        hass = FakeHass(str(config_dir))
        client = FailingSyncClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        hass._entity_registry = DictRegistry(entities={
            "light.a": {"area_id": "area1", "device_id": None},
            "light.b": {"area_id": "area2", "device_id": None},
        })
        hass._device_registry = DictRegistry(devices={})
        hass._area_registry = DictRegistry(areas={
            "area1": {"area_id": "area1", "name": "Salotto"},
            "area2": {"area_id": "area2", "name": "Cucina"},
        })
        fa._async_register_services(hass)
        return hass, client

    def test_all_bulk_ops_fail_raises(self):
        hass, client = self._make()
        handler = hass.services.handlers[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS]
        with self.assertRaises(HAError):
            asyncio.run(handler(FakeCall({"execute": True, "confirm": True})))
        self.assertTrue(client.membership_calls, "bulk ops should have been attempted")

    def test_dry_run_does_not_raise(self):
        hass, client = self._make()
        handler = hass.services.handlers[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS]
        asyncio.run(handler(FakeCall({"execute": False})))
        self.assertEqual(client.membership_calls, [])


if __name__ == "__main__":
    unittest.main()
