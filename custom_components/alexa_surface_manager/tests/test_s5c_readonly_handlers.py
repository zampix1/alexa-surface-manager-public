"""S5-C: bulk-extracted voice + reports read-only handlers.

Reuses the C3 bootstrap. Verifies both new domain modules register via
functools.partial with their frozen contexts, preserve output, and perform no
cloud mutation.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import importlib
import unittest
from pathlib import Path

from test_c3_confirm_gating import FakeCall, FakeClient, _make, fa

voice = importlib.import_module("alexa_surface_manager.service_handlers_voice")
reports = importlib.import_module("alexa_surface_manager.service_handlers_reports")

VOICE = {
    fa.SERVICE_BUILD_VOICE_READY_REPORT: (voice.build_voice_ready_report, "_voice_ctx"),
    fa.SERVICE_BUILD_ATTENTION_REPORT: (voice.build_attention_report, "_voice_ctx"),
    fa.SERVICE_RUN_VOICE_READY_CHECK: (voice.run_voice_ready_check, "_voice_ctx"),
    fa.SERVICE_BUILD_VOICE_SURFACE_REPORT: (voice.build_voice_surface_report, "_voice_ctx"),
    fa.SERVICE_BUILD_VOICE_COMMAND_REPORT: (voice.build_voice_command_report, "_voice_ctx"),
}
REPORTS = {
    fa.SERVICE_DIFF_INVENTORY: reports.diff_inventory,
    fa.SERVICE_BUILD_POST_DISCOVERY_DRIFT: reports.build_post_discovery_drift,
    fa.SERVICE_LIST_ROOMS: reports.list_rooms,
    fa.SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR: reports.build_room_membership_editor,
    fa.SERVICE_AUDIT_COMPLEX_DEVICES: reports.audit_complex_devices,
    fa.SERVICE_BUILD_RENAME_ADVISOR: reports.build_rename_advisor,
    fa.SERVICE_BUILD_HOMELESS_TRIAGE: reports.build_homeless_triage,
}


class WrClient(FakeClient):
    def __init__(self, hass) -> None:
        super().__init__(hass)
        self.inventory = {"generated_at": "2026-07-10T00:00:00", "counts": {}, "endpoints": [], "groups": [], "members": []}
        self.written: list = []

    async def async_write_report(self, prefix, payload, output_dir):
        self.written.append(prefix)
        return f"{prefix}.json"


def _register(hass):
    fa._async_register_services(hass)
    return hass.services.handlers


class S5CHandlerTest(unittest.TestCase):
    def test_modules_import_clean(self) -> None:
        for fn, _c in VOICE.values():
            self.assertTrue(callable(fn))
        for fn in REPORTS.values():
            self.assertTrue(callable(fn))

    def test_not_nested_in_init(self) -> None:
        src = Path(fa.__file__).read_text(encoding="utf-8")
        for h in ("build_voice_ready_report", "build_attention_report", "run_voice_ready_check",
                  "build_voice_surface_report", "build_voice_command_report", "diff_inventory",
                  "build_post_discovery_drift", "list_rooms", "build_room_membership_editor",
                  "audit_complex_devices", "build_rename_advisor", "build_homeless_triage"):
            self.assertNotIn(f"    async def {h}(call", src)

    def test_contexts_are_frozen_scoped(self) -> None:
        vf = {f.name for f in dataclasses.fields(voice.VoiceHandlerContext)}
        self.assertEqual(vf, {"get_client", "output_dir", "voice_ready_sources", "build_voice_ready_report",
                              "build_attention_report", "voice_surface_report", "voice_command_report"})
        rf = {f.name for f in dataclasses.fields(reports.ReportsHandlerContext)}
        self.assertEqual(len(rf), 12)
        self.assertTrue(dataclasses.fields(voice.VoiceHandlerContext))

    def test_registration_partials_and_count(self) -> None:
        hass, _c, _cfg, keep = _make()
        h = _register(hass)
        self.assertEqual(len(h), 60)
        for name, (fn, _ctx) in VOICE.items():
            handler = h[name].__wrapped__
            self.assertIsInstance(handler, functools.partial)
            self.assertIs(handler.func, fn)
            self.assertIsInstance(handler.args[1], voice.VoiceHandlerContext)
        for name, fn in REPORTS.items():
            handler = h[name].__wrapped__
            self.assertIsInstance(handler, functools.partial)
            self.assertIs(handler.func, fn)
            self.assertIsInstance(handler.args[1], reports.ReportsHandlerContext)

    def test_diff_inventory_skip_no_mutation(self) -> None:
        hass, _c, _cfg, keep = _make()
        client = WrClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        asyncio.run(_register(hass)[fa.SERVICE_DIFF_INVENTORY](FakeCall({})))
        self.assertEqual(hass.data[fa.DOMAIN]["last_inventory_diff"]["reason"], "not_enough_inventory_reports")
        self.assertEqual(client.written, [fa.SERVICE_DIFF_INVENTORY])
        self.assertEqual(hass.bus.events[-1][1]["service"], fa.SERVICE_DIFF_INVENTORY)
        self.assertEqual(client.deleted_endpoints, [])
        self.assertEqual(client.membership_calls, [])

    def test_post_discovery_legacy_power_change_does_not_hide_other_drift(self) -> None:
        discovery = {"status": "EXECUTED", "execute": True, "ok": True}
        path = Path(__file__)
        for added, status in ((0, "ok"), (1, "warning")):
            with self.subTest(added=added):
                diff = {
                    "counts": {"groups_changed": 1, "endpoints_added": added},
                    "groups_changed": [{"changed_fields": ["devices_on"]}],
                }
                result = fa._build_post_discovery_drift_report(path, discovery, path, diff)
                self.assertEqual(result["status"], status)
                self.assertEqual(result["counts"]["drift_total"], added)

    def test_voice_ready_output_no_mutation(self) -> None:
        hass, _c, _cfg, keep = _make()
        client = WrClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        asyncio.run(_register(hass)[fa.SERVICE_BUILD_VOICE_READY_REPORT](FakeCall({})))
        rep = hass.data[fa.DOMAIN]["last_voice_ready_report"]
        self.assertIn("counts", rep)
        self.assertEqual(client.written, [fa.SERVICE_BUILD_VOICE_READY_REPORT])
        self.assertEqual(client.deleted_groups, [])
        self.assertEqual(client.membership_calls, [])


if __name__ == "__main__":
    unittest.main()
