"""C6: privacy masking / report leakage.

Loads client.py in isolation (stubs for yarl/alexapy/homeassistant) and checks
two leaks:
  1. stable_mask must not echo the raw suffix of the value it masks.
  2. async_delete_endpoint must not surface the raw Amazon response body.

Asserts the safe (post-fix) contract, so it fails (red) on the pre-fix code and
passes (green) after the fix. No real Home Assistant or Alexa call is made.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _install(name: str, **attrs: object) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    sys.modules[name] = module
    return module


class _StubHomeAssistantError(Exception):
    pass


def _load_client():
    _install("yarl", URL=type("URL", (), {}))
    _install("alexapy", AlexaAPI=type("AlexaAPI", (), {}), AlexaLogin=type("AlexaLogin", (), {}))
    _install("homeassistant")
    _install("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}))
    _install("homeassistant.exceptions", HomeAssistantError=_StubHomeAssistantError)
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_client_c6", ROOT / "client.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cm = _load_client()


SENSITIVE_INPUTS = [
    "light.soggiorno_lampada_segreta",       # entity/endpoint id
    "G2A0R3X9ZQ7KLMNP",                        # opaque endpoint id
    "SN-ABC123456789",                         # serial-like
    "beta.tester@example.com",              # email-like
    "amzn1.account.AGXYZ0099887766",           # account id
]


class StableMaskTest(unittest.TestCase):
    def test_omits_raw_suffix(self):
        for raw in SENSITIVE_INPUTS:
            masked = cm.stable_mask(raw)
            self.assertNotIn(raw, masked, f"full raw value leaked for {raw!r}")
            self.assertNotIn(raw[-8:], masked, f"raw suffix leaked for {raw!r} -> {masked!r}")

    def test_deterministic(self):
        for raw in SENSITIVE_INPUTS:
            self.assertEqual(cm.stable_mask(raw), cm.stable_mask(raw))

    def test_distinguishable_for_correlation(self):
        masked = [cm.stable_mask(raw) for raw in SENSITIVE_INPUTS]
        self.assertEqual(len(set(masked)), len(masked), "masked values collide, correlation lost")

    def test_empty_and_none(self):
        self.assertEqual(cm.stable_mask(""), "")
        self.assertEqual(cm.stable_mask(None), "")


class DeleteEndpointBodyTest(unittest.TestCase):
    RAW_BODY = json.dumps({
        "error": "ENDPOINT_UNREACHABLE",
        "applianceId": "AAA#light.soggiorno_lampada_segreta",
        "serialNumber": "SN-ABC123456789",
        "email": "beta.tester@example.com",
        "accountId": "amzn1.account.AGXYZ0099887766",
    })
    SENSITIVE_MARKERS = [
        "light.soggiorno_lampada_segreta",
        "SN-ABC123456789",
        "beta.tester@example.com",
        "amzn1.account.AGXYZ0099887766",
        "ENDPOINT_UNREACHABLE",
    ]

    def _client(self):
        row = {
            "name": "Lampada",
            "entity_id": "light.soggiorno",
            "endpoint_id": "endpoint-1",
            "appliance_id": "AAA#light.soggiorno_lampada_segreta",
        }
        raw_body = self.RAW_BODY

        class _Resp:
            status = 500

            async def text(self):
                return raw_body

        async def _fake_static_request(method, login, path, *a, **k):
            return _Resp()

        cm.AlexaAPI._static_request = _fake_static_request

        class FakeClient(cm.AlexaCloudClient):
            def __init__(self):
                self.account = None
                self._row = row

            async def async_fetch_inventory(self):
                return {"endpoints": [self._row], "groups": [], "members": []}

            def _select_endpoints(self, inventory, selector):
                return [self._row]

            def _validate_selection(self, rows, allow_multiple):
                return None

            async def _async_login(self):
                class _L:
                    async def close(self_inner):
                        return None
                return _L()

        return FakeClient()

    def test_execute_result_has_no_raw_body(self):
        client = self._client()
        result = asyncio.run(client.async_delete_endpoint(
            {"name": "Lampada"},
            expected_current_name="Lampada",
            confirm=True,
            execute=True,
            allow_multiple=False,
        ))
        blob = json.dumps(result)
        for marker in self.SENSITIVE_MARKERS:
            self.assertNotIn(marker, blob, f"raw Amazon body leaked marker {marker!r}")
        row = result["rows"][0]
        self.assertNotIn("body", row, "raw body field still present")
        self.assertEqual(row["status"], 500, "status code diagnostic lost")
        self.assertFalse(row["ok"], "ok flag diagnostic lost")
        # a redacted/hash + length representation should remain for correlation
        self.assertTrue(row.get("body_digest"), "no sanitized body digest kept")
        self.assertEqual(row.get("body_length"), len(self.RAW_BODY))

    def test_dry_run_has_no_body(self):
        client = self._client()
        result = asyncio.run(client.async_delete_endpoint(
            {"name": "Lampada"},
            expected_current_name=None,
            confirm=False,
            execute=False,
            allow_multiple=False,
        ))
        row = result["rows"][0]
        self.assertNotIn("body", row)
        self.assertEqual(row["status"], "DRY_RUN")


if __name__ == "__main__":
    unittest.main()
