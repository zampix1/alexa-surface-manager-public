"""Refresh the canonical panel reports without reusing failed sources."""

from __future__ import annotations

import asyncio
import copy
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_c3_confirm_gating import FakeCall, _make, fa
from alexa_surface_manager import service_handlers_voice as voice


class VoiceRefreshWorkflowTest(unittest.TestCase):
    def run_workflow(self, fail_services=(), *, session_report=None, check_attention=False):
        hass, client, config, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        Path(config, "alexa.yaml").write_text("entity_config: {}\n", encoding="utf-8")
        fa._async_register_services(hass)
        calls = []
        writes = []
        scope_events = []

        @contextmanager
        def inventory_scope():
            scope_events.append("enter")
            try:
                yield
            finally:
                scope_events.append("exit")

        client.inventory_snapshot_scope = inventory_scope
        previous_run = {"generated_at": "2000-01-01", "status": "error", "counts": {"errors": 3}}
        hass.data[fa.DOMAIN]["last_run_voice_ready_check"] = previous_run

        async def dispatch(domain, service, data, *, blocking):
            self.assertEqual(scope_events, ["enter"])
            calls.append((domain, service, dict(data), blocking))
            if service == "check_alexa_session" and session_report is not None:
                hass.data[fa.DOMAIN]["last_check_alexa_session"] = dict(session_report)
            if service == "build_attention_report" and check_attention:
                current = voice._current_workflow.get()
                self.assertIs(current[0], hass)
                self.assertEqual(current[1], "audit_reports")
                self.assertIsNot(current[2], previous_run)
                self.assertEqual(current[2]["status"], "running")
                self.assertEqual(current[2]["counts"]["steps"], 34)
            if service in fail_services:
                raise RuntimeError("Synthetic source failure")

        async def write_report(prefix, payload, output_dir):
            writes.append((prefix, copy.deepcopy(payload), output_dir))
            return f"{prefix}.json"

        hass.services.async_call = dispatch
        client.async_write_report = write_report
        asyncio.run(
            hass.services.handlers[fa.SERVICE_RUN_VOICE_READY_CHECK](
                FakeCall({"output_dir": "audit_reports", "execute": True, "confirm": True})
            )
        )
        report = hass.data[fa.DOMAIN]["last_run_voice_ready_check"]
        self.assertEqual(scope_events, ["enter", "exit"])
        self.assertIsNone(voice._current_workflow.get())
        self.assertEqual(report["counts"]["steps"], len(report["results"]))
        self.assertEqual(
            report["counts"]["steps"],
            sum(report["counts"][key] for key in ("ok", "errors", "blocked", "skipped", "optional_unavailable")),
        )
        self.assertEqual(
            report["counts"]["skipped"],
            sum(bool(row.get("blocked_by")) for row in report["results"]),
        )
        self.assertEqual(client.membership_calls, [])
        self.assertEqual(client.deleted_endpoints, [])
        self.assertEqual(client.deleted_groups, [])
        self.assertEqual(writes[-1], (fa.SERVICE_RUN_VOICE_READY_CHECK, report, "audit_reports"))
        return calls, report

    def test_refresh_covers_canonical_panel_reports_once_and_only_reads(self):
        calls, report = self.run_workflow()
        services = [call[1] for call in calls]
        required = {
            "audit_complex_devices", "build_repair_plan", "build_room_sync_plan",
            "build_room_membership_editor", "build_voice_surface_report",
            "suggest_ha_areas_from_alexa", "list_rooms", "build_autofix_plan",
            "build_semantic_yaml_plan",
        }
        self.assertTrue(required.issubset(services))
        self.assertEqual(len(services), 35)
        self.assertEqual(len(services), len(set(services)))
        self.assertEqual(services.count("check_alexa_session"), 1)
        self.assertEqual(services.count("refresh_inventory"), 1)
        for domain, service, data, blocking in calls:
            self.assertEqual(domain, fa.DOMAIN)
            self.assertTrue(blocking)
            self.assertEqual(data, {"output_dir": "audit_reports"})
            self.assertFalse(service.startswith(("apply_", "render_", "build_approved_")))
            self.assertNotIn(service, {
                "start_discovery", "delete_endpoint", "delete_group", "rename_endpoint",
                "rename_group", "add_endpoint_to_group", "remove_endpoint_from_group",
                "sync_rooms_from_ha_areas", "prune_reports", "rollback_apply_report",
            })
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["counts"], {"steps": 35, "ok": 35, "errors": 0, "skipped": 0,
                                            "optional_unavailable": 0, "blocked": 0, "completed": 35})

    def test_sources_precede_derived_reports_and_summaries(self):
        calls, _report = self.run_workflow()
        services = [call[1] for call in calls]
        for source, derived in [
            ("refresh_inventory", "list_rooms"),
            ("audit_alexa_to_ha", "build_room_assignment_editor"),
            ("audit_alexa_to_ha", "build_room_sync_plan"),
            ("build_repair_plan", "build_autofix_plan"),
            ("audit_alexa_yaml", "build_alexa_yaml_plan"),
            ("build_alexa_yaml_plan", "build_yaml_editor"),
            ("build_alexa_yaml_plan", "build_yaml_cleanup_plan"),
            ("build_homeless_triage", "build_policy_editor"),
            ("validate_semantic_policy", "build_semantic_device_model"),
            ("build_semantic_device_model", "build_master_feature_wizard"),
            ("build_semantic_device_model", "build_semantic_yaml_plan"),
            ("build_native_discovery_preview", "build_native_state_report_preview"),
            ("build_native_discovery_preview", "build_native_directive_plan"),
            ("build_native_directive_plan", "build_native_handler_fixtures"),
            ("build_native_handler_fixtures", "build_native_dispatch_dry_run"),
            ("build_native_state_report_preview", "build_native_dispatch_dry_run"),
        ]:
            with self.subTest(source=source, derived=derived):
                self.assertLess(services.index(source), services.index(derived))
        self.assertEqual(services[-2:], ["build_voice_ready_report", "build_attention_report"])

    def test_repair_failure_prevents_old_plan_reuse_but_other_audits_continue(self):
        calls, report = self.run_workflow({"build_repair_plan"})
        dispatched = {call[1] for call in calls}
        results = {row["service"]: row for row in report["results"]}
        self.assertNotIn("build_autofix_plan", dispatched)
        self.assertEqual(results["build_autofix_plan"]["blocked_by"], ["build_repair_plan"])
        self.assertIn("audit_alexa_yaml", dispatched)
        self.assertIn("build_voice_command_report", dispatched)
        self.assertNotIn("build_voice_ready_report", dispatched)
        self.assertNotIn("build_attention_report", dispatched)
        self.assertEqual(report["status"], "error")
        self.assertEqual(report["legacy_counts"], {"steps": 35, "ok": 31, "errors": 4, "skipped": 3})
        self.assertEqual(report["counts"], {"steps": 35, "ok": 31, "errors": 1, "skipped": 3,
                                            "optional_unavailable": 0, "blocked": 0, "completed": 31})

    def test_failed_sources_block_each_saved_report_dependency_chain(self):
        cases = [
            ("audit_alexa_yaml", {
                "build_alexa_yaml_plan", "build_yaml_editor", "build_yaml_cleanup_plan",
            }, "build_homeless_triage"),
            ("build_alexa_yaml_plan", {
                "build_yaml_editor", "build_yaml_cleanup_plan",
            }, "build_homeless_triage"),
            ("audit_alexa_to_ha", {
                "build_room_assignment_editor", "build_room_sync_plan",
                "suggest_ha_areas_from_alexa", "build_repair_plan", "build_autofix_plan",
            }, "audit_alexa_yaml"),
            ("build_homeless_triage", {"build_policy_editor"}, "build_voice_command_report"),
            ("validate_semantic_policy", {
                "build_semantic_device_model", "build_master_feature_wizard",
                "build_semantic_yaml_plan",
            }, "build_native_discovery_preview"),
            ("build_semantic_device_model", {
                "build_master_feature_wizard", "build_semantic_yaml_plan",
            }, "build_rename_advisor"),
            ("build_native_discovery_preview", {
                "build_native_state_report_preview", "build_native_readiness_report",
                "build_native_directive_plan", "build_native_handler_fixtures",
                "build_native_dispatch_dry_run",
            }, "build_voice_command_report"),
            ("build_native_state_report_preview", {
                "build_native_dispatch_dry_run",
            }, "build_native_handler_fixtures"),
        ]
        for failed, blocked, independent in cases:
            with self.subTest(failed=failed):
                calls, report = self.run_workflow({failed})
                dispatched = {call[1] for call in calls}
                results = {row["service"]: row for row in report["results"]}
                self.assertEqual(results[failed]["status"], "ERROR")
                for service in blocked:
                    self.assertNotIn(service, dispatched)
                    self.assertEqual(results[service]["status"], "SKIPPED")
                    self.assertTrue(results[service]["blocked_by"])
                self.assertIn(independent, dispatched)
                self.assertNotIn("build_voice_ready_report", dispatched)
                self.assertNotIn("build_attention_report", dispatched)
                self.assertEqual(report["status"], "error")

    def test_inventory_failure_blocks_inventory_derivatives_not_local_preview(self):
        calls, report = self.run_workflow({"refresh_inventory"})
        dispatched = {call[1] for call in calls}
        for service in {
            "diff_inventory", "list_rooms", "audit_alexa_to_ha", "audit_alexa_yaml",
            "build_repair_plan", "build_autofix_plan", "build_voice_surface_report",
            "build_voice_command_report", "build_rename_advisor",
        }:
            self.assertNotIn(service, dispatched)
        self.assertIn("validate_semantic_policy", dispatched)
        self.assertIn("build_native_discovery_preview", dispatched)
        self.assertGreater(report["counts"]["skipped"], 0)

    def test_session_failure_does_not_prevent_an_independent_inventory_read(self):
        calls, report = self.run_workflow({"check_alexa_session"})
        dispatched = {call[1] for call in calls}
        self.assertIn("refresh_inventory", dispatched)
        self.assertIn("audit_alexa_to_ha", dispatched)
        self.assertIn("build_voice_command_report", dispatched)
        self.assertEqual(report["counts"]["errors"], 1)
        self.assertEqual(report["legacy_counts"]["errors"], 3)
        self.assertEqual(report["counts"]["skipped"], 2)
        self.assertEqual(report["status"], "error")

    def test_session_error_report_is_visible_but_does_not_block_fresh_sources_or_summaries(self):
        calls, report = self.run_workflow(session_report={"status": "error", "ok": False})
        dispatched = {call[1] for call in calls}
        self.assertIn("refresh_inventory", dispatched)
        self.assertIn("build_voice_ready_report", dispatched)
        self.assertIn("build_attention_report", dispatched)
        result = next(row for row in report["results"] if row["service"] == "check_alexa_session")
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["failure_kind"], "report_error")
        self.assertNotIn("blocked_by", result)
        self.assertEqual(report["counts"], {"steps": 35, "ok": 34, "errors": 1, "skipped": 0,
                                            "optional_unavailable": 0, "blocked": 0, "completed": 35})
        self.assertEqual(report["status"], "error")

    def test_attention_sees_current_run_and_context_is_reset_even_on_failure(self):
        self.run_workflow(check_attention=True)
        self.run_workflow({"build_attention_report"}, check_attention=True)

    def test_attention_source_override_is_scoped_to_hass_and_output_directory(self):
        hass, client, _config, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        current = {"generated_at": "2030-01-01", "counts": {"steps": 34, "errors": 0}}
        captured = []
        ctx = voice.VoiceHandlerContext(
            get_client=lambda _: client,
            output_dir=lambda _hass, call: call.data["output_dir"],
            voice_ready_sources=(),
            build_voice_ready_report=lambda _, **kwargs: {},
            build_attention_report=lambda sources, **kwargs: captured.append(sources) or {"counts": {}},
            voice_surface_report=lambda *_a, **_k: {},
            voice_command_report=lambda *_a, **_k: {},
        )

        async def run(output_dir, scope_hass):
            token = voice._current_workflow.set((scope_hass, "audit_reports", current))
            try:
                await voice.build_attention_report(hass, ctx, FakeCall({"output_dir": output_dir}))
            finally:
                voice._current_workflow.reset(token)

        with patch.object(voice, "_latest_report_paths", return_value=[]):
            asyncio.run(run("audit_reports", hass))
            self.assertIs(captured[-1]["run_voice_ready_check"][1], current)
            asyncio.run(run("other_reports", hass))
            self.assertIsNone(captured[-1]["run_voice_ready_check"])
            asyncio.run(run("audit_reports", object()))
            self.assertIsNone(captured[-1]["run_voice_ready_check"])

    def test_inventory_scope_always_exits_on_cancellation_or_final_report_write_failure(self):
        for failure in ("cancel", "write"):
            with self.subTest(failure=failure):
                hass, client, _config, keep = _make()
                self.addCleanup(keep["_tmp"].cleanup)
                fa._async_register_services(hass)
                scope_events = []

                @contextmanager
                def inventory_scope():
                    scope_events.append("enter")
                    try:
                        yield
                    finally:
                        scope_events.append("exit")

                async def dispatch(_domain, service, _data, *, blocking):
                    self.assertEqual(scope_events, ["enter"])
                    if failure == "cancel" and service == "refresh_inventory":
                        raise asyncio.CancelledError()

                async def write_report(*_args):
                    raise RuntimeError("Synthetic final report write failure")

                client.inventory_snapshot_scope = inventory_scope
                hass.services.async_call = dispatch
                client.async_write_report = write_report
                expected_error = asyncio.CancelledError if failure == "cancel" else RuntimeError
                with self.assertRaises(expected_error):
                    asyncio.run(hass.services.handlers[fa.SERVICE_RUN_VOICE_READY_CHECK](FakeCall({})))
                self.assertEqual(scope_events, ["enter", "exit"])
                self.assertIsNone(voice._current_workflow.get())


