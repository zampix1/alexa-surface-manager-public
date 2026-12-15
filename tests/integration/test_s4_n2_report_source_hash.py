"""N2: pin the source report by hash so apply can't run the wrong report.

Unit-tests ``_source_report_fingerprint`` and drives the real
``apply_alexa_yaml_plan`` handler to prove that a mismatched
``expected_source_hash`` is refused *before* any write, while a matching hash
proceeds and records the source fingerprint. Stubs stand in for the Home
Assistant / alexapy import surface; no real HA or Alexa call is made.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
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
HAError = fa.HomeAssistantError


class FakeCall:
    def __init__(self, data):
        self.data = data
        self.context = types.SimpleNamespace(user_id=None)


class FingerprintUnitTest(unittest.TestCase):
    def _tmpfile(self, text: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name) / "report.json"
        p.write_text(text, encoding="utf-8")
        return p

    def test_no_expected_returns_fingerprint(self):
        p = self._tmpfile('{"a": 1}')
        fp = fa._source_report_fingerprint(p, FakeCall({}))
        self.assertEqual(fp["sha256"], hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(fp["path"], str(p))

    def test_matching_hash_passes(self):
        p = self._tmpfile('{"a": 1}')
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        fp = fa._source_report_fingerprint(p, FakeCall({"expected_source_hash": digest.upper()}))
        self.assertEqual(fp["sha256"], digest)

    def test_mismatch_raises(self):
        p = self._tmpfile('{"a": 1}')
        with self.assertRaises(HAError):
            fa._source_report_fingerprint(p, FakeCall({"expected_source_hash": "deadbeef"}))


# --- apply_alexa_yaml_plan handler --------------------------------------------

class FakeConfig:
    def __init__(self, base): self._base = base
    def path(self, *parts): return str(Path(self._base, *parts))


class FakeBus:
    def __init__(self): self.events = []
    def async_fire(self, event, data=None): self.events.append((event, data))


class FakeServices:
    def __init__(self): self.handlers = {}
    def async_register(self, domain, name, handler, schema=None): self.handlers[name] = handler


class FakeHass:
    def __init__(self, base):
        self.config = FakeConfig(base)
        self.bus = FakeBus()
        self.services = FakeServices()
        self.data = {fa.DOMAIN: {}}

    async def async_add_executor_job(self, func, *args):
        return func(*args)


class FakeClient(fa.AlexaCloudClient):
    async def async_write_report(self, prefix, payload, output_dir):
        return f"{prefix}.json"


class ApplyYamlPlanSourcePinTest(unittest.TestCase):
    def _setup(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config_dir = Path(tmp.name) / "config"
        (config_dir / "alexa_surface_manager").mkdir(parents=True)
        # runtime target file the apply would rewrite
        alexa = config_dir / "alexa.yaml"
        alexa.write_text("smart_home:\n  entities: []\n", encoding="utf-8")
        # a minimal plan report (no actions -> NO_CHANGE on a matching apply)
        plan = config_dir / "alexa_surface_manager" / "build_alexa_yaml_plan_20260101_000000.json"
        plan.write_text(json.dumps({"safe_actions": [], "source_yaml_path": "alexa.yaml"}), encoding="utf-8")
        hass = FakeHass(str(config_dir))
        client = FakeClient(hass)
        hass.data[fa.DOMAIN][fa.DATA_CLIENT] = client
        fa._async_register_services(hass)
        handler = hass.services.handlers[fa.SERVICE_APPLY_ALEXA_YAML_PLAN]
        return hass, handler, alexa, plan

    def test_mismatch_refuses_before_write(self):
        hass, handler, alexa, plan = self._setup()
        before = alexa.read_text(encoding="utf-8")
        with self.assertRaises(HAError):
            asyncio.run(handler(FakeCall({
                "execute": True, "confirm": True,
                "plan_path": str(plan), "expected_source_hash": "0" * 64,
            })))
        self.assertEqual(alexa.read_text(encoding="utf-8"), before, "alexa.yaml mutated despite hash mismatch")

    def test_matching_hash_proceeds_and_records_source(self):
        hass, handler, alexa, plan = self._setup()
        digest = hashlib.sha256(plan.read_bytes()).hexdigest()
        asyncio.run(handler(FakeCall({
            "execute": True, "confirm": True,
            "plan_path": str(plan), "expected_source_hash": digest,
        })))
        report = hass.data[fa.DOMAIN]["last_apply_alexa_yaml_plan"]
        self.assertEqual(report["source_report"]["sha256"], digest)

    def test_no_hash_is_backward_compatible(self):
        hass, handler, alexa, plan = self._setup()
        asyncio.run(handler(FakeCall({"execute": False, "plan_path": str(plan)})))
        report = hass.data[fa.DOMAIN]["last_apply_alexa_yaml_plan"]
        self.assertIn("sha256", report["source_report"])


if __name__ == "__main__":
    unittest.main()
