"""Small HTTP panel/API for AlexaSurfaceManager."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import Unauthorized

from .client import validate_entity_id_selector, validate_selector_text
from .const import (
    CONF_OUTPUT_DIR,
    DATA_DIAGNOSTICS_COORDINATOR,
    DEFAULT_OUTPUT_DIR,
    DOMAIN,
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_APPLY_ALEXA_YAML_PLAN,
    SERVICE_APPLY_AUTOFIX_PLAN,
    SERVICE_APPLY_HA_AREA_SUGGESTIONS,
    SERVICE_APPLY_POLICY,
    SERVICE_APPLY_REPAIR_PLAN,
    SERVICE_APPLY_SEMANTIC_POLICY,
    SERVICE_AUDIT_ALEXA_TO_HA,
    SERVICE_AUDIT_ALEXA_YAML,
    SERVICE_AUDIT_COMPLEX_DEVICES,
    SERVICE_BUILD_YAML_EDITOR,
    SERVICE_CHECK_ALEXA_SESSION,
    SERVICE_BUILD_ATTENTION_REPORT,
    SERVICE_BUILD_ALEXA_YAML_PLAN,
    SERVICE_BUILD_POST_DISCOVERY_DRIFT,
    SERVICE_BUILD_POLICY_EDITOR,
    SERVICE_BUILD_APPROVED_POLICY_PLAN,
    SERVICE_BUILD_YAML_CLEANUP_PLAN,
    SERVICE_BUILD_APPROVED_YAML_PLAN,
    SERVICE_BUILD_SEMANTIC_YAML_PLAN,
    SERVICE_BUILD_RENAME_ADVISOR,
    SERVICE_BUILD_HOMELESS_TRIAGE,
    SERVICE_BUILD_AUTOFIX_PLAN,
    SERVICE_BUILD_REPAIR_PLAN,
    SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR,
    SERVICE_BUILD_ROOM_SYNC_PLAN,
    SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
    SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
    SERVICE_BUILD_MASTER_FEATURE_WIZARD,
    SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN,
    SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,
    SERVICE_BUILD_NATIVE_READINESS_REPORT,
    SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
    SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
    SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
    SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
    SERVICE_BUILD_VOICE_COMMAND_REPORT,
    SERVICE_BUILD_VOICE_READY_REPORT,
    SERVICE_BUILD_VOICE_SURFACE_REPORT,
    SERVICE_RUN_VOICE_READY_CHECK,
    SERVICE_VALIDATE_SEMANTIC_POLICY,
    SERVICE_DELETE_GROUP,
    SERVICE_DIFF_INVENTORY,
    SERVICE_EXPORT_REPORT,
    SERVICE_PRUNE_REPORTS,
    SERVICE_LIST_ROOMS,
    SERVICE_REFRESH_INVENTORY,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
    SERVICE_RENAME_GROUP,
    SERVICE_RENDER_ALEXA_YAML,
    SERVICE_RENDER_POLICY,
    SERVICE_RENDER_SEMANTIC_POLICY,
    SERVICE_ROLLBACK_APPLY_REPORT,
    SERVICE_START_DISCOVERY,
    SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA,
    SERVICE_SYNC_ROOMS_FROM_HA_AREAS,
    SERVICE_VALIDATE_POLICY,
)

MAX_PANEL_ROWS = 250
INVENTORY_REPORT_PREFIX = "inventory"

PANEL_REPORTS = {
    INVENTORY_REPORT_PREFIX: ("endpoints", "groups", "members"),
    SERVICE_CHECK_ALEXA_SESSION: ("errors",),
    SERVICE_AUDIT_ALEXA_TO_HA: (
        "ha_area_mismatches",
        "ha_area_missing",
        "ha_entity_missing",
        "external_endpoints_in_rooms",
        "allowed_external_endpoints_in_rooms",
        "unknown_members",
        "homeless_endpoints",
        "ignored_homeless_endpoints",
        "empty_groups",
        "meta_groups",
        "rows",
    ),
    SERVICE_BUILD_REPAIR_PLAN: ("findings", "physical_actions", "physical_contract_version", "expires_at"),
    SERVICE_BUILD_ROOM_SYNC_PLAN: ("safe_actions", "manual_review_actions", "blocked_actions"),
    SERVICE_BUILD_AUTOFIX_PLAN: ("safe_actions", "manual_review_actions", "blocked_actions"),
    SERVICE_DIFF_INVENTORY: (
        "endpoints_added",
        "endpoints_removed",
        "endpoints_renamed",
        "endpoints_changed",
        "groups_added",
        "groups_removed",
        "groups_renamed",
        "groups_changed",
        "memberships_added",
        "memberships_removed",
        "endpoint_room_changes",
    ),
    SERVICE_BUILD_POST_DISCOVERY_DRIFT: ("rows",),
    SERVICE_BUILD_ATTENTION_REPORT: (
        "rows", "quick_actions", "sources", "schema_version", "canonical",
        "findings", "history", "information", "complete", "missing_sources",
        "stale_sources", "partial_sources", "coverage", "freshness",
    ),
    SERVICE_PRUNE_REPORTS: ("results",),
    SERVICE_LIST_ROOMS: ("empty_groups", "duplicate_group_names"),
    SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR: ("rows", "groups"),
    SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR: ("rows",),
    SERVICE_AUDIT_COMPLEX_DEVICES: (
        "duplicate_logical_devices",
        "color_capable_lights",
        "color_capable_policy",
        "color_capable_by_manufacturer",
    ),
    SERVICE_VALIDATE_SEMANTIC_POLICY: ("rows", "errors", "warnings"),
    SERVICE_BUILD_SEMANTIC_DEVICE_MODEL: ("rows", "suggested_actions"),
    SERVICE_BUILD_MASTER_FEATURE_WIZARD: ("rows",),
    SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN: ("rows",),
    SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW: ("rows", "event"),
    SERVICE_BUILD_NATIVE_READINESS_REPORT: ("rows", "interface_rows", "suggested_actions"),
    SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW: ("rows", "state_rows"),
    SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN: ("rows", "directive_rows", "state_rows", "suggested_actions"),
    SERVICE_BUILD_NATIVE_HANDLER_FIXTURES: ("rows", "fixture_rows", "skipped_rows"),
    SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN: ("rows", "dispatch_rows", "errors"),
    SERVICE_AUDIT_ALEXA_YAML: (
        "entity_config_missing",
        "entity_config_orphans",
        "ha_entity_missing",
        "alexa_endpoint_missing",
        "name_mismatches",
        "display_category_mismatches",
        "duplicate_include_entities",
        "excluded_included_entities",
        "rows",
    ),
    SERVICE_BUILD_YAML_EDITOR: ("rows", "action_rows"),
    SERVICE_BUILD_ALEXA_YAML_PLAN: ("safe_actions", "manual_review_actions", "blocked_actions"),
    SERVICE_BUILD_YAML_CLEANUP_PLAN: ("safe_actions", "manual_review_actions", "blocked_actions"),
    SERVICE_BUILD_SEMANTIC_YAML_PLAN: ("safe_actions", "manual_review_actions", "blocked_actions"),
    SERVICE_BUILD_APPROVED_YAML_PLAN: ("safe_actions", "manual_review_actions", "blocked_actions"),
    SERVICE_RENDER_ALEXA_YAML: ("rows",),
    SERVICE_RENDER_SEMANTIC_POLICY: ("rows", "rendered_yaml"),
    SERVICE_APPLY_SEMANTIC_POLICY: ("results", "errors"),
    SERVICE_BUILD_VOICE_READY_REPORT: (
        "rows", "sources", "schema_version", "canonical", "findings", "history",
        "information", "complete", "missing_sources", "stale_sources", "partial_sources",
        "coverage", "freshness",
    ),
    SERVICE_RUN_VOICE_READY_CHECK: ("results",),
    SERVICE_BUILD_VOICE_SURFACE_REPORT: ("rooms", "rows", "homeless_endpoints"),
    SERVICE_BUILD_VOICE_COMMAND_REPORT: ("room_summaries", "rows"),
    SERVICE_BUILD_HOMELESS_TRIAGE: ("rows", "suggested_ignore_entries"),
    SERVICE_BUILD_RENAME_ADVISOR: ("endpoint_rows", "group_rows"),
    SERVICE_VALIDATE_POLICY: ("errors", "warnings", "unknown_keys", "invalid_values", "legacy_keys", "stale_entries"),
    SERVICE_BUILD_POLICY_EDITOR: ("rows", "empty_keys", "suggested_entries", "errors", "warnings"),
    SERVICE_RENDER_POLICY: ("rows", "rendered_yaml", "warnings", "invalid_values", "unknown_keys"),
    SERVICE_BUILD_APPROVED_POLICY_PLAN: ("rows", "rendered_yaml", "warnings", "invalid_values", "unknown_keys"),
    SERVICE_APPLY_POLICY: ("results", "errors", "status", "recommended_expected_source_hash"),
    SERVICE_APPLY_REPAIR_PLAN: ("results",),
    SERVICE_APPLY_ALEXA_YAML_PLAN: ("results", "status", "recommended_expected_source_hash"),
    SERVICE_APPLY_AUTOFIX_PLAN: ("results",),
    SERVICE_APPLY_HA_AREA_SUGGESTIONS: ("results",),
    SERVICE_ROLLBACK_APPLY_REPORT: ("results",),
    SERVICE_DELETE_GROUP: ("rows",),
    SERVICE_START_DISCOVERY: (),
    SERVICE_RENAME_ENDPOINT: ("rows",),
    SERVICE_RENAME_GROUP: ("rows",),
    SERVICE_ADD_ENDPOINT_TO_GROUP: ("rows",),
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP: ("rows",),
    SERVICE_SYNC_ROOMS_FROM_HA_AREAS: ("rows",),
    SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA: ("rows",),
}

PANEL_ACTION_SERVICES = {
    SERVICE_REFRESH_INVENTORY,
    SERVICE_CHECK_ALEXA_SESSION,
    SERVICE_START_DISCOVERY,
    SERVICE_DIFF_INVENTORY,
    SERVICE_BUILD_POST_DISCOVERY_DRIFT,
    SERVICE_EXPORT_REPORT,
    SERVICE_PRUNE_REPORTS,
    SERVICE_VALIDATE_POLICY,
    SERVICE_BUILD_POLICY_EDITOR,
    SERVICE_RENDER_POLICY,
    SERVICE_BUILD_APPROVED_POLICY_PLAN,
    SERVICE_APPLY_POLICY,
    SERVICE_LIST_ROOMS,
    SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
    SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR,
    SERVICE_AUDIT_COMPLEX_DEVICES,
    SERVICE_VALIDATE_SEMANTIC_POLICY,
    SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
    SERVICE_BUILD_MASTER_FEATURE_WIZARD,
    SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN,
    SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,
    SERVICE_BUILD_NATIVE_READINESS_REPORT,
    SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
    SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
    SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
    SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
    SERVICE_AUDIT_ALEXA_YAML,
    SERVICE_BUILD_YAML_EDITOR,
    SERVICE_BUILD_ALEXA_YAML_PLAN,
    SERVICE_BUILD_YAML_CLEANUP_PLAN,
    SERVICE_BUILD_SEMANTIC_YAML_PLAN,
    SERVICE_BUILD_APPROVED_YAML_PLAN,
    SERVICE_RENDER_ALEXA_YAML,
    SERVICE_RENDER_SEMANTIC_POLICY,
    SERVICE_APPLY_SEMANTIC_POLICY,
    SERVICE_BUILD_VOICE_READY_REPORT,
    SERVICE_BUILD_ATTENTION_REPORT,
    SERVICE_RUN_VOICE_READY_CHECK,
    SERVICE_BUILD_VOICE_SURFACE_REPORT,
    SERVICE_BUILD_VOICE_COMMAND_REPORT,
    SERVICE_BUILD_HOMELESS_TRIAGE,
    SERVICE_BUILD_RENAME_ADVISOR,
    SERVICE_AUDIT_ALEXA_TO_HA,
    SERVICE_BUILD_ROOM_SYNC_PLAN,
    SERVICE_BUILD_REPAIR_PLAN,
    SERVICE_BUILD_AUTOFIX_PLAN,
    SERVICE_APPLY_REPAIR_PLAN,
    SERVICE_APPLY_ALEXA_YAML_PLAN,
    SERVICE_APPLY_AUTOFIX_PLAN,
    SERVICE_APPLY_HA_AREA_SUGGESTIONS,
    SERVICE_ROLLBACK_APPLY_REPORT,
    SERVICE_DELETE_GROUP,
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
    SERVICE_RENAME_GROUP,
    SERVICE_SYNC_ROOMS_FROM_HA_AREAS,
    SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA,
}

PANEL_ACTION_FIELDS = {
    "physical_changes",
    "allow_delete_groups",
    "allow_delete",
    "allow_multiple",
    "actions",
    "approval_note",
    "after_path",
    "before_path",
    "commands",
    "confirm",
    "area",
    "domains",
    "display_category",
    "endpoint_id",
    "entity_id",
    "entries",
    "expected_current_name",
    "format",
    "group_id",
    "group_name",
    "include_delete_groups",
    "include_empty_groups",
    "include_external",
    "include_manual_review",
    "include_snapshot",
    "include_suggestions",
    "ignore_path",
    "keep_days",
    "keep_latest",
    "manufacturer",
    "master_entity",
    "max_actions",
    "name",
    "new_name",
    "output_dir",
    "package_paths",
    "package_path",
    "pams_partner_id",
    "plan_path",
    "power_entity",
    "prefixes",
    "report_prefix",
    "report_path",
    "request_id",
    "remove_wrong_groups",
    "rooms",
    "sections",
    "semantic_policy_path",
    "scripts_path",
    "skill_id",
    "skill_stage",
    "feature_entity",
    "supported_features",
    "triage_report_path",
    "yaml_path",
}

FORCE_DRY_RUN_SERVICES = {
    SERVICE_APPLY_AUTOFIX_PLAN,
    SERVICE_APPLY_ALEXA_YAML_PLAN,
    SERVICE_APPLY_POLICY,
    SERVICE_APPLY_SEMANTIC_POLICY,
    SERVICE_APPLY_HA_AREA_SUGGESTIONS,
    SERVICE_APPLY_REPAIR_PLAN,
    SERVICE_ROLLBACK_APPLY_REPORT,
    SERVICE_PRUNE_REPORTS,
    SERVICE_DELETE_GROUP,
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
    SERVICE_RENAME_GROUP,
    SERVICE_SYNC_ROOMS_FROM_HA_AREAS,
}

PANEL_EXECUTE_SERVICES = {
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
    SERVICE_RENAME_GROUP,
}

PANEL_EXECUTE_CONFIRMATION = "EXECUTE"


def async_register_panel_views(hass: HomeAssistant) -> None:
    """Register AlexaSurfaceManager HTTP diagnostic views."""
    hass.http.register_view(AlexaSurfaceManagerSummaryView())
    hass.http.register_view(AlexaSurfaceManagerPanelDataView())
    hass.http.register_view(AlexaSurfaceManagerPanelActionView())
    hass.http.register_view(AlexaSurfaceManagerPanelView())
    _async_register_sidebar_panel(hass)


def _async_register_sidebar_panel(hass: HomeAssistant) -> None:
    """Register a Home Assistant sidebar panel for the diagnostic UI."""
    try:
        from homeassistant.components import frontend
    except ImportError:
        return

    frontend.async_register_built_in_panel(
        hass,
        component_name="iframe",
        sidebar_title="Alexa Surface Manager",
        sidebar_icon="mdi:robot-angry",
        frontend_url_path="alexa-surface-manager",
        config={"url": "/api/alexa_surface_manager/panel"},
        require_admin=True,
    )


def _summary(hass: HomeAssistant) -> dict[str, Any]:
    coordinator = hass.data.get(DOMAIN, {}).get(DATA_DIAGNOSTICS_COORDINATOR)
    data = getattr(coordinator, "data", None) if coordinator is not None else None
    return data if isinstance(data, dict) else {}


def _report_dir(hass: HomeAssistant) -> Path:
    output_dir = str(hass.data.get(DOMAIN, {}).get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR)
    return Path(hass.config.path()) / output_dir


def _load_panel_data(report_dir: Path, summary: dict[str, Any]) -> dict[str, Any]:
    reports: dict[str, Any] = {}
    for prefix, sections in PANEL_REPORTS.items():
        report_path = _latest_report(report_dir, prefix)
        if report_path is None:
            reports[prefix] = {"available": False}
            continue
        payload = _read_json(report_path)
        reports[prefix] = {
            "available": True,
            "path": str(report_path),
            "file": report_path.name,
            "generated_at": payload.get("generated_at"),
            "counts": payload.get("counts") if isinstance(payload.get("counts"), dict) else {},
            "status_counts": payload.get("status_counts") if isinstance(payload.get("status_counts"), dict) else {},
            "observation": {
                "status": str(payload.get("status") or "")[:120],
                "execute": payload.get("execute") if isinstance(payload.get("execute"), bool) else None,
                "dry_run": payload.get("dry_run") if isinstance(payload.get("dry_run"), bool) else None,
                "ok": payload.get("ok") if isinstance(payload.get("ok"), bool) else None,
                "has_errors": bool(payload.get("errors") or payload.get("error")),
            },
            "history": _report_history(report_dir, prefix),
            "truncated_sections": [section for section in sections if _section_is_truncated(payload.get(section))],
            "max_panel_rows": MAX_PANEL_ROWS,
            "data": {section: _limit_section(payload.get(section)) for section in sections},
        }
    return {"summary": summary, "reports": reports}


def _latest_report(report_dir: Path, prefix: str) -> Path | None:
    reports = sorted(report_dir.glob(f"{prefix}_*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    return reports[0] if reports else None


def _report_history(report_dir: Path, prefix: str, limit: int = 8) -> list[dict[str, Any]]:
    reports = sorted(report_dir.glob(f"{prefix}_*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    history: list[dict[str, Any]] = []
    for path in reports[:limit]:
        payload = _read_json(path)
        history.append(
            {
                "path": str(path),
                "file": path.name,
                "generated_at": payload.get("generated_at"),
                "counts": payload.get("counts") if isinstance(payload.get("counts"), dict) else {},
                "status_counts": payload.get("status_counts") if isinstance(payload.get("status_counts"), dict) else {},
            }
        )
    return history


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _section_is_truncated(value: Any) -> bool:
    """Expose when the panel adapter clips evidence, including nested lists."""
    if isinstance(value, list):
        return len(value) > MAX_PANEL_ROWS or any(_section_is_truncated(item) for item in value)
    if isinstance(value, dict):
        return any(_section_is_truncated(item) for item in value.values())
    return False


def _limit_section(value: Any) -> Any:
    if isinstance(value, list):
        return [_limit_section(item) for item in value[:MAX_PANEL_ROWS]]
    if isinstance(value, dict):
        return {str(key): _limit_section(item) for key, item in value.items()}
    return value


def _clean_action(service: str, data: dict[str, Any], *, execute: bool = False) -> dict[str, Any]:
    # Validate supplied targets before dropping optional empty values. Otherwise
    # a blank/invalid target can become an omitted filter at the API boundary.
    selector_services = (
        SERVICE_RENAME_ENDPOINT, SERVICE_RENAME_GROUP, SERVICE_DELETE_GROUP,
        SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    )
    if service in selector_services:
        for key in ("entity_id", "endpoint_id", "name", "group_id", "group_name"):
            if key in data and data[key] is not None:
                validator = validate_entity_id_selector if key == "entity_id" else validate_selector_text
                validator(data[key])
    cleaned = {key: value for key, value in data.items() if key in PANEL_ACTION_FIELDS and value not in ("", None)}
    if execute and service in PANEL_EXECUTE_SERVICES:
        cleaned["execute"] = True
    elif service in FORCE_DRY_RUN_SERVICES:
        cleaned["execute"] = False
    if service == SERVICE_APPLY_AUTOFIX_PLAN:
        cleaned["include_manual_review"] = bool(cleaned.get("include_manual_review", False))
        cleaned["allow_delete_groups"] = bool(cleaned.get("allow_delete_groups", False))
    return cleaned


def _is_admin_request(request: Any) -> bool:
    """Return True only for an authenticated Home Assistant admin user.

    ``requires_auth = True`` guarantees an authenticated user but not an admin
    one, and the sidebar's ``require_admin`` gates only the sidebar route, not
    these API endpoints. The admin decision must therefore be enforced here.
    """
    try:
        user = request["hass_user"]
    except (TypeError, KeyError):
        return False
    return bool(getattr(user, "is_admin", False))


def _require_admin(request: web.Request) -> None:
    """Reject non-admin (and unauthenticated) callers on the API views."""
    if not _is_admin_request(request):
        raise Unauthorized()


class AlexaSurfaceManagerSummaryView(HomeAssistantView):
    """Return the latest AlexaSurfaceManager diagnostic summary."""

    url = "/api/alexa_surface_manager/summary"
    name = "api:alexa_surface_manager:summary"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Handle summary requests."""
        _require_admin(request)
        return self.json(_summary(request.app["hass"]))


