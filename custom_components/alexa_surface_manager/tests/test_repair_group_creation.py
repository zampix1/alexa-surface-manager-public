"""Existing repair service can create only an explicitly reviewed missing room."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

from test_c3_confirm_gating import fa, FakeCall, DictRegistry, _make, _handlers, _write_plan
from test_mutation_selectors import complete


class RepairGroupCreationTest(unittest.TestCase):
    def setup_case(self):
        hass, client, directory, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        hass._entity_registry = DictRegistry(entities={"binary_sensor.example": SimpleNamespace(area_id="area-upper", device_id=None)})
        hass._device_registry = DictRegistry(devices={})
        hass._area_registry = DictRegistry(areas={"area-upper": SimpleNamespace(id="area-upper", name="Upper floor")})
        calls = []
        async def create(name, *, execute):
            calls.append((name, execute))
            return {"status": "EXECUTED" if execute else "DRY_RUN", "ok": execute,
                    "created": execute, "errors": []}
        client.async_create_group = create
        captured = {}
        async def write(prefix, payload, output):
            captured[prefix] = payload
            return "report.json"
        client.async_write_report = write
        row = {"entity_id": "binary_sensor.example", "ha_area_id": "area-upper", "desired_alexa_group": "Upper floor",
               "suggested_actions": [{"service": "create_group", "data": {"group_name": "Upper floor"},
                                      "status": "requires_review", "creation_contract_version": 1}]}
        return hass, client, directory, calls, captured, row

    def run_case(self, case, *, execute=False, sections=None, confirm=False, row=None):
        hass, client, directory, calls, captured, original = case
        section = (sections or ["missing_alexa_groups"])[0]
        path = _write_plan(directory, "build_repair_plan_example.json", {"findings": {section: [row or original]}})
        data = {"report_path": path, "execute": execute, "confirm": confirm, "max_actions": 1}
        if sections is not None:
            data["sections"] = sections
        complete(_handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN](FakeCall(data)))
        return captured[fa.SERVICE_APPLY_REPAIR_PLAN]

    def test_preview_checks_exact_name_without_execute(self):
        case = self.setup_case()
        report = self.run_case(case, sections=["missing_alexa_groups"])
        self.assertEqual(case[3], [("Upper floor", False)])
        self.assertEqual(report["counts"]["applied"], 0)
        self.assertEqual(report["results"][0]["status"], "DRY_RUN")

    def test_explicit_confirmed_section_executes_once(self):
        case = self.setup_case()
        report = self.run_case(case, execute=True, confirm=True, sections=["missing_alexa_groups"])
        self.assertEqual(case[3], [("Upper floor", True)])
        self.assertEqual(report["counts"]["applied"], 1)
        self.assertEqual(report["counts"]["failed"], 0)

    def test_execute_requires_confirmation_before_calls(self):
        case = self.setup_case()
        with self.assertRaises(fa.HomeAssistantError):
            self.run_case(case, execute=True, sections=["missing_alexa_groups"])
        self.assertEqual(case[3], [])

    def test_default_all_sections_cannot_acquire_new_creation_side_effect(self):
        case = self.setup_case()
        report = self.run_case(case, execute=True, confirm=True)
        self.assertEqual(case[3], [])
        self.assertEqual(report["results"][0]["reason"], "create_group_requires_explicit_section")

    def test_legacy_report_cannot_acquire_new_creation_capability(self):
        case = self.setup_case()
        del case[-1]["suggested_actions"][0]["creation_contract_version"]
        report = self.run_case(case, execute=True, confirm=True, sections=["missing_alexa_groups"])
        self.assertEqual(case[3], [])
        self.assertEqual(report["results"][0]["reason"], "create_group_requires_fresh_plan")

    def test_creation_in_other_section_is_rejected(self):
        case = self.setup_case()
        report = self.run_case(case, execute=True, confirm=True, sections=["naming"])
        self.assertEqual(case[3], [])
        self.assertEqual(report["results"][0]["reason"], "create_group_requires_explicit_section")

    def test_changed_ha_area_or_mapping_is_rejected(self):
        for change in ("area", "mapping"):
            with self.subTest(change=change):
                case = self.setup_case()
                if change == "area":
                    case[0]._entity_registry.entities["binary_sensor.example"].area_id = "other"
                else:
                    case[0].data[fa.DOMAIN][fa.CONF_ROOM_NAME_MAP] = {"Upper floor": "Other room"}
                report = self.run_case(case, execute=True, confirm=True, sections=["missing_alexa_groups"])
                self.assertEqual(case[3], [])
                self.assertEqual(report["results"][0]["reason"], "create_group_stale_area_mapping")

    def test_action_name_must_match_reviewed_plan_row(self):
        case = self.setup_case()
        case[-1]["suggested_actions"][0]["data"]["group_name"] = "Unexpected room"
        report = self.run_case(case, execute=True, confirm=True, sections=["missing_alexa_groups"])
        self.assertEqual(case[3], [])
        self.assertEqual(report["results"][0]["reason"], "create_group_invalid_plan_target")

    def test_business_failure_is_counted_failed_not_applied(self):
        case = self.setup_case()
        async def create(name, *, execute):
            return {"status": "ERROR", "ok": False, "errors": ["synthetic failure"]}
        case[1].async_create_group = create
        with self.assertRaises(fa.HomeAssistantError):
            self.run_case(case, execute=True, confirm=True, sections=["missing_alexa_groups"])
        report = case[4][fa.SERVICE_APPLY_REPAIR_PLAN]
        self.assertEqual(report["counts"]["applied"], 0)
        self.assertEqual(report["counts"]["failed"], 1)

    def test_same_normalized_name_is_never_retried_after_uncertain_write(self):
        for first_result in ("timeout", "unverified", "success"):
            with self.subTest(first_result=first_result):
                case = self.setup_case()
                hass, client, directory, calls, captured, row = case
                other = deepcopy(row)
                other.update(entity_id="binary_sensor.second", ha_area_id="area-second",
                             desired_alexa_group="ＵＰＰＥＲ   floor")
                other["suggested_actions"][0]["data"]["group_name"] = "ＵＰＰＥＲ   floor"
                hass._entity_registry.entities["binary_sensor.second"] = SimpleNamespace(
                    area_id="area-second", device_id=None)
                hass._area_registry.areas["area-second"] = SimpleNamespace(id="area-second", name="ＵＰＰＥＲ   floor")
                async def create(name, *, execute):
                    calls.append((name, execute))
                    if first_result == "timeout":
                        raise TimeoutError("write outcome unknown")
                    if first_result == "unverified":
                        return {"status": "ERROR", "ok": False, "outcome": "unverified_do_not_retry"}
                    return {"status": "EXECUTED", "ok": True}
                client.async_create_group = create
                path = _write_plan(directory, "build_repair_plan_same_room.json", {
                    "findings": {"missing_alexa_groups": [row, other]}})
                call = FakeCall({"report_path": path, "execute": True, "confirm": True,
                                 "sections": ["missing_alexa_groups"], "max_actions": 50})
                if first_result == "success":
                    complete(_handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN](call))
                else:
                    with self.assertRaises(fa.HomeAssistantError):
                        complete(_handlers(hass)[fa.SERVICE_APPLY_REPAIR_PLAN](call))
                report = captured[fa.SERVICE_APPLY_REPAIR_PLAN]
                self.assertEqual(calls, [("Upper floor", True)])
                self.assertEqual(report["results"][1]["reason"], "create_group_already_attempted_in_apply")
                self.assertEqual(report["counts"]["skipped"], 1)
                self.assertEqual(report["counts"]["failed"], 0 if first_result == "success" else 1)
                self.assertEqual(report["counts"]["applied"], 1 if first_result == "success" else 0)


if __name__ == "__main__":
    unittest.main()