class OptionalSkillWorkflowTest(unittest.TestCase):
    """Run the registered services and real JSON writer in an isolated HA stub."""

    def setUp(self):
        hass, client, config, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
        self.config = Path(config)
        self.reports = self.config / "audit_reports"
        self.reports.mkdir()
        self.data = hass.data[fa.DOMAIN]
        self.client = client
        self.calls = []
        hass.states = SimpleNamespace(get=lambda _: None, async_all=lambda: [], async_entity_ids=lambda: [])
        hass._area_registry = SimpleNamespace(areas={}, async_list_areas=lambda: [], async_get_area=lambda _: None)
        hass._entity_registry = SimpleNamespace(entities={}, async_get=lambda _: None)
        hass._device_registry = SimpleNamespace(devices={}, async_get=lambda _: None)
        client.inventory.update({
            "generated_at": datetime.now().isoformat(),
            "query_status": {"endpoints": "ok", "device_groups": "ok"},
            "device_groups_complete": True, "errors": [], "counts": {}, "device_groups": [],
        })

        async def session():
            return {"ok": True, "status": "ok", "generated_at": datetime.now().isoformat(), "counts": {}}

        async def forbid_network(*args, **kwargs):
            raise AssertionError("Unexpected cloud request")

        client.async_check_session = session
        client._async_login = client._async_gql = forbid_network
        client.async_write_report = fa.AlexaCloudClient.async_write_report.__get__(client)
        handlers = {}

        def register(domain, name, handler, schema=None):
            handlers[name] = (handler, schema)

        async def dispatch(domain, service, data, *, blocking):
            self.assertEqual(domain, fa.DOMAIN)
            self.assertTrue(blocking)
            self.calls.append(service)
            handler, schema = handlers[service]
            call = FakeCall(schema(data))
            self.assertFalse(call.data.get("execute") or call.data.get("confirm"))
            call.domain, call.service = domain, service
            await handler(call)

        hass.services.async_register = register
        hass.services.async_call = dispatch
        fa._async_register_services(hass)
        self.dispatch = dispatch

    def run_service(self, service="run_voice_ready_check"):
        asyncio.run(self.dispatch(fa.DOMAIN, service, {"output_dir": "audit_reports"}, blocking=True))
        self.assertIsNone(voice._current_workflow.get())
        self.assertFalse(self.client.membership_calls or self.client.deleted_endpoints or self.client.deleted_groups)
        return self.data["last_run_voice_ready_check"]

    def test_missing_yaml_preserves_core_and_does_not_open_stale_optional_sources(self):
        for service in voice._YAML_STEPS | {"run_voice_ready_check"}:
            (self.reports / f"{service}_old.json").write_text("invalid old JSON", encoding="utf-8")
        report = self.run_service()
        self.assertEqual(report["status"], "partial", report["results"])
        self.assertEqual(report["counts"], {"steps": 35, "completed": 22, "ok": 21, "skipped": 1,
                                            "optional_unavailable": 13, "errors": 0, "blocked": 0})
        self.assertIn("last_rooms", self.data)
        self.assertIn("last_inventory", self.data)
        self.assertTrue(voice._YAML_STEPS.isdisjoint(self.calls))
        self.assertFalse((self.config / "alexa.yaml").exists())
        rows = {row["service"]: row for row in report["results"]}
        self.assertEqual(rows["diff_inventory"]["reason"], "not_enough_inventory_reports")
        for key in voice._YAML_STEPS:
            self.assertEqual(rows[key]["status"], "OPTIONAL_UNAVAILABLE")
            self.assertEqual(rows[key]["reason"], "alexa_yaml_missing")
        for key in ("last_voice_ready_report", "last_attention_report"):
            summary = self.data[key]
            self.assertFalse(summary["complete"])
            self.assertEqual(summary["counts"]["critical"], 0)
            self.assertEqual(summary["missing_sources"], [])
            self.assertEqual(set(summary["optional_unavailable_sources"]), voice._YAML_STEPS)
        # Also validate independent summary regeneration after a workflow.
        self.run_service("build_voice_ready_report")
        self.run_service("build_attention_report")
        self.assertEqual(self.data["last_attention_report"]["counts"]["critical"], 0)

    def test_missing_optional_yaml_preserves_retired_and_unresolved_room_evidence(self):
        self.client.inventory.update({
            "endpoints": [{"endpoint_id": "retired", "endpoint_id_masked": "retired-mask",
                           "manufacturer": "Home Assistant", "entity_id": "light.retired",
                           "name": "Former light", "capabilities": ["Alexa.PowerController"]}],
            "groups": [{"group_id": "room", "group_id_masked": "room-mask", "name": "Example room",
                        "member_count": 2}],
            "members": [{"group_id": "room", "group_name": "Example room", "member_id": member_id,
                         "member_id_masked": f"{member_id}-mask"} for member_id in ("retired", "speaker")],
            "counts": {"endpoints": 1, "groups": 1, "members": 2},
        })
        report = self.run_service()
        self.assertEqual(report["counts"]["errors"], 0, report["results"])
        self.assertEqual(report["counts"]["optional_unavailable"], 13)
        audit = self.data["last_alexa_to_ha_audit"]
        self.assertEqual(audit["counts"]["ha_entity_missing"], 1)
        self.assertEqual(audit["counts"]["unknown_members"], 1)
        voice_report = self.data["last_voice_command_report"]
        self.assertEqual(voice_report["counts"]["unknown_ha_targets"], 1)
        self.assertTrue(all(not row["scope_complete"] for row in voice_report["rows"]))
        self.assertGreater(self.data["last_attention_report"]["counts"]["critical"], 0)
        self.assertFalse((self.config / "alexa.yaml").exists())

    def test_minimal_yaml_native_blocks_are_distinct_from_failed_services(self):
        (self.config / "alexa.yaml").write_text("entity_config: {}\n", encoding="utf-8")
        self.run_service()
        report = self.run_service()
        self.assertEqual(report["status"], "partial", report["results"])
        blocked = {row["service"] for row in report["results"] if row["status"] == "BLOCKED"}
        self.assertEqual(blocked, {"build_native_state_report_preview", "build_native_readiness_report",
                                   "build_native_directive_plan"})
        self.assertEqual(report["counts"], {"steps": 35, "completed": 35, "ok": 32, "skipped": 0,
                                            "optional_unavailable": 0, "errors": 0, "blocked": 3})
        self.assertEqual(report["legacy_counts"]["ok"], 35)
        model = self.data["last_semantic_device_model"]
        self.assertEqual(model["read_errors"], [])
        self.assertEqual(model["missing_optional_files"], ["scripts.yaml", "packages/matter_shelly_master_lights.yaml"])
        self.assertEqual(self.data["last_attention_report"]["counts"]["critical"], 0)
        self.assertFalse(self.data["last_attention_report"]["complete"])

    def test_existing_malformed_scripts_still_reach_attention(self):
        (self.config / "alexa.yaml").write_text("entity_config: {}\n", encoding="utf-8")
        (self.config / "scripts.yaml").write_text("[]\n", encoding="utf-8")
        self.run_service()
        model = self.data["last_semantic_device_model"]
        self.assertEqual(len(model["read_errors"]), 1)
        self.assertNotIn("scripts.yaml", model["missing_optional_files"])
        self.assertEqual(self.data["last_attention_report"]["counts"]["critical"], 1)

    def test_invalid_yaml_is_an_error_and_cannot_reuse_previous_plans(self):
        for invalid in ("entity_config: [invalid", "[]", "false", "0"):
            with self.subTest(invalid=invalid):
                (self.config / "alexa.yaml").write_text(invalid, encoding="utf-8")
                report = self.run_service()
                self.assertEqual(report["status"], "error")
                self.assertEqual(report["counts"]["errors"], 3)
                self.assertEqual(report["counts"]["optional_unavailable"], 0)
                self.assertEqual(report["legacy_counts"]["errors"], 15)
                self.assertIn("last_rooms", self.data)
                self.assertNotIn("build_alexa_yaml_plan", self.calls)
                self.assertNotIn("build_voice_ready_report", self.calls)


if __name__ == "__main__":
    unittest.main()
