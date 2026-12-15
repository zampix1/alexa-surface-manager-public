"""B1b: the diagnostics coordinator is reload-safe.

Reuses the B1a test harness (Home Assistant stubs + FakeHass). Verifies that
shutting down the diagnostics coordinator pops it from ``hass.data`` so a later
``async_get_diagnostics_coordinator`` builds a fresh coordinator with a fresh
EVENT_REPORT listener, while the old remover is still called exactly once and
the global service/panel flags are untouched.

No real Home Assistant or Alexa call is made.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
import unittest

from test_s4b1a_config_entry_unload import FakeHass, diag, fa


class ReloadSafeCoordinatorTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addAsyncCleanup(self._cleanup)

    async def _cleanup(self) -> None:
        self.tempdir.cleanup()

    def _make_hass(self) -> FakeHass:
        config_dir = Path(self.tempdir.name) / "config"
        config_dir.mkdir(exist_ok=True)
        return FakeHass(str(config_dir))

    async def test_shutdown_pops_coordinator_from_hass_data(self) -> None:
        hass = self._make_hass()
        await diag.async_get_diagnostics_coordinator(hass)
        self.assertIn(diag.DATA_DIAGNOSTICS_COORDINATOR, hass.data[fa.DOMAIN])
        await diag.async_shutdown_diagnostics_coordinator(hass)
        self.assertNotIn(diag.DATA_DIAGNOSTICS_COORDINATOR, hass.data[fa.DOMAIN])

    async def test_get_after_shutdown_creates_fresh_coordinator_and_listener(self) -> None:
        hass = self._make_hass()
        first = await diag.async_get_diagnostics_coordinator(hass)
        await diag.async_shutdown_diagnostics_coordinator(hass)
        second = await diag.async_get_diagnostics_coordinator(hass)

        self.assertIsNot(second, first, "reload reused the shut-down coordinator")
        # two EVENT_REPORT registrations (original + fresh), old remover once.
        self.assertEqual([e for e, _ in hass.bus.listeners], [fa.EVENT_REPORT, fa.EVENT_REPORT])
        self.assertEqual(hass.bus.remove_calls, 1)
        self.assertTrue(callable(getattr(second, diag.LISTENER_REMOVE_ATTR, None)))
        self.assertFalse(getattr(second, diag.SHUTDOWN_DONE_ATTR, False))

    async def test_repeated_shutdown_safe_after_pop(self) -> None:
        hass = self._make_hass()
        await diag.async_get_diagnostics_coordinator(hass)
        await diag.async_shutdown_diagnostics_coordinator(hass)
        await diag.async_shutdown_diagnostics_coordinator(hass)
        self.assertEqual(hass.bus.remove_calls, 1)

    async def test_shutdown_without_coordinator_is_noop(self) -> None:
        hass = self._make_hass()
        await diag.async_shutdown_diagnostics_coordinator(hass)
        self.assertEqual(hass.bus.remove_calls, 0)

    async def test_shutdown_preserves_service_and_panel_flags(self) -> None:
        hass = self._make_hass()
        await diag.async_get_diagnostics_coordinator(hass)
        await diag.async_shutdown_diagnostics_coordinator(hass)
        self.assertIs(hass.data[fa.DOMAIN][fa.DATA_SERVICES_REGISTERED], True)
        self.assertIs(hass.data[fa.DOMAIN][fa.DATA_PANEL_REGISTERED], True)
        self.assertEqual(hass.services.removed, [], "a service was unregistered")


if __name__ == "__main__":
    unittest.main()
