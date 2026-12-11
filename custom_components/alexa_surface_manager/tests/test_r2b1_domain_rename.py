"""R2-B1 domain-rename contracts.

The internal integration domain was renamed from the historical private-beta
domain ``fuck_alexa`` to ``alexa_surface_manager`` in R2-B1. These tests pin
the renamed runtime identifiers, the current 60-name service catalog, the
new default paths, explicit legacy-path support, and the absence of
old-domain residue in runtime files.

This module is the only place in the integration tree where the legacy
domain literal may appear (allowlisted in
``tests/test_portability_contracts.py``); it exists to verify legacy-path
support and to scan for unintended residue, never to reintroduce the name.
"""

from __future__ import annotations

import asyncio
import importlib.util
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]

NEW_DOMAIN = "alexa_surface_manager"
LEGACY_DOMAIN = "fuck_alexa"

# The original service-name set plus the separately approved master-control
# backend service. All pre-existing service names remain unchanged.
EXPECTED_SERVICES = (
    "add_endpoint_to_group",
    "apply_alexa_yaml_plan",
    "apply_autofix_plan",
    "apply_ha_area_suggestions",
    "apply_policy",
    "apply_repair_plan",
    "apply_semantic_policy",
    "audit_alexa_to_ha",
    "audit_alexa_yaml",
    "audit_complex_devices",
    "build_alexa_yaml_plan",
    "build_approved_policy_plan",
    "build_approved_yaml_plan",
    "build_attention_report",
    "build_autofix_plan",
    "build_homeless_triage",
    "build_master_feature_create_plan",
    "build_master_feature_wizard",
    "build_native_directive_plan",
    "build_native_discovery_preview",
    "build_native_dispatch_dry_run",
    "build_native_handler_fixtures",
    "build_native_readiness_report",
    "build_native_state_report_preview",
    "build_policy_editor",
    "build_post_discovery_drift",
    "build_rename_advisor",
    "build_repair_plan",
    "build_room_assignment_editor",
    "build_room_membership_editor",
    "build_room_sync_plan",
    "build_semantic_device_model",
    "build_semantic_yaml_plan",
    "build_voice_command_report",
    "build_voice_ready_report",
    "build_voice_surface_report",
    "build_yaml_cleanup_plan",
    "build_yaml_editor",
    "check_alexa_session",
    "control_master_light",
    "delete_endpoint",
    "delete_group",
    "diff_inventory",
    "export_report",
    "list_rooms",
    "prune_reports",
    "refresh_inventory",
    "remove_endpoint_from_group",
    "rename_endpoint",
    "rename_group",
    "render_alexa_yaml",
    "render_policy",
    "render_semantic_policy",
    "rollback_apply_report",
    "run_voice_ready_check",
    "start_discovery",
    "suggest_ha_areas_from_alexa",
    "sync_rooms_from_ha_areas",
    "validate_policy",
    "validate_semantic_policy",
)


