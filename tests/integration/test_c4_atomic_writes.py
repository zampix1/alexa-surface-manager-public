"""C4: runtime-critical files must be written atomically.

Loads the real ``alexa_surface_manager`` package with lightweight stubs (same approach as
test_c3_confirm_gating) and exercises the atomic write helper plus the
policy-apply path. No real Home Assistant, Alexa, or runtime file is touched.

Asserts the *safe* (post-fix) contract, so tests fail (red) against the pre-fix
code (no atomic helper; service writes via Path.write_text) and pass (green)
after the fix.
"""

from __future__ import annotations

import importlib
import sys
import tempfile
import types
from pathlib import Path
import unittest

from asm_test_paths import COMPONENT as ROOT

PKG_PARENT = ROOT.parent


def _install(name: str, **attrs: object) -> types.ModuleType:
    module = sys.modules.get(name)
    if module is None:
        module = types.ModuleType(name)
        sys.modules[name] = module
    for key, value in attrs.items():
        setattr(module, key, value)
    if "." in name:
        parent_name, _, child = name.rpartition(".")
        parent = sys.modules.get(parent_name)
        if parent is not None:
            setattr(parent, child, module)
    return module


class _StubHomeAssistantError(Exception):
    pass


class _StubUnauthorized(Exception):
    pass


def _install_stubs() -> None:
    _install("yarl", URL=type("URL", (), {}))
    _install("alexapy", AlexaAPI=type("AlexaAPI", (), {}), AlexaLogin=type("AlexaLogin", (), {}))
    web = types.ModuleType("aiohttp.web")
    for attr in ("Response", "Request", "Application", "json_response", "HTTPFound"):
        setattr(web, attr, type(attr, (), {}))
    _install("aiohttp", web=web)
    sys.modules["aiohttp.web"] = web
    _install("homeassistant")
    _install("homeassistant.config_entries", ConfigEntry=type("ConfigEntry", (), {}))
    _install("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}), ServiceCall=type("ServiceCall", (), {}))
    _install("homeassistant.exceptions", HomeAssistantError=_StubHomeAssistantError, Unauthorized=_StubUnauthorized)
    _install("homeassistant.components")
    _install("homeassistant.components.http", HomeAssistantView=type("HomeAssistantView", (), {}))
    _install("homeassistant.helpers")
    cv = types.ModuleType("homeassistant.helpers.config_validation")
    cv.boolean = bool
    cv.string = str
    cv.entity_id = str
    cv.ensure_list = lambda value: value if isinstance(value, list) else ([] if value is None else [value])
    sys.modules["homeassistant.helpers.config_validation"] = cv
    setattr(sys.modules["homeassistant.helpers"], "config_validation", cv)
    _install("homeassistant.helpers.area_registry", async_get=lambda hass: getattr(hass, "_area_registry", None))
    _install("homeassistant.helpers.device_registry", async_get=lambda hass: getattr(hass, "_device_registry", None))
    _install("homeassistant.helpers.entity_registry", async_get=lambda hass: getattr(hass, "_entity_registry", None))
    _install("homeassistant.helpers.discovery", async_load_platform=lambda *a, **k: None)


_install_stubs()
if str(PKG_PARENT) not in sys.path:
    sys.path.insert(0, str(PKG_PARENT))
fa = importlib.import_module("alexa_surface_manager")


class AtomicWriteHelperTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.target = self.dir / "ignore.yaml"
        self.target.write_text("original: true\n", encoding="utf-8")

    def _temps(self) -> list:
        return [p for p in self.dir.iterdir() if p != self.target]

    def test_success_updates_and_leaves_no_temp(self) -> None:
        fa._atomic_write_text(self.target, "updated: true\n")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "updated: true\n")
        self.assertEqual(self._temps(), [], "temporary file left behind after success")

    def test_replace_failure_preserves_original_and_cleans_temp(self) -> None:
        original_replace = fa.os.replace
        self.addCleanup(setattr, fa.os, "replace", original_replace)

        def boom(src, dst):
            raise OSError("simulated replace failure")

        fa.os.replace = boom
        with self.assertRaises(OSError):
            fa._atomic_write_text(self.target, "updated: true\n")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "original: true\n",
                         "original file was corrupted on write failure")
        self.assertEqual(self._temps(), [], "temporary file left behind after failure")

    def test_fsync_failure_preserves_original_and_cleans_temp(self) -> None:
        original_fsync = fa.os.fsync
        self.addCleanup(setattr, fa.os, "fsync", original_fsync)

        def boom(fd):
            raise OSError("simulated fsync failure")

        fa.os.fsync = boom
        with self.assertRaises(OSError):
            fa._atomic_write_text(self.target, "updated: true\n")
        self.assertEqual(self.target.read_text(encoding="utf-8"), "original: true\n",
                         "original file was corrupted on fsync failure")
        self.assertEqual(self._temps(), [], "temporary file left behind after failure")


