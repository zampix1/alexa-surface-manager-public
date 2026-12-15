"""Targeted optional adoption uses core auth and never retries event writes."""
from copy import deepcopy
import importlib
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from test_c3_confirm_gating import fa
from test_create_group_safety import GroupClient
from test_mutation_selectors import complete

a = importlib.import_module("alexa_surface_manager.physical_adoption")


class PhysicalAdoptionTest(unittest.TestCase):
    def run_case(self, *, execute, status=202, exposed=True, error=None, supported=True):
        client = GroupClient()
        client.after = deepcopy(client.before)
        client.after["endpoints"].append({"endpoint_id": "new-example", "entity_id": "light.example", "name": "Example", "manufacturer": "Home Assistant"})
        hass = SimpleNamespace(states=SimpleNamespace(get=lambda entity: SimpleNamespace(state="off")))
        config = SimpleNamespace(should_expose=lambda entity: exposed, entity_config={"light.example": {"name": "Example"}})
        send = AsyncMock(side_effect=error, return_value=SimpleNamespace(status=status, release=Mock()))
        entities = ModuleType("homeassistant.components.alexa.entities")
        entities.ENTITY_ADAPTERS = {"light": object()} if supported else {}
        state = ModuleType("homeassistant.components.alexa.state_report")
        state.async_send_add_or_update_message = send
        with patch.dict(sys.modules, {entities.__name__: entities, state.__name__: state}), patch.object(a, "_config", new=AsyncMock(return_value=config)):
            result = complete(a.adopt_entity(hass, client, {"type": "adopt_ha_entity", "entity_id": "light.example", "expected_name": "Example"}, execute=execute))
        return result, send

    def test_preview_does_not_send_event(self):
        result, send = self.run_case(execute=False)
        self.assertEqual(result["status"], "DRY_RUN")
        send.assert_not_awaited()

    def test_scoped_event_requires_observed_catalog_convergence(self):
        result, send = self.run_case(execute=True)
        self.assertTrue(result["ok"] and result["postconditions_verified"])
        self.assertEqual(send.await_args.args[2], ["light.example"])
        send.assert_awaited_once()

    def test_nonaccepted_event_is_failure_without_retry(self):
        result, send = self.run_case(execute=True, status=403)
        self.assertFalse(result["ok"])
        send.assert_awaited_once()

    def test_timeout_is_uncertain_without_retry_or_private_error_text(self):
        result, send = self.run_case(execute=True, error=TimeoutError("private token"))
        self.assertFalse(result["ok"])
        self.assertNotIn("private token", str(result))
        send.assert_awaited_once()

    def test_unsupported_or_excluded_targets_are_blocked(self):
        for kwargs in ({"supported": False}, {"exposed": False}):
            with self.assertRaises(a.HomeAssistantError):
                self.run_case(execute=True, **kwargs)
