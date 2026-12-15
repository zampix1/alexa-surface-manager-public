"""N3a: critical apply services must fail loudly, not silently succeed.

Loads the real ``alexa_surface_manager`` package with lightweight stubs for the Home
Assistant / alexapy / aiohttp import surface, captures the registered service
handlers, and drives them with fake hass/client/plan objects. No real Home
Assistant or Alexa call is made.

Asserts the post-fix contract: an ``execute`` apply whose actions all fail
raises ``HomeAssistantError`` and logs the failure (bounded, no secrets), while
dry-run and successful/partial paths keep their prior behavior.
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
    """Delete endpoint returns a configurable ok flag per call (FIFO)."""

    def __init__(self, hass, delete_ok=None) -> None:
        super().__init__(hass)
        self._delete_ok = list(delete_ok if delete_ok is not None else [True])
        self.written_reports: list = []

    async def async_fetch_inventory(self):
        return {"endpoints": [], "groups": [], "members": []}

    async def async_delete_endpoint(self, selector, *, expected_current_name, confirm, execute, allow_multiple=False):
        ok = self._delete_ok.pop(0) if self._delete_ok else True
        return {"rows": [{"ok": ok}]}

    async def async_write_report(self, prefix, payload, output_dir):
        self.written_reports.append((prefix, payload))
        return f"{prefix}.json"


class FakeCall:
    def __init__(self, data: dict) -> None:
        self.data = data
        self.context = types.SimpleNamespace(user_id=None)


def _make():
    tmp = tempfile.TemporaryDirectory()
    config_dir = Path(tmp.name) / "config"
    config_dir.mkdir()
    hass = FakeHass(str(config_dir))
    return hass, config_dir, tmp


def _handlers(hass):
    fa._async_register_services(hass)
    return hass.services.handlers


def _repair_plan(config_dir, n_actions: int) -> str:
    actions = [
        {"service": fa.SERVICE_DELETE_ENDPOINT,
         "data": {"entity_id": f"light.x{i}", "expected_current_name": "Old Name"}}
        for i in range(n_actions)
    ]
    path = Path(config_dir) / "build_repair_plan.json"
    path.write_text(json.dumps({"findings": {"naming": [{"endpoint": {"name": "Old Name"},
                                                          "suggested_actions": actions}]}}), encoding="utf-8")
    return str(path)


class RepairPlanObservabilityTest(unittest.TestCase):
    def _run(self, delete_ok, call_data, keep):
        hass, config_dir, tmp = _make()
        keep.append(tmp)
        client = FakeClient(hass, delete_ok=delete_ok)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        plan_path = _repair_plan(config_dir, n_actions=len(delete_ok))
        handler = _handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN]
        call = FakeCall({"allow_delete": True, "plan_path": plan_path, **call_data})
        return hass, client, lambda: asyncio.run(handler(call))

    def test_total_failure_raises_and_logs(self):
        keep: list = []
        hass, client, run = self._run([False], {"execute": True, "confirm": True}, keep)
        with self.assertLogs(LOGGER_NAME, level="ERROR") as cm:
            with self.assertRaises(HAError):
                run()
        # a failure log record exists, bounded and free of secrets
        joined = "\n".join(cm.output)
        self.assertIn(fa.SERVICE_APPLY_REPAIR_PLAN, joined)
        for leak in ("eyJ", "@", "light.x0", "Bearer", "cookie", ".storage"):
            self.assertNotIn(leak, joined, f"log leaked sensitive fragment: {leak!r}")

    def test_partial_failure_does_not_raise(self):
        keep: list = []
        hass, client, run = self._run([True, False], {"execute": True, "confirm": True}, keep)
        run()  # must not raise: one action applied, one failed
        report = hass.data[fa.DOMAIN]["last_apply_repair_plan"]
        self.assertEqual(report["counts"]["applied"], 1)
        self.assertEqual(report["counts"]["failed"], 1)

    def test_full_success_does_not_raise(self):
        keep: list = []
        hass, client, run = self._run([True], {"execute": True, "confirm": True}, keep)
        run()
        report = hass.data[fa.DOMAIN]["last_apply_repair_plan"]
        self.assertEqual(report["counts"]["applied"], 1)
        self.assertEqual(report["counts"]["failed"], 0)

    def test_dry_run_does_not_raise(self):
        keep: list = []
        hass, client, run = self._run([False], {"execute": False}, keep)
        run()  # dry-run never executes, so never raises
        report = hass.data[fa.DOMAIN]["last_apply_repair_plan"]
        self.assertEqual(report["counts"]["applied"], 0)


class ModuleLoggerTest(unittest.TestCase):
    def test_module_logger_exists(self):
        self.assertTrue(hasattr(fa, "_LOGGER"))


if __name__ == "__main__":
    unittest.main()
