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
- removing the integration deletes nothing, including user/policy files
  and reports. Explicit YAML can resume after removal.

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
from unittest.mock import AsyncMock

from test_s4b1a_config_entry_unload import diag, fa  # coordinator and HA stubs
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
        self.active: dict = {}

    def async_register(self, domain, service, handler, schema=None, **kw) -> None:
        if domain != DOMAIN or service in self.active:
            raise AssertionError(f"Unexpected or duplicate registration: {domain}.{service}")
        self.active[service] = handler
        self.registered.append(service)

    def async_remove(self, domain, service) -> None:
        if domain != DOMAIN:
            raise AssertionError(f"Unexpected service domain: {domain}")
        del self.active[service]
        self.removed.append(service)


class CountingHttp:
    def __init__(self) -> None:
        self.views: list[object] = []

    def register_view(self, view) -> None:
        self.views.append(view)


class FakeConfigEntries:
    def __init__(self, hass, *, entries=(), unload_result: bool = True) -> None:
        self.hass = hass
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

    async def async_unload(self, entry) -> bool:
        if not await fa.async_unload_entry(self.hass, entry):
            return False
        while entry.on_unload:
            entry.on_unload.pop()()
        return True

    async def async_reload(self, entry_id) -> bool:
        entry = next(item for item in self._entries if item.entry_id == entry_id)
        return await self.async_unload(entry) and await fa.async_setup_entry(self.hass, entry)