def _load_const_module() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(
        "alexa_surface_manager_const_r2b1_test", ROOT / "const.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DomainIdentifierContracts(unittest.TestCase):
    """The renamed runtime identifiers, pinned as literals."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.const = _load_const_module()

    def test_domain_constant(self) -> None:
        self.assertEqual(self.const.DOMAIN, NEW_DOMAIN)

    def test_report_event_name(self) -> None:
        self.assertEqual(self.const.EVENT_REPORT, f"{NEW_DOMAIN}_report")

    def test_default_output_and_policy_paths(self) -> None:
        self.assertEqual(self.const.DEFAULT_OUTPUT_DIR, NEW_DOMAIN)
        self.assertEqual(
            self.const.DEFAULT_IGNORE_PATH, f"{NEW_DOMAIN}/ignore.yaml"
        )
        init_src = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn(
            f'default_name="{NEW_DOMAIN}/semantic_devices.yaml"', init_src
        )

    def test_config_flow_domain_and_unique_id(self) -> None:
        src = (ROOT / "config_flow.py").read_text(encoding="utf-8")
        self.assertIn(
            "class AlexaSurfaceManagerConfigFlow("
            "config_entries.ConfigFlow, domain=DOMAIN)",
            src,
        )
        # The single-instance unique id is the domain itself.
        self.assertEqual(src.count("async_set_unique_id(DOMAIN)"), 2)

    def test_entity_unique_id_prefixes(self) -> None:
        sensor_src = (ROOT / "sensor.py").read_text(encoding="utf-8")
        binary_src = (ROOT / "binary_sensor.py").read_text(encoding="utf-8")
        self.assertIn('f"{DOMAIN}_{description.key}"', sensor_src)
        self.assertIn('f"{DOMAIN}_needs_attention"', binary_src)

    def test_panel_frontend_route(self) -> None:
        src = (ROOT / "panel.py").read_text(encoding="utf-8")
        self.assertIn('frontend_url_path="alexa-surface-manager"', src)

    def test_panel_api_routes(self) -> None:
        src = (ROOT / "panel.py").read_text(encoding="utf-8")
        api_urls = re.findall(r'url\s*=\s*"(/api/[^"]+)"', src)
        self.assertGreaterEqual(len(api_urls), 4)
        for url in api_urls:
            self.assertTrue(
                url.startswith(f"/api/{NEW_DOMAIN}/"),
                f"panel API route outside the domain namespace: {url}",
            )
        for endpoint in ("summary", "panel-data", "action", "panel"):
            self.assertIn(f"/api/{NEW_DOMAIN}/{endpoint}", api_urls)

    def test_browser_local_storage_keys(self) -> None:
        src = (ROOT / "panel_js.py").read_text(encoding="utf-8")
        self.assertIn('"alexaSurfaceManager.actionQueue.v1"', src)
        self.assertIn('"alexaSurfaceManager.actionQueueResult.v1"', src)


class ServiceCatalogContract(unittest.TestCase):
    """60 services; the original names plus the approved master-control service."""

    def test_service_catalog_name_set_unchanged(self) -> None:
        services = yaml.safe_load(
            (ROOT / "services.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual(len(EXPECTED_SERVICES), 60)
        self.assertEqual(tuple(sorted(services)), EXPECTED_SERVICES)


def _install_stub(name: str, **attrs: object) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


class _StubHomeAssistantError(Exception):
    """Stand-in for homeassistant.exceptions.HomeAssistantError."""


def _load_client_module() -> types.ModuleType:
    _install_stub("yarl", URL=type("URL", (), {}))
    _install_stub(
        "alexapy",
        AlexaAPI=type("AlexaAPI", (), {}),
        AlexaLogin=type("AlexaLogin", (), {}),
    )
    _install_stub("homeassistant")
    _install_stub("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}))
    _install_stub(
        "homeassistant.exceptions", HomeAssistantError=_StubHomeAssistantError
    )

    spec = importlib.util.spec_from_file_location(
        "alexa_surface_manager_client_r2b1_test", ROOT / "client.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeConfig:
    def __init__(self, base: str) -> None:
        self._base = base

    def path(self, *parts: str) -> str:
        return str(Path(self._base, *parts))


class _FakeHass:
    def __init__(self, base: str) -> None:
        self.config = _FakeConfig(base)

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class LegacyOutputDirSupport(unittest.TestCase):
    """An explicitly configured legacy ``output_dir`` is honoured unchanged.

    This is ordinary custom-path support, not a runtime shim: the legacy
    directory name gets no special treatment, no rewriting to the new
    default, and nothing is migrated, moved or deleted.
    """

    def setUp(self) -> None:
        self.client_module = _load_client_module()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.config_dir = Path(self._tmp.name) / "config"
        self.config_dir.mkdir()
        self.client = self.client_module.AlexaCloudClient(
            _FakeHass(str(self.config_dir))
        )

    def test_legacy_output_dir_is_honoured_unchanged(self) -> None:
        result = Path(
            asyncio.run(
                self.client.async_write_report(
                    "report", {"ok": True}, LEGACY_DOMAIN
                )
            )
        )
        self.assertTrue(result.exists())
        self.assertEqual(
            result.resolve().parent,
            (self.config_dir / LEGACY_DOMAIN).resolve(),
        )
        # Nothing was silently redirected into the new default directory.
        self.assertFalse((self.config_dir / NEW_DOMAIN).exists())


class NoLegacyResidueInRuntime(unittest.TestCase):
    """No old-domain identifier survives in runtime (non-test) files."""

    def test_runtime_files_contain_no_legacy_domain(self) -> None:
        # The profanity prefix of the legacy domain catches every case and
        # separator variant (snake, kebab, camel, title) in one scan.
        legacy_prefix = LEGACY_DOMAIN[:4].encode()
        violations: list[str] = []
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("tests/") or "__pycache__" in path.parts:
                continue
            data = path.read_bytes().lower()
            if legacy_prefix in data:
                violations.append(rel)
        self.assertEqual(
            violations, [],
            "legacy-domain residue in runtime files: " + ", ".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
