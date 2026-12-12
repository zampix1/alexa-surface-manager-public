"""Static contract tests for the AlexaSurfaceManager custom integration.

These tests intentionally avoid importing Home Assistant. The local Codex
runtime used for repository checks does not include the HA package.
"""

from __future__ import annotations

import ast
import copy
from collections import defaultdict
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import unittest

from jinja2.nativetypes import NativeEnvironment
import yaml


ROOT = Path(__file__).resolve().parents[1]
PANEL_TEXT = "\n".join(
    (ROOT / name).read_text(encoding="utf-8")
    for name in ("panel.py", "panel_template.py", "panel_css.py", "panel_js.py")
)
LAB_ROOT = ROOT.parents[1]


def _lab_path(test: unittest.TestCase, *parts: str) -> Path:
    """Return a path from the surrounding lab checkout, or skip the test.

    The full private lab checkout keeps runtime policy files and release docs
    outside the integration folder. A clean HACS/community export ships only
    ``custom_components/alexa_surface_manager/``; those lab-only files are then absent, so
    the test skips instead of erroring. This keeps the suite green from a clean
    export while still validating in the full lab checkout.
    """
    path = LAB_ROOT.joinpath(*parts)
    if not path.exists():
        test.skipTest(f"lab-only file not present in clean export: {'/'.join(parts)}")
    return path


def _lab_text(test: unittest.TestCase, *parts: str) -> str:
    """Read a lab-only file's text, or skip the test if it is absent."""
    return _lab_path(test, *parts).read_text(encoding="utf-8")


def load_native_bridge_module():
    spec = importlib.util.spec_from_file_location("alexa_surface_manager_native_bridge_test", ROOT / "native_bridge.py")
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load_diagnostic_findings_module():
    spec = importlib.util.spec_from_file_location("asm_diagnostic_contract_test", ROOT / "diagnostic_findings.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def native_readiness_contract_builder(init_text):
    """Run the real report-only function without importing Home Assistant."""
    module = ast.parse(init_text)
    nodes = [
        node for node in module.body
        if isinstance(node, ast.FunctionDef) and node.name == "_native_readiness_report"
        or isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "_NATIVE_STATE_ONLY_INTERFACES"
            for target in node.targets)
    ]
    future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
    namespace = {
        "defaultdict": defaultdict,
        "NATIVE_DIRECTIVES_BY_INTERFACE": load_native_bridge_module().NATIVE_DIRECTIVES_BY_INTERFACE,
    }
    compiled = ast.fix_missing_locations(ast.Module(body=[future, *nodes], type_ignores=[]))
    exec(compile(compiled, str(ROOT / "__init__.py"), "exec"), namespace)
    return namespace["_native_readiness_report"]


def master_feature_template_fixture(features=None):
    """Generate the real package without importing Home Assistant."""
    module = ast.parse((ROOT / "__init__.py").read_text(encoding="utf-8"))
    nodes = [node for node in module.body if isinstance(node, ast.FunctionDef)
             and node.name in {"_quoted_template", "_master_feature_template_snippet"}]
    namespace = {"json": json}
    compiled = ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[]))
    exec(compile(compiled, str(ROOT / "__init__.py"), "exec"), namespace)
    snippet = namespace["_master_feature_template_snippet"](
        name="Fixture lamp", unique_id="fixture_master", master_entity="light.fixture_master",
        power_entity="switch.fixture_power", feature_entity="light.fixture_bulb",
        supported_features=features if features is not None else ["brightness", "color_temperature", "color"],
    )
    return yaml.safe_load(snippet)["template"][0]["light"][0]


def render_master_feature_attribute(environment, template):
    """Apply HA's stripped native-value parsing to folded YAML whitespace."""
    value = environment.from_string(template).render()
    return ast.literal_eval(value.strip()) if isinstance(value, str) else value


