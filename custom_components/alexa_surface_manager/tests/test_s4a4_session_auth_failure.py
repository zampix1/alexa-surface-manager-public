"""S4-A4 / N1b: Alexa auth/session failures are explicit and safe.

Loads client.py in isolation (stubs for yarl/alexapy/homeassistant) and drives
async_fetch_inventory / _async_login with a fake GraphQL + login layer. No real
Home Assistant or Alexa call is made; no real ids/tokens/cookies are used.

Asserts the post-fix contract: HTTP 401/403 and auth GraphQL errors raise a
sanitized auth-specific HomeAssistantError (distinct from the generic C2 path),
a session with no cookies fails closed at login, and non-auth failures keep the
existing C2 behavior.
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
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_client_a4", ROOT / "client.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cm = _load_client()
HAError = cm.HomeAssistantError


def _endpoints(items=None, *, status=200, ok=True, errors=None, body_present=True):
    body = None
    if body_present:
        body = {"data": {"endpoints": {"items": items or []}}}
        if errors is not None:
            body = {"errors": errors, "data": None}
    return {"ok": ok, "status": status, "body": body}


def _groups(groups=None, *, status=200, ok=True, errors=None):
    body = {"data": {"listDeviceGroups": {"deviceGroups": groups or [], "completeResult": True, "paginationInfo": {}}}}
    if errors is not None:
        body = {"errors": errors, "data": None}
    return {"ok": ok, "status": status, "body": body}


class _FakeLogin:
    async def close(self):
        return None


class FakeClient(cm.AlexaCloudClient):
    def __init__(self, endpoints_result, groups_result):
        self.account = None
        self._er = endpoints_result
        self._gr = groups_result

    async def _async_login(self):
        return _FakeLogin()

    async def _async_gql(self, login, query, variables=None, *, retry_safe=False):
        return self._er if query == cm.ENDPOINTS_QUERY else self._gr


class AuthHelperUnitTest(unittest.TestCase):
    def test_status_classifier(self):
        self.assertTrue(cm._is_auth_failure_status(401))
        self.assertTrue(cm._is_auth_failure_status(403))
        for s in (200, 500, 429, None):
            self.assertFalse(cm._is_auth_failure_status(s))

    def test_graphql_error_classifier(self):
        self.assertTrue(cm._graphql_errors_indicate_auth([{"errorType": "UNAUTHORIZED"}]))
        self.assertTrue(cm._graphql_errors_indicate_auth([{"extensions": {"code": "access-denied"}}]))
        self.assertTrue(cm._graphql_errors_indicate_auth([{"message": "Your session has expired"}]))
        self.assertFalse(cm._graphql_errors_indicate_auth([{"message": "THROTTLED"}]))
        self.assertFalse(cm._graphql_errors_indicate_auth([]))
        self.assertFalse(cm._graphql_errors_indicate_auth(None))


class InventoryAuthFailureTest(unittest.TestCase):
    def _fetch_raises_auth(self, client):
        try:
            asyncio.run(client.async_fetch_inventory())
            self.fail("expected HomeAssistantError")
        except HAError as err:
            msg = str(err)
            self.assertIn("session", msg.lower())
            self.assertTrue("unauthorized" in msg.lower() or "expired" in msg.lower())
            return msg

    def test_http_401_raises_auth(self):
        self._fetch_raises_auth(FakeClient(_endpoints(status=401, ok=False, body_present=False), _groups()))

    def test_http_403_raises_auth(self):
        self._fetch_raises_auth(FakeClient(_endpoints(), _groups(status=403, ok=False)))

    def test_graphql_unauthorized_raises_auth(self):
        errored = _endpoints(status=200, ok=True, errors=[{"errorType": "UNAUTHENTICATED", "message": "no"}])
        self._fetch_raises_auth(FakeClient(errored, _groups()))

    def test_graphql_session_expired_message_raises_auth(self):
        errored = _endpoints(status=200, ok=True, errors=[{"message": "Alexa session has expired"}])
        self._fetch_raises_auth(FakeClient(errored, _groups()))

    def test_auth_message_is_sanitized(self):
        leaky = [{"errorType": "UNAUTHORIZED",
                  "message": "token abcd1234 cookie=SESSIONID for user@example.com endpoint AAA#light.x csrf=zzz"}]
        client = FakeClient(_endpoints(status=401, ok=False, errors=leaky), _groups())
        msg = self._fetch_raises_auth(client)
        for leak in ("abcd1234", "SESSIONID", "user@example.com", "AAA#light.x", "csrf=zzz"):
            self.assertNotIn(leak, msg, f"auth message leaked {leak!r}")

    def test_non_auth_error_uses_generic_c2_path(self):
        # A throttling/generic failure is NOT auth -> keeps the C2 wording.
        errored = _endpoints(status=200, ok=True, errors=[{"message": "THROTTLED"}])
        try:
            asyncio.run(FakeClient(errored, _groups()).async_fetch_inventory())
            self.fail("expected HomeAssistantError")
        except HAError as err:
            msg = str(err).lower()
            self.assertIn("unavailable", msg)
            self.assertNotIn("unauthorized", msg)

    def test_success_and_true_empty_still_return(self):
        inv = asyncio.run(FakeClient(_endpoints([]), _groups([])).async_fetch_inventory())
        self.assertEqual(inv["counts"]["endpoints"], 0)
        endpoint = {"id": "e1", "friendlyName": "L", "legacyAppliance": {"applianceId": "AAA#light.x"}}
        inv2 = asyncio.run(FakeClient(_endpoints([endpoint]), _groups([])).async_fetch_inventory())
        self.assertEqual(inv2["counts"]["endpoints"], 1)


class DeleteEndpointAuthFailureTest(unittest.TestCase):
    def test_delete_emits_no_phoenix_request_on_auth_failure(self):
        calls = []

        async def _spy(method, login, path, *a, **k):
            calls.append((method, path))
            return None

        cm.AlexaAPI._static_request = _spy
        client = FakeClient(_endpoints(status=401, ok=False, body_present=False), _groups())
        with self.assertRaises(HAError):
            asyncio.run(client.async_delete_endpoint(
                {"name": "Lampada"}, expected_current_name="Lampada", confirm=True, execute=True, allow_multiple=False))
        self.assertEqual(calls, [], "a Phoenix DELETE was emitted despite an auth failure")


# --- login-level: no session cookies must fail closed -----------------------

class _FakeCookieJar:
    def update_cookies(self, cookies, url):
        return None


class _FakeSession:
    def __init__(self):
        self.cookie_jar = _FakeCookieJar()


class FakeAlexaLogin:
    cookies_to_return: object = None

    def __init__(self, **kwargs):
        self.url = kwargs.get("url")
        self.status: dict = {}
        self._headers: dict = {}
        self.session = _FakeSession()

    async def load_cookie(self):
        return FakeAlexaLogin.cookies_to_return

    async def get_csrf(self):
        return None


class FakeAlexaAPI:
    def __init__(self, *args, **kwargs):
        pass


class _LoginHass:
    def __init__(self):
        self.config = types.SimpleNamespace(path=lambda *p: str(Path("/tmp/cfg", *p)))

    async def async_add_executor_job(self, fn, *a):
        return fn(*a)


class LoginClient(cm.AlexaCloudClient):
    def __init__(self, hass, snapshot):
        super().__init__(hass)
        self._snapshot = snapshot

    def _find_alexa_media_entry(self):
        return {"data": {"email": "fixture-session@example.org", "url": "amazon.com"}}

    def _load_json_cookie_snapshot(self, email):
        return self._snapshot


class LoginNoCookieTest(unittest.TestCase):
    def setUp(self):
        self._orig_login = cm.AlexaLogin
        self._orig_api = cm.AlexaAPI
        cm.AlexaLogin = FakeAlexaLogin
        cm.AlexaAPI = FakeAlexaAPI

    def tearDown(self):
        cm.AlexaLogin = self._orig_login
        cm.AlexaAPI = self._orig_api

    def test_no_cookies_fails_closed(self):
        FakeAlexaLogin.cookies_to_return = None
        client = LoginClient(_LoginHass(), snapshot={})
        try:
            asyncio.run(client._async_login())
            self.fail("expected HomeAssistantError")
        except HAError as err:
            self.assertIn("session unavailable", str(err).lower())

    def test_cookies_present_proceeds(self):
        FakeAlexaLogin.cookies_to_return = {"session-id": "x"}
        client = LoginClient(_LoginHass(), snapshot={})
        login = asyncio.run(client._async_login())
        self.assertTrue(login.status.get("login_successful"))

    def test_snapshot_only_proceeds(self):
        FakeAlexaLogin.cookies_to_return = None
        client = LoginClient(_LoginHass(), snapshot={"session-id": "y"})
        login = asyncio.run(client._async_login())
        self.assertTrue(login.status.get("login_successful"))


if __name__ == "__main__":
    unittest.main()
