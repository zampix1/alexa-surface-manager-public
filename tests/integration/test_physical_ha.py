"""Reviewed physical locations use precise, stale-safe HA registry callbacks."""
from copy import deepcopy
import importlib
from types import SimpleNamespace
import unittest

from test_c3_confirm_gating import _install, fa

_install("homeassistant.helpers.floor_registry", async_get=lambda hass: hass._floor_registry)
physical = importlib.import_module("alexa_surface_manager.physical_ha")


class Registry:
    def __init__(self, name, entries):
        setattr(self, name, deepcopy(entries))
        self.name = name
        self.calls = []
        self.after = None
        self.fail_on = None
        self.ignore = False

    def async_get(self, identity, **kwargs):
        return getattr(self, self.name).get(identity)

    def _update(self, identity, changes):
        self.calls.append((identity, changes))
        if identity == self.fail_on:
            raise ValueError("synthetic private payload")
        if not self.ignore:
            getattr(self, self.name)[identity].update(changes)
            getattr(self, self.name)[identity]["modified_at"] = "new-time"
        if self.after:
            self.after(identity)
        return getattr(self, self.name)[identity]

    def async_update_device(self, identity, **changes):
        return self._update(identity, changes)

    def async_update(self, identity, **changes):
        return self._update(identity, changes)

    def async_list_floors(self):
        return list(self.floors.values())

    def async_create(self, name, *, level):
        self.calls.append((name, {"level": level}))
        entry = {"floor_id": "upper-floor", "name": name, "level": level,
                 "aliases": set(), "icon": None, "modified_at": "new-time"}
        self.floors["upper-floor"] = entry
        if self.after:
            self.after("upper-floor")
        return entry


