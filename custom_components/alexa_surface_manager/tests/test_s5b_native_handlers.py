"""S5-B: native read-only preview handlers extracted to a domain module.

Reuses the C3 bootstrap (HA/alexapy/aiohttp stubs, fakes). Verifies the six
native handlers register via functools.partial to module-level functions with
a minimal NativeHandlerContext, and that a representative handler preserves
output and performs no cloud mutation.
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import importlib
import types
import unittest
from pathlib import Path

from test_c3_confirm_gating import FakeCall, FakeClient, _make, fa

nat = importlib.import_module("alexa_surface_manager.service_handlers_native")

NATIVE_SERVICES = [
    (fa.SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW, nat.build_native_discovery_preview),
    (fa.SERVICE_BUILD_NATIVE_READINESS_REPORT, nat.build_native_readiness_report),
    (fa.SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN, nat.build_native_directive_plan),
    (fa.SERVICE_BUILD_NATIVE_HANDLER_FIXTURES, nat.build_native_handler_fixtures),
    (fa.SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN, nat.build_native_dispatch_dry_run),
    (fa.SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW, nat.build_native_state_report_preview),
]


class NativeClient(FakeClient):
    async def async_write_report(self, prefix, payload, output_dir):
        self.written = getattr(self, "written", [])
        self.written.append((prefix, payload, output_dir))
        return f"{prefix}.json"


def _register(hass):
    fa._async_register_services(hass)
    return hass.services.handlers


class S5BNativeHandlerTest(unittest.TestCase):
    def test_module_imports_clean(self) -> None:
        for _name, fn in NATIVE_SERVICES:
            self.assertTrue(callable(fn))

    def test_handlers_not_nested_in_init(self) -> None:
        src = Path(fa.__file__).read_text(encoding="utf-8")
        for suffix in ("discovery_preview", "readiness_report", "directive_plan",
                       "handler_fixtures", "dispatch_dry_run", "state_report_preview"):
            self.assertNotIn(f"    async def build_native_{suffix}(call", src)

    def test_context_only_required_deps(self) -> None:
        names = {f.name for f in dataclasses.fields(nat.NativeHandlerContext)}
        self.assertEqual(
            names,
            {
                "get_client", "output_dir", "report_path_from_call", "report_path_from_raw",
                "load_yaml_mapping", "native_discovery_preview_report", "native_readiness_report",
                "native_directive_plan_report", "native_handler_fixture_report", "native_state_report_preview",
            },
        )

    def test_registration_binds_partials_with_context(self) -> None:
        hass, _c, _cfg, keep = _make()
        handlers = _register(hass)
        self.assertEqual(len(handlers), 60)
        for name, fn in NATIVE_SERVICES:
            h = handlers[name].__wrapped__
            self.assertIsInstance(h, functools.partial)
            self.assertIs(h.func, fn)
            self.assertIs(h.args[0], hass)
            self.assertIsInstance(h.args[1], nat.NativeHandlerContext)

    def test_discovery_preview_output_preserved_no_mutation(self) -> None:
        hass, _c, cfg, keep = _make()
        client = NativeClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        hass.states = types.SimpleNamespace(get=lambda *a, **k: None, async_all=lambda *a, **k: [])
        # minimal alexa.yaml so the preview builder runs
        (Path(cfg) / "alexa.yaml").write_text("smart_home:\n  filter: {}\n", encoding="utf-8")
        handler = _register(hass)[fa.SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW]
        asyncio.run(handler(FakeCall({})))
        rep = hass.data[fa.DOMAIN]["last_native_discovery_preview"]
        self.assertIn("counts", rep)
        self.assertEqual(client.written[0][0], fa.SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW)
        self.assertEqual(hass.bus.events[-1][1]["service"], fa.SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW)
        self.assertEqual(client.deleted_endpoints, [])
        self.assertEqual(client.deleted_groups, [])
        self.assertEqual(client.membership_calls, [])

    def test_readiness_failure_preserves_error(self) -> None:
        hass, _c, cfg, keep = _make()
        client = NativeClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        handler = _register(hass)[fa.SERVICE_BUILD_NATIVE_READINESS_REPORT]
        # no discovery preview report present -> report_path_from_call raises HAError
        with self.assertRaises(fa.HomeAssistantError):
            asyncio.run(handler(FakeCall({})))


if __name__ == "__main__":
    unittest.main()
