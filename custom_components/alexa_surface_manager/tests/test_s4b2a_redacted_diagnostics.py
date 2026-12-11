"""B2a: redacted Home Assistant diagnostics for AlexaSurfaceManager.

Reuses the B1a harness (HA stubs + importable ``alexa_surface_manager`` package), then
imports ``alexa_surface_manager.diagnostics`` and drives async_get_config_entry_diagnostics
with a fake config entry and a fake coordinator. No real HA or Alexa call.
"""

from __future__ import annotations

import asyncio
import copy
import importlib
import json
import unittest

from test_s4b1a_config_entry_unload import fa  # noqa: F401 - installs stubs + package

diagmod = importlib.import_module("alexa_surface_manager.diagnostics")


class _Coordinator:
    """Minimal stand-in exposing .data; async_refresh must NOT be called."""

    def __init__(self, data):
        self.data = data
        self.refreshed = False

    async def async_refresh(self):
        self.refreshed = True

    async def async_request_refresh(self):
        self.refreshed = True


class _Entry:
    def __init__(self, title="AlexaSurfaceManager", options=None, data=None):
        self.title = title
        self.options = options or {}
        self.data = data or {}


class _Hass:
    def __init__(self, domain_data=None):
        self.data = {fa.DOMAIN: dict(domain_data or {})}


def _run(hass, entry):
    return asyncio.run(diagmod.async_get_config_entry_diagnostics(hass, entry))


_SUMMARY = {
    "available": True,
    "findings_total": 3,
    "sections": {"duplicate_endpoint_names": 1},
    "output_dir": "C:/secretuser/config/alexa_surface_manager",
    "repair_plan_path": "C:/secretuser/config/alexa_surface_manager/build_repair_plan_20260704_020502.json",
    "last_report_service": "refresh_inventory",
    "last_report_path": "/home/secretuser/config/alexa_surface_manager/refresh_inventory_20260707.json",
    "last_report_counts": {"endpoints": 99, "note": "contact user@example.com"},
    "alexa_session_status": "ok",
}


class DiagnosticsExportTest(unittest.TestCase):
    def test_module_exports_function(self):
        self.assertTrue(callable(getattr(diagmod, "async_get_config_entry_diagnostics", None)))

    def test_returns_dict_without_coordinator(self):
        result = _run(_Hass(), _Entry())
        self.assertIsInstance(result, dict)
        self.assertFalse(result["coordinator"]["present"])
        self.assertIsNone(result["coordinator"]["summary"])

    def test_includes_safe_metadata(self):
        entry = _Entry(options={"account": "user@example.com", "output_dir": "/abs/reports"})
        result = _run(_Hass(), entry)
        self.assertEqual(result["integration"]["domain"], "alexa_surface_manager")
        self.assertEqual(result["integration"]["name"], "Alexa Surface Manager")
        self.assertIn("version", result["integration"])
        self.assertEqual(result["entry"]["option_keys"], ["account", "output_dir"])
        self.assertTrue(result["entry"]["account_configured"])
        self.assertTrue(result["entry"]["output_dir_configured"])

    def test_includes_sanitized_coordinator_summary(self):
        hass = _Hass({diagmod.DATA_DIAGNOSTICS_COORDINATOR: _Coordinator(copy.deepcopy(_SUMMARY))})
        result = _run(hass, _Entry())
        summary = result["coordinator"]["summary"]
        self.assertTrue(result["coordinator"]["present"])
        self.assertEqual(summary["findings_total"], 3)
        self.assertEqual(summary["last_report_service"], "refresh_inventory")
        # path fields reduced to basename
        self.assertEqual(summary["output_dir"], "alexa_surface_manager")
        self.assertEqual(summary["repair_plan_path"], "build_repair_plan_20260704_020502.json")
        self.assertEqual(summary["last_report_path"], "refresh_inventory_20260707.json")

    def test_no_absolute_paths_leaked(self):
        hass = _Hass({diagmod.DATA_DIAGNOSTICS_COORDINATOR: _Coordinator(copy.deepcopy(_SUMMARY))})
        blob = json.dumps(_run(hass, _Entry()))
        for leak in ("secretuser", "C:/secretuser", "/home/secretuser", "/config/alexa_surface_manager"):
            self.assertNotIn(leak, blob, f"leaked path fragment {leak!r}")

    def test_no_sensitive_value_leak(self):
        entry = _Entry(
            title="Account fixture-private@example.org",
            options={"account": "fixture-private@example.org", "ignore_path": "/etc/secretpath"},
            data={"token": "abcd1234", "url": "amazon.com"},
        )
        hass = _Hass({diagmod.DATA_DIAGNOSTICS_COORDINATOR: _Coordinator(copy.deepcopy(_SUMMARY))})
        blob = json.dumps(_run(hass, entry))
        for leak in ("fixture-private@example.org", "user@example.com", "abcd1234", "/etc/secretpath"):
            self.assertNotIn(leak, blob, f"leaked sensitive value {leak!r}")
        # key names are allowed, values are not
        result = _run(hass, entry)
        self.assertIn("token", result["entry"]["data_keys"])
        self.assertEqual(result["entry"]["title"], "Account <redacted_email>")

    def test_does_not_refresh_or_call_client(self):
        coord = _Coordinator(copy.deepcopy(_SUMMARY))
        hass = _Hass({diagmod.DATA_DIAGNOSTICS_COORDINATOR: coord})
        _run(hass, _Entry())
        self.assertFalse(coord.refreshed, "diagnostics triggered a coordinator refresh")

    def test_does_not_mutate_hass_data(self):
        coord = _Coordinator(copy.deepcopy(_SUMMARY))
        hass = _Hass({diagmod.DATA_DIAGNOSTICS_COORDINATOR: coord})
        before = copy.deepcopy(hass.data[fa.DOMAIN].get(fa.DATA_SERVICES_REGISTERED))
        keys_before = set(hass.data[fa.DOMAIN])
        _run(hass, _Entry())
        self.assertEqual(set(hass.data[fa.DOMAIN]), keys_before)
        self.assertEqual(hass.data[fa.DOMAIN].get(fa.DATA_SERVICES_REGISTERED), before)
        # the coordinator's own summary must be untouched (redaction copies)
        self.assertEqual(coord.data["output_dir"], _SUMMARY["output_dir"])


if __name__ == "__main__":
    unittest.main()
