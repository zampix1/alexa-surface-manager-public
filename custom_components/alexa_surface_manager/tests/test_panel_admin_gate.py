"""Behavioral test for the AlexaSurfaceManager panel API admin gate (finding C1).

The panel API views (summary, panel-data, action) must reject authenticated
but non-admin callers, not only unauthenticated ones. ``requires_auth = True``
guarantees an authenticated user but NOT an admin one, and the sidebar's
``require_admin`` gates only the sidebar route, not these endpoints.

``panel.py`` imports Home Assistant modules that are not installed in this
runtime, so it cannot be imported directly. We compile only the named
top-level function from the real source and exercise it in isolation, so the
test verifies the actual admin-gate decision without pulling in HA.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

PANEL = Path(__file__).resolve().parents[1] / "panel.py"


def _load_function(name: str):
    """Extract and compile a single top-level function from panel.py."""
    module = ast.parse(PANEL.read_text(encoding="utf-8"))
    for node in module.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            # Prepend ``from __future__ import annotations`` so the function's
            # annotations stay unevaluated strings when compiled standalone
            # (panel.py itself uses that future import).
            future = ast.ImportFrom(
                module="__future__",
                names=[ast.alias(name="annotations", asname=None)],
                level=0,
            )
            compiled = ast.Module(body=[future, node], type_ignores=[])
            ast.fix_missing_locations(compiled)
            namespace: dict = {}
            exec(compile(compiled, str(PANEL), "exec"), namespace)
            return namespace[name]
    raise AssertionError(f"{name} not found in panel.py")


class _FakeUser:
    def __init__(self, is_admin: bool) -> None:
        self.is_admin = is_admin


class _FakeRequest(dict):
    """Minimal aiohttp-request stand-in: supports request['hass_user']."""


class PanelAdminGateDecisionTest(unittest.TestCase):
    """The pure admin-gate decision function."""

    def setUp(self) -> None:
        self.is_admin_request = _load_function("_is_admin_request")

    def test_admin_user_passes(self) -> None:
        req = _FakeRequest(hass_user=_FakeUser(is_admin=True))
        self.assertTrue(self.is_admin_request(req))

    def test_non_admin_user_rejected(self) -> None:
        req = _FakeRequest(hass_user=_FakeUser(is_admin=False))
        self.assertFalse(self.is_admin_request(req))

    def test_missing_hass_user_rejected(self) -> None:
        self.assertFalse(self.is_admin_request(_FakeRequest()))

    def test_non_mapping_request_rejected(self) -> None:
        self.assertFalse(self.is_admin_request(None))

    def test_user_without_is_admin_attribute_rejected(self) -> None:
        req = _FakeRequest(hass_user=object())
        self.assertFalse(self.is_admin_request(req))


class PanelAdminGateWiringTest(unittest.TestCase):
    """The three sensitive API views must invoke the admin guard."""

    SENSITIVE_VIEWS = {
        "AlexaSurfaceManagerSummaryView",
        "AlexaSurfaceManagerPanelDataView",
        "AlexaSurfaceManagerPanelActionView",
    }
    SHELL_VIEW = "AlexaSurfaceManagerPanelView"

    def setUp(self) -> None:
        self.module = ast.parse(PANEL.read_text(encoding="utf-8"))

    def _called_names(self, class_node: ast.ClassDef) -> set[str]:
        return {
            call.func.id
            for call in ast.walk(class_node)
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        }

    def test_sensitive_views_require_admin(self) -> None:
        wired = {}
        for node in self.module.body:
            if isinstance(node, ast.ClassDef) and node.name in self.SENSITIVE_VIEWS:
                wired[node.name] = "_require_admin" in self._called_names(node)
        self.assertEqual(wired, {name: True for name in self.SENSITIVE_VIEWS})

    def test_html_shell_view_is_not_admin_gated(self) -> None:
        # The unauthenticated HTML shell must stay reachable by the iframe
        # loader; over-gating it would break the panel.
        for node in self.module.body:
            if isinstance(node, ast.ClassDef) and node.name == self.SHELL_VIEW:
                self.assertNotIn("_require_admin", self._called_names(node))
                return
        self.fail(f"{self.SHELL_VIEW} not found in panel.py")


if __name__ == "__main__":
    unittest.main()