class PhysicalHaTest(unittest.TestCase):
    def test_real_registry_shapes_ignore_private_serialization_caches(self):
        from dataclasses import make_dataclass
        hass = self.fixture()
        original = hass._entity_registry.entities["light.example"]
        class AttrEntry:
            __slots__ = (*original, "_cache")
            __attrs_attrs__ = tuple(SimpleNamespace(name=n) for n in __slots__)
        entity = AttrEntry()
        for key, value in original.items():
            setattr(entity, key, value)
        entity._cache = {"storage": object()}
        hass._entity_registry.entities["light.example"] = entity
        area = hass._area_registry.areas["area-new"]
        Area = make_dataclass("Area", [(key, object) for key in area] + [("_cache", object)])
        hass._area_registry.areas["area-new"] = Area(**area, _cache={"json": object()})
        action = self.build_device(hass)
        entity._cache["storage"] = object()
        result = physical.apply_ha_action(hass, action, execute=False)
        self.assertEqual(result["status"], "DRY_RUN")
        self.assertTrue(result["ok"])
        self.assert_no_writes(hass)

    def fixture(self):
        hass = SimpleNamespace(
            _entity_registry=Registry("entities", {
                "light.example": {"entity_id": "light.example", "device_id": "device-one", "area_id": None},
                "sensor.example": {"entity_id": "sensor.example", "device_id": "device-one", "area_id": "area-third"},
                "climate.example": {"entity_id": "climate.example", "device_id": "device-two", "area_id": None},
            }),
            _device_registry=Registry("devices", {
                "device-one": {"id": "device-one", "area_id": "area-old", "name": "Example controller", "modified_at": "old-time"},
                "device-two": {"id": "device-two", "area_id": "area-new", "name": "Other controller"},
            }),
            _area_registry=Registry("areas", {
                "area-old": {"id": "area-old", "name": "Old room", "floor_id": "lower-floor", "aliases": {"Old"}},
                "area-new": {"id": "area-new", "name": "New room", "floor_id": None},
                "area-third": {"id": "area-third", "name": "Third room", "floor_id": None},
            }),
            _floor_registry=Registry("floors", {
                "lower-floor": {"floor_id": "lower-floor", "name": "Lower level", "level": 0},
            }),
        )
        return hass

    def build_device(self, hass):
        return physical.build_ha_action(hass, {"type": "set_device_area", "entity_id": "light.example", "area_id": "area-new"})

    def build_floor(self, hass, **changes):
        return physical.build_ha_action(hass, {"type": "ensure_floor", "name": "Upper level", "level": 1,
                                               "area_ids": ["area-new", "area-old", "area-third"], **changes})

    def assert_no_writes(self, hass):
        for name in ("_entity_registry", "_device_registry", "_area_registry", "_floor_registry"):
            self.assertEqual(getattr(hass, name).calls, [])

    def test_floor_creation_with_iterable_device_registry(self):
        hass = self.fixture()
        registry = hass._device_registry
        devices = registry.devices
        registry.devices = devices.values()
        action = self.build_floor(hass)
        self.assertEqual(physical._entries(registry, "devices"), devices)
        self.assertTrue(physical.apply_ha_action(hass, action, execute=True)["postconditions_verified"])
        self.assertEqual(physical._entries(registry, "devices"), devices)
        self.assertEqual(registry.calls, [])

    def test_iterable_device_view_rejects_missing_or_duplicate_ids(self):
        for rows in ([{}], [{"id": "same"}, {"id": "same"}], ["key"], [dict(id=1)]):
            with self.subTest(rows=rows):
                hass = self.fixture()
                hass._device_registry.devices = rows
                with self.assertRaisesRegex(physical._PhysicalActionError, "Invalid registry identities"):
                    self.build_floor(hass)
                self.assert_no_writes(hass)

    def test_device_preview_no_writes_and_sibling_overrides_are_preserved(self):
        hass = self.fixture()
        action = self.build_device(hass)
        result = physical.apply_ha_action(hass, action, execute=False)
        self.assertEqual(result["status"], "DRY_RUN")
        self.assert_no_writes(hass)
        self.assertEqual(action["preconditions"]["context"]["siblings"]["sensor.example"]["area_id"], "area-third")

    def test_device_area_changes_inherited_area_only_and_verifies(self):
        hass = self.fixture()
        entities = deepcopy(hass._entity_registry.entities)
        result = physical.apply_ha_action(hass, self.build_device(hass), execute=True)
        self.assertEqual(result["status"], "EXECUTED")
        self.assertTrue(result["postconditions_verified"])
        self.assertEqual(hass._device_registry.calls, [("device-one", {"area_id": "area-new"})])
        self.assertEqual(hass._entity_registry.entities, entities)
        self.assertEqual(hass._device_registry.devices["device-two"]["area_id"], "area-new")

    def test_no_change_skips_both_actions(self):
        hass = self.fixture()
        hass._device_registry.devices["device-one"]["area_id"] = "area-new"
        self.assertEqual(physical.apply_ha_action(hass, self.build_device(hass), execute=True)["status"], "SKIPPED")
        action = self.build_floor(hass, name="Lower level", level=0, area_ids=["area-old"])
        self.assertEqual(action["status"], "NO_CHANGE")
        self.assertEqual(physical.apply_ha_action(hass, action, execute=True)["status"], "SKIPPED")
        self.assert_no_writes(hass)

    def test_missing_targets_and_conflicting_entity_override_block_build(self):
        for mutation in ("entity", "device", "area", "override"):
            with self.subTest(mutation=mutation):
                hass = self.fixture()
                if mutation == "entity":
                    hass._entity_registry.entities.clear()
                elif mutation == "device":
                    hass._device_registry.devices.clear()
                elif mutation == "area":
                    del hass._area_registry.areas["area-new"]
                else:
                    hass._entity_registry.entities["light.example"]["area_id"] = "area-old"
                with self.assertRaises(physical.HomeAssistantError):
                    self.build_device(hass)
                self.assert_no_writes(hass)

    def test_stale_device_entity_identity_and_sibling_override_block_before_write(self):
        for mutation in ("device", "identity", "sibling", "new_sibling", "target_area"):
            with self.subTest(mutation=mutation):
                hass = self.fixture()
                action = self.build_device(hass)
                if mutation == "device":
                    hass._device_registry.devices["device-one"]["area_id"] = None
                elif mutation == "identity":
                    hass._entity_registry.entities["light.example"]["device_id"] = "device-two"
                elif mutation == "sibling":
                    hass._entity_registry.entities["sensor.example"]["area_id"] = None
                elif mutation == "new_sibling":
                    hass._entity_registry.entities["sensor.new"] = {"device_id": "device-one", "area_id": None}
                else:
                    hass._area_registry.areas["area-new"]["name"] = "Changed name"
                result = physical.apply_ha_action(hass, action, execute=True)
                self.assertEqual(result["status"], "ERROR")
                self.assert_no_writes(hass)

    def test_unicode_duplicate_area_and_floor_names_block(self):
        hass = self.fixture()
        hass._area_registry.areas["duplicate"] = {"id": "duplicate", "name": "ＮＥＷ   room"}
        with self.assertRaises(physical.HomeAssistantError):
            self.build_device(hass)
        hass = self.fixture()
        hass._floor_registry.floors.update({
            "upper-one": {"floor_id": "upper-one", "name": "UPPER level", "level": 1},
            "upper-two": {"floor_id": "upper-two", "name": "Ｕｐｐｅｒ   level", "level": 1},
        })
        with self.assertRaises(physical.HomeAssistantError):
            self.build_floor(hass)
        self.assert_no_writes(hass)

    def test_floor_preview_does_not_create_or_move_areas(self):
        hass = self.fixture()
        result = physical.apply_ha_action(hass, self.build_floor(hass), execute=False)
        self.assertEqual(result["status"], "DRY_RUN")
        self.assert_no_writes(hass)

    def test_create_floor_moves_only_explicit_areas_preserving_entities_devices(self):
        hass = self.fixture()
        entities = deepcopy(hass._entity_registry.entities)
        devices = deepcopy(hass._device_registry.devices)
        result = physical.apply_ha_action(hass, self.build_floor(hass), execute=True)
        self.assertEqual(result["status"], "EXECUTED")
        self.assertEqual(result["floor_id"], "upper-floor")
        self.assertEqual(hass._floor_registry.calls, [("Upper level", {"level": 1})])
        self.assertEqual(len(hass._area_registry.calls), 3)
        self.assertEqual(hass._area_registry.areas["area-old"]["aliases"], {"Old"})
        self.assertEqual(hass._entity_registry.entities, entities)
        self.assertEqual(hass._device_registry.devices, devices)
        self.assertEqual(hass._floor_registry.floors["lower-floor"]["level"], 0)

    def test_existing_floor_reused_case_insensitively_without_rename_or_create(self):
        hass = self.fixture()
        action = self.build_floor(hass, name="ＬＯＷＥＲ   level", level=0)
        result = physical.apply_ha_action(hass, action, execute=True)
        self.assertEqual(result["status"], "EXECUTED")
        self.assertEqual(result["floor_id"], "lower-floor")
        self.assertEqual(hass._floor_registry.calls, [])
        self.assertEqual(len(hass._area_registry.calls), 2)
        self.assertEqual(hass._floor_registry.floors["lower-floor"]["name"], "Lower level")

    def test_invalid_floor_levels_lists_missing_areas_and_unknown_fields_block(self):
        for changes in ({"level": True}, {"level": None}, {"area_ids": []}, {"area_ids": ["area-new", "area-new"]},
                        {"area_ids": ["absent"]}, {"name": " Upper level"}, {"extra": "value"},
                        {"name": "Lower level", "level": 1}):
            with self.subTest(changes=changes):
                hass = self.fixture()
                with self.assertRaises(physical.HomeAssistantError):
                    self.build_floor(hass, **changes)
                self.assert_no_writes(hass)

    def test_stale_floor_area_or_new_name_collision_blocks_all_writes(self):
        for mutation in ("area", "new_floor"):
            with self.subTest(mutation=mutation):
                hass = self.fixture()
                action = self.build_floor(hass)
                if mutation == "area":
                    hass._area_registry.areas["area-new"]["floor_id"] = "lower-floor"
                else:
                    hass._floor_registry.floors["upper"] = {"floor_id": "upper", "name": "Upper level", "level": 1}
                self.assertEqual(physical.apply_ha_action(hass, action, execute=True)["status"], "ERROR")
                self.assert_no_writes(hass)

    def test_unrelated_prior_registry_change_does_not_invalidate_reviewed_action(self):
        hass = self.fixture()
        action = self.build_device(hass)
        hass._device_registry.devices["device-two"]["name"] = "Updated elsewhere"
        self.assertEqual(physical.apply_ha_action(hass, action, execute=True)["status"], "EXECUTED")
        self.assertEqual(hass._device_registry.devices["device-two"]["name"], "Updated elsewhere")

    def test_partial_floor_failure_stops_before_next_area_and_reports_actual_state(self):
        hass = self.fixture()
        hass._area_registry.fail_on = "area-old"
        result = physical.apply_ha_action(hass, self.build_floor(hass), execute=True)
        self.assertEqual(result["status"], "ERROR")
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["applied_steps"]), 2)  # floor + area-new
        self.assertEqual(len(result["attempted_steps"]), 3)
        self.assertEqual(hass._area_registry.areas["area-new"]["floor_id"], "upper-floor")
        self.assertIsNone(hass._area_registry.areas["area-third"]["floor_id"])
        self.assertEqual(result["observed_targets"]["areas"]["area-new"]["floor_id"], "upper-floor")
        self.assertNotIn("private payload", str(result))

    def test_callback_write_then_raise_is_reported_without_blind_rollback(self):
        hass = self.fixture()
        def fail(_identity):
            raise physical.HomeAssistantError("synthetic private payload")
        hass._device_registry.after = fail
        result = physical.apply_ha_action(hass, self.build_device(hass), execute=True)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["applied_steps"], [])
        self.assertEqual(len(hass._device_registry.calls), 1)
        self.assertEqual(result["observed_targets"]["device"]["area_id"], "area-new")
        self.assertNotIn("private payload", str(result))

    def test_silent_noop_and_unrelated_mutation_fail_postconditions(self):
        for mutation in ("noop", "unrelated"):
            with self.subTest(mutation=mutation):
                hass = self.fixture()
                if mutation == "noop":
                    hass._device_registry.ignore = True
                else:
                    hass._device_registry.after = lambda _identity: hass._entity_registry.entities["sensor.example"].update(area_id=None)
                result = physical.apply_ha_action(hass, self.build_device(hass), execute=True)
                self.assertEqual(result["status"], "ERROR")
                self.assertEqual(result["applied_steps"], [])

    def test_tampered_contract_or_execute_value_never_writes(self):
        for mutation in ("version", "data", "metadata", "execute"):
            with self.subTest(mutation=mutation):
                hass = self.fixture()
                action = self.build_device(hass)
                execute = True
                if mutation == "version":
                    action["contract_version"] = 0
                elif mutation == "data":
                    action["data"]["area_id"] = "area-third"
                elif mutation == "metadata":
                    action["unreviewed"] = True
                else:
                    execute = "true"
                self.assertEqual(physical.apply_ha_action(hass, action, execute=execute)["status"], "ERROR")
                self.assert_no_writes(hass)


if __name__ == "__main__":
    unittest.main()
