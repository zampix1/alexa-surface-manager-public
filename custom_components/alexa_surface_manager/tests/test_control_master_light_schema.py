"""Internal master-control service registration and bounded command schema."""

from __future__ import annotations

import functools
import importlib
import unittest

import voluptuous as vol

from test_c3_confirm_gating import _make, fa


schemas = importlib.import_module("alexa_surface_manager.service_schemas")
control = importlib.import_module("alexa_surface_manager.master_control_ha")


class MasterControlServiceSchemaTest(unittest.TestCase):
    def setUp(self):
        self.data = {
            "master_entity": "light.master_example",
            "power_entity": "switch.relay_example",
            "feature_entity": "light.bulb_example",
            "operation": "turn_on",
        }

    def test_registration_binds_only_hass(self):
        hass, _client, _config, _keep = _make()
        fa._async_register_services(hass)
        handler = hass.services.handlers[fa.SERVICE_CONTROL_MASTER_LIGHT].__wrapped__
        self.assertIsInstance(handler, functools.partial)
        self.assertIs(handler.func, control.handle_control_master_light)
        self.assertEqual(handler.args, (hass,))

    def test_defaults_are_dry_run_and_unconfirmed(self):
        result = schemas.CONTROL_MASTER_LIGHT_SCHEMA(self.data)
        self.assertIs(result["execute"], False)
        self.assertIs(result["confirm"], False)

    def test_optional_values_accept_explicit_none(self):
        values = {key: None for key in ("brightness", "color_temp_kelvin", "hs_color", "rgb_color")}
        result = schemas.CONTROL_MASTER_LIGHT_SCHEMA({**self.data, **values})
        for key in values:
            self.assertIsNone(result[key])

    def test_bounds_and_light_power_entity(self):
        for values in (
            {"power_entity": "light.power_example", "operation": "turn_off"},
            {"brightness": 1, "color_temp_kelvin": 1, "hs_color": [0, 0], "rgb_color": [0, 0, 0]},
            {"brightness": 255, "color_temp_kelvin": 6500, "hs_color": [360, 100], "rgb_color": [255, 255, 255]},
        ):
            with self.subTest(values=values):
                schemas.CONTROL_MASTER_LIGHT_SCHEMA({**self.data, **values})

    def test_rejects_unbounded_or_invalid_fields(self):
        for values in (
            {"master_entity": "switch.master_example"},
            {"power_entity": "sensor.power_example"},
            {"feature_entity": "switch.bulb_example"},
            {"master_entity": "light.example,light.other"},
            {"operation": "toggle"},
            {"brightness": 0}, {"brightness": 256}, {"brightness": True},
            {"brightness": 12.5}, {"color_temp_kelvin": 0}, {"color_temp_kelvin": True},
            {"hs_color": [-1, 50]}, {"hs_color": [361, 50]}, {"hs_color": [0, 101]},
            {"hs_color": [0]}, {"hs_color": (0, 50)},
            {"hs_color": [True, 50]}, {"hs_color": [float("nan"), 50]},
            {"rgb_color": [0, 0]}, {"rgb_color": [0, 0, 256]},
            {"rgb_color": [0, True, 0]}, {"rgb_color": [0, 1.5, 0]},
            {"path": "arbitrary"}, {"node_id": 1}, {"endpoint_id": 1},
        ):
            with self.subTest(values=values), self.assertRaises(vol.Invalid):
                schemas.CONTROL_MASTER_LIGHT_SCHEMA({**self.data, **values})

    def test_required_binding_fields_cannot_be_omitted(self):
        for key in self.data:
            incomplete = dict(self.data)
            incomplete.pop(key)
            with self.subTest(key=key), self.assertRaises(vol.Invalid):
                schemas.CONTROL_MASTER_LIGHT_SCHEMA(incomplete)


if __name__ == "__main__":
    unittest.main()
