"""Refresh the canonical panel reports without reusing failed sources."""

from __future__ import annotations

import asyncio
import copy
from contextlib import contextmanager
import unittest
from unittest.mock import patch

from test_c3_confirm_gating import FakeCall, _make, fa
from alexa_surface_manager import service_handlers_voice as voice


class VoiceRefreshWorkflowTest(unittest.TestCase):
    def run_workflow(self, fail_services=(), *, session_report=None, check_attention=False):
        hass, client, _config, keep = _make()
        self.addCleanup(keep["_tmp"].cleanup)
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
            report["counts"]["ok"] + report["counts"]["errors"],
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
        self.assertEqual(report["counts"], {"steps": 35, "ok": 35, "errors": 0, "skipped": 0})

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
        self.assertEqual(report["counts"], {"steps": 35, "ok": 31, "errors": 4, "skipped": 3})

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
                    self.assertEqual(results[service]["status"], "ERROR")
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
        self.assertEqual(report["counts"]["errors"], 3)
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
        self.assertEqual(report["counts"], {"steps": 35, "ok": 34, "errors": 1, "skipped": 0})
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
            build_voice_ready_report=lambda _: {},
            build_attention_report=lambda sources: captured.append(sources) or {"counts": {}},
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


if __name__ == "__main__":
    unittest.main()
