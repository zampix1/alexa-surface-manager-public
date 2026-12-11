"""Public entity states from synthetic reports, using the real coordinator."""

from dataclasses import dataclass
import importlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_c3_confirm_gating import fa  # Load service schemas before the coordinator stubs.
from test_s4b1a_config_entry_unload import FakeHass, diag


@dataclass(frozen=True, kw_only=True)
class _Description:
    key: str
    name: str


class _Entity:
    extra_state_attributes = None


class _CoordinatorEntity:
    def __class_getitem__(cls, item):
        return cls

    def __init__(self, coordinator):
        self.coordinator = coordinator

    @property
    def available(self):
        return self.coordinator.last_update_success


with patch.dict(sys.modules, {
    "homeassistant.components.sensor": SimpleNamespace(
        SensorEntity=_Entity, SensorEntityDescription=_Description,
    ),
    "homeassistant.components.binary_sensor": SimpleNamespace(
        BinarySensorEntity=_Entity, BinarySensorDeviceClass=SimpleNamespace(PROBLEM="problem"),
    ),
    "homeassistant.helpers.entity_platform": SimpleNamespace(AddEntitiesCallback=object),
    "homeassistant.helpers.update_coordinator": SimpleNamespace(
        CoordinatorEntity=_CoordinatorEntity, DataUpdateCoordinator=dict,
    ),
}):
    sensor = importlib.import_module("alexa_surface_manager.sensor")
    binary_sensor = importlib.import_module("alexa_surface_manager.binary_sensor")


class DiagnosticEntitiesTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        base = self.enterContext(tempfile.TemporaryDirectory())
        self.report_dir = Path(base) / "private_reports"
        hass = FakeHass(base)
        hass.data[fa.DOMAIN][diag.CONF_OUTPUT_DIR] = self.report_dir.name
        self.coordinator = await diag.async_get_diagnostics_coordinator(hass)
        self.coordinator.last_update_success = True
        sensors, binary = [], []
        await sensor.async_setup_entry(hass, None, sensors.extend)
        await binary_sensor.async_setup_entry(hass, None, binary.extend)
        self.sensors = {s.entity_description.key: s for s in sensors}
        self.binary, = binary
        self.assertEqual(len(self.sensors), 18)
        for key, entity in self.sensors.items():
            self.assertEqual(entity._attr_unique_id, f"{fa.DOMAIN}_{key}")
        self.assertEqual(self.binary._attr_unique_id, f"{fa.DOMAIN}_needs_attention")

    def report(self, prefix, payload, suffix=""):
        self.report_dir.mkdir(exist_ok=True)
        path = self.report_dir / f"{prefix}_20300101_010101{suffix}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    async def assert_states(self, expected, attention):
        await self.coordinator.async_refresh()
        for key, entity in self.sensors.items():
            with self.subTest(sensor=key):
                self.assertIs(entity.available, key in expected)
                self.assertEqual(entity.native_value, expected.get(key))
                self.assertFalse(entity.extra_state_attributes)
        self.assertIs(self.binary.available, attention is not None)
        self.assertIs(self.binary.is_on, attention)
        self.assertFalse(self.binary.extra_state_attributes)

    async def test_no_reports_or_unreadable_report(self):
        await self.assert_states({}, None)
        path = self.report("build_repair_plan", {"counts": {"findings_total": 3}})
        await self.assert_states({"findings_total": 3, "last_report": "build_repair_plan"}, True)
        path.write_text("{", encoding="utf-8")
        await self.assert_states({}, None)

    async def test_session_error_and_recovery_before_repair_plan(self):
        for status in ("error", "ok"):
            self.report("check_alexa_session", {"status": status, "counts": {"endpoints": 0}})
            await self.assert_states({
                "last_report": "check_alexa_session",
                "alexa_session_status": status,
                "alexa_session_endpoints": 0,
            }, status == "error")
        self.coordinator.last_update_success = False
        self.assertFalse(self.sensors["alexa_session_status"].available)
        self.assertFalse(self.binary.available)

    async def test_independent_sources_and_zero_counts(self):
        cases = (
            ("build_repair_plan", {"counts": {"findings_total": 0, "sections": {
                "duplicate_endpoint_names": 0, "homeless_endpoints": 0,
            }}}, {"findings_total": 0, "duplicate_endpoint_names": 0, "homeless_endpoints": 0}, False),
            ("diff_inventory", {"counts": {
                "endpoints_added": 2, "endpoints_removed": 0, "endpoint_room_changes": 1,
            }}, {"inventory_added": 2, "inventory_removed": 0, "inventory_changed": 1}, None),
            ("build_voice_ready_report", {"status": "warning", "counts": {
                "critical": 0, "warnings": 2, "ready_actions": 0,
            }}, {"voice_critical": 0, "voice_warnings": 2, "voice_ready_actions": 0, "voice_status": "warning"}, True),
            ("build_post_discovery_drift", {"status": "not_applicable", "counts": {
                "drift_total": 0, "needs_diff_after_discovery": 0,
            }}, {"post_discovery_drift": 0, "post_discovery_needs_diff": 0, "post_discovery_status": "not_applicable"}, False),
            ("build_attention_report", {"status": "critical", "counts": {"quick_actions": 0}},
             {"attention_status": "critical", "attention_quick_actions": 0}, True),
            ("inventory", {"counts": {"endpoints": 2}}, {}, None),
        )
        for prefix, payload, expected, attention in cases:
            with self.subTest(prefix=prefix):
                path = self.report(prefix, payload, suffix="_2")
                await self.assert_states({"last_report": prefix, **expected}, attention)
                path.unlink()

    async def test_attention_uses_available_counts_even_without_status(self):
        for prefix, field in (
            ("build_attention_report", "critical"), ("build_attention_report", "warnings"),
            ("build_voice_ready_report", "critical"), ("build_voice_ready_report", "warnings"),
            ("build_post_discovery_drift", "discovery_failed"),
            ("build_post_discovery_drift", "needs_diff_after_discovery"),
            ("build_post_discovery_drift", "drift_total"),
        ):
            with self.subTest(prefix=prefix, field=field):
                for count in (1, 0):
                    path = self.report(prefix, {"counts": {field: count}})
                    await self.coordinator.async_refresh()
                    self.assertTrue(self.binary.available)
                    self.assertIs(self.binary.is_on, bool(count))
                path.unlink()

    async def test_one_failed_source_does_not_hide_others(self):
        self.report("build_repair_plan", {"counts": {"findings_total": 0}})
        self.report("check_alexa_session", {"status": "ok"})
        voice = self.report("build_voice_ready_report", {"counts": {"warnings": 1}})
        await self.coordinator.async_refresh()
        self.assertTrue(self.binary.is_on)
        voice.write_text("invalid", encoding="utf-8")
        await self.coordinator.async_refresh()
        self.assertFalse(self.sensors["voice_warnings"].available)
        self.assertFalse(self.sensors["alexa_session_endpoints"].available)
        self.assertTrue(self.sensors["alexa_session_status"].available)
        self.assertTrue(self.sensors["findings_total"].available)
        self.assertIs(self.binary.is_on, False)

    async def test_details_stay_in_admin_summary(self):
        counts = {"endpoints": 3, "details": [{"name": "private_fixture"}]}
        path = self.report("check_alexa_session", {"status": "error", "counts": counts})
        await self.assert_states({
            "last_report": "check_alexa_session", "alexa_session_status": "error", "alexa_session_endpoints": 3,
        }, True)
        summary = self.coordinator.data
        self.assertEqual(summary["alexa_session_path"], str(path))
        self.assertEqual(summary["output_dir"], str(self.report_dir))
        self.assertEqual(summary["alexa_session_counts"], counts)
        self.assertEqual(summary["last_report_counts"], counts)

    async def test_untrusted_strings_and_detailed_values_cannot_be_states(self):
        self.report("private_fixture", {"counts": {"detail": "private"}})
        await self.assert_states({}, None)
        self.coordinator.data = {
            "available": True, "findings_total": -1, "last_report_service": "private_fixture",
            "sections": {"homeless_endpoints": False, "duplicate_endpoint_names": "private"},
            "alexa_session_counts": {"endpoints": [{"name": "private"}]},
            "alexa_session_status": "private", "voice_ready_status": {"error": "private"},
            "voice_ready_counts": {"critical": "private", "warnings": -1},
            "post_discovery_counts": {"drift_total": ["private"]},
            "attention_counts": {"warnings": True}, "attention_status": "/private/file",
        }
        for entity in self.sensors.values():
            self.assertFalse(entity.available)
            self.assertIsNone(entity.native_value)
        self.assertFalse(self.binary.available)
        self.assertIsNone(self.binary.is_on)
