"""R1-B: installation and lifecycle contract tests.

These tests pin the supported-installation contract documented in
``docs/INSTALLATION_CONTRACT.md`` and the README:

- clean config-entry setup populates state, registers the panel views and all
  60 services exactly once, forwards both entity platforms, performs no Alexa
  login/network call and creates no files or directories;
- legacy YAML setup still works and loads the same platforms via discovery;
- panel/service registration is idempotent across unload -> setup (reload);
- the Alexa Media Player dependency is declared in the manifest, and a
  missing/ambiguous AMP config entry fails with an explicit error;
- a missing ``alexa.yaml`` fails with a clear error and is never auto-created;
- there is no code dependency on HAASKA;
- the report directory is created only on the first report write, contained
  under the HA config directory;
- removing the integration deletes nothing: there is no removal hook, and
  unload preserves user/policy files and reports.

Everything runs against the same lightweight Home Assistant stubs installed by
``test_s4b1a_config_entry_unload``. No real Home Assistant or Alexa call is
made.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

# Bootstrap order matters: C3 imports the package with the REAL voluptuous
# (service_schemas needs vol.In etc.); B1a then only adds the
# update_coordinator/callback stubs that the unload path imports lazily.
from test_c3_confirm_gating import fa  # installs stubs + imports package
import test_s4b1a_config_entry_unload  # noqa: F401 - coordinator stubs
import test_s4b3b_import_flow as b3b  # augments config_entries stub, exposes cf

client_mod = importlib.import_module("alexa_surface_manager.client")
cf = b3b.cf
DOMAIN = fa.DOMAIN
# The stub exception class the package actually raises (bound at fa import).
HAError = fa.HomeAssistantError
COMPONENT_ROOT = Path(fa.__file__).resolve().parent

EXPECTED_SERVICE_COUNT = 60


class FakeConfig:
    def __init__(self, base: str) -> None:
        self._base = base

    def path(self, *parts: str) -> str:
        return str(Path(self._base, *parts))


class FakeBus:
    def async_listen(self, event, handler):
        return lambda: None


class CountingServices:
    def __init__(self) -> None:
        self.registered: list[str] = []
        self.removed: list[str] = []

    def async_register(self, domain, service, handler, schema=None, **kw) -> None:
        self.registered.append(service)

    def async_remove(self, domain, service) -> None:
        self.removed.append(service)


class CountingHttp:
    def __init__(self) -> None:
        self.views: list[object] = []

    def register_view(self, view) -> None:
        self.views.append(view)


class FakeConfigEntries:
    def __init__(self, *, entries=(), unload_result: bool = True) -> None:
        self._entries = list(entries)
        self.unload_result = unload_result
        self.forwarded: list[tuple[object, list[str]]] = []
        self.unloaded: list[tuple[object, list[str]]] = []

    def async_entries(self, domain):
        return list(self._entries)

    async def async_forward_entry_setups(self, entry, platforms) -> None:
        self.forwarded.append((entry, list(platforms)))

    async def async_unload_platforms(self, entry, platforms) -> bool:
        self.unloaded.append((entry, list(platforms)))
        return self.unload_result


class FakeHass:
    def __init__(self, base: str, *, entries=(), unload_result: bool = True) -> None:
        self.config = FakeConfig(base)
        self.bus = FakeBus()
        self.services = CountingServices()
        self.http = CountingHttp()
        self.config_entries = FakeConfigEntries(entries=entries, unload_result=unload_result)
        self.data: dict = {}
        self.tasks: list[object] = []

    def async_create_task(self, coro):
        self.tasks.append(coro)
        return None

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class FakeEntry:
    def __init__(self, data=None, options=None) -> None:
        self.data = data or {}
        self.options = options or {}


class _ForbiddenLogin:
    """AlexaLogin stand-in that fails the test if setup ever logs in."""

    calls: list[tuple] = []

    def __init__(self, *args, **kwargs) -> None:
        _ForbiddenLogin.calls.append((args, kwargs))
        raise AssertionError("AlexaLogin must never be constructed during setup/unload")


class _TempConfigCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addAsyncCleanup(self._cleanup)
        self.config_dir = Path(self.tempdir.name) / "config"
        self.config_dir.mkdir()

    async def _cleanup(self) -> None:
        self.tempdir.cleanup()


class CleanEntrySetupTest(_TempConfigCase):
    """Supported path: config-entry setup on a clean instance."""

    async def test_entry_setup_registers_everything_once_without_side_effects(self) -> None:
        hass = FakeHass(str(self.config_dir))
        entry = FakeEntry(data={"account": ""}, options={})

        original_login = client_mod.AlexaLogin
        _ForbiddenLogin.calls = []
        client_mod.AlexaLogin = _ForbiddenLogin
        try:
            result = await fa.async_setup_entry(hass, entry)
            unloaded = await fa.async_unload_entry(hass, entry)
        finally:
            client_mod.AlexaLogin = original_login

        self.assertTrue(result)
        self.assertTrue(unloaded)
        # State populated.
        self.assertIn(fa.DATA_CLIENT, hass.data[DOMAIN])
        self.assertEqual(hass.data[DOMAIN][fa.CONF_OUTPUT_DIR], fa.DEFAULT_OUTPUT_DIR)
        # Panel views + services registered exactly once.
        self.assertEqual(len(hass.http.views), 4)
        self.assertEqual(len(hass.services.registered), EXPECTED_SERVICE_COUNT)
        self.assertEqual(len(set(hass.services.registered)), EXPECTED_SERVICE_COUNT)
        # Both entity platforms forwarded.
        self.assertEqual(hass.config_entries.forwarded, [(entry, ["sensor", "binary_sensor"])])
        # No Alexa login/network during setup or unload.
        self.assertEqual(_ForbiddenLogin.calls, [])
        # No files or directories created under config (report dir included).
        self.assertEqual(sorted(p.name for p in self.config_dir.iterdir()), [])

    async def test_entry_options_override_output_dir(self) -> None:
        hass = FakeHass(str(self.config_dir))
        entry = FakeEntry(options={fa.CONF_OUTPUT_DIR: "custom_reports"})
        await fa.async_setup_entry(hass, entry)
        self.assertEqual(hass.data[DOMAIN][fa.CONF_OUTPUT_DIR], "custom_reports")


class ReloadIdempotencyTest(_TempConfigCase):
    """Reload/restart: registration must not duplicate services or views."""

    async def test_unload_then_setup_registers_nothing_twice(self) -> None:
        hass = FakeHass(str(self.config_dir))
        entry = FakeEntry()
        await fa.async_setup_entry(hass, entry)
        self.assertTrue(await fa.async_unload_entry(hass, entry))
        await fa.async_setup_entry(hass, entry)

        self.assertEqual(len(hass.http.views), 4)
        self.assertEqual(len(hass.services.registered), EXPECTED_SERVICE_COUNT)
        self.assertEqual(len(hass.config_entries.forwarded), 2)

    async def test_panel_registration_guard_is_idempotent(self) -> None:
        hass = FakeHass(str(self.config_dir))
        hass.data[DOMAIN] = {}
        fa._async_register_panel(hass)
        fa._async_register_panel(hass)
        self.assertEqual(len(hass.http.views), 4)


class YamlSetupTest(_TempConfigCase):
    """Legacy YAML setup still supported when no config entry exists."""

    async def test_yaml_setup_populates_state_and_loads_platforms(self) -> None:
        discovery = sys.modules["homeassistant.helpers.discovery"]
        loaded: list[str] = []
        original = discovery.async_load_platform

        def record(hass, platform, domain, info, config):
            loaded.append(platform)

        discovery.async_load_platform = record
        try:
            hass = FakeHass(str(self.config_dir), entries=[])
            ok = await fa.async_setup(hass, {DOMAIN: {"output_dir": "yaml_reports"}})
        finally:
            discovery.async_load_platform = original

        self.assertTrue(ok)
        self.assertEqual(hass.data[DOMAIN][fa.CONF_OUTPUT_DIR], "yaml_reports")
        self.assertIn(fa.DATA_CLIENT, hass.data[DOMAIN])
        self.assertEqual(sorted(loaded), ["binary_sensor", "sensor"])
        self.assertEqual(len(hass.services.registered), EXPECTED_SERVICE_COUNT)


class MissingAlexaMediaPlayerTest(_TempConfigCase):
    """AMP is a hard prerequisite and its absence fails explicitly."""

    def test_manifest_declares_alexa_media_dependency(self) -> None:
        manifest = json.loads((COMPONENT_ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("alexa_media", manifest.get("dependencies", []))

    def _client_with_entries(self, entries: list[dict]) -> object:
        storage = self.config_dir / ".storage"
        storage.mkdir(exist_ok=True)
        (storage / "core.config_entries").write_text(
            json.dumps({"data": {"entries": entries}}), encoding="utf-8"
        )
        hass = FakeHass(str(self.config_dir))
        return client_mod.AlexaCloudClient(hass, None)

    def test_no_alexa_media_entry_raises_clear_error(self) -> None:
        client = self._client_with_entries(
            [{"domain": "other_integration", "data": {}}]
        )
        err_type = HAError
        with self.assertRaises(err_type) as ctx:
            client._find_alexa_media_entry()
        self.assertIn("No alexa_media config entry found", str(ctx.exception))

    def test_multiple_entries_without_account_raise_actionable_error(self) -> None:
        client = self._client_with_entries(
            [
                {"domain": "alexa_media", "title": "Account A", "data": {"email": "a@example.com"}},
                {"domain": "alexa_media", "title": "Account B", "data": {"email": "b@example.com"}},
            ]
        )
        err_type = HAError
        with self.assertRaises(err_type) as ctx:
            client._find_alexa_media_entry()
        self.assertIn("set account", str(ctx.exception))


class MissingAlexaYamlTest(_TempConfigCase):
    """alexa.yaml is optional: absence errors clearly and is never created."""

    async def test_missing_alexa_yaml_raises_and_is_not_created(self) -> None:
        yaml_path = self.config_dir / "alexa.yaml"
        err_type = HAError
        with self.assertRaises(err_type) as ctx:
            fa._load_yaml_mapping(yaml_path, label="Alexa YAML")
        self.assertIn("does not exist", str(ctx.exception))
        self.assertFalse(yaml_path.exists())


class NoHaaskaDependencyTest(unittest.TestCase):
    """HAASKA is a documentation concept only, never a code dependency."""

    def test_no_haaska_import_in_runtime_modules(self) -> None:
        pattern = re.compile(r"^\s*(?:import|from)\s+haaska\b", re.MULTILINE)
        offenders = [
            path.name
            for path in COMPONENT_ROOT.glob("*.py")
            if pattern.search(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(offenders, [])


class ReportDirectoryCreationTest(_TempConfigCase):
    """The report directory appears only on the first report write."""

    async def test_first_report_write_creates_missing_output_dir(self) -> None:
        hass = FakeHass(str(self.config_dir))
        client = client_mod.AlexaCloudClient(hass, None)
        report_dir = self.config_dir / "alexa_surface_manager"
        self.assertFalse(report_dir.exists())

        written = await client.async_write_report(
            "check_alexa_session", {"status": "ok"}, "alexa_surface_manager"
        )

        self.assertTrue(report_dir.is_dir())
        written_path = Path(written)
        self.assertEqual(written_path.parent, report_dir)
        payload = json.loads(written_path.read_text(encoding="utf-8"))
        self.assertEqual(payload, {"status": "ok"})


class UninstallPreservationTest(_TempConfigCase):
    """Removing the integration must never delete user data or Alexa state."""

    def test_no_config_entry_removal_hook_exists(self) -> None:
        # No async_remove_entry: HA runs no integration code at entry removal,
        # so nothing on disk (or on the Alexa side) can be touched.
        self.assertFalse(hasattr(fa, "async_remove_entry"))

    async def test_unload_preserves_user_and_policy_files(self) -> None:
        protected = {
            self.config_dir / "alexa.yaml": "smart_home:\n  filter: {}\n",
            self.config_dir / "alexa_surface_manager" / "ignore.yaml": "ignore: {}\n",
            self.config_dir / "alexa_surface_manager" / "semantic_devices.yaml": "devices: {}\n",
            self.config_dir / "alexa_surface_manager" / "build_repair_plan_20260101_000000.json": "{}\n",
        }
        for path, content in protected.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

        hass = FakeHass(str(self.config_dir))
        entry = FakeEntry()
        await fa.async_setup_entry(hass, entry)
        self.assertTrue(await fa.async_unload_entry(hass, entry))

        for path, content in protected.items():
            self.assertTrue(path.exists(), f"{path.name} was deleted")
            self.assertEqual(path.read_text(encoding="utf-8"), content)


class ConfigFlowValidationTest(unittest.TestCase):
    """Invalid options are rejected in-form with no partial entry state."""

    def _flow(self):
        flow = cf.AlexaSurfaceManagerConfigFlow()
        flow._existing = False
        return flow

    def test_invalid_room_map_json_shows_error_and_creates_nothing(self) -> None:
        result = asyncio.run(
            self._flow().async_step_user({cf.CONF_ROOM_NAME_MAP: "{not json"})
        )
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["errors"], {cf.CONF_ROOM_NAME_MAP: "invalid_room_name_map"})

    def test_valid_input_creates_single_instance_entry(self) -> None:
        result = asyncio.run(
            self._flow().async_step_user(
                {cf.CONF_OUTPUT_DIR: "reports", cf.CONF_ROOM_NAME_MAP: '{"Studio": "Study"}'}
            )
        )
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["options"][cf.CONF_OUTPUT_DIR], "reports")
        self.assertEqual(result["options"][cf.CONF_ROOM_NAME_MAP], {"Studio": "Study"})


if __name__ == "__main__":
    unittest.main()
