"""S4-A5 / N1c: bounded timeout, throttling and read-only retry.

Loads client.py in isolation (stubs for yarl/alexapy/homeassistant) and drives
the real _async_gql / _request_with_retry / async_delete_endpoint with a fake
AlexaAPI._static_request. Backoff sleeps are stubbed to zero, so no real time
passes. No real Home Assistant or Alexa call is made; no real ids/tokens/bodies.

Contract: read-only calls (retry_safe=True) retry a bounded number of times on
transient timeout/5xx/empty responses; 429 is always raised as throttling and
never retried nor classified as auth; mutations and the Phoenix delete
(retry_safe=False) never retry. Messages are bounded and sanitized.
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _install(name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[name] = m
    return m


class _StubHAError(Exception):
    pass


def _load_client():
    _install("yarl", URL=lambda *a, **k: object())
    _install("alexapy", AlexaAPI=type("AlexaAPI", (), {}), AlexaLogin=type("AlexaLogin", (), {}))
    _install("homeassistant")
    _install("homeassistant.core", HomeAssistant=type("HomeAssistant", (), {}))
    _install("homeassistant.exceptions", HomeAssistantError=_StubHAError)
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_client_a5", ROOT / "client.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cm = _load_client()
HAError = cm.HomeAssistantError


class FakeResponse:
    def __init__(self, status, text="{}"):
        self.status = status
        self._t = text

    async def text(self):
        return self._t


class Spy:
    """Yields a sequence of behaviors (FakeResponse | None | Exception) per call."""

    def __init__(self, behaviors):
        self.behaviors = list(behaviors)
        self.calls = 0

    async def __call__(self, method, login, path, data=None):
        b = self.behaviors[min(self.calls, len(self.behaviors) - 1)]
        self.calls += 1
        if isinstance(b, BaseException):
            raise b
        return b


class _FakeLogin:
    async def close(self):
        return None


class RetryClient(cm.AlexaCloudClient):
    def __init__(self):
        self.account = None
        self.sleeps = []

    async def _sleep(self, seconds):
        self.sleeps.append(seconds)  # no real delay

    async def _async_login(self):
        return _FakeLogin()


def _run(coro):
    return asyncio.run(coro)


class HelperUnitTest(unittest.TestCase):
    def test_transient_status_classifier(self):
        for s in (408, 500, 502, 503, 504):
            self.assertTrue(cm._is_transient_status(s))
        for s in (200, 401, 403, 429, None):
            self.assertFalse(cm._is_transient_status(s))


class GqlRetryTest(unittest.TestCase):
    def setUp(self):
        self.client = RetryClient()

    def _set(self, behaviors):
        self.spy = Spy(behaviors)
        cm.AlexaAPI._static_request = self.spy

    def test_read_retries_then_succeeds_on_5xx(self):
        self._set([FakeResponse(500), FakeResponse(200, '{"data":{}}')])
        res = _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
        self.assertEqual(res["status"], 200)
        self.assertEqual(self.spy.calls, 2)
        self.assertEqual(len(self.client.sleeps), 1)

    def test_read_retries_on_timeout_then_succeeds(self):
        self._set([asyncio.TimeoutError(), FakeResponse(200, '{"data":{}}')])
        res = _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
        self.assertEqual(res["status"], 200)
        self.assertEqual(self.spy.calls, 2)

    def test_read_retries_on_request_error_then_succeeds(self):
        self._set([RuntimeError("conn reset"), FakeResponse(200, '{"data":{}}')])
        res = _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
        self.assertEqual(res["status"], 200)

    def test_read_exhausts_budget_and_raises_transient(self):
        self._set([FakeResponse(503), FakeResponse(503), FakeResponse(503)])
        with self.assertRaises(HAError) as ctx:
            _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
        self.assertEqual(self.spy.calls, cm.MAX_READ_ATTEMPTS)
        msg = str(ctx.exception).lower()
        self.assertIn("transient", msg)
        self.assertIn("attempts=3", msg)

    def test_429_raises_throttle_not_retried_not_auth(self):
        self._set([FakeResponse(429, "rate limited"), FakeResponse(200)])
        with self.assertRaises(HAError) as ctx:
            _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
        self.assertEqual(self.spy.calls, 1, "429 must not be retried")
        msg = str(ctx.exception).lower()
        self.assertTrue("throttl" in msg or "rate limit" in msg)
        self.assertNotIn("unauthorized", msg)
        self.assertNotIn("session expired", msg)

    def test_mutation_does_not_retry_on_5xx(self):
        # Mutations are a passthrough: a 5xx is reported (ok=False), not retried
        # and not reclassified, so apply/rename/delete behavior is unchanged.
        self._set([FakeResponse(500), FakeResponse(200)])
        res = _run(self.client._async_gql(_FakeLogin(), cm.UPDATE_DEVICE_GROUP_MUTATION, {"input": {}}))
        self.assertEqual(res["status"], 500)
        self.assertFalse(res["ok"])
        self.assertEqual(self.spy.calls, 1, "a mutation was retried")

    def test_mutation_429_is_reported_once_not_retried(self):
        self._set([FakeResponse(429), FakeResponse(200)])
        res = _run(self.client._async_gql(_FakeLogin(), cm.DELETE_DEVICE_GROUP_MUTATION, {"input": {}}))
        self.assertEqual(res["status"], 429)
        self.assertEqual(self.spy.calls, 1, "a mutation 429 was retried")

    def test_401_returns_dict_for_caller_auth_classifier(self):
        self._set([FakeResponse(401, "")])
        res = _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
        self.assertEqual(res["status"], 401)
        self.assertFalse(res["ok"])

    def test_success_returns_ok(self):
        self._set([FakeResponse(200, '{"data":{"x":1}}')])
        res = _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
        self.assertTrue(res["ok"])

    def test_transient_message_is_sanitized(self):
        self._set([FakeResponse(500, "token abcd1234 cookie=SID user@example.com AAA#light.x")] * 3)
        try:
            _run(self.client._async_gql(_FakeLogin(), cm.ENDPOINTS_QUERY, retry_safe=True))
            self.fail("expected HomeAssistantError")
        except HAError as err:
            msg = str(err)
            for leak in ("abcd1234", "SID", "user@example.com", "AAA#light.x"):
                self.assertNotIn(leak, msg)


class PhoenixDeleteNoRetryTest(unittest.TestCase):
    def test_delete_does_not_retry_and_reports_transient_row(self):
        # Phoenix delete is a passthrough: a 5xx is reported as a failed row
        # (behavior unchanged) and issued exactly once (no retry).
        spy = Spy([FakeResponse(500, "boom"), FakeResponse(500, "boom")])
        cm.AlexaAPI._static_request = spy

        class DeleteClient(RetryClient):
            async def async_fetch_inventory(self):
                return {
                    "endpoints": [{"name": "Lampada", "appliance_id": "AAA#light.x",
                                   "entity_id": "light.x", "id": "e1"}],
                    "groups": [], "members": [],
                }

        client = DeleteClient()
        report = _run(client.async_delete_endpoint(
            {"name": "Lampada"}, expected_current_name="Lampada",
            confirm=True, execute=True, allow_multiple=False))
        self.assertEqual(spy.calls, 1, "Phoenix DELETE was retried")
        self.assertFalse(report["rows"][0]["ok"])


if __name__ == "__main__":
    unittest.main()