class FakeHass:
    def __init__(self, base: str, *, entries=(), unload_result: bool = True) -> None:
        self.config = FakeConfig(base)
        self.bus = FakeBus()
        self.services = CountingServices()
        self.http = CountingHttp()
        self.config_entries = FakeConfigEntries(self, entries=entries, unload_result=unload_result)
        self.data: dict = {}
        self.tasks: list[object] = []

    def async_create_task(self, coro):
        self.tasks.append(coro)
        return None

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class FakeEntry:
    def __init__(self, data=None, options=None) -> None:
        self.entry_id = "fixture"
        self.disabled_by = None
        self.data = data or {}
        self.options = options or {}
        self.listeners = []
        self.on_unload = []

    def add_update_listener(self, listener):
        self.listeners.append(listener)
        return lambda: self.listeners.remove(listener)

    def async_on_unload(self, unsubscribe):
        self.on_unload.append(unsubscribe)

    async def update_options(self, hass, **options):
        self.options = options
        for listener in list(self.listeners):
            await listener(hass, self)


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
            self.assertIn(fa.DATA_CLIENT, hass.data[DOMAIN])
            self.assertEqual(hass.data[DOMAIN][fa.CONF_OUTPUT_DIR], fa.DEFAULT_OUTPUT_DIR)
            self.assertTrue(hass.data[DOMAIN][fa.DATA_PANEL_REGISTERED])
            unloaded = await hass.config_entries.async_unload(entry)
            await fa.async_remove_entry(hass, entry)
        finally:
            client_mod.AlexaLogin = original_login

        self.assertTrue(result)
        self.assertTrue(unloaded)
        self.assertNotIn(DOMAIN, hass.data)
        self.assertFalse(hass.services.active)
        self.assertCountEqual(hass.services.registered, hass.services.removed)
        self.assertFalse(entry.listeners)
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

    async def test_unload_then_setup_keeps_one_active_registration(self) -> None:
        hass = FakeHass(str(self.config_dir))
        entry = FakeEntry()
        await fa.async_setup_entry(hass, entry)
        stale = hass.services.active[fa.SERVICE_START_DISCOVERY]
        self.assertTrue(await hass.config_entries.async_unload(entry))
        self.assertFalse(hass.services.active)
        self.assertTrue(await fa.async_unload_entry(hass, entry))
        await fa.async_remove_entry(hass, entry)
        entry = FakeEntry()
        await fa.async_setup_entry(hass, entry)
        await fa.async_setup_entry(hass, entry)

        with self.assertRaisesRegex(HAError, "configuration changed"):
            await stale(types.SimpleNamespace(context=types.SimpleNamespace(user_id=None)))
        self.assertEqual(len(hass.http.views), 4)
        self.assertEqual(len(hass.services.active), EXPECTED_SERVICE_COUNT)
        self.assertEqual(len(hass.services.removed), EXPECTED_SERVICE_COUNT)
        self.assertEqual(len(entry.listeners), 1)
        self.assertEqual(len(hass.config_entries.forwarded), 2)

    async def test_options_reload_switches_services_and_diagnostics_and_revokes_previews(self) -> None:
        entry = FakeEntry()
        hass = FakeHass(str(self.config_dir), entries=[entry])
        await fa.async_setup_entry(hass, entry)
        old = await diag.async_get_diagnostics_coordinator(hass)
        client = fa._client(hass)
        previews = hass.data[DOMAIN]["_panel_previews"] = {"pending": object()}
        hass.data[DOMAIN]["last_inventory"] = {"obsolete": True}
        call = types.SimpleNamespace(data={})

        await entry.update_options(hass, output_dir="second", room_name_map={"Study": "Office"})
        self.assertEqual(fa._output_dir(hass, call), "second")
        self.assertEqual(fa._alexa_room_name_for_area(hass, "Study"), "Office")
        self.assertIsNot(fa._client(hass), client)
        self.assertFalse(previews)
        self.assertNotIn("_panel_previews", hass.data[DOMAIN])
        self.assertNotIn("last_inventory", hass.data[DOMAIN])
        refreshed = await diag.async_get_diagnostics_coordinator(hass)
        self.assertIsNot(refreshed, old)
        self.assertEqual(Path(refreshed.data["output_dir"]), self.config_dir / "second")

        await entry.update_options(hass)
        self.assertEqual(fa._output_dir(hass, call), fa.DEFAULT_OUTPUT_DIR)
        self.assertEqual(fa._alexa_room_name_for_area(hass, "Study"), "Study")
        self.assertEqual(len(entry.listeners), 1)
        self.assertEqual(len(hass.config_entries.forwarded), 3)
        self.assertEqual(len(hass.services.active), EXPECTED_SERVICE_COUNT)
        self.assertEqual(len(hass.http.views), 4)
        await hass.config_entries.async_unload(entry)
        self.assertFalse(entry.listeners)

    async def test_failed_unload_keeps_entry_usable_and_listener_until_success(self) -> None:
        entry = FakeEntry()
        hass = FakeHass(str(self.config_dir), entries=[entry], unload_result=False)
        await fa.async_setup_entry(hass, entry)
        original = fa._client(hass)
        self.assertFalse(await hass.config_entries.async_unload(entry))
        self.assertIs(fa._client(hass), original)
        self.assertEqual(len(entry.listeners), 1)
        self.assertTrue(hass.data[DOMAIN][fa.DATA_PANEL_REGISTERED])
        self.assertEqual(len(hass.services.active), EXPECTED_SERVICE_COUNT)
        hass.config_entries.unload_result = True
        self.assertTrue(await hass.config_entries.async_unload(entry))
        self.assertFalse(entry.listeners)
        self.assertNotIn(DOMAIN, hass.data)

    async def test_platform_setup_exception_leaves_no_live_services_or_listener(self) -> None:
        hass = FakeHass(str(self.config_dir))
        entry = FakeEntry()
        hass.config_entries.async_forward_entry_setups = AsyncMock(side_effect=RuntimeError("setup failed"))
        with self.assertRaisesRegex(RuntimeError, "setup failed"):
            await fa.async_setup_entry(hass, entry)
        self.assertFalse(entry.listeners)
        self.assertFalse(hass.services.active)
        self.assertNotIn(DOMAIN, hass.data)

    async def test_panel_registration_guard_is_idempotent(self) -> None:
        hass = FakeHass(str(self.config_dir))
        hass.data[DOMAIN] = {}
        fa._async_register_panel(hass)
        fa._async_register_panel(hass)
        self.assertEqual(len(hass.http.views), 4)


