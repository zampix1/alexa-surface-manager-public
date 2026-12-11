"""B1a: config entry unload and diagnostics listener cleanup.

These tests load the real ``alexa_surface_manager`` package and the real
``diagnostics_coordinator`` module with lightweight Home Assistant stubs.
They verify the minimal lifecycle contract only:

- config entry unload forwards platform unload for ``sensor`` and
  ``binary_sensor``
- unload returns the platform unload result
- unload preserves global service/panel singleton flags
- the diagnostics coordinator stores the EVENT_REPORT unsubscribe callback
- coordinator shutdown removes the listener exactly once and is idempotent

No real Home Assistant or Alexa call is made.
"""

from __future__ import annotations

import asyncio
import importlib
import sys
import tempfile
import types
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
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


class _StubDataUpdateCoordinator:
    def __init__(self, hass, logger, name, update_method, update_interval=None) -> None:
        self.hass = hass
        self.logger = logger
        self.name = name
        self.update_method = update_method
        self.update_interval = update_interval
        self.data = None

    async def async_refresh(self) -> None:
        self.data = await self.update_method()

    async def async_request_refresh(self) -> None:
        await self.async_refresh()


def _install_stubs() -> None:
    vol = types.ModuleType("voluptuous")

    class _Schema:
        def __init__(self, schema, extra=None) -> None:
            self.schema = schema
            self.extra = extra

        def __call__(self, value):
            return value

    vol.Schema = _Schema
    vol.Optional = lambda key, default=None: key
    vol.Required = lambda key, default=None: key
    vol.All = lambda *validators: validators[0] if validators else None
    vol.Coerce = lambda typ: typ
    vol.ALLOW_EXTRA = object()
    sys.modules["voluptuous"] = vol

    _install("yarl", URL=type("URL", (), {}))
    _install("alexapy", AlexaAPI=type("AlexaAPI", (), {}), AlexaLogin=type("AlexaLogin", (), {}))

    web = types.ModuleType("aiohttp.web")
    for attr in ("Response", "Request", "Application", "json_response", "HTTPFound"):
        setattr(web, attr, type(attr, (), {}))
    _install("aiohttp", web=web)
    sys.modules["aiohttp.web"] = web

    _install("homeassistant")
    _install("homeassistant.components")
    _install("homeassistant.components.http", HomeAssistantView=type("HomeAssistantView", (), {}))
    _install("homeassistant.config_entries", ConfigEntry=type("ConfigEntry", (), {}))

    def _callback(func):
        return func

    _install(
        "homeassistant.core",
        HomeAssistant=type("HomeAssistant", (), {}),
        ServiceCall=type("ServiceCall", (), {}),
        callback=_callback,
    )
    _install("homeassistant.exceptions", HomeAssistantError=_StubHomeAssistantError, Unauthorized=_StubUnauthorized)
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
    _install(
        "homeassistant.helpers.update_coordinator",
        DataUpdateCoordinator=_StubDataUpdateCoordinator,
        CoordinatorEntity=type("CoordinatorEntity", (), {}),
    )


_install_stubs()
if str(PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(PKG_PARENT))

fa = importlib.import_module("alexa_surface_manager")
diag = importlib.import_module("alexa_surface_manager.diagnostics_coordinator")


class FakeConfig:
    def __init__(self, base: str) -> None:
        self._base = base

    def path(self, *parts: str) -> str:
        return str(Path(self._base, *parts))


class FakeBus:
    def __init__(self) -> None:
        self.listeners: list[tuple[str, object]] = []
        self.remove_calls = 0

    def async_listen(self, event: str, handler):
        self.listeners.append((event, handler))

        def _remove() -> None:
            self.remove_calls += 1

        return _remove


class FakeServices:
    def __init__(self) -> None:
        self.removed: list[tuple[str, str]] = []

    def async_remove(self, domain: str, service: str) -> None:
        self.removed.append((domain, service))


class FakeConfigEntries:
    def __init__(self, unload_result: bool) -> None:
        self.unload_result = unload_result
        self.calls: list[tuple[object, list[str]]] = []

    async def async_unload_platforms(self, entry, platforms) -> bool:
        self.calls.append((entry, list(platforms)))
        return self.unload_result


class FakeHass:
    def __init__(self, base: str, *, unload_result: bool = True) -> None:
        self.config = FakeConfig(base)
        self.bus = FakeBus()
        self.services = FakeServices()
        self.config_entries = FakeConfigEntries(unload_result)
        self.data = {
            fa.DOMAIN: {
                fa.DATA_SERVICES_REGISTERED: True,
                fa.DATA_PANEL_REGISTERED: True,
            }
        }

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class FakeEntry:
    pass


class ConfigEntryUnloadTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addAsyncCleanup(self._cleanup_tempdir)

    async def _cleanup_tempdir(self) -> None:
        self.tempdir.cleanup()

    def _make_hass(self, *, unload_result: bool = True) -> FakeHass:
        config_dir = Path(self.tempdir.name) / "config"
        config_dir.mkdir(exist_ok=True)
        return FakeHass(str(config_dir), unload_result=unload_result)

    async def test_async_unload_entry_exists(self) -> None:
        self.assertTrue(callable(getattr(fa, "async_unload_entry", None)))

    async def test_async_unload_entry_unloads_platforms_and_returns_true(self) -> None:
        hass = self._make_hass(unload_result=True)
        entry = FakeEntry()
        result = await fa.async_unload_entry(hass, entry)
        self.assertTrue(result)
        self.assertEqual(hass.config_entries.calls, [(entry, ["sensor", "binary_sensor"])])

    async def test_async_unload_entry_returns_false_when_platform_unload_fails(self) -> None:
        hass = self._make_hass(unload_result=False)
        entry = FakeEntry()
        result = await fa.async_unload_entry(hass, entry)
        self.assertFalse(result)
        self.assertEqual(hass.config_entries.calls, [(entry, ["sensor", "binary_sensor"])])

    async def test_async_unload_entry_preserves_global_singleton_flags_and_services(self) -> None:
        hass = self._make_hass(unload_result=True)
        entry = FakeEntry()
        result = await fa.async_unload_entry(hass, entry)
        self.assertTrue(result)
        self.assertTrue(hass.data[fa.DOMAIN][fa.DATA_SERVICES_REGISTERED])
        self.assertTrue(hass.data[fa.DOMAIN][fa.DATA_PANEL_REGISTERED])
        self.assertEqual(hass.services.removed, [])

    async def test_async_unload_entry_shuts_down_coordinator_when_present(self) -> None:
        hass = self._make_hass(unload_result=True)
        coordinator = await diag.async_get_diagnostics_coordinator(hass)
        self.assertEqual(hass.bus.remove_calls, 0)
        result = await fa.async_unload_entry(hass, FakeEntry())
        self.assertTrue(result)
        # B1b: a shut-down coordinator is popped so reload builds a fresh one.
        self.assertNotIn(diag.DATA_DIAGNOSTICS_COORDINATOR, hass.data[fa.DOMAIN])
        self.assertEqual(hass.bus.remove_calls, 1)

    async def test_async_unload_entry_does_not_shutdown_coordinator_on_platform_failure(self) -> None:
        hass = self._make_hass(unload_result=False)
        await diag.async_get_diagnostics_coordinator(hass)
        result = await fa.async_unload_entry(hass, FakeEntry())
        self.assertFalse(result)
        self.assertEqual(hass.bus.remove_calls, 0)


class DiagnosticsCoordinatorShutdownTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addAsyncCleanup(self._cleanup_tempdir)

    async def _cleanup_tempdir(self) -> None:
        self.tempdir.cleanup()

    def _make_hass(self) -> FakeHass:
        config_dir = Path(self.tempdir.name) / "config"
        config_dir.mkdir(exist_ok=True)
        return FakeHass(str(config_dir))

    async def test_coordinator_stores_event_report_listener_remover(self) -> None:
        hass = self._make_hass()
        coordinator = await diag.async_get_diagnostics_coordinator(hass)
        self.assertEqual(hass.bus.listeners[0][0], fa.EVENT_REPORT)
        self.assertTrue(callable(getattr(coordinator, diag.LISTENER_REMOVE_ATTR, None)))

    async def test_shutdown_calls_remover_once(self) -> None:
        hass = self._make_hass()
        await diag.async_get_diagnostics_coordinator(hass)
        await diag.async_shutdown_diagnostics_coordinator(hass)
        self.assertEqual(hass.bus.remove_calls, 1)

    async def test_shutdown_is_idempotent(self) -> None:
        hass = self._make_hass()
        await diag.async_get_diagnostics_coordinator(hass)
        await diag.async_shutdown_diagnostics_coordinator(hass)
        await diag.async_shutdown_diagnostics_coordinator(hass)
        self.assertEqual(hass.bus.remove_calls, 1)


if __name__ == "__main__":
    unittest.main()
