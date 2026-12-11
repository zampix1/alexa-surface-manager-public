"""B3b: YAML import flow + duplicate-mode guard (no auto-migration)."""

from __future__ import annotations

import asyncio
import importlib
import sys
import types
import unittest

from test_s4b1a_config_entry_unload import fa  # installs stubs + package

# Augment the config_entries stub with the flow bases config_flow.py needs.
_ce = sys.modules["homeassistant.config_entries"]


class _AbortFlow(Exception):
    pass


class _ConfigFlow:
    def __init_subclass__(cls, **kwargs):  # swallow domain=...
        return None

    def __init__(self):
        self._unique = None
        self._existing = False

    async def async_set_unique_id(self, uid):
        self._unique = uid

    def _abort_if_unique_id_configured(self):
        if self._existing:
            raise _AbortFlow("already_configured")

    def async_create_entry(self, *, title, data=None, options=None):
        return {"type": "create_entry", "title": title, "data": data or {}, "options": options or {}}

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}


_ce.ConfigFlow = _ConfigFlow
_ce.OptionsFlow = type("OptionsFlow", (), {})
_ce.FlowResult = dict

_vol = sys.modules["voluptuous"]
for _name in ("In", "Range", "Any", "Length"):
    if not hasattr(_vol, _name):
        setattr(_vol, _name, lambda *a, **k: (lambda v: v))

cf = importlib.import_module("alexa_surface_manager.config_flow")
C = fa  # constants live on the package namespace where re-exported; use module consts otherwise
DOMAIN = cf.DOMAIN


def _flow(existing=False):
    f = cf.AlexaSurfaceManagerConfigFlow()
    f._existing = existing
    return f


class ImportFlowTest(unittest.TestCase):
    def test_async_step_import_exists(self):
        self.assertTrue(callable(getattr(cf.AlexaSurfaceManagerConfigFlow, "async_step_import", None)))

    def test_import_maps_data_and_options(self):
        res = asyncio.run(_flow().async_step_import({
            "account": "acct-label",
            "output_dir": "reports_dir",
            "room_name_map": {"Camera da letto": "Camera"},
        }))
        self.assertEqual(res["type"], "create_entry")
        self.assertEqual(res["data"], {"account": "acct-label"})
        self.assertEqual(res["options"]["output_dir"], "reports_dir")
        self.assertEqual(res["options"]["room_name_map"], {"Camera da letto": "Camera"})

    def test_import_preserves_defaults_when_missing(self):
        res = asyncio.run(_flow().async_step_import({}))
        self.assertEqual(res["data"], {"account": ""})
        self.assertEqual(res["options"]["output_dir"], cf.DEFAULT_OUTPUT_DIR)
        self.assertEqual(res["options"]["room_name_map"], {})

    def test_import_aborts_if_already_configured(self):
        with self.assertRaises(_AbortFlow):
            asyncio.run(_flow(existing=True).async_step_import({}))


# --- async_setup duplicate-mode guard ---------------------------------------

class _Services:
    def __init__(self):
        self.registered = []
        self.removed = []

    def async_register(self, domain, service, handler, schema=None, **kw):
        self.registered.append(service)

    def async_remove(self, domain, service):
        self.removed.append(service)


class _Bus:
    def async_listen(self, *a, **k):
        return lambda: None


class _GuardHass:
    def __init__(self, entries, data=None):
        self.data = data if data is not None else {}
        self.services = _Services()
        self.bus = _Bus()
        self.config = types.SimpleNamespace(path=lambda *p: "/tmp/cfg")
        self.config_entries = types.SimpleNamespace(async_entries=lambda domain: entries)

    def async_create_task(self, coro):
        return None


class DuplicateGuardTest(unittest.TestCase):
    def setUp(self):
        self._panel = fa.async_register_panel_views
        fa.async_register_panel_views = lambda hass: None

    def tearDown(self):
        fa.async_register_panel_views = self._panel

    def test_skips_legacy_when_entry_exists(self):
        hass = _GuardHass(entries=[object()])
        ok = asyncio.run(fa.async_setup(hass, {DOMAIN: {"output_dir": "x"}}))
        self.assertTrue(ok)
        self.assertNotIn(DOMAIN, hass.data)  # no legacy data written
        self.assertEqual(hass.services.registered, [])

    def test_guard_preserves_flags_and_services(self):
        pre = {DOMAIN: {fa.DATA_SERVICES_REGISTERED: True, fa.DATA_PANEL_REGISTERED: True}}
        hass = _GuardHass(entries=[object()], data=pre)
        ok = asyncio.run(fa.async_setup(hass, {DOMAIN: {}}))
        self.assertTrue(ok)
        self.assertIs(hass.data[DOMAIN][fa.DATA_SERVICES_REGISTERED], True)
        self.assertIs(hass.data[DOMAIN][fa.DATA_PANEL_REGISTERED], True)
        self.assertEqual(hass.services.removed, [])

    def test_legacy_runs_when_no_entry(self):
        hass = _GuardHass(entries=[])
        ok = asyncio.run(fa.async_setup(hass, {DOMAIN: {"output_dir": "x"}}))
        self.assertTrue(ok)
        self.assertIn(fa.DATA_CLIENT, hass.data[DOMAIN])  # legacy body ran past guard
        self.assertIs(hass.data[DOMAIN][fa.DATA_SERVICES_REGISTERED], True)


if __name__ == "__main__":
    unittest.main()