class YamlSetupTest(_TempConfigCase):
    """Legacy YAML setup still supported when no config entry exists."""

    async def test_empty_component_setup_never_enables_yaml_fallback(self) -> None:
        entry = FakeEntry()
        hass = FakeHass(str(self.config_dir))
        await fa.async_setup(hass, {})
        self.assertNotIn(DOMAIN, hass.data)
        self.assertFalse(hass.services.active)
        await fa.async_setup_entry(hass, entry)
        entry.disabled_by = "user"
        await hass.config_entries.async_unload(entry)
        await fa.async_remove_entry(hass, entry)
        self.assertNotIn(DOMAIN, hass.data)
        self.assertFalse(hass.services.active)
        self.assertFalse(hass.tasks)

    async def test_deferred_yaml_resumes_on_removal_but_not_on_reload(self) -> None:
        entry = FakeEntry(options={"output_dir": "entry"})
        hass = FakeHass(str(self.config_dir), entries=[entry])
        await fa.async_setup(hass, {DOMAIN: {"output_dir": "legacy"}})
        self.assertFalse(hass.tasks)
        await fa.async_setup_entry(hass, entry)
        await hass.config_entries.async_reload(entry.entry_id)
        self.assertFalse(hass.tasks)
        self.assertEqual(hass.data[DOMAIN][fa.CONF_OUTPUT_DIR], "entry")
        await hass.config_entries.async_unload(entry)
        await fa.async_remove_entry(hass, entry)
        await fa.async_remove_entry(hass, entry)
        self.assertEqual(hass.data[DOMAIN][fa.CONF_OUTPUT_DIR], "legacy")
        self.assertEqual(len(hass.tasks), 2)
        self.assertEqual(len(hass.services.active), EXPECTED_SERVICE_COUNT)
        self.assertEqual(len(hass.http.views), 4)

    async def test_disabling_last_entry_activates_only_explicit_yaml(self) -> None:
        entry = FakeEntry(options={"output_dir": "entry"})
        hass = FakeHass(str(self.config_dir), entries=[entry])
        await fa.async_setup(hass, {DOMAIN: {}})
        await fa.async_setup_entry(hass, entry)
        entry.disabled_by = "user"
        await hass.config_entries.async_unload(entry)
        self.assertEqual(hass.data[DOMAIN][fa.CONF_OUTPUT_DIR], fa.DEFAULT_OUTPUT_DIR)
        self.assertFalse(entry.listeners)
        self.assertEqual(len(hass.tasks), 2)
        self.assertEqual(len(hass.services.active), EXPECTED_SERVICE_COUNT)

    async def test_service_waiting_for_admin_check_cannot_cross_a_source_change(self) -> None:
        hass = FakeHass(str(self.config_dir))
        await fa.async_setup(hass, {DOMAIN: {}})
        entry = FakeEntry(options={"output_dir": "new"})

        async def change_source(user_id):
            await fa.async_setup_entry(hass, entry)
            return types.SimpleNamespace(is_admin=True, is_active=True)

        hass.auth = types.SimpleNamespace(async_get_user=change_source)
        call = types.SimpleNamespace(context=types.SimpleNamespace(user_id="fixture"), data={})
        with self.assertRaisesRegex(HAError, "configuration changed"):
            await hass.services.active[fa.SERVICE_START_DISCOVERY](call)
        self.assertEqual(list(self.config_dir.iterdir()), [])
        self.assertEqual(len(hass.services.registered), EXPECTED_SERVICE_COUNT)

    async def test_yaml_owns_platforms_if_first_and_recovers_its_options(self) -> None:
        entry = FakeEntry(data={"account": "selected"}, options={"output_dir": "entry"})
        entry.disabled_by = "user"
        hass = FakeHass(str(self.config_dir), entries=[entry])
        yaml = {"output_dir": "legacy", "account": "legacy", "room_name_map": {"Study": "Office"}}
        await fa.async_setup(hass, {DOMAIN: yaml})
        coordinator = await diag.async_get_diagnostics_coordinator(hass)
        entry.disabled_by = None
        await fa.async_setup_entry(hass, entry)
        self.assertEqual(fa._client(hass).account, "selected")
        self.assertEqual(Path(coordinator.data["output_dir"]), self.config_dir / "entry")
        self.assertEqual(fa._alexa_room_name_for_area(hass, "Study"), "Study")
        previews = hass.data[DOMAIN]["_panel_previews"] = {"pending": object()}
        hass.data[DOMAIN]["last_inventory"] = {"obsolete": True}
        await hass.config_entries.async_unload(entry)
        await fa.async_remove_entry(hass, entry)
        self.assertFalse(previews)
        self.assertNotIn("last_inventory", hass.data[DOMAIN])
        self.assertEqual(fa._client(hass).account, "legacy")
        self.assertEqual(Path(coordinator.data["output_dir"]), self.config_dir / "legacy")
        self.assertEqual(fa._alexa_room_name_for_area(hass, "Study"), "Office")
        self.assertFalse(hass.config_entries.forwarded)
        self.assertFalse(hass.config_entries.unloaded)
        self.assertEqual(len(hass.tasks), 2)
        self.assertEqual(len(hass.services.registered), EXPECTED_SERVICE_COUNT)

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

    async def test_unload_and_removal_preserve_user_and_policy_files(self) -> None:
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
        self.assertTrue(await hass.config_entries.async_unload(entry))
        await fa.async_remove_entry(hass, entry)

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
