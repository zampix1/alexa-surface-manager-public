"""C3: destructive/bulk mutations must require explicit caller confirm.

These tests load the real ``alexa_surface_manager`` package with lightweight stubs for the
Home Assistant / alexapy / aiohttp import surface, then capture the registered
service handlers and drive them with fake hass, client, and plan objects. No
real Home Assistant or Alexa call is made.

They assert the *safe* (post-fix) contract, so they fail (red) against the
pre-fix code and pass (green) after the fix.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
import tempfile
import types
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]          # .../custom_components/alexa_surface_manager
PKG_PARENT = ROOT.parent                              # .../custom_components


def _install(name: str, **attrs: object) -> types.ModuleType:
    module = sys.modules.get(name)
    if module is None:
        module = types.ModuleType(name)
        sys.modules[name] = module
    for key, value in attrs.items():
        setattr(module, key, value)
    # wire as attribute of parent package for `from pkg import sub`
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
    _install("homeassistant.helpers.config_validation")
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
HAError = fa.HomeAssistantError  # the stubbed exception the package actually raises


# --- fakes -----------------------------------------------------------------

class FakeConfig:
    def __init__(self, base: str) -> None:
        self._base = base

    def path(self, *parts: str) -> str:
        return str(Path(self._base, *parts))


class FakeBus:
    def __init__(self) -> None:
        self.events: list = []

    def async_fire(self, event, data=None):
        self.events.append((event, data))


class FakeServices:
    def __init__(self) -> None:
        self.handlers: dict = {}

    def async_register(self, domain, name, handler, schema=None):
        self.handlers[name] = handler


class FakeHass:
    def __init__(self, base: str) -> None:
        self.config = FakeConfig(base)
        self.bus = FakeBus()
        self.services = FakeServices()
        self.data = {fa.DOMAIN: {}}
        self._entity_registry = None
        self._device_registry = None
        self._area_registry = None

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class FakeClient(fa.AlexaCloudClient):
    def __init__(self, hass) -> None:
        super().__init__(hass)
        self.deleted_endpoints: list = []
        self.deleted_groups: list = []
        self.membership_calls: list = []
        self.fetch_calls = 0
        self.inventory = {"endpoints": [], "groups": [], "members": []}

    async def async_fetch_inventory(self):
        self.fetch_calls += 1
        return self.inventory

    async def async_delete_endpoint(self, selector, *, expected_current_name, confirm, execute, allow_multiple=False):
        self.deleted_endpoints.append({"confirm": confirm, "execute": execute})
        return {"rows": [{"ok": True}]}

    async def async_delete_group(self, selector, *, expected_current_name, confirm, execute):
        self.deleted_groups.append({"confirm": confirm, "execute": execute})
        return {"rows": [{"ok": True}]}

    async def async_update_group_membership_by_ids(self, group_id, endpoint_ids, operation, *, execute):
        self.membership_calls.append({"group_id": group_id, "operation": operation, "execute": execute})
        return {"status": "EXECUTED", "ok": True}

    async def async_write_report(self, prefix, payload, output_dir):
        return "report.json"


class DictRegistry:
    def __init__(self, **attrs) -> None:
        self.__dict__.update(attrs)


class FakeCall:
    def __init__(self, data: dict) -> None:
        self.data = data
        self.context = types.SimpleNamespace(user_id=None)


def _make() -> tuple[FakeHass, FakeClient, str, dict]:
    tmp = tempfile.TemporaryDirectory()
    config_dir = Path(tmp.name) / "config"
    config_dir.mkdir()
    hass = FakeHass(str(config_dir))
    client = FakeClient(hass)
    hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
    return hass, client, str(config_dir), {"_tmp": tmp}


def _handlers(hass: FakeHass) -> dict:
    fa._async_register_services(hass)
    return hass.services.handlers


def _write_plan(config_dir: str, name: str, payload: dict) -> str:
    path = Path(config_dir) / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return str(path)


class RepairPlanConfirmTest(unittest.TestCase):
    def _plan(self, config_dir: str) -> str:
        return _write_plan(config_dir, "build_repair_plan.json", {
            "findings": {
                "naming": [
                    {
                        "endpoint": {"name": "Old Name"},
                        "suggested_actions": [
                            {"service": fa.SERVICE_DELETE_ENDPOINT,
                             "data": {"entity_id": "light.x", "expected_current_name": "Old Name"}},
                        ],
                    }
                ]
            }
        })

    def test_execute_without_confirm_does_not_delete(self):
        hass, client, config_dir, keep = _make()
        plan_path = self._plan(config_dir)
        handler = _handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN]
        with self.assertRaises(HAError):
            asyncio.run(handler(FakeCall({"execute": True, "allow_delete": True, "plan_path": plan_path})))
        self.assertEqual(client.deleted_endpoints, [], "destructive delete ran without confirm")

    def test_execute_with_confirm_deletes(self):
        hass, client, config_dir, keep = _make()
        plan_path = self._plan(config_dir)
        handler = _handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN]
        asyncio.run(handler(FakeCall({"execute": True, "allow_delete": True, "confirm": True, "plan_path": plan_path})))
        self.assertEqual(len(client.deleted_endpoints), 1)
        self.assertTrue(client.deleted_endpoints[0]["confirm"])

    def test_dry_run_does_not_delete(self):
        hass, client, config_dir, keep = _make()
        plan_path = self._plan(config_dir)
        handler = _handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN]
        asyncio.run(handler(FakeCall({"execute": False, "allow_delete": True, "plan_path": plan_path})))
        self.assertEqual(client.deleted_endpoints, [])


class AutofixPlanConfirmTest(unittest.TestCase):
    def _plan(self, config_dir: str, plan_confirm: bool) -> str:
        return _write_plan(config_dir, "build_autofix_plan.json", {
            "safe_actions": [
                {"service": fa.SERVICE_DELETE_GROUP, "section": "groups",
                 "data": {"group_id": "g1", "expected_current_name": "Room", "confirm": plan_confirm}},
            ]
        })

    def test_plan_file_confirm_does_not_authorize(self):
        hass, client, config_dir, keep = _make()
        plan_path = self._plan(config_dir, plan_confirm=True)
        handler = _handlers(hass)[fa.SERVICE_APPLY_AUTOFIX_PLAN]
        with self.assertRaises(HAError):
            asyncio.run(handler(FakeCall({"execute": True, "allow_delete_groups": True, "plan_path": plan_path})))
        self.assertEqual(client.deleted_groups, [], "plan-file confirm authorized a destructive delete")

    def test_execute_with_caller_confirm_deletes(self):
        hass, client, config_dir, keep = _make()
        plan_path = self._plan(config_dir, plan_confirm=False)
        handler = _handlers(hass)[fa.SERVICE_APPLY_AUTOFIX_PLAN]
        asyncio.run(handler(FakeCall({"execute": True, "allow_delete_groups": True, "confirm": True, "plan_path": plan_path})))
        self.assertEqual(len(client.deleted_groups), 1)
        self.assertTrue(client.deleted_groups[0]["confirm"], "caller confirm not propagated to delete")

    def test_dry_run_does_not_delete(self):
        hass, client, config_dir, keep = _make()
        plan_path = self._plan(config_dir, plan_confirm=True)
        handler = _handlers(hass)[fa.SERVICE_APPLY_AUTOFIX_PLAN]
        asyncio.run(handler(FakeCall({"execute": False, "allow_delete_groups": True, "plan_path": plan_path})))
        self.assertEqual(client.deleted_groups, [])


class SyncRoomsConfirmTest(unittest.TestCase):
    def _setup_inventory(self, hass, client):
        hass._entity_registry = DictRegistry(entities={
            "light.a": {"area_id": "area1", "device_id": None},
            "light.b": {"area_id": "area2", "device_id": None},
        })
        hass._device_registry = DictRegistry(devices={})
        hass._area_registry = DictRegistry(areas={
            "area1": {"area_id": "area1", "name": "Salotto"},
            "area2": {"area_id": "area2", "name": "Cucina"},
        })
        client.inventory = {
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

    def test_execute_without_confirm_no_mutation(self):
        hass, client, config_dir, keep = _make()
        self._setup_inventory(hass, client)
        handler = _handlers(hass)[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS]
        with self.assertRaises(HAError):
            asyncio.run(handler(FakeCall({"execute": True})))
        self.assertEqual(client.membership_calls, [], "bulk mutation ran without confirm")
        self.assertEqual(client.fetch_calls, 0, "inventory fetched before confirm gate")

    def test_max_actions_bounds_mutations(self):
        hass, client, config_dir, keep = _make()
        self._setup_inventory(hass, client)
        handler = _handlers(hass)[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS]
        asyncio.run(handler(FakeCall({"execute": True, "confirm": True, "max_actions": 1})))
        self.assertEqual(len(client.membership_calls), 1, "max_actions did not bound bulk mutation")

    def test_dry_run_plans_but_no_mutation(self):
        hass, client, config_dir, keep = _make()
        self._setup_inventory(hass, client)
        handler = _handlers(hass)[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS]
        asyncio.run(handler(FakeCall({"execute": False})))
        self.assertEqual(client.membership_calls, [])
        report = hass.data[fa.DOMAIN]["last_room_sync"]
        self.assertEqual(report["counts"]["planned_operations"], 2)


if __name__ == "__main__":
    unittest.main()
