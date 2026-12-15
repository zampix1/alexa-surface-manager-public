"""Direct service access must enforce admin rights before reaching any handler."""

from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from test_c3_confirm_gating import FakeCall, _make, fa


class ServiceAuthorizationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.hass, self.client, _, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.lookup = AsyncMock(return_value=SimpleNamespace(is_admin=False, is_active=True))
        self.hass.auth = SimpleNamespace(async_get_user=self.lookup)
        fa._async_register_services(self.hass)
        self.handlers = self.hass.services.handlers

    def call(self, user_id):
        call = FakeCall({"execute": True, "confirm": True, "name": "Fixture", "expected_current_name": "Fixture"})
        call.context = SimpleNamespace(user_id=user_id, parent_id="fixture-parent")
        return call

    async def test_every_registered_service_rejects_non_admin_before_handler(self):
        self.assertEqual(len(self.handlers), 60)
        call = self.call("ordinary")
        for name, handler in self.handlers.items():
            with self.subTest(service=name), self.assertRaises(fa.Unauthorized):
                await handler(call)
        self.assertEqual(self.lookup.await_count, len(self.handlers))
        self.assertEqual(self.hass.bus.events, [])
        self.assertEqual(self.client.fetch_calls, 0)
        self.assertEqual(self.client.deleted_endpoints, [])
        self.assertEqual(self.client.membership_calls, [])

    async def test_admin_can_execute_and_revocation_takes_effect_on_the_next_call(self):
        delete = self.handlers[fa.SERVICE_DELETE_ENDPOINT]
        self.lookup.return_value = SimpleNamespace(is_admin=True, is_active=True)
        call = self.call("operator")
        await delete(call)
        self.lookup.assert_awaited_once_with("operator")
        for user in (None, SimpleNamespace(is_admin=True, is_active=False),
                     SimpleNamespace(is_admin=False, is_active=True)):
            self.lookup.return_value = user
            with self.subTest(user=user), self.assertRaises(fa.Unauthorized):
                await delete(call)
        self.assertEqual(self.client.deleted_endpoints, [{"confirm": True, "execute": True}])

    async def test_invalid_or_absent_context_cannot_claim_internal_access(self):
        call = self.call(None)
        call.data["user_id"] = "operator"
        for context in (None, SimpleNamespace(), SimpleNamespace(user_id=""), SimpleNamespace(user_id=0)):
            call.context = context
            with self.subTest(context=context), self.assertRaises(fa.Unauthorized):
                await self.handlers[fa.SERVICE_DELETE_ENDPOINT](call)
        self.lookup.assert_not_awaited()
        self.assertEqual(self.client.deleted_endpoints, [])

    async def test_internal_service_keeps_its_own_confirmation_checks(self):
        call = self.call(None)
        call.data["confirm"] = False
        with self.assertRaisesRegex(fa.HomeAssistantError, "requires confirm"):
            await self.handlers[fa.SERVICE_SYNC_ROOMS_FROM_HA_AREAS](call)
        self.lookup.assert_not_awaited()
        self.assertEqual(self.client.fetch_calls, 0)
        self.assertEqual(self.client.membership_calls, [])

    async def test_template_controller_preserves_binding_and_context(self):
        from alexa_surface_manager import master_control_ha as bridge

        control = self.handlers[fa.SERVICE_CONTROL_MASTER_LIGHT]
        call = FakeCall({
            "master_entity": "light.fixture",
            "feature_entity": "light.fixture_bulb",
            "power_entity": "switch.fixture_relay",
            "operation": "turn_on",
            "execute": False,
        })
        self.hass.states = SimpleNamespace(get=lambda _: SimpleNamespace(state="off"))
        with patch.object(bridge, "_binding_from_policy", return_value={"supported_features": []}) as binding, \
                patch.object(bridge, "HAMasterPort") as port:
            await control(call)
            binding.assert_awaited_once()
            port.assert_called_once_with(self.hass, call.context, "light.fixture_bulb")
            self.assertEqual(self.hass.bus.events[-1][1]["status"], "preview")
            call.data.update(execute=True, confirm=False)
            with self.assertRaises(fa.HomeAssistantError):
                await control(call)
            self.assertEqual(port.call_count, 1)
            self.lookup.assert_not_awaited()
