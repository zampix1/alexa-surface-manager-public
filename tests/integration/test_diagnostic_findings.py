"""Canonical findings preserve object identity, evidence and uncertainty."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest

from test_c3_confirm_gating import fa
from alexa_surface_manager.diagnostic_findings import build_diagnostic_findings
from alexa_surface_manager.attention_report import build_attention_report


NOW = datetime(2026, 1, 2, 12, tzinfo=timezone.utc)
STAMP = NOW.isoformat()


class DiagnosticFindingsTest(unittest.TestCase):
    def attention(self, sources):
        expected = tuple((key, key) for key in sources if key not in {"build_voice_ready_report", "run_voice_ready_check"})
        # Attention rebuilds from source reports at the current clock. Keep
        # synthetic source timestamps current; historical tests use NOW.
        sources = deepcopy(sources)
        for key, value in sources.items():
            if key not in {"build_voice_ready_report", "run_voice_ready_check"}:
                value[1]["generated_at"] = datetime.now(timezone.utc).isoformat()
        return build_attention_report(sources, expected)

    def report(self, data, *, expected=None):
        sources = {key: (f"/reports/{key}.json", {"generated_at": STAMP, **deepcopy(value)})
                   for key, value in data.items()}
        result = build_diagnostic_findings(
            sources, expected or tuple((key, key) for key in data), now=NOW)
        return result, sources

    def yaml_sources(self):
        rows = [{"entity_id": f"light.fixture_{index}", "ha_name": f"Fixture {index}",
                 "status": "warning", "issues": ["alexa_endpoint_missing"]}
                for index in range(4)]
        actions = [{"reason": "entity_in_yaml_not_found_in_alexa_inventory",
                    "service": "yaml_review_missing_alexa_endpoint",
                    "data": {"entity_id": row["entity_id"]}}
                   for row in rows]
        return {
            "audit_alexa_yaml": {"rows": rows, "counts": {"rows": 4, "warnings": 4}},
            "build_alexa_yaml_plan": {"manual_review_actions": actions, "counts": {"manual_review_actions": 4}},
            "build_yaml_editor": {
                "rows": [{**row, "status": "needs_edit"} for row in rows],
                "action_rows": [{**action, "bucket": "manual_review_actions"} for action in actions],
                "counts": {"rows": 4, "needs_edit": 4, "manual_review_actions": 4}},
        }

    def test_four_yaml_entities_survive_three_sources_with_all_evidence(self):
        result, _ = self.report(self.yaml_sources())
        self.assertTrue(result["complete"])
        self.assertEqual(result["counts"]["current_total"], 4)
        self.assertEqual({r["object"]["entity_id"] for r in result["rows"]},
                         {f"light.fixture_{i}" for i in range(4)})
        self.assertTrue(all(len(r["source_refs"]) == 3 for r in result["rows"]))
        self.assertTrue(all(r["actions"] for r in result["rows"]))
        reversed_data = dict(reversed(list(self.yaml_sources().items())))
        other, _ = self.report(reversed_data)
        self.assertEqual({r["id"] for r in result["rows"]}, {r["id"] for r in other["rows"]})

    def test_different_cause_on_same_entity_is_retained(self):
        data = self.yaml_sources()
        data["build_yaml_editor"]["rows"][0]["issues"].append("future_exposure_problem")
        result, _ = self.report(data)
        self.assertEqual(result["counts"]["current_total"], 5)
        self.assertIn("future_exposure_problem", {row["cause"] for row in result["rows"]})

    def test_fresh_clean_sources_clear_previous_issues(self):
        result, _ = self.report({key: {"rows": [], "counts": {"rows": 0}}
                                 for key in self.yaml_sources()})
        self.assertTrue(result["complete"])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["findings"], [])

    def test_voice_unavailable_dedup_keeps_all_phrase_and_source_evidence(self):
        phrases = [{"room": room, "command": command, "phrase": f"{command} {room}",
                    "warnings": ["ha_voice_target_unavailable"],
                    "unavailable_ha_targets": [{"entity_id": "light.fixture", "name": "Fixture"}]}
                   for room, command in [("Room", "lights"), ("Room", "dimming"), ("Floor", "lights")]]
        result, _ = self.report({
            "build_voice_command_report": {"rows": phrases, "counts": {"rows_with_warnings": 3}},
            "audit_alexa_yaml": {"rows": [{"entity_id": "light.fixture", "ha_state": "unavailable"}]},
        })
        self.assertEqual(result["counts"]["current_total"], 1)
        finding = result["rows"][0]
        self.assertEqual(len(finding["affected_phrases"]), 3)
        self.assertEqual(len(finding["source_refs"]), 2)
        self.assertEqual(finding["object"]["entity_id"], "light.fixture")

    def test_unavailable_sensor_and_adopted_unknown_sensor_are_not_lost(self):
        result, _ = self.report({"audit_alexa_yaml": {"rows": [
            {"entity_id": "binary_sensor.contact", "ha_state": "unavailable"},
            {"entity_id": "binary_sensor.other", "ha_state": "unknown", "alexa_endpoint_count": 1},
            {"entity_id": "select.not_adopted", "ha_state": "unknown", "alexa_endpoint_count": 0},
        ]}})
        self.assertEqual({r["cause"] for r in result["rows"]}, {"ha_target_unavailable", "ha_target_unknown"})
        self.assertEqual(result["counts"]["unknown"], 1)
        self.assertFalse(result["complete"])
        self.assertNotIn("select.not_adopted", {r["object"]["entity_id"] for r in result["rows"]})

    def test_roomless_external_is_info_ha_actionable_ignored_excluded(self):
        external = {"endpoint_id_masked": "masked-external", "name": "External", "manufacturer": "Vendor"}
        ha = {"entity_id": "light.ha", "endpoint_id_masked": "masked-ha", "manufacturer": "Home Assistant"}
        ignored = {"entity_id": "light.ignored", "endpoint_id_masked": "masked-ignored"}
        result, _ = self.report({
            "audit_alexa_to_ha": {"homeless_endpoints": [external, ha, ignored],
                                 "ignored_homeless_endpoints": [ignored],
                                 "counts": {"homeless_endpoints": 3}},
            "build_homeless_triage": {"rows": [
                {"classification": "external_roomless", "endpoint": external},
                {"classification": "missing_alexa_room_for_area", "endpoint": ha},
                {"classification": "ignored", "endpoint": ignored}]},
        })
        self.assertEqual(result["counts"]["current_total"], 1)
        self.assertEqual(result["counts"]["external_roomless"], 1)
        self.assertEqual(result["counts"]["actionable_ha_roomless"], 1)
        self.assertEqual(result["rows"][0]["object"]["entity_id"], "light.ha")
        self.assertTrue(result["complete"])

    def test_explicit_external_policy_remains_actionable_and_unknown_origin_uncertain(self):
        result, _ = self.report({"build_homeless_triage": {"rows": [
            {"classification": "external_roomless", "desired_alexa_room": "Required",
             "endpoint": {"endpoint_id_masked": "external", "manufacturer": "Vendor"}},
            {"classification": "external_roomless", "endpoint": {"endpoint_id_masked": "unknown"}},
        ]}})
        self.assertEqual({row["cause"] for row in result["rows"]},
                         {"external_room_policy_mismatch", "room_origin_unknown"})
        self.assertFalse(result["complete"])

    def test_allowed_external_room_member_is_not_a_problem(self):
        result, _ = self.report({"audit_alexa_to_ha": {"rows": [{
            "status": "external_endpoint_allowed", "endpoint": {"endpoint_id_masked": "allowed"}}]}})
        self.assertEqual(result["counts"]["current_total"], 0)

    def test_stale_ignore_cannot_hide_current_ha_roomless_object(self):
        endpoint = {"entity_id": "light.current", "manufacturer": "Home Assistant"}
        result, _ = self.report({
            "audit_alexa_to_ha": {"homeless_endpoints": [endpoint]},
            "build_homeless_triage": {"generated_at": "2025-01-01T00:00:00",
                                     "rows": [{"classification": "ignored", "endpoint": endpoint}]},
        })
        self.assertFalse(result["complete"])
        self.assertTrue(any(r["cause"] == "ha_room_missing" and r["object"]["entity_id"] == "light.current"
                            for r in result["rows"]))

    def test_aggregate_overlap_is_information_flat_overlap_remains_warning(self):
        rows = [{"room": room, "group": {"group_id_masked": room, "child_group_count": children},
                 "warnings": ["group_and_individual_light_targets_overlap"],
                 "scope_complete": True, "command": "lights_power", "phrase": f"Lights {room}"}
                for room, children in [("Floor", 2), ("Room", 0)]]
        result, _ = self.report({"build_voice_command_report": {"rows": rows}})
        self.assertEqual(result["counts"]["current_total"], 1)
        self.assertEqual(result["rows"][0]["object"]["room"], "Room")
        self.assertEqual(result["information"][0]["object"]["room"], "Floor")
        self.assertEqual(result["information"][0]["cause"], "aggregate_light_paths_overlap")

    def test_historical_discovery_retains_operation_time_and_actual_error(self):
        data = {
            "start_discovery": {"execute": True, "ok": False, "errors": [{"message": "schema mismatch"}]},
            "build_post_discovery_drift": {"counts": {"discovery_failed": 1},
                "source_discovery_path": "/reports/start_discovery_20260101_091317.json"},
        }
        sources = {key: (f"/reports/{key}.json", {"generated_at": STAMP, **value}) for key, value in data.items()}
        sources["start_discovery"] = ("/reports/start_discovery_20260101_091317.json", data["start_discovery"])
        result = build_diagnostic_findings(sources, tuple((key, key) for key in sources), now=NOW)
        self.assertEqual(result["counts"]["critical"], 0)
        self.assertEqual(result["counts"]["historical_total"], 1)
        row = result["history"][0]
        self.assertEqual(row["observed_at"], "2026-01-01T09:13:17")
        self.assertEqual(row["failure_details"], [{"message": "schema mismatch"}])
        self.assertEqual(len(row["source_refs"]), 2)

    def test_newer_discovery_does_not_replace_old_failure_cause(self):
        result, _ = self.report({
            "start_discovery": {"execute": True, "ok": True, "errors": ["unrelated operation"]},
            "build_post_discovery_drift": {"counts": {"discovery_failed": 1},
                "source_discovery_path": "/reports/start_discovery_20260101_091317.json"},
        })
        self.assertEqual(result["history"][0]["failure_details"], [])

    def test_missing_stale_and_unattributable_counts_prevent_green(self):
        result, _ = self.report({
            "audit_alexa_yaml": {"generated_at": "2026-01-01T12:00:00", "rows": [], "counts": {"warnings": 4}},
            "build_yaml_editor": {"rows": [], "counts": {}},
        }, expected=(("audit_alexa_yaml", "Audit"), ("build_yaml_editor", "Editor"), ("validate_policy", "Policy")))
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "warning")
        self.assertEqual(set(result["missing_sources"]), {"validate_policy"})
        self.assertEqual(set(result["stale_sources"]), {"audit_alexa_yaml"})
        self.assertEqual(set(result["partial_sources"]), {"audit_alexa_yaml"})
        self.assertEqual(result["counts"]["unknown"], 3)
        self.assertEqual(result["counts"]["warnings"], 3)

    def test_incomplete_source_does_not_erase_new_editor_cause(self):
        data = self.yaml_sources()
        data["audit_alexa_yaml"]["rows"] = []
        data["build_yaml_editor"]["rows"][0]["issues"].append("new_editor_only_cause")
        result, _ = self.report(data)
        self.assertFalse(result["complete"])
        self.assertIn("new_editor_only_cause", {r["cause"] for r in result["rows"]})
        self.assertEqual(len([r for r in result["rows"] if r["cause"] == "alexa_endpoint_missing"]), 4)

    def test_policy_read_error_is_not_accounted_for_by_unrelated_review(self):
        result, _ = self.report({"build_policy_editor": {
            "rows": [{"entity_id": "light.fixture", "status": "review"}],
            "counts": {"review": 1, "read_errors": 1},
        }})
        self.assertFalse(result["complete"])
        self.assertIn("partial_report", {r["cause"] for r in result["rows"]})

    def test_multiple_wizard_actions_do_not_multiply_findings_or_imply_partial_data(self):
        result, _ = self.report({"build_master_feature_wizard": {
            "rows": [{"master_entity": "light.fixture", "status": "review",
                      "next_actions": [{"service": "first"}, {"service": "second"}]}],
            "counts": {"review": 1, "next_actions": 2},
        }})
        self.assertTrue(result["complete"])
        self.assertEqual(result["counts"]["current_total"], 1)
        self.assertEqual(result["partial_sources"], [])

    def test_validator_error_is_one_cause_and_unexplained_failure_stays_unknown(self):
        result, _ = self.report({"validate_policy": {
            "ok": False, "errors": [{"code": "invalid_entry", "key": "setting"}], "counts": {"errors": 1},
        }})
        self.assertEqual(result["counts"]["current_total"], 1)
        self.assertEqual(result["counts"]["critical"], 1)
        result, _ = self.report({"validate_policy": {"ok": False, "errors": [], "counts": {}}})
        self.assertFalse(result["complete"])
        self.assertGreater(result["counts"]["warnings"], 0)

    def test_missing_entity_and_room_aggregates_without_objects_stay_unknown(self):
        for key, count in (("audit_alexa_yaml", "ha_entity_missing"),
                           ("build_room_assignment_editor", "area_mismatch")):
            with self.subTest(source=key):
                result, _ = self.report({key: {"rows": [], "counts": {count: 2}}})
                self.assertFalse(result["complete"])
                self.assertEqual(result["counts"]["unknown"], 1)
                self.assertGreater(result["counts"]["warnings"], 0)

    def test_session_business_error_remains_current_and_dedups_workflow_evidence(self):
        result, sources = self.report({"check_alexa_session": {"status": "ok", "ok": False,
                                                              "errors": [{"message": "not authenticated"}]}})
        sources["build_voice_ready_report"] = ("ready.json", result)
        sources["run_voice_ready_check"] = ("runner.json", {"status": "error", "results": [{
            "service": "check_alexa_session", "status": "ERROR", "failure_kind": "report_error",
        }]})
        attention = self.attention(sources)
        self.assertEqual(attention["counts"]["critical"], 1)
        self.assertEqual(attention["counts"]["current_total"], 1)
        self.assertEqual(len(attention["rows"][0]["source_refs"]), 2)
        self.assertEqual(attention["rows"][0]["failure_details"], [{"message": "not authenticated"}])
        self.assertIn("workflow_failure_details", attention["rows"][0])

    def test_attention_current_workflow_failure_is_critical_and_incomplete(self):
        result, sources = self.report({"check_alexa_session": {"status": "ok", "ok": True}})
        sources["build_voice_ready_report"] = ("ready.json", result)
        sources["run_voice_ready_check"] = ("runner.json", {"status": "error", "results": [{
            "service": "audit_alexa_yaml", "status": "ERROR", "error": "cannot read file",
        }]})
        attention = self.attention(sources)
        self.assertEqual(attention["counts"]["critical"], 1)
        self.assertFalse(attention["complete"])
        self.assertEqual(attention["rows"][0]["object"]["key"], "audit_alexa_yaml")
        self.assertEqual(attention["rows"][0]["action"]["service"], "run_voice_ready_check")

    def test_dependent_skips_do_not_multiply_the_root_error(self):
        result, sources = self.report({"check_alexa_session": {"status": "ok", "ok": True}})
        sources["build_voice_ready_report"] = ("ready.json", result)
        sources["run_voice_ready_check"] = ("runner.json", {"status": "error", "results": [
            {"service": "audit_alexa_yaml", "status": "ERROR"},
            {"service": "build_yaml_editor", "status": "SKIPPED", "blocked_by": ["audit_alexa_yaml"]},
            {"service": "build_alexa_yaml_plan", "status": "ERROR", "blocked_by": ["audit_alexa_yaml"]},
        ]})
        attention = self.attention(sources)
        self.assertEqual(attention["counts"]["critical"], 1)
        self.assertEqual(attention["rows"][0]["object"]["key"], "audit_alexa_yaml")

    def test_timezone_offsets_representing_same_time_are_not_stale(self):
        result, _ = self.report({"audit_alexa_yaml": {"generated_at": "2026-01-02T13:00:00+01:00", "rows": []},
                                "build_yaml_editor": {"generated_at": "2026-01-02T12:00:00Z", "rows": []}})
        self.assertTrue(result["complete"])
        self.assertEqual(result["stale_sources"], [])

    def test_legacy_local_naive_timestamp_matches_same_offset_aware_instant(self):
        local_stamp = NOW.astimezone().replace(tzinfo=None).isoformat()
        result, _ = self.report({"audit_alexa_yaml": {"generated_at": local_stamp, "rows": []},
                                "build_yaml_editor": {"generated_at": STAMP, "rows": []}})
        self.assertTrue(result["complete"])
        self.assertEqual(result["stale_sources"], [])

    def test_legacy_local_age_limit_is_six_hours_without_timezone_extension(self):
        old = (NOW - timedelta(hours=6, seconds=1)).astimezone().replace(tzinfo=None).isoformat()
        result, _ = self.report({"audit_alexa_yaml": {"generated_at": old, "rows": []}})
        self.assertFalse(result["complete"])
        self.assertEqual(result["stale_sources"], ["audit_alexa_yaml"])

    def test_attention_rebuild_includes_new_raw_error_after_clean_summary(self):
        result, sources = self.report({"check_alexa_session": {"status": "ok", "ok": True}})
        sources["build_voice_ready_report"] = ("ready.json", result)
        sources["check_alexa_session"][1].update(ok=False, errors=[{"message": "expired"}])
        attention = self.attention(sources)
        self.assertEqual(attention["counts"]["critical"], 1)
        self.assertEqual(attention["rows"][0]["cause"], "alexa_session_error")


if __name__ == "__main__":
    unittest.main()