class AlexaSurfaceManagerPanelDataView(HomeAssistantView):
    """Return panel data from the latest report files."""

    url = "/api/alexa_surface_manager/panel-data"
    name = "api:alexa_surface_manager:panel_data"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Handle panel-data requests."""
        _require_admin(request)
        hass: HomeAssistant = request.app["hass"]
        data = await hass.async_add_executor_job(_load_panel_data, _report_dir(hass), _summary(hass))
        return self.json(data)


class AlexaSurfaceManagerPanelActionView(HomeAssistantView):
    """Run a limited set of panel actions."""

    url = "/api/alexa_surface_manager/action"
    name = "api:alexa_surface_manager:action"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Handle panel action requests."""
        _require_admin(request)
        hass: HomeAssistant = request.app["hass"]
        try:
            payload = await request.json()
        except json.JSONDecodeError:
            return self.json({"ok": False, "error": "invalid_json"}, status_code=400)
        service = str(payload.get("service") or "")
        if service not in PANEL_ACTION_SERVICES:
            return self.json({"ok": False, "error": "service_not_allowed"}, status_code=400)
        execute_requested = bool(payload.get("execute", False))
        if execute_requested and service not in PANEL_EXECUTE_SERVICES:
            return self.json({"ok": False, "error": "service_not_executable_from_panel"}, status_code=400)
        if execute_requested and str(payload.get("confirm_execute") or "") != PANEL_EXECUTE_CONFIRMATION:
            return self.json({"ok": False, "error": "execute_confirmation_required"}, status_code=400)
        raw_data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        try:
            data = _clean_action(service, raw_data, execute=execute_requested)
        except ValueError:
            return self.json({"ok": False, "error": "invalid_selector"}, status_code=400)
        await hass.services.async_call(DOMAIN, service, data, blocking=True)
        return self.json({"ok": True, "service": service, "data": data, "execute": execute_requested})


class AlexaSurfaceManagerPanelView(HomeAssistantView):
    """Return the AlexaSurfaceManager diagnostic panel."""

    url = "/api/alexa_surface_manager/panel"
    name = "api:alexa_surface_manager:panel"
    # HA's iframe panel loader does not pass the Authorization header to this
    # HTML shell. Keep the shell unauthenticated and keep data/actions protected.
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        """Handle panel requests."""
        return web.Response(text=PANEL_HTML, content_type="text/html")



from .panel_template import PANEL_HTML  # noqa: E402  (large HTML split out, N4e)
