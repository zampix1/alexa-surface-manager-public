"""Verify that retained HTTP routes never outlive the active ASM client."""
from __future__ import annotations

import importlib
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_c3_confirm_gating import fa


panel = importlib.import_module("alexa_surface_manager.panel")
components = importlib.import_module("homeassistant.components")


class NotFound(Exception):
    pass


class Conflict(Exception):
    def __init__(self, *, reason):
        super().__init__(reason)


class Request(dict):
    def __init__(self, hass):
        super().__init__(hass_user=SimpleNamespace(is_admin=True, is_active=True, id="reviewer"))
        self.app = {"hass": hass}
        self.json = AsyncMock(return_value={"service": "diff_inventory"})


class PanelLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass = SimpleNamespace(
            data={}, http=Mock(), config=SimpleNamespace(path=lambda: "."),
            services=SimpleNamespace(async_call=AsyncMock()), async_add_executor_job=AsyncMock(),
        )
        self.frontend = Mock()
        self.enterContext(patch.object(components, "frontend", self.frontend, create=True))
        self.enterContext(patch.object(panel.web, "HTTPNotFound", NotFound, create=True))
        self.enterContext(patch.object(panel.web, "HTTPConflict", Conflict, create=True))
        self.request = Request(self.hass)
        self.activate()

    def activate(self):
        self.hass.data[fa.DOMAIN] = {panel.DATA_CLIENT: object()}
        fa._async_register_panel(self.hass)

    def test_sidebar_rebinds_without_reinstalling_static_routes(self):
        fa._async_register_panel(self.hass)
        self.assertEqual(self.hass.http.register_view.call_count, 4)
        self.frontend.async_register_built_in_panel.assert_called_once()
        panel.async_unregister_panel(self.hass)
        panel.async_unregister_panel(self.hass)
        self.frontend.async_remove_panel.assert_called_once_with(self.hass, "alexa-surface-manager")
        self.hass.data.pop(fa.DOMAIN)
        self.activate()
        self.assertEqual(self.hass.http.register_view.call_count, 4)
        self.assertEqual(self.frontend.async_register_built_in_panel.call_count, 2)

    async def test_unloaded_routes_do_not_serve_cached_data_or_parse_actions(self):
        panel.async_unregister_panel(self.hass)
        for remove_state in (False, True):
            if remove_state:
                self.hass.data.pop(fa.DOMAIN)
            for call in self.hass.http.register_view.call_args_list:
                view = call.args[0]
                method = view.post if isinstance(view, panel.AlexaSurfaceManagerPanelActionView) else view.get
                with self.subTest(view=view.name, removed=remove_state), self.assertRaises(NotFound):
                    await method(self.request)
        self.request.json.assert_not_awaited()
        self.hass.async_add_executor_job.assert_not_awaited()
        self.hass.services.async_call.assert_not_awaited()
        self.assertNotIn(fa.DOMAIN, self.hass.data)

    async def test_reload_during_request_invalidates_old_report_and_action(self):
        def reload_during_io(*args):
            panel.async_unregister_panel(self.hass)
            self.activate()
            return {"service": "diff_inventory"}

        self.hass.async_add_executor_job.side_effect = reload_during_io
        self.request.json.side_effect = reload_during_io
        with self.assertRaises(Conflict):
            await panel.AlexaSurfaceManagerPanelDataView().get(self.request)
        with self.assertRaises(Conflict):
            await panel.AlexaSurfaceManagerPanelActionView().post(self.request)
        self.hass.services.async_call.assert_not_awaited()

    async def test_reinstalled_view_serves_only_current_state(self):
        view = panel.AlexaSurfaceManagerSummaryView()
        view.json = lambda value: value
        key = panel.DATA_DIAGNOSTICS_COORDINATOR
        self.hass.data[fa.DOMAIN][key] = SimpleNamespace(data={"old": True})
        panel.async_unregister_panel(self.hass)
        self.activate()
        self.hass.data[fa.DOMAIN][key] = SimpleNamespace(data={"new": True})
        self.assertEqual(await view.get(self.request), {"new": True})
