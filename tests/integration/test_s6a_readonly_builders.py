"""S6-A: policy/yaml/semantic read-only builder handlers extracted to modules.

Reuses the C3 bootstrap. Verifies registration wiring via functools.partial
with per-domain frozen contexts, representative success/failure, and no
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

pol = importlib.import_module("alexa_surface_manager.service_handlers_policy")
yml = importlib.import_module("alexa_surface_manager.service_handlers_yaml")
sem = importlib.import_module("alexa_surface_manager.service_handlers_semantic")

BIND = {
    fa.SERVICE_VALIDATE_POLICY: (pol.validate_policy, pol.PolicyHandlerContext),
    fa.SERVICE_BUILD_POLICY_EDITOR: (pol.build_policy_editor, pol.PolicyHandlerContext),
    fa.SERVICE_RENDER_POLICY: (pol.render_policy, pol.PolicyHandlerContext),
    fa.SERVICE_BUILD_APPROVED_POLICY_PLAN: (pol.build_approved_policy_plan, pol.PolicyHandlerContext),
    fa.SERVICE_AUDIT_ALEXA_YAML: (yml.audit_alexa_yaml, yml.YamlHandlerContext),
    fa.SERVICE_BUILD_ALEXA_YAML_PLAN: (yml.build_alexa_yaml_plan, yml.YamlHandlerContext),
    fa.SERVICE_BUILD_YAML_EDITOR: (yml.build_yaml_editor, yml.YamlHandlerContext),
    fa.SERVICE_BUILD_YAML_CLEANUP_PLAN: (yml.build_yaml_cleanup_plan, yml.YamlHandlerContext),
    fa.SERVICE_BUILD_SEMANTIC_YAML_PLAN: (yml.build_semantic_yaml_plan, yml.YamlHandlerContext),
    fa.SERVICE_BUILD_APPROVED_YAML_PLAN: (yml.build_approved_yaml_plan, yml.YamlHandlerContext),
    fa.SERVICE_RENDER_ALEXA_YAML: (yml.render_alexa_yaml, yml.YamlHandlerContext),
    fa.SERVICE_VALIDATE_SEMANTIC_POLICY: (sem.validate_semantic_policy, sem.SemanticHandlerContext),
    fa.SERVICE_BUILD_SEMANTIC_DEVICE_MODEL: (sem.build_semantic_device_model, sem.SemanticHandlerContext),
    fa.SERVICE_BUILD_MASTER_FEATURE_WIZARD: (sem.build_master_feature_wizard, sem.SemanticHandlerContext),
    fa.SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN: (sem.build_master_feature_create_plan, sem.SemanticHandlerContext),
    fa.SERVICE_RENDER_SEMANTIC_POLICY: (sem.render_semantic_policy, sem.SemanticHandlerContext),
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


class S6AHandlerTest(unittest.TestCase):
    def test_modules_import_clean(self) -> None:
        for fn, _c in BIND.values():
            self.assertTrue(callable(fn))

    def test_not_nested_in_init(self) -> None:
        src = Path(fa.__file__).read_text(encoding="utf-8")
        for name, _b in BIND.items():
            self.assertNotIn(f"    async def {name}(call", src)

    def test_context_fields_scoped(self) -> None:
        self.assertEqual(len(dataclasses.fields(pol.PolicyHandlerContext)), 8)
        self.assertEqual(len(dataclasses.fields(yml.YamlHandlerContext)), 12)
        self.assertEqual(len(dataclasses.fields(sem.SemanticHandlerContext)), 13)

    def test_registration_partials_and_count(self) -> None:
        hass, _c, _cfg, keep = _make()
        h = _register(hass)
        self.assertEqual(len(h), 60)
        for name, (fn, ctxtype) in BIND.items():
            handler = h[name].__wrapped__
            self.assertIsInstance(handler, functools.partial)
            self.assertIs(handler.func, fn)
            self.assertIs(handler.args[0], hass)
            self.assertIsInstance(handler.args[1], ctxtype)

    def test_validate_semantic_policy_success_no_mutation(self) -> None:
        hass, _c, _cfg, keep = _make()
        client = WrClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        asyncio.run(_register(hass)[fa.SERVICE_VALIDATE_SEMANTIC_POLICY](FakeCall({})))
        rep = hass.data[fa.DOMAIN]["last_semantic_policy_validation"]
        self.assertIn("counts", rep)
        self.assertEqual(client.written, [fa.SERVICE_VALIDATE_SEMANTIC_POLICY])
        self.assertEqual(client.deleted_endpoints, [])
        self.assertEqual(client.membership_calls, [])

    def test_master_feature_wizard_failure_preserves_haerror(self) -> None:
        hass, _c, _cfg, keep = _make()
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = WrClient(hass)
        h = _register(hass)[fa.SERVICE_BUILD_MASTER_FEATURE_WIZARD]
        with self.assertRaises(fa.HomeAssistantError):
            asyncio.run(h(FakeCall({})))


if __name__ == "__main__":
    unittest.main()
