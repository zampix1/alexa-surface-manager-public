"""Containment tests for report writes (audit finding C5).

These tests intentionally avoid importing the real Home Assistant and alexapy
packages. Lightweight stubs are injected so that ``client.py`` can be loaded in
isolation, mirroring the module-loading style used by the other unit tests.

The contract under test: ``AlexaCloudClient.async_write_report`` must confine
its output to the Home Assistant config directory. A traversal (``..``) or an
absolute ``output_dir`` must be rejected instead of writing outside ``/config``.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _install_stub(name: str, **attrs: object) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


class _StubHomeAssistantError(Exception):
    """Stand-in for homeassistant.exceptions.HomeAssistantError."""


def _load_client_module():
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
        "alexa_surface_manager_client_test", ROOT / "client.py"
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


class ReportWriteContainmentTest(unittest.TestCase):
    """Validate that report writes stay under the config directory."""

    def setUp(self) -> None:
        self.client_module = _load_client_module()
        self.error_type = self.client_module.HomeAssistantError
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.config_dir = Path(self._tmp.name) / "config"
        self.config_dir.mkdir()
        self.client = self.client_module.AlexaCloudClient(
            _FakeHass(str(self.config_dir))
        )

    def _write(self, output_dir: str) -> str:
        return asyncio.run(
            self.client.async_write_report("report", {"ok": True}, output_dir)
        )

    def test_writes_inside_config_dir(self) -> None:
        result = Path(self._write("alexa_surface_manager"))
        self.assertTrue(result.exists())
        self.assertEqual(result.resolve().parent, (self.config_dir / "alexa_surface_manager").resolve())

    def test_rejects_parent_traversal(self) -> None:
        with self.assertRaises(self.error_type):
            self._write("../escape")
        escaped = self.config_dir.parent / "escape"
        self.assertFalse(escaped.exists(), "report escaped the config directory")

    def test_rejects_absolute_output_dir(self) -> None:
        outside = Path(self._tmp.name) / "outside"
        with self.assertRaises(self.error_type):
            self._write(str(outside))
        self.assertFalse(outside.exists(), "report escaped via absolute path")


if __name__ == "__main__":
    unittest.main()