class AlexaSurfaceManagerStaticContractTest(unittest.TestCase):
    """Validate service metadata and panel safety contracts."""

    def test_services_yaml_contains_core_services(self) -> None:
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        for service in {
            "audit_alexa_to_ha",
            "check_alexa_session",
            "start_discovery",
            "build_room_sync_plan",
            "build_room_membership_editor",
            "build_room_assignment_editor",
            "build_post_discovery_drift",
            "export_report",
            "build_autofix_plan",
            "build_voice_surface_report",
            "build_voice_command_report",
            "build_voice_ready_report",
            "build_attention_report",
            "run_voice_ready_check",
            "prune_reports",
            "build_homeless_triage",
            "build_rename_advisor",
            "validate_policy",
            "build_policy_editor",
            "render_policy",
            "build_approved_policy_plan",
            "apply_policy",
            "validate_semantic_policy",
            "render_semantic_policy",
            "apply_semantic_policy",
            "render_alexa_yaml",
            "build_yaml_editor",
            "build_semantic_device_model",
            "build_master_feature_wizard",
            "build_yaml_cleanup_plan",
            "build_semantic_yaml_plan",
            "build_approved_yaml_plan",
            "apply_repair_plan",
            "apply_autofix_plan",
            "apply_ha_area_suggestions",
            "rollback_apply_report",
            "delete_group",
        }:
            self.assertIn(service, services)

    def test_manifest_declares_frontend_http_dependencies(self) -> None:
        manifest = (ROOT / "manifest.json").read_text(encoding="utf-8")
        self.assertIn('"frontend"', manifest)
        self.assertIn('"http"', manifest)
        self.assertIn('"config_flow": true', manifest)
        self.assertIn('"version": "0.1.0-beta.1"', manifest)
        self.assertIn("## 0.1.0-beta.1", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))

    def test_release_docs_include_service_safety_matrix(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        matrix = _lab_text(self, "docs", "alexa_surface_manager_service_matrix_20260705.md")
        self.assertIn("alexa_surface_manager_service_matrix_20260705.md", readme)
        self.assertIn("| Service | Surface touched | Default | Execute gate | Panel behavior |", matrix)
        for service in {
            "refresh_inventory",
            "rename_endpoint",
            "delete_endpoint",
            "apply_alexa_yaml_plan",
            "prune_reports",
            "run_voice_ready_check",
        }:
            self.assertIn(f"`{service}`", matrix)

    def test_release_docs_include_session_renewal_runbook(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        runbook = _lab_text(self, "docs", "alexa_surface_manager_session_renewal_20260705.md")
        self.assertIn("alexa_surface_manager_session_renewal_20260705.md", readme)
        self.assertIn("Alexa Media Player", runbook)
        self.assertIn("alexa_surface_manager.check_alexa_session", runbook)
        self.assertIn("Fallback se Amazon cambia API", runbook)

    def test_release_docs_include_first_audit_and_cleanup_runbooks(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        first_audit = _lab_text(self, "docs", "alexa_surface_manager_first_audit_20260705.md")
        cleanup = _lab_text(self, "docs", "alexa_surface_manager_cleanup_orphans_duplicates_20260705.md")
        self.assertIn("alexa_surface_manager_first_audit_20260705.md", readme)
        self.assertIn("alexa_surface_manager_cleanup_orphans_duplicates_20260705.md", readme)
        self.assertIn("Run voice check", first_audit)
        self.assertIn("alexa_surface_manager.build_attention_report", first_audit)
        self.assertIn("duplicate_endpoint_names", cleanup)
        self.assertIn("Delete endpoint, delete group, bulk repair", cleanup)

    def test_release_docs_include_install_master_and_rollback_runbooks(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        install = _lab_text(self, "docs", "alexa_surface_manager_private_install_20260705.md")
        master = _lab_text(self, "docs", "alexa_surface_manager_master_shelly_feature_devices_20260705.md")
        rollback = _lab_text(self, "docs", "alexa_surface_manager_disaster_recovery_rollback_20260705.md")
        self.assertIn("alexa_surface_manager_private_install_20260705.md", readme)
        self.assertIn("alexa_surface_manager_master_shelly_feature_devices_20260705.md", readme)
        self.assertIn("alexa_surface_manager_disaster_recovery_rollback_20260705.md", readme)
        self.assertIn("Alexa Media Player", install)
        self.assertIn("master_entity", master)
        self.assertIn("raw_endpoints_not_in_rooms", master)
        self.assertIn("rollback_apply_report", rollback)
        self.assertIn("bak_alexa_surface_manager", rollback)

    def test_config_flow_has_strings(self) -> None:
        strings = yaml.safe_load((ROOT / "strings.json").read_text(encoding="utf-8"))
        self.assertIn("config", strings)
        self.assertIn("options", strings)
        self.assertIn("user", strings["config"]["step"])
        self.assertIn("init", strings["options"]["step"])
        self.assertIn("invalid_room_name_map", strings["config"]["error"])

    def test_english_translation_mirrors_strings(self) -> None:
        # HA renders custom-integration dialogs from translations/en.json; a
        # missing or drifted en.json shows raw translation keys in the UI.
        strings = yaml.safe_load((ROOT / "strings.json").read_text(encoding="utf-8"))
        english = yaml.safe_load((ROOT / "translations" / "en.json").read_text(encoding="utf-8"))
        self.assertEqual(strings, english)

    def test_panel_does_not_accept_execute_from_user_payload(self) -> None:
        module = ast.parse((ROOT / "panel.py").read_text(encoding="utf-8"))
        fields_node = next(
            node.value
            for node in module.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "PANEL_ACTION_FIELDS" for target in node.targets)
        )
        self.assertIsInstance(fields_node, ast.Set)
        fields = {item.value for item in fields_node.elts if isinstance(item, ast.Constant)}
        self.assertNotIn("execute", fields)
        self.assertIn("include_external", fields)
        self.assertIn("include_suggestions", fields)
        self.assertIn("include_empty_groups", fields)
        self.assertIn("ignore_path", fields)
        self.assertIn("triage_report_path", fields)

    def test_panel_execute_requires_whitelist_and_confirmation(self) -> None:
        panel_text = PANEL_TEXT
        module = ast.parse(panel_text)

        def set_names(name: str) -> set[str]:
            set_node = next(
                node.value
                for node in module.body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
            )
            self.assertIsInstance(set_node, ast.Set)
            return {item.id for item in set_node.elts if isinstance(item, ast.Name)}

        execute_services = set_names("PANEL_EXECUTE_SERVICES")
        force_dry_run_services = set_names("FORCE_DRY_RUN_SERVICES")
        self.assertEqual(
            execute_services,
            {
                "SERVICE_ADD_ENDPOINT_TO_GROUP",
                "SERVICE_REMOVE_ENDPOINT_FROM_GROUP",
                "SERVICE_RENAME_ENDPOINT",
                "SERVICE_RENAME_GROUP",
            },
        )
        self.assertIn("SERVICE_PRUNE_REPORTS", force_dry_run_services)
        self.assertNotIn("SERVICE_PRUNE_REPORTS", execute_services)
        self.assertIn('PANEL_EXECUTE_CONFIRMATION = "EXECUTE"', panel_text)
        self.assertIn("execute_confirmation_required", panel_text)
        self.assertIn("service_not_executable_from_panel", panel_text)
        self.assertIn('id="queue-execute-dialog"', panel_text)
        self.assertIn("function confirmQueueExecute", panel_text)
        self.assertIn("dialog.showModal()", panel_text)

    def test_task_landing_ia_markers(self) -> None:
        panel_text = PANEL_TEXT
        for marker in (
            'id="task-landing"',
            'class="landing-strip"',
            'Vedi stato / cosa non va',
            'Sistema stanze e gruppi',
            'Pulisci configurazione voce',
            'Verifica comandi vocali',
            'Applica modifiche in sicurezza',
            'risk-badge',
            'data-open-expert',
            'Apri il catalogo degli strumenti',
            'renderLandingStatus',
        ):
            self.assertIn(marker, panel_text, f"missing IA marker: {marker!r}")
        # expert container still present; landing must not carry execute/confirm.
        self.assertIn('id="command-menu"', panel_text)
        landing = panel_text.split('id="task-landing"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("execute=true", landing)
        self.assertNotIn('"execute": true', landing)
        self.assertNotIn("data-execute", landing)
        self.assertNotIn("confirm=true", landing)
        self.assertNotIn('"confirm": true', landing)
        self.assertNotIn("data-confirm", landing)

    def test_default_view_decluttered(self) -> None:
        panel_text = PANEL_TEXT
        self.assertIn('class="quick-actions"', panel_text)
        self.assertIn("Azioni rapide", panel_text)
        self.assertIn('class="section-nav"', panel_text)
        self.assertIn("Vai a sezione", panel_text)
        for marker in ('id="task-landing"', 'id="safe-apply-guide"', 'id="command-menu"', 'id="view-tabs"'):
            self.assertIn(marker, panel_text)

    def test_ia_view_wiring_and_labels(self) -> None:
        panel_text = PANEL_TEXT
        for marker in (
            'data-view="dashboard"',
            'data-view="rooms"',
            'data-view="yaml"',
            'data-open-queue',
            '["dashboard", "Stato"]',
            '["actions", "Applica"]',
            'data-open-expert',
            'id="command-menu"',
        ):
            self.assertIn(marker, panel_text, f"missing IA wiring marker: {marker!r}")
        self.assertNotIn('"99+"', panel_text)
        landing = panel_text.split('id="task-landing"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("execute=true", landing)
        self.assertNotIn('"execute": true', landing)
        self.assertNotIn("data-execute", landing)

    def test_guided_safe_apply_workflow(self) -> None:
        panel_text = PANEL_TEXT
        for marker in (
            'id="safe-apply-guide"',
            "1 · Anteprima",
            "2 · Rivedi",
            "3 · File di configurazione",
            "4 · Conferma in coda",
            "5 · Verifica",
            "recommended_expected_source_hash",
            'id="command-menu"',
            "Alexa Surface Manager",
        ):
            self.assertIn(marker, panel_text, f"missing guided marker: {marker!r}")
        guide = panel_text.split('id="safe-apply-guide"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("execute=true", guide)
        self.assertNotIn('"execute": true', guide)
        self.assertIn("risk-dry", guide)

    def test_panel_shell_auth_contract(self) -> None:
        module = ast.parse((ROOT / "panel.py").read_text(encoding="utf-8"))
        classes = {node.name: node for node in module.body if isinstance(node, ast.ClassDef)}

        def class_bool(class_name: str, attr_name: str) -> bool:
            class_node = classes[class_name]
            for item in class_node.body:
                if (
                    isinstance(item, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == attr_name for target in item.targets)
                    and isinstance(item.value, ast.Constant)
                    and isinstance(item.value.value, bool)
                ):
                    return item.value.value
            raise AssertionError(f"{class_name}.{attr_name} not found")

        self.assertFalse(class_bool("AlexaSurfaceManagerPanelView", "requires_auth"))
        self.assertTrue(class_bool("AlexaSurfaceManagerPanelDataView", "requires_auth"))
        self.assertTrue(class_bool("AlexaSurfaceManagerPanelActionView", "requires_auth"))

    def test_panel_uses_collapsed_mobile_command_menu(self) -> None:
        panel_text = PANEL_TEXT
        self.assertIn('class="quickbar"', panel_text)
        self.assertNotIn('class="command-menu"', panel_text)
        self.assertIn('class="tool-groups"', panel_text)
        self.assertIn('id="view-tabs"', panel_text)
        self.assertIn("const viewTabs", panel_text)
        self.assertIn("function applyViewVisibility()", panel_text)
        self.assertIn('button.title = count + " righe nei report; possono riferirsi allo stesso oggetto"', panel_text)
        self.assertIn('data-views="dashboard"', panel_text)
        self.assertIn(".view-hidden", panel_text)
        self.assertIn("max-height: 40vh", panel_text)
        self.assertIn('id="voice-ready-overview"', panel_text)
        self.assertIn("function renderVoiceReadyOverview()", panel_text)
        self.assertIn("dashboard-mode", panel_text)
        self.assertIn('id="dashboard-focus"', panel_text)
        self.assertIn("function renderDashboardFocus()", panel_text)
        self.assertIn("workflow-card", panel_text)
        self.assertIn("tab-count", panel_text)
        self.assertIn("function annotateTables()", panel_text)
        self.assertIn('content: attr(data-label)', panel_text)
        self.assertIn("const compact = state.view === \"dashboard\"", panel_text)
        self.assertIn('["Alexa OK", counts.ok ?? 0, "ok"]', panel_text)
        self.assertIn("function formatShortDate", panel_text)
        self.assertIn("voice-focus-row", panel_text)
        self.assertIn("voice-actions", panel_text)
        self.assertIn("voice-next-actions", panel_text)
        self.assertIn("grid-template-columns: minmax(170px, max-content) minmax(0, 1fr) 64px", panel_text)
        self.assertIn("runnableServices", panel_text)
        self.assertIn('action.service && runnableServices.has(action.service)', panel_text)
        self.assertIn('runAction("run_voice_ready_check")', panel_text)
        self.assertIn("def _report_history", panel_text)
        self.assertIn('INVENTORY_REPORT_PREFIX = "inventory"', panel_text)
        self.assertIn('INVENTORY_REPORT_PREFIX: ("endpoints", "groups", "members")', panel_text)
        self.assertIn('"history": _report_history', panel_text)
        self.assertIn('"before_path"', panel_text)
        self.assertIn('"after_path"', panel_text)
        self.assertIn("Storico report", panel_text)
        self.assertIn("function buildHistoryRows()", panel_text)
        self.assertIn("function renderHistoryRows()", panel_text)
        self.assertIn("function historyActionCell(row)", panel_text)
        self.assertIn('runAction("diff_inventory", {before_path: row.previousPath, after_path: row.path})', panel_text)
        self.assertIn('id="history-diff-before"', panel_text)
        self.assertIn('id="history-diff-after"', panel_text)
        self.assertIn('id="history-diff-selected"', panel_text)
        self.assertIn("function renderHistoryDiffControls()", panel_text)
        self.assertIn("function runSelectedInventoryDiff()", panel_text)
        self.assertIn("beforePath === afterPath", panel_text)
        self.assertIn('data-service="audit_alexa_to_ha" data-preset="all"', panel_text)
        self.assertIn('id="reload"', panel_text)

    def test_panel_uses_master_detail_for_operational_views(self) -> None:
        panel_text = PANEL_TEXT
        self.assertIn('id="workbench"', panel_text)
        self.assertIn('data-views="actions rooms yaml native"', panel_text)
        self.assertIn("MASTER_DETAIL_LIMIT = 5", panel_text)
        self.assertIn("function renderMasterDetail()", panel_text)
        self.assertIn("function masterDetailItems(view)", panel_text)
        self.assertIn("function priorityItem(item, index)", panel_text)
        self.assertIn("function openReportDetail(reportId, scope, insightFilter, target = {})", panel_text)
        self.assertIn("function renderDetailCounts()", panel_text)
        self.assertIn('id="detail-room-audit"', panel_text)
        self.assertIn('id="detail-room-sync"', panel_text)
        self.assertIn('id="detail-insights"', panel_text)
        self.assertIn('id="detail-plans"', panel_text)
        self.assertIn('id="detail-apply"', panel_text)
        self.assertIn("planRowsForCurrentView", panel_text)
        self.assertIn("Apri report completo", panel_text)
        self.assertIn(".priority-item", panel_text)
        self.assertIn(".report-detail", panel_text)

    def test_new_service_constant_is_registered(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        const_text = (ROOT / "const.py").read_text(encoding="utf-8")
        self.assertIn('SERVICE_BUILD_ROOM_SYNC_PLAN = "build_room_sync_plan"', const_text)
        self.assertIn('SERVICE_CHECK_ALEXA_SESSION = "check_alexa_session"', const_text)
        self.assertIn('SERVICE_BUILD_VOICE_SURFACE_REPORT = "build_voice_surface_report"', const_text)
        self.assertIn('SERVICE_BUILD_VOICE_COMMAND_REPORT = "build_voice_command_report"', const_text)
        self.assertIn('SERVICE_BUILD_VOICE_READY_REPORT = "build_voice_ready_report"', const_text)
        self.assertIn('SERVICE_BUILD_ATTENTION_REPORT = "build_attention_report"', const_text)
        self.assertIn('SERVICE_RUN_VOICE_READY_CHECK = "run_voice_ready_check"', const_text)
        self.assertIn('SERVICE_PRUNE_REPORTS = "prune_reports"', const_text)
        self.assertIn('SERVICE_BUILD_POLICY_EDITOR = "build_policy_editor"', const_text)
        self.assertIn('SERVICE_BUILD_POST_DISCOVERY_DRIFT = "build_post_discovery_drift"', const_text)
        self.assertIn('SERVICE_BUILD_YAML_EDITOR = "build_yaml_editor"', const_text)
        self.assertIn('SERVICE_BUILD_HOMELESS_TRIAGE = "build_homeless_triage"', const_text)
        self.assertIn('SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR = "build_room_membership_editor"', const_text)
        self.assertIn('SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR = "build_room_assignment_editor"', const_text)
        self.assertIn('SERVICE_BUILD_SEMANTIC_DEVICE_MODEL = "build_semantic_device_model"', const_text)
        self.assertIn('SERVICE_BUILD_MASTER_FEATURE_WIZARD = "build_master_feature_wizard"', const_text)
        self.assertIn('SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN = "build_master_feature_create_plan"', const_text)
        self.assertIn('SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW = "build_native_discovery_preview"', const_text)
        self.assertIn('SERVICE_BUILD_NATIVE_READINESS_REPORT = "build_native_readiness_report"', const_text)
        self.assertIn('SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN = "build_native_directive_plan"', const_text)
        self.assertIn('SERVICE_BUILD_NATIVE_HANDLER_FIXTURES = "build_native_handler_fixtures"', const_text)
        self.assertIn('SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN = "build_native_dispatch_dry_run"', const_text)
        self.assertIn('SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW = "build_native_state_report_preview"', const_text)
        self.assertIn('SERVICE_VALIDATE_SEMANTIC_POLICY = "validate_semantic_policy"', const_text)
        self.assertIn('SERVICE_RENDER_SEMANTIC_POLICY = "render_semantic_policy"', const_text)
        self.assertIn('SERVICE_APPLY_SEMANTIC_POLICY = "apply_semantic_policy"', const_text)
        self.assertIn('SERVICE_BUILD_SEMANTIC_YAML_PLAN = "build_semantic_yaml_plan"', const_text)
        self.assertIn('SERVICE_BUILD_APPROVED_YAML_PLAN = "build_approved_yaml_plan"', const_text)
        self.assertIn('SERVICE_BUILD_RENAME_ADVISOR = "build_rename_advisor"', const_text)
        self.assertIn('SERVICE_EXPORT_REPORT = "export_report"', const_text)
        self.assertIn('SERVICE_VALIDATE_POLICY = "validate_policy"', const_text)
        self.assertIn('SERVICE_RENDER_POLICY = "render_policy"', const_text)
        self.assertIn('SERVICE_BUILD_APPROVED_POLICY_PLAN = "build_approved_policy_plan"', const_text)
        self.assertIn('SERVICE_APPLY_POLICY = "apply_policy"', const_text)
        self.assertIn('SERVICE_AUDIT_ALEXA_YAML = "audit_alexa_yaml"', const_text)
        self.assertIn('SERVICE_BUILD_ALEXA_YAML_PLAN = "build_alexa_yaml_plan"', const_text)
        self.assertIn('SERVICE_BUILD_YAML_CLEANUP_PLAN = "build_yaml_cleanup_plan"', const_text)
        self.assertIn('SERVICE_APPLY_ALEXA_YAML_PLAN = "apply_alexa_yaml_plan"', const_text)
        self.assertIn('SERVICE_RENDER_ALEXA_YAML = "render_alexa_yaml"', const_text)
        self.assertIn('SERVICE_START_DISCOVERY = "start_discovery"', const_text)
        self.assertIn('SERVICE_APPLY_HA_AREA_SUGGESTIONS = "apply_ha_area_suggestions"', const_text)
        self.assertIn("SERVICE_BUILD_ROOM_SYNC_PLAN", init_text)
        self.assertIn("SERVICE_CHECK_ALEXA_SESSION", init_text)
        # check_alexa_session was extracted to service_handlers_inventory.py (S5-A)
        # and wired in __init__ via functools.partial; the handler no longer lives
        # inline. Assert both the extraction and the registration wiring.
        inv_text = (ROOT / "service_handlers_inventory.py").read_text(encoding="utf-8")
        self.assertIn("async def check_alexa_session", inv_text)
        self.assertIn("_handler_check_alexa_session", init_text)
        self.assertIn("async_check_session", (ROOT / "client.py").read_text(encoding="utf-8"))
        self.assertIn("build_room_sync_plan", init_text)
        self.assertIn("SERVICE_BUILD_VOICE_SURFACE_REPORT", init_text)
        self.assertIn("SERVICE_BUILD_VOICE_COMMAND_REPORT", init_text)
        self.assertIn("SERVICE_BUILD_VOICE_READY_REPORT", init_text)
        self.assertIn("SERVICE_BUILD_ATTENTION_REPORT", init_text)
        self.assertIn("SERVICE_RUN_VOICE_READY_CHECK", init_text)
        self.assertIn("SERVICE_PRUNE_REPORTS", init_text)
        self.assertIn("SERVICE_BUILD_POLICY_EDITOR", init_text)
        self.assertIn("SERVICE_BUILD_APPROVED_POLICY_PLAN", init_text)
        self.assertIn("SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR", init_text)
        self.assertIn("SERVICE_BUILD_POST_DISCOVERY_DRIFT", init_text)
        self.assertIn("SERVICE_BUILD_YAML_EDITOR", init_text)
        self.assertIn("SERVICE_BUILD_HOMELESS_TRIAGE", init_text)
        self.assertIn("SERVICE_BUILD_SEMANTIC_DEVICE_MODEL", init_text)
        self.assertIn("SERVICE_BUILD_MASTER_FEATURE_WIZARD", init_text)
        self.assertIn("SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN", init_text)
        self.assertIn("SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW", init_text)
        self.assertIn("SERVICE_BUILD_NATIVE_READINESS_REPORT", init_text)
        self.assertIn("SERVICE_VALIDATE_SEMANTIC_POLICY", init_text)
        self.assertIn("SERVICE_RENDER_SEMANTIC_POLICY", init_text)
        self.assertIn("SERVICE_APPLY_SEMANTIC_POLICY", init_text)
        self.assertIn("SERVICE_BUILD_SEMANTIC_YAML_PLAN", init_text)
        self.assertIn("SERVICE_BUILD_APPROVED_YAML_PLAN", init_text)
        self.assertIn("SERVICE_BUILD_RENAME_ADVISOR", init_text)
        self.assertIn("SERVICE_EXPORT_REPORT", init_text)
        self.assertIn("SERVICE_VALIDATE_POLICY", init_text)
        self.assertIn("SERVICE_AUDIT_ALEXA_YAML", init_text)
        self.assertIn("SERVICE_BUILD_ALEXA_YAML_PLAN", init_text)
        self.assertIn("SERVICE_BUILD_YAML_CLEANUP_PLAN", init_text)
        self.assertIn("SERVICE_APPLY_ALEXA_YAML_PLAN", init_text)
        self.assertIn("SERVICE_RENDER_ALEXA_YAML", init_text)
        self.assertIn("SERVICE_START_DISCOVERY", init_text)
        self.assertIn("SERVICE_APPLY_HA_AREA_SUGGESTIONS", init_text)

    def test_panel_exposes_room_sync_dry_run_services(self) -> None:
        panel_text = PANEL_TEXT
        module = ast.parse(panel_text)

        def set_names(name: str) -> set[str]:
            set_node = next(
                node.value
                for node in module.body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
            )
            self.assertIsInstance(set_node, ast.Set)
            return {item.id for item in set_node.elts if isinstance(item, ast.Name)}

        action_services = set_names("PANEL_ACTION_SERVICES")
        dry_run_services = set_names("FORCE_DRY_RUN_SERVICES")
        self.assertIn("SERVICE_SYNC_ROOMS_FROM_HA_AREAS", action_services)
        self.assertIn("SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA", action_services)
        self.assertIn("SERVICE_SYNC_ROOMS_FROM_HA_AREAS", dry_run_services)
        self.assertIn("remove_wrong_groups", panel_text)
        self.assertIn('preset: "external"', panel_text)
        self.assertIn('service: "export_report"', panel_text)
        self.assertIn('service: "start_discovery"', panel_text)
        self.assertIn('service: "apply_ha_area_suggestions"', panel_text)
        self.assertIn("report_prefix", panel_text)

    def test_panel_exposes_inventory_policy_sections(self) -> None:
        panel_text = PANEL_TEXT
        module = ast.parse(panel_text)

        def set_names(name: str) -> set[str]:
            set_node = next(
                node.value
                for node in module.body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
            )
            self.assertIsInstance(set_node, ast.Set)
            return {item.id for item in set_node.elts if isinstance(item, ast.Name)}

        action_services = set_names("PANEL_ACTION_SERVICES")
        self.assertIn("SERVICE_DIFF_INVENTORY", action_services)
        self.assertIn("SERVICE_BUILD_POST_DISCOVERY_DRIFT", action_services)
        self.assertIn("SERVICE_LIST_ROOMS", action_services)
        self.assertIn("SERVICE_AUDIT_COMPLEX_DEVICES", action_services)
        self.assertIn("SERVICE_BUILD_SEMANTIC_DEVICE_MODEL", action_services)
        self.assertIn("SERVICE_BUILD_MASTER_FEATURE_WIZARD", action_services)
        self.assertIn("SERVICE_VALIDATE_SEMANTIC_POLICY", action_services)
        self.assertIn("SERVICE_RENDER_SEMANTIC_POLICY", action_services)
        self.assertIn("SERVICE_APPLY_SEMANTIC_POLICY", action_services)
        self.assertIn("SERVICE_BUILD_SEMANTIC_YAML_PLAN", action_services)
        self.assertIn("SERVICE_BUILD_APPROVED_YAML_PLAN", action_services)
        self.assertIn("SERVICE_VALIDATE_POLICY", action_services)
        self.assertIn("SERVICE_BUILD_POLICY_EDITOR", action_services)
        self.assertIn("SERVICE_AUDIT_ALEXA_YAML", action_services)
        self.assertIn("SERVICE_BUILD_YAML_EDITOR", action_services)
        self.assertIn("SERVICE_BUILD_ALEXA_YAML_PLAN", action_services)
        self.assertIn("SERVICE_BUILD_YAML_CLEANUP_PLAN", action_services)
        self.assertIn("SERVICE_APPLY_ALEXA_YAML_PLAN", action_services)
        self.assertIn("SERVICE_RENDER_ALEXA_YAML", action_services)
        self.assertIn("Inventario e policy", panel_text)
        self.assertIn("color_capable_policy", panel_text)
        self.assertIn("function buildInsightRows()", panel_text)
        self.assertIn('["audit_complex_devices", "Dispositivi complessi"]', panel_text)
        self.assertIn("build_semantic_device_model", panel_text)
        self.assertIn("build_master_feature_wizard", panel_text)
        self.assertIn("Funzione principale", panel_text)
        self.assertIn("master_wizard", panel_text)
        self.assertIn("function buildMasterFeatureWizardRows", panel_text)
        self.assertIn("validate_semantic_policy", panel_text)
        self.assertIn("render_semantic_policy", panel_text)
        self.assertIn("apply_semantic_policy", panel_text)
        self.assertIn("build_semantic_yaml_plan", panel_text)
        self.assertIn("build_approved_yaml_plan", panel_text)
        self.assertIn("yamlPlanServices", panel_text)
        self.assertIn("runService", panel_text)
        self.assertIn("queue-build-approved-yaml-plan", panel_text)
        self.assertIn("queue-build-approved-policy-plan", panel_text)
        self.assertIn("queue-approval-wizard", panel_text)
        self.assertIn("queue-approval-details", panel_text)
        self.assertIn("approvalStateFromActions", panel_text)
        self.assertIn("renderApprovalDetails", panel_text)
        self.assertIn("buildApprovedPolicyPlanFromQueue", panel_text)
        self.assertIn("yamlActionEffect", panel_text)
        self.assertIn("approval_preview", panel_text)
        self.assertIn("policy_ready", panel_text)
        self.assertIn("approveButton.disabled = !approval.ready", panel_text)
        self.assertIn("approvePolicyButton.disabled = !approval.policyReady", panel_text)
        self.assertIn('["build_rename_advisor", "Rinomina"]', panel_text)
        self.assertIn('["build_homeless_triage", "Senza stanza"]', panel_text)
        self.assertIn("build_voice_surface_report", panel_text)
        self.assertIn("build_voice_command_report", panel_text)
        self.assertIn("build_voice_ready_report", panel_text)
        self.assertIn("run_voice_ready_check", panel_text)
        self.assertIn("build_post_discovery_drift", panel_text)
        self.assertIn("buildPostDiscoveryRows", panel_text)
        self.assertIn("build_room_membership_editor", panel_text)
        self.assertIn("Dispositivi nella stanza", panel_text)
        self.assertIn("function buildRoomMembershipRows", panel_text)
        self.assertIn("build_room_assignment_editor", panel_text)
        self.assertIn("Assegna stanze", panel_text)
        self.assertIn("function buildRoomAssignmentRows", panel_text)
        self.assertIn("build_homeless_triage", panel_text)
        self.assertIn("build_rename_advisor", panel_text)
        self.assertIn("validate_policy", panel_text)
        self.assertIn("build_policy_editor", panel_text)
        self.assertIn("function buildPolicyEditorRows", panel_text)
        self.assertIn("render_policy", panel_text)
        self.assertIn("Policy YAML", panel_text)
        self.assertIn("build_approved_policy_plan", panel_text)
        self.assertIn("Approved policy", panel_text)
        self.assertIn("apply_policy", panel_text)
        self.assertIn("Policy apply dry-run", panel_text)
        self.assertIn("Voice ready", panel_text)
        self.assertIn("audit_alexa_yaml", panel_text)
        self.assertIn("build_yaml_editor", panel_text)
        self.assertIn("YAML editor", panel_text)
        self.assertIn("build_alexa_yaml_plan", panel_text)
        self.assertIn("build_yaml_cleanup_plan", panel_text)
        self.assertIn("apply_alexa_yaml_plan", panel_text)
        self.assertIn("render_alexa_yaml", panel_text)
        self.assertIn("buildAlexaYamlRows", panel_text)
        self.assertIn("build_master_feature_create_plan", panel_text)
        self.assertIn("Create master", panel_text)
        self.assertIn("buildMasterFeatureCreateRows", panel_text)
        self.assertIn("build_native_discovery_preview", panel_text)
        self.assertIn("Native preview", panel_text)
        self.assertIn("buildNativeDiscoveryRows", panel_text)
        self.assertIn("build_native_readiness_report", panel_text)
        self.assertIn("Native readiness", panel_text)
        self.assertIn("buildNativeReadinessRows", panel_text)

    def test_yaml_editor_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_yaml_editor"].get("fields", {})

        self.assertIn("def _yaml_editor_report", init_text)
        self.assertIn("async def build_yaml_editor", (ROOT / "service_handlers_yaml.py").read_text(encoding="utf-8"))
        self.assertIn("_yaml_build_yaml_editor", init_text)
        self.assertIn("source_audit_path", init_text)
        self.assertIn("action_rows", init_text)
        self.assertIn("SERVICE_BUILD_YAML_EDITOR", panel_text)
        self.assertIn("YAML editor", panel_text)
        self.assertIn("build_yaml_editor", services)
        self.assertIn("report_path", service_fields)
        self.assertIn("plan_report_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)

    def test_policy_editor_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_policy_editor"].get("fields", {})

        self.assertIn("def _policy_editor_report", init_text)
        self.assertIn("async def build_policy_editor", (ROOT / "service_handlers_policy.py").read_text(encoding="utf-8"))
        self.assertIn("_policy_build_policy_editor", init_text)
        self.assertIn("suggested_entries", init_text)
        self.assertIn("empty_keys", init_text)
        self.assertIn("SERVICE_BUILD_POLICY_EDITOR", panel_text)
        self.assertIn("Policy editor", panel_text)
        self.assertIn("policy_add_ignore_entry", panel_text)
        self.assertIn("build_policy_editor", services)
        self.assertIn("ignore_path", service_fields)
        self.assertIn("triage_report_path", service_fields)
        self.assertIn("include_suggestions", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)

    def test_approved_policy_plan_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_approved_policy_plan"].get("fields", {})

        self.assertIn("def _build_approved_policy_plan_report", init_text)
        self.assertIn("def _selected_policy_entries", init_text)
        self.assertIn("async def build_approved_policy_plan", (ROOT / "service_handlers_policy.py").read_text(encoding="utf-8"))
        self.assertIn("_policy_build_approved_policy_plan", init_text)
        self.assertIn("SERVICE_BUILD_APPROVED_POLICY_PLAN", init_text)
        self.assertIn("build_approved_policy_plan", services)
        self.assertIn("entries", service_fields)
        self.assertIn("approval_note", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_APPROVED_POLICY_PLAN", panel_text)
        self.assertIn("Anteprima regole", panel_text)

    def test_master_feature_wizard_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_master_feature_wizard"].get("fields", {})

        self.assertIn("def _master_feature_wizard_report", init_text)
        self.assertIn("async def build_master_feature_wizard", (ROOT / "service_handlers_semantic.py").read_text(encoding="utf-8"))
        self.assertIn("_semantic_build_master_feature_wizard", init_text)
        self.assertIn("master_feature_wizard", init_text)
        self.assertIn("recommended_voice_endpoint", init_text)
        self.assertIn("next_actions", init_text)
        self.assertIn("SERVICE_BUILD_MASTER_FEATURE_WIZARD", panel_text)
        self.assertIn("Funzione principale", panel_text)
        self.assertIn("recommended_voice_endpoint", panel_text)
        self.assertIn("build_master_feature_wizard", services)
        self.assertIn("report_path", service_fields)
        self.assertIn("output_dir", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)

    def test_semantic_device_model_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8") + "\n" + (ROOT / "policy_writers.py").read_text(encoding="utf-8")
        semantic_text = (ROOT / "semantic_model.py").read_text(encoding="utf-8")
        yaml_plans_text = (ROOT / "yaml_plans.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("def _semantic_device_model_report", init_text)
        self.assertIn("def _semantic_models_from_package_payload", init_text)
        self.assertIn("def _semantic_models_from_policy_payload", init_text)
        self.assertIn("def _semantic_policy_validation_report", init_text)
        self.assertIn("def _render_semantic_policy_report", init_text)
        self.assertIn("def _apply_semantic_policy_report", init_text)
        self.assertIn("def _dedupe_semantic_models", init_text)
        self.assertIn("async def validate_semantic_policy", (ROOT / "service_handlers_semantic.py").read_text(encoding="utf-8"))
        self.assertIn("_semantic_validate_semantic_policy", init_text)
        self.assertIn("async def render_semantic_policy", (ROOT / "service_handlers_semantic.py").read_text(encoding="utf-8"))
        self.assertIn("_semantic_render_semantic_policy", init_text)
        self.assertIn("async def apply_semantic_policy", init_text)
        self.assertIn("async def build_semantic_device_model", (ROOT / "service_handlers_semantic.py").read_text(encoding="utf-8"))
        self.assertIn("_semantic_build_semantic_device_model", init_text)
        self.assertIn("semantic_policy_path", init_text)
        self.assertIn("def _build_semantic_yaml_plan_report", init_text)
        self.assertIn("def _build_approved_yaml_plan_report", init_text)
        self.assertIn("async def build_semantic_yaml_plan", (ROOT / "service_handlers_yaml.py").read_text(encoding="utf-8"))
        self.assertIn("_yaml_build_semantic_yaml_plan", init_text)
        self.assertIn("async def build_approved_yaml_plan", (ROOT / "service_handlers_yaml.py").read_text(encoding="utf-8"))
        self.assertIn("_yaml_build_approved_yaml_plan", init_text)
        self.assertIn("build_semantic_device_model_payload", init_text)
        self.assertIn("raw_feature_not_exposed", semantic_text)
        self.assertIn("raw_power_not_exposed", semantic_text)
        self.assertIn("external_duplicates_out_of_rooms", semantic_text)
        self.assertIn("remove_raw_entity_from_include_entities_before_adding_exclude", yaml_plans_text)
        self.assertIn("non_yaml_action_for_semantic_yaml_plan", yaml_plans_text)
        self.assertIn("SERVICE_BUILD_SEMANTIC_DEVICE_MODEL", panel_text)
        self.assertIn("SERVICE_VALIDATE_SEMANTIC_POLICY", panel_text)
        self.assertIn("SERVICE_RENDER_SEMANTIC_POLICY", panel_text)
        self.assertIn("SERVICE_APPLY_SEMANTIC_POLICY", panel_text)
        self.assertIn("SERVICE_BUILD_SEMANTIC_YAML_PLAN", panel_text)
        self.assertIn("SERVICE_BUILD_APPROVED_YAML_PLAN", panel_text)
        self.assertIn("Modello dispositivi", panel_text)
        self.assertIn("Semantic policy", panel_text)
        self.assertIn("Semantic policy YAML", panel_text)
        self.assertIn("Semantic policy dry-run", panel_text)
        self.assertIn("Semantic YAML plan", panel_text)
        self.assertIn("Approved YAML", panel_text)
        self.assertIn("validate_semantic_policy", services)
        self.assertIn("render_semantic_policy", services)
        self.assertIn("apply_semantic_policy", services)
        self.assertIn("build_semantic_device_model", services)
        self.assertIn("build_semantic_yaml_plan", services)
        self.assertIn("build_approved_yaml_plan", services)
        self.assertIn("semantic_policy_path", services["validate_semantic_policy"]["fields"])
        self.assertIn("report_path", services["render_semantic_policy"]["fields"])
        self.assertIn("semantic_policy_path", services["apply_semantic_policy"]["fields"])
        self.assertIn("execute", services["apply_semantic_policy"]["fields"])
        self.assertIn("confirm", services["apply_semantic_policy"]["fields"])
        self.assertIn("semantic_policy_path", services["build_semantic_device_model"]["fields"])
        self.assertNotIn("execute", services["validate_semantic_policy"].get("fields", {}))
        self.assertNotIn("execute", services["render_semantic_policy"].get("fields", {}))
        self.assertNotIn("execute", services["build_semantic_device_model"].get("fields", {}))
        self.assertNotIn("execute", services["build_semantic_yaml_plan"].get("fields", {}))
        self.assertNotIn("execute", services["build_approved_yaml_plan"].get("fields", {}))
        self.assertIn("actions", services["build_approved_yaml_plan"]["fields"])
        self.assertTrue(_lab_path(self, "alexa_surface_manager", "semantic_devices.yaml").exists())

    def test_render_alexa_yaml_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("def _render_alexa_yaml_report", init_text)
        self.assertIn("def _render_entity_config_yaml", init_text)
        self.assertIn("async def render_alexa_yaml", (ROOT / "service_handlers_yaml.py").read_text(encoding="utf-8"))
        self.assertIn("_yaml_render_alexa_yaml", init_text)
        self.assertIn("rendered_yaml", init_text)
        self.assertIn("SERVICE_RENDER_ALEXA_YAML", panel_text)
        self.assertIn("YAML preview", panel_text)
        self.assertIn("render_alexa_yaml", services)
        self.assertNotIn("execute", services["render_alexa_yaml"].get("fields", {}))

    def test_apply_alexa_yaml_plan_is_guarded(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8") + "\n" + (ROOT / "yaml_logic.py").read_text(encoding="utf-8")
        yaml_plans_text = (ROOT / "yaml_plans.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("def _build_yaml_cleanup_plan_report", init_text)
        self.assertIn("_YAML_CLEANUP_REVIEW_DOMAINS", init_text)
        self.assertIn("build_yaml_cleanup_plan_payload", init_text)
        self.assertIn("high_value_voice_domain_requires_manual_review", yaml_plans_text)
        self.assertIn("async def build_yaml_cleanup_plan", (ROOT / "service_handlers_yaml.py").read_text(encoding="utf-8"))
        self.assertIn("_yaml_build_yaml_cleanup_plan", init_text)
        self.assertIn("async def apply_alexa_yaml_plan", init_text)
        self.assertIn("execute_requires_confirm_true", init_text)
        self.assertIn("_backup_before_write(yaml_path, original_bytes)", init_text)
        self.assertIn("bak_alexa_surface_manager", (ROOT / "write_helpers.py").read_text(encoding="utf-8"))
        self.assertIn("unified_diff", init_text)
        self.assertIn("yaml_add_exclude_entity", init_text)
        self.assertIn("yaml_remove_entity_config", init_text)
        self.assertIn("yaml_remove_include_entity", init_text)
        self.assertIn("def _remove_entity_config_block", init_text)
        self.assertIn("def _selected_yaml_actions", init_text)
        self.assertIn("selected_actions_requested", init_text)
        self.assertIn("entity_still_in_include_entities", init_text)
        self.assertIn("promoted_from_selected_actions", init_text)
        self.assertIn("SERVICE_BUILD_APPROVED_YAML_PLAN, 1", init_text)
        self.assertIn("unsupported_yaml_action_for_approval", init_text)
        self.assertIn("actions: [action]", panel_text)
        self.assertIn("SERVICE_APPLY_ALEXA_YAML_PLAN", panel_text)
        self.assertIn("apply_alexa_yaml_plan", panel_text)
        self.assertIn("YAML cleanup plan", panel_text)
        self.assertIn("build_yaml_cleanup_plan", services)
        self.assertIn("confirm", services["apply_alexa_yaml_plan"]["fields"])
        self.assertIn("execute", services["apply_alexa_yaml_plan"]["fields"])
        self.assertIn("actions", services["apply_alexa_yaml_plan"]["fields"])
        self.assertIn("build_approved_yaml_plan", services["apply_alexa_yaml_plan"]["description"])

    def test_voice_surface_and_rename_reports_are_registered(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        self.assertIn("def _voice_surface_report", init_text)
        self.assertIn("def _voice_command_report", init_text)
        self.assertIn("def _homeless_triage_report", init_text)
        self.assertIn("missing_alexa_room_for_area", init_text)
        self.assertIn("def _rename_advisor_report", init_text)
        self.assertIn("build_voice_surface_report", init_text)
        self.assertIn("build_voice_command_report", init_text)
        self.assertIn("build_homeless_triage", init_text)
        self.assertIn("build_rename_advisor", init_text)
        self.assertIn("buildVoiceSurfaceRows", panel_text)
        self.assertIn("buildVoiceCommandRows", panel_text)
        self.assertIn("buildHomelessTriageRows", panel_text)
        self.assertIn("buildRenameAdvisorRows", panel_text)
        self.assertIn("command_not_applicable", init_text)
        self.assertIn("by_status", init_text)
        self.assertIn("by_note", init_text)
        self.assertIn("switch_backed_light", init_text)
        self.assertIn("individual_light_duplicates_ha_group_in_room_voice_command", init_text)
        self.assertIn("covered_by_ha_group_endpoint_in_alexa_room", init_text)
        self.assertIn("not_applicable", panel_text)
        self.assertIn("build_voice_command_report", panel_text)
        self.assertIn("ignored_homeless_endpoints", panel_text)
        self.assertEqual(init_text.count("def _suggest_endpoint_name"), 1)
        self.assertIn(
            "def _suggest_repair_endpoint_name",
            (ROOT / "service_handlers_repair.py").read_text(encoding="utf-8"),
        )
        self.assertIn("shelly_multi_output_needs_load_label", init_text)
        self.assertIn("ha_area_source", init_text)
        self.assertIn("alexa_room_used_for_entity_not_in_registry", init_text)

    def test_complex_device_policy_has_room_specific_actions(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("external_room_memberships", init_text)
        self.assertIn("members_by_endpoint_id", init_text)
        self.assertIn('"group_name": membership.get("group_name")', init_text)
        self.assertIn("remove_external_duplicate_from_real_room", init_text)

    def test_external_room_policy_separates_allowed_endpoints(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        ignore_text = _lab_text(self, "alexa_surface_manager", "ignore.yaml")
        self.assertIn("def _external_room_policy", init_text)
        self.assertIn("def _external_room_policy_override", init_text)
        self.assertIn("external_endpoint_allowed", init_text)
        self.assertIn("allowed_external_endpoints_in_rooms", init_text)
        self.assertIn("external_endpoint_can_affect_room_voice_commands", init_text)
        self.assertIn("allowed_external_room_names", init_text)
        self.assertIn("review_external_room_names", init_text)
        self.assertIn("allowed_external_room_categories", ignore_text)
        self.assertIn("review_external_room_capabilities", ignore_text)
        self.assertIn("allowed_external_endpoints_in_rooms", panel_text)
        self.assertIn('"Esterni OK"', panel_text)

    def test_panel_persists_action_queue_and_apply_reports(self) -> None:
        panel_text = PANEL_TEXT
        module = ast.parse(panel_text)

        def set_names(name: str) -> set[str]:
            set_node = next(
                node.value
                for node in module.body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
            )
            self.assertIsInstance(set_node, ast.Set)
            return {item.id for item in set_node.elts if isinstance(item, ast.Name)}

        action_services = set_names("PANEL_ACTION_SERVICES")
        dry_run_services = set_names("FORCE_DRY_RUN_SERVICES")
        self.assertIn("SERVICE_APPLY_REPAIR_PLAN", action_services)
        self.assertIn("SERVICE_ROLLBACK_APPLY_REPORT", action_services)
        self.assertIn("SERVICE_APPLY_REPAIR_PLAN", dry_run_services)
        self.assertIn("SERVICE_APPLY_SEMANTIC_POLICY", dry_run_services)
        self.assertIn("SERVICE_ROLLBACK_APPLY_REPORT", dry_run_services)
        self.assertIn("apply_repair_plan", panel_text)
        self.assertIn("rollback_apply_report", panel_text)
        self.assertIn("export_report", panel_text)
        self.assertIn("QUEUE_STORAGE_KEY", panel_text)
        self.assertIn("function loadQueueState()", panel_text)
        self.assertIn("function persistQueueState()", panel_text)
        self.assertIn("function renderApplyRows()", panel_text)

    def test_ignore_policy_contract_is_wired(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        const_text = (ROOT / "const.py").read_text(encoding="utf-8")
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        ignore_file = _lab_path(self, "alexa_surface_manager", "ignore.yaml")
        self.assertIn('DEFAULT_IGNORE_PATH = "alexa_surface_manager/ignore.yaml"', const_text)
        self.assertIn("def _load_ignore_policy", init_text)
        self.assertIn("def _homeless_ignore_reason", init_text)
        self.assertIn("ignored_homeless_endpoints", init_text)
        self.assertIn("ignore_path", services["audit_alexa_to_ha"]["fields"])
        self.assertIn("ignore_path", services["build_room_sync_plan"]["fields"])
        self.assertIn("ignore_path", services["validate_policy"]["fields"])
        self.assertTrue(ignore_file.exists())

    def test_validate_policy_contract_is_wired(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("def _read_ignore_policy_for_validation", init_text)
        self.assertIn("def _validate_ignore_policy_report", init_text)
        self.assertIn("_POLICY_KEY_META", init_text)
        self.assertIn("stale_entries", init_text)
        self.assertIn("legacy_keys", init_text)
        self.assertIn("async def validate_policy", (ROOT / "service_handlers_policy.py").read_text(encoding="utf-8"))
        self.assertIn("_policy_validate_policy", init_text)
        self.assertIn("validate_policy", services)
        self.assertIn("SERVICE_VALIDATE_POLICY", panel_text)
        self.assertIn("buildPolicyValidationRows", panel_text)

    def test_room_membership_editor_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("def _room_membership_editor_report", init_text)
        self.assertIn("async def build_room_membership_editor", (ROOT / "service_handlers_reports.py").read_text(encoding="utf-8"))
        self.assertIn("_reports_build_room_membership_editor", init_text)
        self.assertIn("SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR", init_text)
        self.assertIn("build_room_membership_editor", services)
        self.assertNotIn("execute", services["build_room_membership_editor"].get("fields", {}))
        self.assertIn("remove_endpoint_from_room_membership", init_text)
        self.assertIn("SERVICE_REMOVE_ENDPOINT_FROM_GROUP", init_text)
        self.assertIn("SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR", panel_text)
        self.assertIn("room_membership_editor", panel_text)

    def test_room_assignment_editor_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_room_assignment_editor"].get("fields", {})

        rooms_text = (ROOT / "service_handlers_rooms.py").read_text(encoding="utf-8")
        self.assertIn("def _room_assignment_editor_report", init_text)
        self.assertIn("async def build_room_assignment_editor", rooms_text)
        self.assertIn("SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR", init_text)
        self.assertIn("room_assignment_editor", init_text)
        self.assertIn("build_room_assignment_editor", services)
        self.assertIn("domains", service_fields)
        self.assertIn("include_external", service_fields)
        self.assertIn("ignore_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertIn("SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR", panel_text)
        self.assertIn("Assegna stanze", panel_text)
        self.assertIn("buildRoomAssignmentRows", panel_text)

    def test_master_feature_create_plan_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_master_feature_create_plan"].get("fields", {})

        self.assertIn("def _master_feature_create_plan_report", init_text)
        self.assertIn("async def build_master_feature_create_plan", (ROOT / "service_handlers_semantic.py").read_text(encoding="utf-8"))
        self.assertIn("_semantic_build_master_feature_create_plan", init_text)
        self.assertIn("manual_append_package_yaml", init_text)
        self.assertIn("manual_append_semantic_policy", init_text)
        self.assertIn("yaml_add_include_entity", init_text)
        self.assertIn("yaml_add_exclude_entity", init_text)
        self.assertIn("build_master_feature_create_plan", services)
        self.assertIn("master_entity", service_fields)
        self.assertIn("power_entity", service_fields)
        self.assertIn("feature_entity", service_fields)
        self.assertIn("supported_features", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN", panel_text)
        self.assertIn("Create master", panel_text)
        self.assertIn("master_feature_create_plan", panel_text)

    def test_master_feature_template_preserves_actions_and_feature_selection(self) -> None:
        lamp = master_feature_template_fixture()
        for key, service in (("turn_on", "on"), ("turn_off", "off"),
                             ("set_level", "set_level"), ("set_temperature", "set_temperature"),
                             ("set_hs", "set_hs"), ("set_rgb", "set_rgb")):
            self.assertEqual(lamp[key][0]["service"], f"script.matter_shelly_master_{service}")
            self.assertEqual(lamp[key][0]["data"]["power_entity"], "switch.fixture_power")
            self.assertEqual(lamp[key][0]["data"]["bulb_entity"], "light.fixture_bulb")
        self.assertNotIn("286", lamp["temperature"])
        power_only = master_feature_template_fixture([])
        for key in ("temperature", "hs", "rgb", "set_temperature", "set_hs", "set_rgb", "level", "set_level"):
            self.assertNotIn(key, power_only)

    def test_master_feature_template_cct_ignores_converted_color_attributes(self) -> None:
        lamp = master_feature_template_fixture()
        environment = NativeEnvironment()
        for kelvin, expected in ((2702, 370), (5524, 181), (0, None), (-1, None), (None, None)):
            attributes = {"color_mode": "color_temp", "color_temp_kelvin": kelvin,
                          "hs_color": [32, 48], "rgb_color": [255, 190, 130]}
            environment.globals["state_attr"] = lambda entity, key: attributes.get(key)
            with self.subTest(kelvin=kelvin):
                self.assertEqual(render_master_feature_attribute(environment, lamp["temperature"]), expected)
                self.assertIsNone(render_master_feature_attribute(environment, lamp["hs"]))
                self.assertIsNone(render_master_feature_attribute(environment, lamp["rgb"]))

    def test_master_feature_template_color_and_unavailable_modes_have_no_fake_defaults(self) -> None:
        lamp = master_feature_template_fixture()
        environment = NativeEnvironment()
        color_modes = ("hs", "rgb", "rgbw", "rgbww", "xy")
        for mode in (*color_modes, "brightness", "onoff", "unknown", None):
            attributes = {"color_mode": mode, "color_temp_kelvin": 4000,
                          "hs_color": [210, 73], "rgb_color": [69, 161, 255]}
            environment.globals["state_attr"] = lambda entity, key: attributes.get(key)
            with self.subTest(mode=mode):
                self.assertIsNone(render_master_feature_attribute(environment, lamp["temperature"]))
                for key, attribute in (("hs", "hs_color"), ("rgb", "rgb_color")):
                    expected = attributes[attribute] if mode in color_modes else None
                    self.assertEqual(render_master_feature_attribute(environment, lamp[key]), expected)
        attributes = {"color_mode": "rgb"}
        for key in ("hs", "rgb", "temperature"):
            self.assertIsNone(render_master_feature_attribute(environment, lamp[key]))

    def test_native_discovery_preview_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        native_bridge_text = (ROOT / "native_bridge.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_native_discovery_preview"].get("fields", {})

        self.assertIn("def _native_discovery_preview_report", init_text)
        # build_native_discovery_preview extracted to service_handlers_native.py (S5-B)
        self.assertIn(
            "async def build_native_discovery_preview",
            (ROOT / "service_handlers_native.py").read_text(encoding="utf-8"),
        )
        self.assertIn("_native_build_native_discovery_preview", init_text)
        self.assertIn("native_discovery_preview_payload", init_text)
        self.assertIn("def native_discovery_preview_report", native_bridge_text)
        self.assertIn("Discover.Response", native_bridge_text)
        self.assertIn('source != "include_entities" and domain in exclude_domains', native_bridge_text)
        self.assertIn("Alexa.PowerController", native_bridge_text)
        self.assertIn("Alexa.ColorTemperatureController", native_bridge_text)
        self.assertIn("Alexa.RangeController", native_bridge_text)
        self.assertIn("build_native_discovery_preview", services)
        self.assertIn("yaml_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW", panel_text)
        self.assertIn("Native preview", panel_text)
        self.assertIn("buildNativeDiscoveryRows", panel_text)

    def test_native_readiness_report_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_native_readiness_report"].get("fields", {})

        self.assertIn("def _native_readiness_report", init_text)
        self.assertIn("async def build_native_readiness_report", (ROOT / "service_handlers_native.py").read_text(encoding="utf-8"))
        self.assertIn("_native_build_native_readiness_report", init_text)
        self.assertIn("manual_implement_native_directive_handler", init_text)
        self.assertIn("directive_handlers_todo", init_text)
        readiness = native_readiness_contract_builder(init_text)({
            "counts": {"endpoints": 1, "ready": 1},
            "rows": [{"entity_id": "light.contract_fixture", "status": "ready",
                      "endpoint": {"capabilities": [{"interface": "Alexa.PowerController"}]}}],
        })
        self.assertEqual(readiness["counts"]["directive_handlers_todo"], 1)
        self.assertEqual(readiness["suggested_actions"][0]["service"], "manual_implement_native_directive_handler")
        self.assertEqual(readiness["suggested_actions"][0]["review_reason"], "native_bridge_backend_work")
        self.assertNotIn('(SERVICE_BUILD_NATIVE_READINESS_REPORT, "Native bridge readiness")', init_text)
        self.assertIn("SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW", init_text)
        self.assertIn("build_native_readiness_report", services)
        self.assertIn("report_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_NATIVE_READINESS_REPORT", panel_text)
        self.assertIn("Native readiness", panel_text)
        self.assertIn("buildNativeReadinessRows", panel_text)

    def test_native_state_report_preview_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        native_bridge_text = (ROOT / "native_bridge.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_native_state_report_preview"].get("fields", {})

        self.assertIn("def _native_state_report_preview", init_text)
        self.assertIn("async def build_native_state_report_preview", (ROOT / "service_handlers_native.py").read_text(encoding="utf-8"))
        self.assertIn("_native_build_native_state_report_preview", init_text)
        self.assertIn("native_state_report_preview_payload", init_text)
        self.assertIn("def native_state_report_preview", native_bridge_text)
        self.assertIn("Alexa.EndpointHealth", native_bridge_text)
        self.assertIn("UNREACHABLE", native_bridge_text)
        self.assertIn("build_native_state_report_preview", services)
        self.assertIn("report_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW", panel_text)
        self.assertIn("Native state", panel_text)
        self.assertIn("buildNativeStateRows", panel_text)

    def test_native_directive_plan_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        native_bridge_text = (ROOT / "native_bridge.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_native_directive_plan"].get("fields", {})

        self.assertIn("def _native_directive_plan_report", init_text)
        self.assertIn("async def build_native_directive_plan", (ROOT / "service_handlers_native.py").read_text(encoding="utf-8"))
        self.assertIn("_native_build_native_directive_plan", init_text)
        self.assertIn("manual_implement_native_directive_handler", native_bridge_text)
        self.assertIn("def native_directive_service_template", native_bridge_text)
        self.assertIn("ready_to_implement", native_bridge_text)
        self.assertIn("state_provider_needed", native_bridge_text)
        self.assertIn("SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW", init_text)
        self.assertIn("build_native_directive_plan", services)
        self.assertIn("report_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN", panel_text)
        self.assertIn("Native directives", panel_text)
        self.assertIn("buildNativeDirectiveRows", panel_text)

    def test_native_handler_fixtures_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        native_bridge_text = (ROOT / "native_bridge.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_native_handler_fixtures"].get("fields", {})

        self.assertIn("native_handler_fixture_report", init_text)
        self.assertIn("def native_handler_fixture_report", native_bridge_text)
        self.assertIn("async def build_native_handler_fixtures", (ROOT / "service_handlers_native.py").read_text(encoding="utf-8"))
        self.assertIn("_native_build_native_handler_fixtures", init_text)
        self.assertIn("fixture_rows", native_bridge_text)
        self.assertIn("Alexa.Response", native_bridge_text)
        self.assertIn("ha_call", native_bridge_text)
        self.assertIn("SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN", init_text)
        self.assertIn("build_native_handler_fixtures", services)
        self.assertIn("report_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_NATIVE_HANDLER_FIXTURES", panel_text)
        self.assertIn("Native fixtures", panel_text)
        self.assertIn("buildNativeFixtureRows", panel_text)

    def test_native_dispatch_dry_run_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        native_bridge_text = (ROOT / "native_bridge.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        service_fields = services["build_native_dispatch_dry_run"].get("fields", {})

        self.assertIn("native_dispatch_dry_run_report", init_text)
        self.assertIn("def native_dispatch_dry_run_report", native_bridge_text)
        self.assertIn("def native_dispatch_request_preview", native_bridge_text)
        self.assertIn("def native_payload_validation_errors", native_bridge_text)
        self.assertIn("def native_resolve_payload_templates", native_bridge_text)
        self.assertIn("missing_payload_field", native_bridge_text)
        self.assertIn("async def build_native_dispatch_dry_run", (ROOT / "service_handlers_native.py").read_text(encoding="utf-8"))
        self.assertIn("_native_build_native_dispatch_dry_run", init_text)
        self.assertIn("dispatch_rows", native_bridge_text)
        self.assertIn("SERVICE_BUILD_NATIVE_HANDLER_FIXTURES", init_text)
        self.assertIn("build_native_dispatch_dry_run", services)
        self.assertIn("report_path", service_fields)
        self.assertIn("state_report_path", service_fields)
        self.assertNotIn("execute", service_fields)
        self.assertNotIn("confirm", service_fields)
        self.assertIn("SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN", panel_text)
        self.assertIn("Native dispatch", panel_text)
        self.assertIn("nativeDispatchCounts.errors || nativeDispatchCounts.warnings", panel_text)
        self.assertIn("Payload", panel_text)
        self.assertIn("Dati HA", panel_text)
        self.assertIn("Contesto", panel_text)
        self.assertIn("runtime envelope", panel_text)
        self.assertIn("buildNativeDispatchRows", panel_text)

    def test_native_bridge_module_builds_light_plan_and_fixture(self) -> None:
        native_bridge = load_native_bridge_module()
        preview = {
            "path": "preview.json",
            "source_yaml_path": "alexa.yaml",
            "counts": {"endpoints": 1},
            "rows": [
                {
                    "status": "ready",
                    "entity_id": "light.test_lamp",
                    "domain": "light",
                    "name": "Test Lamp",
                    "endpoint": {
                        "endpointId": "ha:light.test_lamp",
                        "friendlyName": "Test Lamp",
                        "cookie": {"entity_id": "light.test_lamp", "domain": "light"},
                        "capabilities": [
                            {"interface": "Alexa.PowerController", "properties": {"supported": [{"name": "powerState"}]}},
                            {"interface": "Alexa.BrightnessController", "properties": {"supported": [{"name": "brightness"}]}},
                        ],
                    },
                }
            ],
        }

        plan = native_bridge.native_directive_plan_report(preview)
        fixtures = native_bridge.native_handler_fixture_report(plan)

        self.assertEqual(plan["counts"]["directive_rows"], 4)
        self.assertEqual(plan["counts"]["needs_manual_mapping"], 0)
        self.assertEqual(fixtures["counts"]["fixtures"], 4)
        self.assertEqual(fixtures["fixture_rows"][0]["ha_call"]["target"]["entity_id"], "light.test_lamp")
        self.assertEqual(fixtures["fixture_rows"][0]["response"]["event"]["header"]["name"], "Response")
        brightness_fixture = next(
            row
            for row in fixtures["fixture_rows"]
            if row["interface"] == "Alexa.BrightnessController" and row["directive"] == "SetBrightness"
        )
        self.assertEqual(brightness_fixture["payload_fields"], ["brightness"])
        state_report = {
            "path": "state.json",
            "state_rows": [
                {
                    "status": "ready",
                    "entity_id": "light.test_lamp",
                    "interface": "Alexa.PowerController",
                    "property": "powerState",
                    "value": "ON",
                    "ha_state": "on",
                },
                {
                    "status": "ready",
                    "entity_id": "light.test_lamp",
                    "interface": "Alexa.EndpointHealth",
                    "property": "connectivity",
                    "value": {"value": "OK"},
                    "ha_state": "on",
                },
            ],
        }
        dispatch = native_bridge.native_dispatch_dry_run_report(fixtures, state_report)
        self.assertEqual(dispatch["counts"]["ready"], 4)
        self.assertEqual(dispatch["counts"]["errors"], 0)
        self.assertEqual(dispatch["source_state_report_path"], "state.json")
        self.assertEqual(dispatch["dispatch_rows"][0]["ha_target"]["entity_id"], "light.test_lamp")
        self.assertEqual(dispatch["dispatch_rows"][0]["response_event"], "Response")
        self.assertGreater(dispatch["dispatch_rows"][0]["context_property_count"], 0)
        power_row = next(row for row in dispatch["dispatch_rows"] if row["interface"] == "Alexa.PowerController")
        self.assertGreater(power_row["resolved_context_property_count"], 0)
        self.assertEqual(power_row["context_properties"][0]["source"], "state_report")
        self.assertEqual(power_row["context_properties"][0]["value"], "ON")
        self.assertEqual(power_row["runtime_envelope"]["request"]["entity_id"], "light.test_lamp")
        self.assertEqual(power_row["runtime_envelope"]["validation"]["status"], "ready")
        self.assertEqual(power_row["runtime_envelope"]["response"]["context"]["properties"][0]["value"], "ON")
        brightness_row = next(row for row in dispatch["dispatch_rows"] if row["directive"] == "SetBrightness")
        self.assertEqual(brightness_row["ha_data_resolved"]["brightness_pct"], 50)
        self.assertEqual(brightness_row["runtime_envelope"]["ha_call"]["data_resolved"]["brightness_pct"], 50)
        self.assertGreater(dispatch["counts"]["resolved_ha_data_fields"], 0)

        real_request = {
            "directive": {
                "header": {
                    "namespace": "Alexa.BrightnessController",
                    "name": "SetBrightness",
                    "messageId": "amzn-request-0001",
                    "correlationToken": "opaque-correlation-token",
                    "payloadVersion": "3",
                },
                "endpoint": {
                    "endpointId": "ha:light.test_lamp",
                    "cookie": {"entity_id": "light.test_lamp", "domain": "light"},
                },
                "payload": {"brightness": 65},
            }
        }
        real_dispatch = native_bridge.native_dispatch_request_preview(real_request, fixtures, state_report)
        real_row = real_dispatch["dispatch_rows"][0]
        self.assertTrue(real_dispatch["matched"])
        self.assertEqual(real_dispatch["status"], "ok")
        self.assertEqual(real_row["ha_data_resolved"]["brightness_pct"], 65)
        self.assertEqual(real_row["runtime_envelope"]["request"]["payload"], {"brightness": 65})
        self.assertEqual(
            real_row["runtime_envelope"]["response"]["event"]["header"]["correlationToken"],
            "opaque-correlation-token",
        )
        self.assertEqual(
            real_row["runtime_envelope"]["response"]["event"]["header"]["messageId"],
            "amzn-request-0001-response",
        )

    def test_native_bridge_dispatch_request_preview_rejects_unknown_endpoint(self) -> None:
        native_bridge = load_native_bridge_module()
        request = {
            "directive": {
                "header": {
                    "namespace": "Alexa.PowerController",
                    "name": "TurnOn",
                    "messageId": "amzn-request-404",
                    "correlationToken": "opaque-correlation-token",
                    "payloadVersion": "3",
                },
                "endpoint": {"endpointId": "ha:light.unknown", "cookie": {}},
                "payload": {},
            }
        }

        report = native_bridge.native_dispatch_request_preview(request, {"fixture_rows": []})

        self.assertFalse(report["matched"])
        self.assertEqual(report["status"], "error")
        self.assertEqual(report["dispatch_rows"][0]["response_event"], "ErrorResponse")
        self.assertEqual(report["dispatch_rows"][0]["error_response"]["event"]["payload"]["type"], "NO_SUCH_ENDPOINT")

    def test_native_bridge_dispatch_rejects_missing_payload_fields(self) -> None:
        native_bridge = load_native_bridge_module()
        preview = {
            "counts": {"endpoints": 1},
            "rows": [
                {
                    "status": "ready",
                    "entity_id": "light.test_lamp",
                    "domain": "light",
                    "name": "Test Lamp",
                    "endpoint": {
                        "endpointId": "ha:light.test_lamp",
                        "friendlyName": "Test Lamp",
                        "cookie": {"entity_id": "light.test_lamp", "domain": "light"},
                        "capabilities": [
                            {"interface": "Alexa.BrightnessController", "properties": {"supported": [{"name": "brightness"}]}}
                        ],
                    },
                }
            ],
        }
        fixtures = native_bridge.native_handler_fixture_report(native_bridge.native_directive_plan_report(preview))
        bad_fixtures = copy.deepcopy(fixtures)
        target = next(
            row
            for row in bad_fixtures["fixture_rows"]
            if row["interface"] == "Alexa.BrightnessController" and row["directive"] == "SetBrightness"
        )
        target["request"]["directive"]["payload"] = {}

        dispatch = native_bridge.native_dispatch_dry_run_report(bad_fixtures)

        self.assertEqual(dispatch["status"], "error")
        self.assertEqual(dispatch["counts"]["payload_errors"], 1)
        bad_row = next(
            row
            for row in dispatch["dispatch_rows"]
            if row["interface"] == "Alexa.BrightnessController" and row["directive"] == "SetBrightness"
        )
        self.assertIn("missing_payload_field:brightness", bad_row["errors"])
        self.assertEqual(bad_row["response_event"], "ErrorResponse")
        self.assertEqual(bad_row["error_response"]["event"]["payload"]["type"], "INVALID_DIRECTIVE")
        self.assertEqual(bad_row["runtime_envelope"]["validation"]["status"], "error")
        self.assertEqual(
            bad_row["runtime_envelope"]["request"]["payload_fields"],
            ["brightness"],
        )

    def test_native_bridge_payload_validation_rejects_bad_ranges(self) -> None:
        native_bridge = load_native_bridge_module()

        self.assertEqual(
            native_bridge.native_payload_validation_errors(
                {"brightness": 150},
                ["brightness"],
            ),
            ["invalid_payload_field:brightness"],
        )
        self.assertIn(
            "invalid_payload_field:color.hue",
            native_bridge.native_payload_validation_errors(
                {"color": {"hue": 420, "saturation": 0.5, "brightness": 0.5}},
                ["color"],
            ),
        )
        self.assertIn(
            "missing_payload_field:targetSetpoint.value",
            native_bridge.native_payload_validation_errors(
                {"targetSetpoint": {"scale": "CELSIUS"}},
                ["targetSetpoint"],
            ),
        )

    def test_native_bridge_resolves_payload_templates(self) -> None:
        native_bridge = load_native_bridge_module()

        resolved, resolved_count, unresolved_count = native_bridge.native_resolve_payload_templates(
            {
                "brightness_pct": "{{ payload.brightness }}",
                "hs_color": ["{{ payload.color.hue }}", "{{ payload.color.saturation }}"],
                "current": "{{ current.color_temp_kelvin + 500 }}",
                "missing": "{{ payload.notFound }}",
            },
            {"brightness": 55, "color": {"hue": 210, "saturation": 0.7}},
            {"color_temp_kelvin": 3000},
        )

        self.assertEqual(resolved["brightness_pct"], 55)
        self.assertEqual(resolved["hs_color"], [210, 0.7])
        self.assertEqual(resolved["current"], 3500)
        self.assertEqual(resolved["missing"], "{{ payload.notFound }}")
        self.assertEqual(resolved_count, 4)
        self.assertEqual(unresolved_count, 1)

    def test_native_bridge_dispatch_resolves_current_color_temperature(self) -> None:
        native_bridge = load_native_bridge_module()
        preview = {
            "path": "preview.json",
            "source_yaml_path": "alexa.yaml",
            "counts": {"endpoints": 1},
            "rows": [
                {
                    "status": "ready",
                    "entity_id": "light.cct_lamp",
                    "domain": "light",
                    "name": "CCT Lamp",
                    "endpoint": {
                        "endpointId": "ha:light.cct_lamp",
                        "friendlyName": "CCT Lamp",
                        "cookie": {"entity_id": "light.cct_lamp", "domain": "light"},
                        "capabilities": [
                            {
                                "interface": "Alexa.ColorTemperatureController",
                                "properties": {"supported": [{"name": "colorTemperatureInKelvin"}]},
                            }
                        ],
                    },
                }
            ],
        }
        state_report = {
            "path": "state.json",
            "state_rows": [
                {
                    "status": "ready",
                    "entity_id": "light.cct_lamp",
                    "interface": "Alexa.ColorTemperatureController",
                    "property": "colorTemperatureInKelvin",
                    "value": 3000,
                    "ha_state": "on",
                },
                {
                    "status": "ready",
                    "entity_id": "light.cct_lamp",
                    "interface": "Alexa.EndpointHealth",
                    "property": "connectivity",
                    "value": {"value": "OK"},
                    "ha_state": "on",
                },
            ],
        }

        fixtures = native_bridge.native_handler_fixture_report(native_bridge.native_directive_plan_report(preview))
        dispatch = native_bridge.native_dispatch_dry_run_report(fixtures, state_report)

        increase = next(row for row in dispatch["dispatch_rows"] if row["directive"] == "IncreaseColorTemperature")
        decrease = next(row for row in dispatch["dispatch_rows"] if row["directive"] == "DecreaseColorTemperature")
        self.assertEqual(increase["ha_data"]["color_temp_kelvin"], "{{ current.color_temp_kelvin + 500 }}")
        self.assertEqual(increase["ha_data_resolved"]["color_temp_kelvin"], 3500)
        self.assertEqual(decrease["ha_data_resolved"]["color_temp_kelvin"], 2500)
        self.assertEqual(increase["ha_current_values"]["color_temp_kelvin"], 3000)
        self.assertEqual(dispatch["counts"]["unresolved_ha_data_fields"], 0)

    def test_native_bridge_dispatch_warns_on_unresolved_current_templates(self) -> None:
        native_bridge = load_native_bridge_module()
        preview = {
            "counts": {"endpoints": 1},
            "rows": [
                {
                    "status": "ready",
                    "entity_id": "light.cct_lamp",
                    "domain": "light",
                    "name": "CCT Lamp",
                    "endpoint": {
                        "endpointId": "ha:light.cct_lamp",
                        "friendlyName": "CCT Lamp",
                        "cookie": {"entity_id": "light.cct_lamp", "domain": "light"},
                        "capabilities": [
                            {
                                "interface": "Alexa.ColorTemperatureController",
                                "properties": {"supported": [{"name": "colorTemperatureInKelvin"}]},
                            }
                        ],
                    },
                }
            ],
        }
        fixtures = native_bridge.native_handler_fixture_report(native_bridge.native_directive_plan_report(preview))

        dispatch = native_bridge.native_dispatch_dry_run_report(fixtures, {"state_rows": []})

        increase = next(row for row in dispatch["dispatch_rows"] if row["directive"] == "IncreaseColorTemperature")
        self.assertEqual(dispatch["status"], "warning")
        self.assertEqual(increase["status"], "warning")
        self.assertEqual(increase["warnings"], ["unresolved_ha_data_template"])
        self.assertEqual(increase["errors"], [])
        self.assertEqual(dispatch["counts"]["warnings"], 2)
        self.assertEqual(dispatch["counts"]["errors"], 0)

    def test_native_bridge_module_builds_discovery_and_state_preview(self) -> None:
        native_bridge = load_native_bridge_module()
        yaml_payload = {
            "smart_home": {
                "filter": {
                    "include_domains": ["light"],
                    "include_entities": ["switch.manual"],
                    "exclude_entities": ["light.excluded"],
                },
                "entity_config": {
                    "light.test_lamp": {
                        "name": "Test Lamp",
                        "description": "Native bridge test lamp",
                        "display_categories": ["LIGHT"],
                    }
                },
            }
        }
        states = {
            "light.test_lamp": {
                "state": "on",
                "attributes": {
                    "friendly_name": "Fallback Name",
                    "brightness": 128,
                    "supported_color_modes": ["brightness"],
                },
            },
            "light.excluded": {"state": "on", "attributes": {}},
            "switch.manual": {"state": "off", "attributes": {"friendly_name": "Manual Switch"}},
        }

        preview = native_bridge.native_discovery_preview_report(yaml_payload, states, yaml_path="alexa.yaml")

        self.assertEqual(preview["counts"]["endpoints"], 2)
        self.assertEqual(preview["counts"].get("skipped", 0), 0)
        endpoint_names = {
            endpoint["friendlyName"]
            for endpoint in preview["event"]["event"]["payload"]["endpoints"]
        }
        self.assertEqual(endpoint_names, {"Test Lamp", "Manual Switch"})
        lamp_endpoint = next(
            endpoint
            for endpoint in preview["event"]["event"]["payload"]["endpoints"]
            if endpoint["cookie"]["entity_id"] == "light.test_lamp"
        )
        self.assertIn(
            "Alexa.BrightnessController",
            {capability["interface"] for capability in lamp_endpoint["capabilities"]},
        )

        state_report = native_bridge.native_state_report_preview(preview, states)

        self.assertEqual(state_report["status"], "ready")
        self.assertGreater(state_report["counts"]["ready"], 0)
        brightness_row = next(
            row
            for row in state_report["state_rows"]
            if row["entity_id"] == "light.test_lamp" and row["property"] == "brightness"
        )
        self.assertEqual(brightness_row["value"], 50)
        power_row = next(
            row
            for row in state_report["state_rows"]
            if row["entity_id"] == "switch.manual" and row["property"] == "powerState"
        )
        self.assertEqual(power_row["value"], "OFF")

    def test_native_bridge_module_builds_error_response_for_invalid_fixture(self) -> None:
        native_bridge = load_native_bridge_module()
        dispatch = native_bridge.native_dispatch_dry_run_report(
            {
                "fixture_rows": [
                    {
                        "handler": "handle_power_turnOn",
                        "request": {
                            "directive": {
                                "header": {
                                    "namespace": "Alexa.PowerController",
                                    "name": "TurnOn",
                                    "messageId": "bad-1",
                                    "correlationToken": "token-1",
                                    "payloadVersion": "3",
                                },
                                "endpoint": {"endpointId": "ha:light.bad", "cookie": {}},
                                "payload": {},
                            }
                        },
                        "ha_call": {},
                        "response": {},
                    }
                ]
            }
        )

        self.assertEqual(dispatch["status"], "error")
        self.assertEqual(dispatch["counts"]["ready"], 0)
        self.assertGreater(dispatch["counts"]["errors"], 0)
        self.assertEqual(dispatch["dispatch_rows"][0]["response_event"], "ErrorResponse")
        self.assertEqual(dispatch["dispatch_rows"][0]["error_response"]["event"]["header"]["name"], "ErrorResponse")
        self.assertEqual(dispatch["dispatch_rows"][0]["error_response"]["event"]["header"]["correlationToken"], "token-1")
        self.assertEqual(dispatch["dispatch_rows"][0]["error_response"]["event"]["payload"]["type"], "INVALID_DIRECTIVE")
        self.assertEqual(dispatch["dispatch_rows"][0]["runtime_envelope"]["validation"]["status"], "error")
        self.assertEqual(dispatch["dispatch_rows"][0]["runtime_envelope"]["response"]["event"]["header"]["name"], "ErrorResponse")

    def test_native_bridge_module_translates_state_values(self) -> None:
        native_bridge = load_native_bridge_module()

        self.assertEqual(
            native_bridge.native_state_value_from_ha_payload(
                "on",
                {"supported_color_modes": ["color_temp", "rgb"], "color_mode": "rgb"},
                "Alexa.ColorTemperatureController",
                "colorTemperatureInKelvin",
            ),
            ("warning", None, "color_temperature_inactive_in_current_mode"),
        )
        self.assertEqual(
            native_bridge.native_state_value_from_ha_payload(
                "unknown",
                {"device_class": "window"},
                "Alexa.ContactSensor",
                "detectionState",
            ),
            ("blocked", None, "state_unavailable"),
        )
        self.assertEqual(
            native_bridge.native_state_value_from_ha_payload(
                "off",
                {},
                "Alexa.BrightnessController",
                "brightness",
            ),
            ("ready", 0, ""),
        )
        self.assertEqual(
            native_bridge.native_state_value_from_ha_payload(
                "20.5",
                {},
                "Alexa.TemperatureSensor",
                "temperature",
            ),
            ("ready", {"value": 20.5, "scale": "CELSIUS"}, ""),
        )

    def test_alexa_to_ha_audit_filters_group_records_before_sorting(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")

        self.assertIn("groups = [group for group in inventory.get(\"groups\", []) if isinstance(group, dict)]", init_text)
        self.assertIn("for group in sorted(groups, key=lambda item: str(item.get(\"name\") or \"\").casefold()):", init_text)

    def test_client_sanitizes_partial_inventory_payloads(self) -> None:
        client_text = (ROOT / "client.py").read_text(encoding="utf-8")

        self.assertIn("def mapping_value", client_text)
        self.assertIn("def list_value", client_text)
        reader = next(node for node in ast.walk(ast.parse(client_text))
                      if isinstance(node, ast.AsyncFunctionDef) and node.name == "_async_fetch_inventory_from_cloud")
        reader_text = ast.get_source_segment(client_text, reader)
        # The inventory boundary now rejects incomplete observations before
        # compaction. Missing containers must not silently become empty lists.
        self.assertIn('not isinstance(endpoint_payload.get("items"), list)', reader_text)
        self.assertIn('not isinstance(group_payload.get("deviceGroups"), list)', reader_text)
        self.assertIn('endpoint_items = endpoint_payload["items"]', reader_text)
        self.assertIn("any(not isinstance(item, dict) for item in endpoint_items + group_items)", reader_text)
        self.assertIn('member_items = mapping_value(group_item.get("memberDevices")).get("items")', reader_text)
        self.assertIn("not isinstance(child_items, list) or not isinstance(member_items, list)", reader_text)
        self.assertIn("any(not isinstance(item, dict) for item in child_items + member_items)", reader_text)
        group_loop = next(node for node in ast.walk(reader)
                          if isinstance(node, ast.For) and isinstance(node.target, ast.Name)
                          and node.target.id == "group_item")
        rejection = next(index for index, node in enumerate(group_loop.body)
                         if isinstance(node, ast.If) and any(isinstance(child, ast.Raise) for child in ast.walk(node)))
        compaction = next(index for index, node in enumerate(group_loop.body)
                          if any(isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
                                 and child.func.attr == "_compact_group" for child in ast.walk(node)))
        self.assertLess(rejection, compaction)

    def test_render_policy_contract_is_report_only(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("async def render_policy", (ROOT / "service_handlers_policy.py").read_text(encoding="utf-8"))
        self.assertIn("_policy_render_policy", init_text)
        self.assertIn("render_ignore_policy_payload", init_text)
        self.assertIn("SERVICE_RENDER_POLICY", init_text)
        self.assertIn("render_policy", services)
        self.assertIn("include_suggestions", services["render_policy"]["fields"])
        self.assertIn("triage_report_path", services["render_policy"]["fields"])
        self.assertNotIn("execute", services["render_policy"].get("fields", {}))
        self.assertIn("SERVICE_RENDER_POLICY", panel_text)
        self.assertIn("Policy YAML", panel_text)

    def test_apply_policy_contract_is_guarded(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8") + "\n" + (ROOT / "policy_writers.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("def _apply_ignore_policy_report", init_text)
        self.assertIn("async def apply_policy", init_text)
        self.assertIn("execute_requires_confirm_true", init_text)
        self.assertIn("_backup_before_write(policy_path, original_bytes)", init_text)
        self.assertIn("bak_alexa_surface_manager", (ROOT / "write_helpers.py").read_text(encoding="utf-8"))
        self.assertIn("unified_diff", init_text)
        self.assertIn("apply_policy", services)
        self.assertIn("execute", services["apply_policy"]["fields"])
        self.assertIn("confirm", services["apply_policy"]["fields"])
        self.assertIn("report_path", services["apply_policy"]["fields"])
        self.assertIn("ignore_path", services["apply_policy"]["fields"])
        self.assertIn("SERVICE_APPLY_POLICY", panel_text)
        self.assertIn("Policy apply dry-run", panel_text)

    def test_voice_ready_report_contract_is_wired(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        attention_text = (ROOT / "attention_report.py").read_text(encoding="utf-8")
        diagnostics_text = (ROOT / "diagnostic_findings.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("VOICE_READY_SOURCES", init_text)
        self.assertIn('(SERVICE_DIFF_INVENTORY, "Inventory drift")', init_text)
        self.assertIn('(SERVICE_CHECK_ALEXA_SESSION, "Alexa session")', init_text)
        self.assertIn("alexa_session_error", diagnostics_text)
        self.assertIn('(SERVICE_BUILD_POST_DISCOVERY_DRIFT, "Post-discovery drift")', init_text)
        self.assertIn("INVENTORY_DIFF_COUNT_KEYS", init_text)
        self.assertIn('"inventory_drift:" + field', diagnostics_text)
        self.assertIn("def _build_post_discovery_drift_report", init_text)
        self.assertIn("async def build_post_discovery_drift", (ROOT / "service_handlers_reports.py").read_text(encoding="utf-8"))
        self.assertIn("_reports_build_post_discovery_drift", init_text)
        self.assertIn('"needs_diff_after_discovery"', diagnostics_text)
        self.assertIn('"post_discovery_" + field', diagnostics_text)
        self.assertIn("def _build_voice_ready_report", init_text)
        self.assertIn("from .diagnostic_findings import build_diagnostic_findings", init_text)
        self.assertIn("return build_diagnostic_findings(", init_text)
        self.assertIn("source_reports, VOICE_READY_SOURCES, optional_unavailable_sources=", init_text)
        self.assertIn("async def build_voice_ready_report", (ROOT / "service_handlers_voice.py").read_text(encoding="utf-8"))
        self.assertIn("_voice_build_voice_ready_report", init_text)
        self.assertIn("ATTENTION_STATUS_ACTIONS", attention_text)
        self.assertIn("return build_attention_report_payload(", init_text)
        self.assertIn("def _build_attention_report", init_text)
        self.assertIn("async def build_attention_report", (ROOT / "service_handlers_voice.py").read_text(encoding="utf-8"))
        self.assertIn("_voice_build_attention_report", init_text)
        self.assertIn("async def run_voice_ready_check", (ROOT / "service_handlers_voice.py").read_text(encoding="utf-8"))
        self.assertIn("_voice_run_voice_ready_check", init_text)
        self.assertIn("SERVICE_REFRESH_INVENTORY", init_text)
        self.assertIn("SERVICE_AUDIT_ALEXA_TO_HA", init_text)
        self.assertIn('(SERVICE_BUILD_POLICY_EDITOR, "Policy editor")', init_text)
        self.assertIn('(SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR, "Room assignment")', init_text)
        self.assertIn('"area_mismatch"', diagnostics_text)
        self.assertIn('"policy" in key', diagnostics_text)
        self.assertIn('(SERVICE_BUILD_RENAME_ADVISOR, "Rename advisor")', init_text)
        self.assertIn('"endpoint_rows"', diagnostics_text)
        self.assertIn('"group_rows"', diagnostics_text)
        self.assertIn('(SERVICE_BUILD_YAML_EDITOR, "YAML editor")', init_text)
        self.assertIn('"needs_edit"', diagnostics_text)
        self.assertIn('(SERVICE_BUILD_MASTER_FEATURE_WIZARD, "Master wizard")', init_text)
        self.assertIn('"next_actions"', diagnostics_text)
        self.assertIn('"section": "data_blocker"', init_text)
        self.assertIn('"directive_handlers_todo"', init_text)
        diagnostic_builder = load_diagnostic_findings_module().build_diagnostic_findings
        self.assertTrue(callable(diagnostic_builder))
        stamp = datetime.now(timezone.utc).isoformat()
        fixture_reports = {
            "check_alexa_session": {"ok": False, "status": "error", "errors": ["fixture session error"]},
            "build_room_assignment_editor": {"rows": [{"entity_id": "light.fixture_room", "status": "area_mismatch"}]},
            "build_policy_editor": {"rows": [{"key": "fixture_policy", "status": "review"}]},
            "build_rename_advisor": {"endpoint_rows": [{"endpoint_id_masked": "fixture-rename", "warnings": ["duplicate_name"]}]},
            "build_yaml_editor": {"rows": [{"entity_id": "light.fixture_yaml", "status": "needs_edit", "issues": ["name_mismatch"]}]},
            "build_master_feature_wizard": {"rows": [{"master_entity": "light.fixture_master", "status": "review", "next_actions": []}]},
        }
        sources = {key: (f"{key}_fixture.json", {"generated_at": stamp, **payload})
                   for key, payload in fixture_reports.items()}
        canonical = diagnostic_builder(sources, tuple((key, key) for key in sources))
        represented = {ref["report_key"] for row in canonical["rows"] for ref in row["source_refs"]}
        self.assertEqual(represented, set(fixture_reports))
        self.assertIs(canonical["canonical"], True)
        self.assertEqual(canonical["schema_version"], 2)
        self.assertTrue(any(row["cause"] == "alexa_session_error" and row["severity"] == "critical"
                            for row in canonical["rows"]))
        self.assertIn("SERVICE_BUILD_POST_DISCOVERY_DRIFT", init_text)
        self.assertIn("not_enough_inventory_reports", (ROOT / "service_handlers_reports.py").read_text(encoding="utf-8"))
        self.assertIn('"status": "ok"', (ROOT / "service_handlers_reports.py").read_text(encoding="utf-8"))
        self.assertIn("build_voice_ready_report", services)
        self.assertIn("build_attention_report", services)
        self.assertIn("run_voice_ready_check", services)
        self.assertIn("prune_reports", services)
        self.assertIn("check_alexa_session", services)
        self.assertIn("SERVICE_BUILD_VOICE_READY_REPORT", panel_text)
        self.assertIn("SERVICE_BUILD_ATTENTION_REPORT", panel_text)
        self.assertIn("SERVICE_RUN_VOICE_READY_CHECK", panel_text)
        self.assertIn("SERVICE_PRUNE_REPORTS", panel_text)
        self.assertIn("SERVICE_CHECK_ALEXA_SESSION", panel_text)
        self.assertIn("SERVICE_PRUNE_REPORTS,", panel_text)
        self.assertIn('service: "prune_reports"', panel_text)
        self.assertIn("buildAttentionRows", panel_text)
        self.assertIn('"Next actions"', panel_text)
        self.assertIn("buildVoiceReadyRows", panel_text)
        self.assertIn('"Critici"', panel_text)
        self.assertIn('"Voice ready"', panel_text)
        self.assertIn("ready_actions", panel_text)

    def test_report_writer_avoids_same_second_overwrite(self) -> None:
        client_text = (ROOT / "client.py").read_text(encoding="utf-8")
        self.assertIn("while target.exists()", client_text)
        self.assertIn('f"{safe_prefix}_{timestamp}_{counter}.json"', client_text)

    def test_voice_ready_diagnostic_sensors_are_wired(self) -> None:
        sensor_text = (ROOT / "sensor.py").read_text(encoding="utf-8")
        binary_sensor_text = (ROOT / "binary_sensor.py").read_text(encoding="utf-8")
        coordinator_text = (ROOT / "diagnostics_coordinator.py").read_text(encoding="utf-8")
        readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn('key="alexa_session_status"', sensor_text)
        self.assertIn('key="alexa_session_endpoints"', sensor_text)
        self.assertIn('key="voice_critical"', sensor_text)
        self.assertIn('key="voice_warnings"', sensor_text)
        self.assertIn('key="voice_ready_actions"', sensor_text)
        self.assertIn('key="voice_status"', sensor_text)
        self.assertIn('key="post_discovery_drift"', sensor_text)
        self.assertIn('key="post_discovery_needs_diff"', sensor_text)
        self.assertIn('key="post_discovery_status"', sensor_text)
        self.assertIn('key="attention_status"', sensor_text)
        self.assertIn('key="attention_quick_actions"', sensor_text)
        self.assertIn('"alexa_session_counts"', coordinator_text)
        self.assertIn('"alexa_session_status"', coordinator_text)
        self.assertIn('_latest_report(report_dir, "check_alexa_session")', coordinator_text)
        self.assertIn('"voice_ready_counts"', coordinator_text)
        self.assertIn('"voice_ready_status"', coordinator_text)
        self.assertIn('_latest_report(report_dir, "build_voice_ready_report")', coordinator_text)
        self.assertIn('"post_discovery_counts"', coordinator_text)
        self.assertIn('"post_discovery_status"', coordinator_text)
        self.assertIn('_latest_report(report_dir, "build_post_discovery_drift")', coordinator_text)
        self.assertIn('"attention_counts"', coordinator_text)
        self.assertIn('"attention_status"', coordinator_text)
        self.assertIn('_latest_report(report_dir, "build_attention_report")', coordinator_text)
        self.assertIn('"alexa_session_status"', binary_sensor_text)
        self.assertIn('"findings_total"', binary_sensor_text)
        self.assertIn('"voice_ready_counts"', binary_sensor_text)
        self.assertIn('"post_discovery_counts"', binary_sensor_text)
        self.assertIn('"attention_counts"', binary_sensor_text)
        self.assertIn("sensor.alexa_surface_manager_voice_critical", readme_text)
        self.assertIn("sensor.alexa_surface_manager_voice_status", readme_text)
        self.assertIn("sensor.alexa_surface_manager_session_status", readme_text)
        self.assertIn("sensor.alexa_surface_manager_attention_status", readme_text)

    def test_write_services_include_inventory_change_diff(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        self.assertIn("def _inventory_change_report", init_text)
        self.assertIn("def _inventory_change_after_execute", init_text)
        self.assertIn('report["inventory_change"] = inventory_change', init_text)
        self.assertIn("inventory_change?.diff?.counts", panel_text)
        self.assertIn('"Diff inv."', panel_text)

    def test_start_discovery_is_guarded(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        client_text = (ROOT / "client.py").read_text(encoding="utf-8")
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("START_GROUP_DISCOVERY_MUTATION", client_text)
        self.assertIn("async_start_discovery", client_text)
        self.assertIn("missing_skill_id", init_text)
        self.assertIn("execute_requires_confirm_true", init_text)
        self.assertIn("confirm", services["start_discovery"]["fields"])

    def test_apply_ha_area_suggestions_is_guarded(self) -> None:
        init_text = (ROOT / "__init__.py").read_text(encoding="utf-8")
        panel_text = PANEL_TEXT
        services = yaml.safe_load((ROOT / "services.yaml").read_text(encoding="utf-8"))
        self.assertIn("async def apply_ha_area_suggestions", init_text)
        self.assertIn("execute_requires_confirm_true", init_text)
        self.assertIn("suggested_area_id", init_text)
        self.assertIn("apply_ha_area_suggestions", panel_text)
        self.assertIn("confirm", services["apply_ha_area_suggestions"]["fields"])


if __name__ == "__main__":
    unittest.main()