class IgnorePolicyApplyTest(unittest.TestCase):
    RENDERED = "homeless_entities:\n- script.foo\n"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.config = Path(self._tmp.name)
        self.policy = self.config / "alexa_surface_manager" / "ignore.yaml"
        self.policy.parent.mkdir(parents=True, exist_ok=True)
        self.policy.write_text("homeless_entities:\n- script.original\n", encoding="utf-8")

    def _apply(self, *, execute: bool, confirm: bool):
        return fa._apply_ignore_policy_report(
            {"rendered_yaml": self.RENDERED},
            self.config,
            "alexa_surface_manager/ignore.yaml",
            execute=execute,
            confirm=confirm,
        )

    def test_service_uses_atomic_write(self) -> None:
        pw = fa.policy_writers
        original = pw._atomic_write_text
        calls: list = []

        def spy(path, text):
            calls.append((Path(path), text))

        pw._atomic_write_text = spy
        self.addCleanup(setattr, pw, "_atomic_write_text", original)

        self._apply(execute=True, confirm=True)
        self.assertTrue(calls, "policy apply did not route the target write through the atomic helper")
        self.assertEqual(calls[0][0], self.policy.resolve())

    def test_successful_apply_updates_file_and_backs_up(self) -> None:
        result = self._apply(execute=True, confirm=True)
        self.assertEqual(result["status"], "EXECUTED")
        self.assertEqual(self.policy.read_text(encoding="utf-8"), self.RENDERED)
        backups = list(self.policy.parent.glob("ignore.yaml.bak_alexa_surface_manager_*"))
        self.assertEqual(len(backups), 1, "backup not created")
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "homeless_entities:\n- script.original\n")

    def test_backups_preserve_exact_bytes_and_never_reuse_names(self):
        first = b"# first\r\nhomeless_entities: []\r\n"
        second = b"# second\r\nhomeless_entities: []\r\n"
        self.policy.write_bytes(first)
        one = Path(self._apply(execute=True, confirm=True)["backup_path"])
        self.policy.write_bytes(second)
        two = Path(self._apply(execute=True, confirm=True)["backup_path"])
        self.assertNotEqual(one, two)
        self.assertEqual((one.read_bytes(), two.read_bytes()), (first, second))
        self.assertIsNone(self._apply(execute=True, confirm=True)["backup_path"])

    def test_backup_failure_or_changed_input_prevents_replacement(self):
        from unittest.mock import patch
        before = self.policy.read_bytes()
        with patch.object(fa.os, "fsync", side_effect=OSError("test")):
            with self.assertRaises(OSError):
                self._apply(execute=True, confirm=True)
        self.assertEqual(list(self.policy.parent.iterdir()), [self.policy])
        for old in (None, b"outdated"):
            with self.assertRaises(OSError):
                fa._backup_before_write(self.policy, old)
        self.assertEqual(self.policy.read_bytes(), before)

    def test_dry_run_does_not_write(self) -> None:
        result = self._apply(execute=False, confirm=False)
        self.assertNotEqual(result["status"], "EXECUTED")
        self.assertEqual(self.policy.read_text(encoding="utf-8"), "homeless_entities:\n- script.original\n")
        self.assertEqual(list(self.policy.parent.glob("ignore.yaml.bak_alexa_surface_manager_*")), [])


if __name__ == "__main__":
    unittest.main()
