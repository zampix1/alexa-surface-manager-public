"""AlexaSurfaceManager custom integration."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from functools import partial, wraps
import difflib
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any

import voluptuous as vol
import yaml

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import discovery
from homeassistant.helpers import entity_registry as er

from .client import AlexaCloudClient, check_group_rename, normalize_group_name, public_endpoint, public_group, public_member
from .panel_evidence import PanelRejected
from .const import (
    CONF_ACCOUNT,
    CONF_IGNORE_PATH,
    CONF_OUTPUT_DIR,
    CONF_ROOM_NAME_MAP,
    DATA_CLIENT,
    DATA_DIAGNOSTICS_COORDINATOR,
    DATA_SERVICES_REGISTERED,
    DATA_PANEL_REGISTERED,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_ROOM_SYNC_DOMAINS,
    DEFAULT_VOICE_COMMANDS,
    DEFAULT_VOICE_SURFACE_DOMAINS,
    DOMAIN,
    EVENT_REPORT,
    PLATFORMS,
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_APPLY_REPAIR_PLAN,
    SERVICE_APPLY_AUTOFIX_PLAN,
    SERVICE_APPLY_HA_AREA_SUGGESTIONS,
    SERVICE_APPLY_ALEXA_YAML_PLAN,
    SERVICE_AUDIT_ALEXA_TO_HA,
    SERVICE_AUDIT_ALEXA_YAML,
    SERVICE_AUDIT_COMPLEX_DEVICES,
    SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR,
    SERVICE_BUILD_YAML_EDITOR,
    SERVICE_CHECK_ALEXA_SESSION,
    SERVICE_BUILD_ATTENTION_REPORT,
    SERVICE_BUILD_POST_DISCOVERY_DRIFT,
    SERVICE_BUILD_POLICY_EDITOR,
    SERVICE_BUILD_APPROVED_POLICY_PLAN,
    SERVICE_BUILD_ALEXA_YAML_PLAN,
    SERVICE_BUILD_YAML_CLEANUP_PLAN,
    SERVICE_BUILD_APPROVED_YAML_PLAN,
    SERVICE_BUILD_SEMANTIC_YAML_PLAN,
    SERVICE_BUILD_RENAME_ADVISOR,
    SERVICE_BUILD_HOMELESS_TRIAGE,
    SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
    SERVICE_BUILD_MASTER_FEATURE_WIZARD,
    SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN,
    SERVICE_CONTROL_MASTER_LIGHT,
    SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,
    SERVICE_BUILD_NATIVE_READINESS_REPORT,
    SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
    SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
    SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
    SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
    SERVICE_VALIDATE_SEMANTIC_POLICY,
    SERVICE_RENDER_SEMANTIC_POLICY,
    SERVICE_APPLY_SEMANTIC_POLICY,
    SERVICE_BUILD_ROOM_SYNC_PLAN,
    SERVICE_BUILD_REPAIR_PLAN,
    SERVICE_BUILD_AUTOFIX_PLAN,
    SERVICE_BUILD_VOICE_COMMAND_REPORT,
    SERVICE_BUILD_VOICE_READY_REPORT,
    SERVICE_RUN_VOICE_READY_CHECK,
    SERVICE_BUILD_VOICE_SURFACE_REPORT,
    SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
    SERVICE_DELETE_ENDPOINT,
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
    SERVICE_ROLLBACK_APPLY_REPORT,
    SERVICE_START_DISCOVERY,
    SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA,
    SERVICE_SYNC_ROOMS_FROM_HA_AREAS,
    SERVICE_VALIDATE_POLICY,
    SERVICE_RENDER_POLICY,
    SERVICE_APPLY_POLICY,
)
from .rollback_logic import (
    _clean_action_data,
    _endpoint_selector_for_rollback,
    _group_selector_for_rollback,
    _rollback_action_for_plan_action,
)
from .master_control_ha import handle_control_master_light
from .policy_writers import (
    _POLICY_KEY_META,
    _apply_ignore_policy_report,
    _apply_semantic_policy_report,
    _ignore_policy_path,
    _policy_values_for_validation,
)
from .policy_paths import resolve_policy_path
from .voice_graph import build_voice_room_scopes
from .write_helpers import _atomic_write_text, _backup_before_write, _read_original
from .yaml_logic import (
    _apply_alexa_yaml_plan_to_text,
    _entity_config_from_payload,
    _filter_entities_from_payload,
    _filter_from_payload,
    _insert_entity_config_block,
    _insert_filter_list_item,
    _remove_entity_config_block,
    _remove_filter_list_item,
    _selected_yaml_actions,
    _smart_home_from_payload,
    _yaml_indent,
    _yaml_scalar_text,
    _yaml_string_list,
)
from .report_helpers import (
    ServiceValidationError,
    _config_child_path,
    _latest_report_paths,
    _read_apply_source,
    _read_json_path,
    _source_report_fingerprint,
)
from .export_helpers import (
    _compact_json,
    _exportable_report_sections,
    _report_rows_to_csv,
    _report_rows_to_markdown,
)
from .service_handlers_inventory import (
    check_alexa_session as _handler_check_alexa_session,
    refresh_inventory as _handler_refresh_inventory,
)
from .service_handlers_native import (
    NativeHandlerContext,
    build_native_discovery_preview as _native_build_native_discovery_preview,
    build_native_readiness_report as _native_build_native_readiness_report,
    build_native_directive_plan as _native_build_native_directive_plan,
    build_native_handler_fixtures as _native_build_native_handler_fixtures,
    build_native_dispatch_dry_run as _native_build_native_dispatch_dry_run,
    build_native_state_report_preview as _native_build_native_state_report_preview,
)
from .service_handlers_voice import (
    VoiceHandlerContext,
    build_voice_ready_report as _voice_build_voice_ready_report,
    build_attention_report as _voice_build_attention_report,
    run_voice_ready_check as _voice_run_voice_ready_check,
    build_voice_surface_report as _voice_build_voice_surface_report,
    build_voice_command_report as _voice_build_voice_command_report,
)
from .service_handlers_reports import (
    ReportsHandlerContext,
    diff_inventory as _reports_diff_inventory,
    build_post_discovery_drift as _reports_build_post_discovery_drift,
    list_rooms as _reports_list_rooms,
    build_room_membership_editor as _reports_build_room_membership_editor,
    audit_complex_devices as _reports_audit_complex_devices,
    build_rename_advisor as _reports_build_rename_advisor,
    build_homeless_triage as _reports_build_homeless_triage,
)
from .service_handlers_policy import (
    PolicyHandlerContext,
    validate_policy as _policy_validate_policy,
    build_policy_editor as _policy_build_policy_editor,
    render_policy as _policy_render_policy,
    build_approved_policy_plan as _policy_build_approved_policy_plan,
)
from .service_handlers_yaml import (
    YamlHandlerContext,
    audit_alexa_yaml as _yaml_audit_alexa_yaml,
    build_alexa_yaml_plan as _yaml_build_alexa_yaml_plan,
    build_yaml_editor as _yaml_build_yaml_editor,
    build_yaml_cleanup_plan as _yaml_build_yaml_cleanup_plan,
    build_semantic_yaml_plan as _yaml_build_semantic_yaml_plan,
    build_approved_yaml_plan as _yaml_build_approved_yaml_plan,
    render_alexa_yaml as _yaml_render_alexa_yaml,
)
from .service_handlers_semantic import (
    SemanticHandlerContext,
    validate_semantic_policy as _semantic_validate_semantic_policy,
    build_semantic_device_model as _semantic_build_semantic_device_model,
    build_master_feature_wizard as _semantic_build_master_feature_wizard,
    build_master_feature_create_plan as _semantic_build_master_feature_create_plan,
    render_semantic_policy as _semantic_render_semantic_policy,
)
from .service_handlers_rooms import (
    RoomsHandlerContext,
    areas_by_room_name as _areas_by_room_name,
    groups_by_room_name as _groups_by_room_name,
    audit_alexa_to_ha as _rooms_audit_alexa_to_ha,
    build_room_sync_plan as _rooms_build_room_sync_plan,
    build_room_assignment_editor as _rooms_build_room_assignment_editor,
    ha_area_assignment_snapshot as _ha_area_assignment_snapshot,
    ha_area_assignment_target as _ha_area_assignment_target,
    ha_device_area_snapshot as _ha_device_area_snapshot,
    device_area_destination_conflict as _device_area_destination_conflict,
    matching_ha_area_candidates as _matching_ha_area_candidates,
    conflicting_room_repairs as _conflicting_room_repairs,
    repair_room_selectors as _repair_room_selectors,
    suggest_ha_areas_from_alexa as _rooms_suggest_ha_areas_from_alexa,
)
from .service_handlers_planning import (
    PlanningHandlerContext,
    build_autofix_plan as _planning_build_autofix_plan,
)
from .service_handlers_repair import (
    RepairHandlerContext,
    build_repair_plan as _repair_build_repair_plan,
)
from .service_schemas import (
    CONTROL_MASTER_LIGHT_SCHEMA,
    REFRESH_INVENTORY_SCHEMA, CHECK_ALEXA_SESSION_SCHEMA, START_DISCOVERY_SCHEMA, DIFF_INVENTORY_SCHEMA, BUILD_POST_DISCOVERY_DRIFT_SCHEMA, EXPORT_REPORT_SCHEMA, PRUNE_REPORTS_SCHEMA, VALIDATE_POLICY_SCHEMA, BUILD_POLICY_EDITOR_SCHEMA, RENDER_POLICY_SCHEMA, BUILD_APPROVED_POLICY_PLAN_SCHEMA, APPLY_POLICY_SCHEMA, AUDIT_ALEXA_YAML_SCHEMA, BUILD_ALEXA_YAML_PLAN_SCHEMA, BUILD_YAML_EDITOR_SCHEMA, BUILD_YAML_CLEANUP_PLAN_SCHEMA, BUILD_SEMANTIC_YAML_PLAN_SCHEMA, BUILD_APPROVED_YAML_PLAN_SCHEMA, RENDER_ALEXA_YAML_SCHEMA, RENDER_SEMANTIC_POLICY_SCHEMA, APPLY_SEMANTIC_POLICY_SCHEMA, BUILD_VOICE_READY_REPORT_SCHEMA, BUILD_ATTENTION_REPORT_SCHEMA, RUN_VOICE_READY_CHECK_SCHEMA, APPLY_ALEXA_YAML_PLAN_SCHEMA, LIST_ROOMS_SCHEMA, BUILD_ROOM_MEMBERSHIP_EDITOR_SCHEMA, BUILD_ROOM_ASSIGNMENT_EDITOR_SCHEMA, AUDIT_COMPLEX_DEVICES_SCHEMA, VALIDATE_SEMANTIC_POLICY_SCHEMA, BUILD_SEMANTIC_DEVICE_MODEL_SCHEMA, BUILD_MASTER_FEATURE_WIZARD_SCHEMA, BUILD_MASTER_FEATURE_CREATE_PLAN_SCHEMA, BUILD_NATIVE_DISCOVERY_PREVIEW_SCHEMA, BUILD_NATIVE_READINESS_REPORT_SCHEMA, BUILD_NATIVE_DIRECTIVE_PLAN_SCHEMA, BUILD_NATIVE_HANDLER_FIXTURES_SCHEMA, BUILD_NATIVE_DISPATCH_DRY_RUN_SCHEMA, BUILD_NATIVE_STATE_REPORT_PREVIEW_SCHEMA, AUDIT_ALEXA_TO_HA_SCHEMA, BUILD_ROOM_SYNC_PLAN_SCHEMA, BUILD_REPAIR_PLAN_SCHEMA, APPLY_REPAIR_PLAN_SCHEMA, BUILD_AUTOFIX_PLAN_SCHEMA, APPLY_AUTOFIX_PLAN_SCHEMA, ROLLBACK_APPLY_REPORT_SCHEMA, RENAME_ENDPOINT_SCHEMA, RENAME_GROUP_SCHEMA, DELETE_GROUP_SCHEMA, ADD_ENDPOINT_TO_GROUP_SCHEMA, REMOVE_ENDPOINT_FROM_GROUP_SCHEMA, DELETE_ENDPOINT_SCHEMA, SYNC_ROOMS_FROM_HA_AREAS_SCHEMA, SUGGEST_HA_AREAS_FROM_ALEXA_SCHEMA, APPLY_HA_AREA_SUGGESTIONS_SCHEMA, BUILD_VOICE_SURFACE_REPORT_SCHEMA, BUILD_VOICE_COMMAND_REPORT_SCHEMA, BUILD_HOMELESS_TRIAGE_SCHEMA, BUILD_RENAME_ADVISOR_SCHEMA,
)
from .attention_report import build_attention_report as build_attention_report_payload
from .diagnostic_findings import build_diagnostic_findings
from .inventory_diff import diff_inventory_reports, structural_diff_counts
from .native_bridge import (
    NATIVE_DIRECTIVES_BY_INTERFACE,
    native_discovery_preview_report as native_discovery_preview_payload,
    native_dispatch_dry_run_report,
    native_directive_plan_report,
    native_handler_fixture_report,
    native_state_report_preview as native_state_report_preview_payload,
)
from .panel import async_register_panel_views, async_unregister_panel
from .policy_render import render_ignore_policy_report as render_ignore_policy_payload
from .semantic_model import build_semantic_device_model_report as build_semantic_device_model_payload
from .yaml_plans import (
    build_alexa_yaml_plan_report as build_alexa_yaml_plan_payload,
    build_semantic_yaml_plan_report as build_semantic_yaml_plan_payload,
    build_yaml_cleanup_plan_report as build_yaml_cleanup_plan_payload,
    yaml_action_blocked,
    yaml_action_sources,
)


_LOGGER = logging.getLogger(__name__)

# Keep the explicit YAML fallback separate from the disposable entry runtime.
_YAML_CONFIG = f"{DOMAIN}_yaml_config"
_YAML_PLATFORMS = "yaml_platforms"
_ACTIVE_ENTRY = "active_entry"
_REGISTERED_SERVICES = "registered_services"


def _observe_apply_result(service: str, execute: bool, counts: dict[str, Any], report_path: str) -> None:
    """Make a failed apply loud instead of a silent service success.

    Logs bounded, secret-free context (service name, integer counts, config-
    relative report path) and raises ``HomeAssistantError`` when an ``execute``
    run applied nothing yet had failures. Dry-runs and any run with at least one
    applied action keep their prior return-only behavior; partial failures are
    logged as a warning without raising.

    Failures are read from both ``failed`` (per-action executor errors) and
    ``errors`` (e.g. an invalid rendered policy) so the same guard fits the
    plan-apply and policy-apply handlers. A pure confirm gate leaves both at
    zero, so it never trips this check.
    """
    if not execute:
        return
    applied = int(counts.get("applied", 0))
    failed = int(counts.get("failed", 0)) + int(counts.get("errors", 0))
    if failed <= 0:
        return
    if applied == 0:
        _LOGGER.error(
            "%s: execute failed - %d action(s) errored, none applied (report: %s)",
            service,
            failed,
            report_path,
        )
        raise HomeAssistantError(
            f"{service}: execute failed - {failed} action(s) errored, none applied. "
            f"See report {report_path}."
        )
    _LOGGER.warning(
        "%s: partial execute - %d applied, %d failed (report: %s)",
        service,
        applied,
        failed,
        report_path,
    )


CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Optional(CONF_ACCOUNT): cv.string,
                vol.Optional(CONF_OUTPUT_DIR, default=DEFAULT_OUTPUT_DIR): cv.string,
                vol.Optional(CONF_ROOM_NAME_MAP, default={}): {cv.string: cv.string},
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


def _selector_from_call(call: ServiceCall) -> dict[str, Any]:
    return {
        "endpoint_id": call.data.get("endpoint_id"),
        "entity_id": call.data.get("entity_id"),
        "name": call.data.get("name"),
        "manufacturer": call.data.get("manufacturer"),
    }


def _group_selector_from_call(call: ServiceCall) -> dict[str, Any]:
    return {
        "group_id": call.data.get("group_id"),
        "group_name": call.data.get("group_name"),
    }


def _configure_runtime(hass: HomeAssistant, account: str | None, options: Mapping[str, Any]) -> None:
    """Replace account-bound state, retaining registrations owned by active YAML."""
    data = hass.data.setdefault(DOMAIN, {})
    data.pop("_panel_previews", {}).clear()
    for key in list(data):
        if key.startswith("last_"):
            del data[key]
    data[CONF_OUTPUT_DIR] = options.get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR
    data[CONF_ROOM_NAME_MAP] = dict(options.get(CONF_ROOM_NAME_MAP) or {})
    data[DATA_CLIENT] = AlexaCloudClient(hass, account or None)
    _async_register_panel(hass)
    _async_register_services(hass)


def _maybe_start_yaml(hass: HomeAssistant, removed: ConfigEntry | None = None) -> None:
    """Only explicit YAML without an enabled entry may own diagnostic platforms."""
    if _YAML_CONFIG not in hass.data or DOMAIN in hass.data:
        return
    if any(
        entry is not removed and getattr(entry, "disabled_by", None) is None
        for entry in hass.config_entries.async_entries(DOMAIN)
    ):
        return
    conf = hass.data[_YAML_CONFIG]
    _configure_runtime(hass, conf.get(CONF_ACCOUNT), conf)
    hass.data[DOMAIN][_YAML_PLATFORMS] = True
    for platform in PLATFORMS:
        hass.async_create_task(discovery.async_load_platform(hass, platform, DOMAIN, {}, {DOMAIN: conf}))


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Defer explicit YAML to an enabled config entry if one exists."""
    if DOMAIN in config:
        hass.data[_YAML_CONFIG] = dict(config[DOMAIN] or {})
        _maybe_start_yaml(hass)
    return True


async def _async_entry_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the active entry with changed options and a fresh client."""
    data = hass.data.get(DOMAIN, {})
    if data.get(_ACTIVE_ENTRY) is entry and entry.disabled_by is None:
        data.pop("_panel_previews", {}).clear()
        await hass.config_entries.async_reload(entry.entry_id)


async def _async_refresh_yaml_diagnostics(hass: HomeAssistant) -> None:
    """Already discovered entities keep their coordinator when the source changes."""
    coordinator = hass.data[DOMAIN].get(DATA_DIAGNOSTICS_COORDINATOR)
    if coordinator is not None:
        await coordinator.async_refresh()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Use one active config entry and one set of diagnostic platforms."""
    data = hass.data.setdefault(DOMAIN, {})
    if _ACTIVE_ENTRY in data:
        return data[_ACTIVE_ENTRY] is entry
    data[_ACTIVE_ENTRY] = entry
    try:
        _configure_runtime(hass, entry.data.get(CONF_ACCOUNT), entry.options)
        if data.get(_YAML_PLATFORMS):
            await _async_refresh_yaml_diagnostics(hass)
        else:
            await hass.config_entries.async_forward_entry_setups(entry, list(PLATFORMS))
        entry.async_on_unload(entry.add_update_listener(_async_entry_updated))
    except BaseException:
        await _async_release_runtime(hass)
        raise
    return True


async def _async_release_runtime(hass: HomeAssistant) -> None:
    """Restore active YAML or tear down all resources owned by the entry."""
    from .diagnostics_coordinator import async_shutdown_diagnostics_coordinator

    data = hass.data[DOMAIN]
    data.pop(_ACTIVE_ENTRY, None)
    if data.get(_YAML_PLATFORMS):
        conf = hass.data[_YAML_CONFIG]
        _configure_runtime(hass, conf.get(CONF_ACCOUNT), conf)
        await _async_refresh_yaml_diagnostics(hass)
        return
    data.pop("_panel_previews", {}).clear()
    for service in data.get(_REGISTERED_SERVICES, ()):
        hass.services.async_remove(DOMAIN, service)
    async_unregister_panel(hass)
    await async_shutdown_diagnostics_coordinator(hass)
    hass.data.pop(DOMAIN).clear()


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Release the active entry only after a successful platform unload."""
    data = hass.data.get(DOMAIN)
    if data is None or data.get(_ACTIVE_ENTRY) is not entry:
        return True
    if not data.get(_YAML_PLATFORMS):
        if not await hass.config_entries.async_unload_platforms(entry, list(PLATFORMS)):
            return False
    await _async_release_runtime(hass)
    if entry.disabled_by is not None:
        _maybe_start_yaml(hass)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Resume deferred YAML after removal, never on a normal entry reload."""
    _maybe_start_yaml(hass, removed=entry)


def _async_register_panel(hass: HomeAssistant) -> None:
    if hass.data[DOMAIN].get(DATA_PANEL_REGISTERED):
        return
    async_register_panel_views(hass)
    hass.data[DOMAIN][DATA_PANEL_REGISTERED] = True


def _client(hass: HomeAssistant) -> AlexaCloudClient:
    client = hass.data.get(DOMAIN, {}).get(DATA_CLIENT)
    if not isinstance(client, AlexaCloudClient):
        raise HomeAssistantError("AlexaSurfaceManager is not initialized")
    return client


def _output_dir(hass: HomeAssistant, call: ServiceCall) -> str:
    return str(call.data.get(CONF_OUTPUT_DIR) or hass.data[DOMAIN].get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR)


def _alexa_room_name_for_area(hass: HomeAssistant, area_name: str | None) -> str | None:
    if not area_name:
        return None
    mapping = hass.data.get(DOMAIN, {}).get(CONF_ROOM_NAME_MAP) or {}
    return str(mapping.get(area_name) or area_name)


def _registry_value(item: Any, key: str) -> Any:
    if isinstance(item, dict):
        return item.get(key)
    return getattr(item, key, None)


def _area_id(area: Any) -> str | None:
    value = _registry_value(area, "area_id") or _registry_value(area, "id")
    return str(value) if value else None


def _registry_item(registry: Any, method_name: str, attr_name: str, key: str | None) -> Any:
    if not key:
        return None
    method = getattr(registry, method_name, None)
    if callable(method):
        return method(key)
    items = getattr(registry, attr_name, None)
    if isinstance(items, dict):
        return items.get(key)
    return None


def _registry_values(registry: Any, attr_name: str, method_name: str | None = None) -> list[Any]:
    if method_name:
        method = getattr(registry, method_name, None)
        if callable(method):
            return list(method())
    items = getattr(registry, attr_name, None)
    if isinstance(items, dict):
        return list(items.values())
    return []


def _ha_area_for_entity(
    entity_id: str | None,
    entity_registry: Any,
    device_registry: Any,
    area_registry: Any,
) -> tuple[str | None, str]:
    if not entity_id:
        return None, "no_entity_id"

    entity = _registry_item(entity_registry, "async_get", "entities", entity_id)
    if entity is None:
        return None, "entity_not_found"

    area_id = _registry_value(entity, "area_id")
    if area_id:
        area = _registry_item(area_registry, "async_get_area", "areas", area_id)
        if area is not None:
            return _registry_value(area, "name"), "entity_area"
        return None, "entity_area_not_found"

    device_id = _registry_value(entity, "device_id")
    device = _registry_item(device_registry, "async_get", "devices", device_id)
    if device is None:
        return None, "no_area"

    area_id = _registry_value(device, "area_id")
    if not area_id:
        return None, "no_area"

    area = _registry_item(area_registry, "async_get_area", "areas", area_id)
    if area is None:
        return None, "device_area_not_found"
    return _registry_value(area, "name"), "device_area"


def _ha_entity_area_detail(
    entity_id: str | None,
    entity_registry: Any,
    device_registry: Any,
    area_registry: Any,
) -> tuple[str | None, str | None, str]:
    if not entity_id:
        return None, None, "no_entity_id"
    entity = _registry_item(entity_registry, "async_get", "entities", entity_id)
    if entity is None:
        return None, None, "entity_not_found"

    entity_area_id = _registry_value(entity, "area_id")
    if entity_area_id:
        area = _registry_item(area_registry, "async_get_area", "areas", entity_area_id)
        return entity_area_id, _registry_value(area, "name") if area is not None else None, "entity_area"

    device = _registry_item(device_registry, "async_get", "devices", _registry_value(entity, "device_id"))
    device_area_id = _registry_value(device, "area_id") if device is not None else None
    if device_area_id:
        area = _registry_item(area_registry, "async_get_area", "areas", device_area_id)
        return device_area_id, _registry_value(area, "name") if area is not None else None, "device_area"

    return None, None, "no_area"


def _entity_domain(entity_id: Any) -> str:
    text = str(entity_id or "")
    return text.split(".", 1)[0] if "." in text else ""


def _public_area(area: Any) -> dict[str, Any]:
    return {
        "area_id": _area_id(area),
        "name": _registry_value(area, "name"),
        "floor_id": _registry_value(area, "floor_id"),
    }


def _report_path_from_call(client: AlexaCloudClient, call: ServiceCall, prefix: str) -> Path:
    raw_path = call.data.get("plan_path") or call.data.get("report_path")
    config_path = client.config_path.resolve()
    if raw_path:
        candidate = Path(str(raw_path))
        if not candidate.is_absolute():
            candidate = config_path / candidate
        candidate = candidate.resolve()
        if config_path not in candidate.parents and candidate != config_path:
            raise HomeAssistantError(f"Report path must be under {config_path}")
        return candidate

    output_dir = _output_dir(client.hass, call)
    report_dir = (config_path / output_dir).resolve()
    if config_path not in report_dir.parents and report_dir != config_path:
        raise HomeAssistantError(f"Output directory must be under {config_path}")
    matches = sorted(report_dir.glob(f"{prefix}_*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    if not matches:
        raise HomeAssistantError(f"No {prefix} report found under {report_dir}")
    return matches[0]


def _report_path_from_raw(client: AlexaCloudClient, raw_path: Any) -> Path:
    config_path = client.config_path.resolve()
    candidate = Path(str(raw_path))
    if not candidate.is_absolute():
        candidate = config_path / candidate
    candidate = candidate.resolve()
    if config_path not in candidate.parents and candidate != config_path:
        raise HomeAssistantError(f"Report path must be under {config_path}")
    return candidate


def _rollback_action_from_apply_result(result: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    stored_action = result.get("rollback_action")
    if isinstance(stored_action, dict):
        return stored_action, "stored"

    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    row = {
        "endpoint": result.get("source_endpoint") if isinstance(result.get("source_endpoint"), dict) else {},
        "entity_id": data.get("entity_id"),
    }
    generated_action = _rollback_action_for_plan_action(
        str(result.get("section") or ""),
        row,
        str(result.get("service") or ""),
        dict(data),
    )
    return generated_action, "synthesized" if generated_action else ""


def _report_prefix_from_path(path: Path) -> str:
    return re.sub(r"_\d{8}_\d{6}(?:_\d+)?$", "", path.stem)


def _exportable_report_rows(payload: dict[str, Any], sections: set[str]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for section, items in _exportable_report_sections(payload, sections):
        for item in items:
            endpoint = item.get("endpoint") if isinstance(item.get("endpoint"), dict) else {}
            source_endpoint = item.get("source_endpoint") if isinstance(item.get("source_endpoint"), dict) else {}
            group = item.get("group") if isinstance(item.get("group"), dict) else {}
            source_group = item.get("source_group") if isinstance(item.get("source_group"), dict) else {}
            data = item.get("data") if isinstance(item.get("data"), dict) else {}
            rows.append(
                {
                    "section": section,
                    "status": _first_text(item.get("status"), item.get("risk_level"), item.get("action")),
                    "room": _first_text(
                        item.get("group_name"),
                        data.get("group_name"),
                        group.get("name"),
                        source_group.get("name"),
                        item.get("room"),
                        item.get("ha_area"),
                    ),
                    "name": _first_text(
                        item.get("name"),
                        item.get("member_name"),
                        endpoint.get("name"),
                        source_endpoint.get("name"),
                        data.get("name"),
                        group.get("name"),
                        source_group.get("name"),
                    ),
                    "entity_id": _first_text(
                        item.get("entity_id"),
                        endpoint.get("entity_id"),
                        source_endpoint.get("entity_id"),
                        data.get("entity_id"),
                    ),
                    "manufacturer": _first_text(
                        item.get("manufacturer"),
                        endpoint.get("manufacturer"),
                        source_endpoint.get("manufacturer"),
                        data.get("manufacturer"),
                    ),
                    "service": _first_text(item.get("service"), data.get("service")),
                    "reason": _first_text(
                        item.get("reason"),
                        item.get("review_reason"),
                        item.get("blocked_reason"),
                        item.get("ignored_reason"),
                    ),
                    "detail": _compact_json(item),
                }
            )
    return rows


def _load_yaml_mapping(path: Path, *, label: str) -> dict[str, Any]:
    if not path.exists():
        raise HomeAssistantError(f"{label} {path} does not exist")
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as err:
        raise HomeAssistantError(f"Cannot read {label} {path}: {err}") from err
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise HomeAssistantError(f"{label} {path} must contain a YAML mapping")
    return payload


def _load_ignore_policy(config_path: Path, raw_path: Any = None) -> dict[str, Any]:
    path = _ignore_policy_path(config_path, raw_path)
    if not path.exists():
        return {"path": str(path), "exists": False}
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as err:
        raise HomeAssistantError(f"Cannot read ignore policy {path}: {err}") from err
    if not isinstance(payload, dict):
        raise HomeAssistantError(f"Ignore policy {path} must contain a YAML mapping")
    return {"path": str(path), "exists": True, **payload}


def _load_configured_ignore_policy(
    hass: HomeAssistant, config_path: Path, raw_path: Any = None
) -> dict[str, Any]:
    return _load_ignore_policy(config_path, resolve_policy_path(hass, raw_path, "ignore.yaml"))


def _read_configured_ignore_policy_for_validation(
    hass: HomeAssistant, config_path: Path, raw_path: Any = None
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return _read_ignore_policy_for_validation(
        config_path, resolve_policy_path(hass, raw_path, "ignore.yaml")
    )


def _read_ignore_policy_for_validation(config_path: Path, raw_path: Any = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        path = _ignore_policy_path(config_path, raw_path)
    except HomeAssistantError as err:
        return {"path": "", "exists": False}, [{"status": "invalid_path", "message": str(err)}]
    if not path.exists():
        return {"path": str(path), "exists": False}, []
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as err:
        return {"path": str(path), "exists": True}, [{"status": "read_error", "message": str(err)}]
    except yaml.YAMLError as err:
        return {"path": str(path), "exists": True}, [{"status": "yaml_error", "message": str(err)}]
    if not isinstance(payload, dict):
        return {
            "path": str(path),
            "exists": True,
        }, [{"status": "invalid_root", "message": "ignore policy must contain a YAML mapping"}]
    return {"path": str(path), "exists": True, **payload}, []


def _policy_match_sets(inventory: dict[str, Any]) -> dict[str, set[str]]:
    matches: dict[str, set[str]] = defaultdict(set)
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict):
            continue
        entity_id = str(endpoint.get("entity_id") or "")
        name = str(endpoint.get("name") or endpoint.get("endpoint_name") or "")
        manufacturer = str(endpoint.get("manufacturer") or "")
        if entity_id:
            matches["entity_id"].add(entity_id.casefold())
            domain = _entity_domain(entity_id)
            if domain:
                matches["domain"].add(domain.casefold())
        if name:
            matches["name"].add(name.casefold())
        if manufacturer:
            matches["manufacturer"].add(manufacturer.casefold())
        for category in _upper_values(endpoint, "display_categories") | _upper_values(endpoint, "appliance_types"):
            matches["category"].add(category.casefold())
        for capability in endpoint.get("capabilities") or []:
            if str(capability):
                matches["capability"].add(str(capability).casefold())
    return matches


def _validate_ignore_policy_report(inventory: dict[str, Any], policy: dict[str, Any], read_errors: list[dict[str, Any]]) -> dict[str, Any]:
    match_sets = _policy_match_sets(inventory)
    unknown_keys = []
    invalid_values = []
    legacy_keys = []
    matching_entries = []
    stale_entries = []
    warnings = []

    for key in sorted(str(item) for item in policy if item not in {"path", "exists"}):
        if key not in _POLICY_KEY_META:
            unknown_keys.append({"key": key, "status": "unknown_key"})
            continue
        canonical_key, match_kind = _POLICY_KEY_META[key]
        if key != canonical_key:
            legacy_keys.append({"key": key, "canonical_key": canonical_key, "status": "legacy_key"})
        values, value_warnings, value_errors = _policy_values_for_validation(policy.get(key))
        for row in value_warnings:
            warnings.append({"key": key, **row})
        for row in value_errors:
            invalid_values.append({"key": key, **row})
        for value in values:
            row = {
                "key": key,
                "canonical_key": canonical_key,
                "match_kind": match_kind,
                "value": value,
            }
            if value.casefold() in match_sets[match_kind]:
                matching_entries.append({**row, "status": "matched"})
            else:
                stale_entries.append({**row, "status": "no_current_match"})

    counts = {
        "errors": len(read_errors),
        "warnings": len(warnings),
        "unknown_keys": len(unknown_keys),
        "invalid_values": len(invalid_values),
        "legacy_keys": len(legacy_keys),
        "matching_entries": len(matching_entries),
        "stale_entries": len(stale_entries),
    }
    return {
        "policy": {
            "path": policy.get("path"),
            "exists": policy.get("exists", False),
        },
        "ok": not read_errors and not unknown_keys and not invalid_values,
        "counts": counts,
        "errors": read_errors,
        "warnings": warnings,
        "unknown_keys": unknown_keys,
        "invalid_values": invalid_values,
        "legacy_keys": legacy_keys,
        "matching_entries": sorted(matching_entries, key=lambda row: (row["key"], row["value"].casefold())),
        "stale_entries": sorted(stale_entries, key=lambda row: (row["key"], row["value"].casefold())),
    }


def _policy_editor_report(
    inventory: dict[str, Any],
    policy: dict[str, Any],
    read_errors: list[dict[str, Any]],
    triage_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build report-only editor rows for ignore.yaml and triage suggestions."""
    match_sets = _policy_match_sets(inventory)
    rows: list[dict[str, Any]] = []
    suggestions: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    current_values: dict[str, set[str]] = defaultdict(set)
    canonical_keys = sorted({meta[0] for meta in _POLICY_KEY_META.values()})

    for raw_key in sorted(str(item) for item in policy if item not in {"path", "exists"}):
        raw_value = policy.get(raw_key)
        if raw_key not in _POLICY_KEY_META:
            rows.append(
                {
                    "section": "policy_entry",
                    "status": "unknown_key",
                    "key": raw_key,
                    "canonical_key": "",
                    "match_kind": "",
                    "value": "",
                    "reason": "policy_key_not_supported",
                }
            )
            counts["unknown_keys"] += 1
            continue

        canonical_key, match_kind = _POLICY_KEY_META[raw_key]
        values, value_warnings, value_errors = _policy_values_for_validation(raw_value)
        for warning in value_warnings:
            rows.append(
                {
                    "section": "policy_entry",
                    "status": warning.get("status") or "warning",
                    "key": raw_key,
                    "canonical_key": canonical_key,
                    "match_kind": match_kind,
                    "value": "",
                    "reason": warning.get("message") or "policy_value_warning",
                }
            )
            counts["warnings"] += 1
        for error in value_errors:
            rows.append(
                {
                    "section": "policy_entry",
                    "status": error.get("status") or "invalid_value",
                    "key": raw_key,
                    "canonical_key": canonical_key,
                    "match_kind": match_kind,
                    "value": "",
                    "reason": error.get("expected") or "policy_value_invalid",
                    "detail": error,
                }
            )
            counts["invalid_values"] += 1
        for value in values:
            current_values[canonical_key].add(value.casefold())
            matched = value.casefold() in match_sets[match_kind]
            status = "matched" if matched else "stale"
            if raw_key != canonical_key:
                status = "legacy_key_" + status
                counts["legacy_keys"] += 1
            counts["matching_entries" if matched else "stale_entries"] += 1
            rows.append(
                {
                    "section": "policy_entry",
                    "status": status,
                    "key": raw_key,
                    "canonical_key": canonical_key,
                    "match_kind": match_kind,
                    "value": value,
                    "reason": "matches_current_inventory" if matched else "no_current_inventory_match",
                }
            )

    empty_keys = [{"key": key, "status": "empty"} for key in canonical_keys if not current_values.get(key)]
    triage_report = triage_report or {}
    for entry in triage_report.get("suggested_ignore_entries") or []:
        if not isinstance(entry, dict):
            continue
        raw_key = str(entry.get("key") or "")
        value = str(entry.get("value") or "").strip()
        if not raw_key or not value:
            continue
        canonical_key, match_kind = _POLICY_KEY_META.get(raw_key, (raw_key, ""))
        already_present = value.casefold() in current_values.get(canonical_key, set())
        status = "already_present" if already_present else "suggested"
        if not already_present:
            counts["suggested_new_entries"] += 1
        suggestions.append(
            {
                "section": "suggested_ignore_entry",
                "status": status,
                "key": raw_key,
                "canonical_key": canonical_key,
                "match_kind": match_kind,
                "value": value,
                "reason": entry.get("reason") or "homeless_triage_suggestion",
                "source_name": entry.get("name"),
                "source_entity_id": entry.get("entity_id"),
                "source_manufacturer": entry.get("manufacturer"),
            }
        )

    counts["read_errors"] = len(read_errors)
    counts["rows"] = len(rows)
    counts["empty_keys"] = len(empty_keys)
    counts["suggestions"] = len(suggestions)
    return {
        "policy": {
            "path": policy.get("path"),
            "exists": policy.get("exists", False),
        },
        "counts": dict(counts),
        "errors": read_errors,
        "rows": sorted(rows, key=lambda row: (str(row.get("key") or ""), str(row.get("value") or "").casefold())),
        "empty_keys": empty_keys,
        "suggested_entries": sorted(suggestions, key=lambda row: (str(row.get("key") or ""), str(row.get("value") or "").casefold())),
    }


def _policy_entry_identity(entry: Any) -> tuple[str, str] | None:
    """Resolve a supported key alias without coercing or changing its value."""
    if not isinstance(entry, dict):
        return None
    key = entry.get("key", entry.get("canonical_key"))
    value = entry.get("value")
    if not isinstance(key, str) or key not in _POLICY_KEY_META:
        return None
    canonical = _POLICY_KEY_META[key][0]
    if entry.get("canonical_key", canonical) != canonical:
        return None
    if not isinstance(value, str) or not value or value != value.strip():
        return None
    return canonical, value


def _selected_policy_entries(entries: Any, suggestions: list[Any]) -> list[dict[str, Any]]:
    """Resolve each selection to a unique editor suggestion before rendering."""
    if not isinstance(entries, list) or not entries:
        raise ServiceValidationError("Select at least one suggested policy entry.")
    metadata = ("section", "match_kind", "source_name", "source_entity_id", "source_manufacturer")
    allowed = {"key", "canonical_key", "value", "status", "reason", "source_bucket", "approval_context", *metadata}
    proposals = defaultdict(list)
    for row in suggestions:
        identity = _policy_entry_identity(row)
        if identity:
            proposals[identity].append(row)

    selected = []
    seen = set()
    for index, entry in enumerate(entries, start=1):
        identity = _policy_entry_identity(entry)
        if identity is None or identity in seen or len(proposals[identity]) != 1:
            raise ServiceValidationError(f"Policy selection {index} must match one distinct editor suggestion.")
        seen.add(identity)
        source = proposals[identity][0]
        if (source.get("status") != "suggested" or source.get("blocked") or source.get("blocked_reason")
                or entry.get("status", "suggested") != "suggested"):
            raise ServiceValidationError(f"Policy selection {index} is not available for approval.")
        # The panel adds queue context and converts absent labels to empty strings.
        # Always copy the approved entry's provenance from the editor.
        reason = source.get("reason") or "policy_editor_suggestion"
        changed = any(
            entry[field] not in (source.get(field), source.get(field) or "")
            for field in metadata if field in entry
        )
        if entry.keys() - allowed or changed or entry.get("reason", reason) != reason:
            raise ServiceValidationError(f"Policy selection {index} differs from its editor suggestion.")
        selected.append({
            "key": identity[0],
            "value": identity[1],
            "reason": reason,
            "name": source.get("source_name"),
            "entity_id": source.get("source_entity_id"),
            "manufacturer": source.get("source_manufacturer"),
        })
    return selected


def _build_approved_policy_plan_report(
    policy: dict[str, Any],
    read_errors: list[dict[str, Any]],
    selected_entries: Any,
    *,
    suggestions: list[Any],
    source_policy_editor_path: str,
    approval_note: str = "panel_selected_policy_entries",
) -> dict[str, Any]:
    """Render a policy plan from only the entries explicitly selected by the user."""
    entries = _selected_policy_entries(selected_entries, suggestions)
    report = render_ignore_policy_payload(
        policy,
        suggested_ignore_entries=entries,
        source_triage_path=source_policy_editor_path,
        read_errors=read_errors,
    )
    if not report["ok"] or report["counts"]["suggestions"] != len(entries):
        raise ServiceValidationError("Check the current policy and rebuild the editor before approving changes.")
    report["source_policy_editor_path"] = source_policy_editor_path
    report["approval_note"] = approval_note
    report["selected_entries_requested"] = len(selected_entries)
    report["selected_entries"] = entries
    report["counts"]["selected_entries"] = len(entries)
    report["counts"]["selection_warnings"] = 0
    return report


def _ignore_values(policy: dict[str, Any], *keys: str) -> set[str]:
    values: set[str] = set()
    for key in keys:
        raw = policy.get(key)
        if raw is None:
            continue
        if isinstance(raw, str):
            raw_values = [raw]
        elif isinstance(raw, list):
            raw_values = raw
        else:
            continue
        values.update(str(item).casefold() for item in raw_values if str(item))
    return values


def _homeless_ignore_reason(endpoint: dict[str, Any], policy: dict[str, Any]) -> str:
    entity_id = str(endpoint.get("entity_id") or "").casefold()
    name = str(endpoint.get("name") or endpoint.get("endpoint_name") or "").casefold()
    manufacturer = str(endpoint.get("manufacturer") or "").casefold()
    domain = _entity_domain(endpoint.get("entity_id")).casefold()

    if entity_id and entity_id in _ignore_values(policy, "homeless_entities", "ignored_entities"):
        return "entity_id_ignored"
    if name and name in _ignore_values(policy, "homeless_names", "ignored_names"):
        return "name_ignored"
    if manufacturer and manufacturer in _ignore_values(policy, "homeless_manufacturers", "ignored_manufacturers"):
        return "manufacturer_ignored"
    if domain and domain in _ignore_values(policy, "homeless_domains", "ignored_domains"):
        return "domain_ignored"
    return ""


def _upper_values(endpoint: dict[str, Any], key: str) -> set[str]:
    raw = endpoint.get(key)
    if isinstance(raw, str):
        return {raw.upper()} if raw else set()
    if isinstance(raw, list):
        return {str(item).upper() for item in raw if str(item)}
    return set()


def _external_room_policy_override(endpoint: dict[str, Any], policy: dict[str, Any]) -> tuple[str, str] | None:
    name = str(endpoint.get("name") or endpoint.get("endpoint_name") or "").casefold()
    manufacturer = str(endpoint.get("manufacturer") or "").casefold()
    categories = {item.casefold() for item in _upper_values(endpoint, "display_categories") | _upper_values(endpoint, "appliance_types")}
    capabilities = {str(item).casefold() for item in endpoint.get("capabilities") or [] if str(item)}

    review_names = _ignore_values(policy, "review_external_room_names", "external_room_review_names")
    allowed_names = _ignore_values(policy, "allowed_external_room_names", "external_room_allowed_names")
    review_manufacturers = _ignore_values(
        policy,
        "review_external_room_manufacturers",
        "external_room_review_manufacturers",
    )
    allowed_manufacturers = _ignore_values(
        policy,
        "allowed_external_room_manufacturers",
        "external_room_allowed_manufacturers",
    )
    review_categories = _ignore_values(policy, "review_external_room_categories", "external_room_review_categories")
    allowed_categories = _ignore_values(policy, "allowed_external_room_categories", "external_room_allowed_categories")
    review_capabilities = _ignore_values(
        policy,
        "review_external_room_capabilities",
        "external_room_review_capabilities",
    )
    allowed_capabilities = _ignore_values(
        policy,
        "allowed_external_room_capabilities",
        "external_room_allowed_capabilities",
    )

    if name and name in review_names:
        return "review", "external_endpoint_forced_to_review_by_name_policy"
    if name and name in allowed_names:
        return "allowed", "external_endpoint_allowed_by_name_policy"
    if manufacturer and manufacturer in review_manufacturers:
        return "review", "external_endpoint_forced_to_review_by_manufacturer_policy"
    if categories & review_categories:
        return "review", "external_endpoint_forced_to_review_by_category_policy"
    if capabilities & review_capabilities:
        return "review", "external_endpoint_forced_to_review_by_capability_policy"
    if manufacturer and manufacturer in allowed_manufacturers:
        return "allowed", "external_endpoint_allowed_by_manufacturer_policy"
    if categories & allowed_categories:
        return "allowed", "external_endpoint_allowed_by_category_policy"
    if capabilities & allowed_capabilities:
        return "allowed", "external_endpoint_allowed_by_capability_policy"
    return None


def _external_room_policy(endpoint: dict[str, Any], policy: dict[str, Any] | None = None) -> tuple[str, str]:
    """Classify non-HA room members for cleanup planning."""
    if policy:
        override = _external_room_policy_override(endpoint, policy)
        if override is not None:
            return override

    categories = _upper_values(endpoint, "display_categories") | _upper_values(endpoint, "appliance_types")
    capabilities = set(str(item) for item in endpoint.get("capabilities") or [] if str(item))

    room_control_categories = {
        "ACTIVITY_TRIGGER",
        "EXTERIOR_BLIND",
        "FAN",
        "INTERIOR_BLIND",
        "LIGHT",
        "OTHER",
        "SMARTLOCK",
        "SMARTPLUG",
        "SWITCH",
    }
    room_control_capabilities = {
        "Alexa.BrightnessController",
        "Alexa.ColorController",
        "Alexa.ColorTemperatureController",
        "Alexa.LockController",
        "Alexa.PowerController",
        "Alexa.PowerLevelController",
    }
    allowed_categories = {
        "ALEXA_VOICE_ENABLED",
        "CAMERA",
        "DOORBELL",
        "MICROWAVE",
        "SCENE_TRIGGER",
        "SPEAKER",
        "TEMPERATURE_SENSOR",
        "THERMOSTAT",
        "TV",
        "WASHER",
    }
    allowed_capabilities = {
        "Alexa.TemperatureSensor",
        "Alexa.ThermostatController",
    }

    if categories & room_control_categories:
        return "review", "external_endpoint_can_affect_room_voice_commands"
    if categories & allowed_categories or capabilities & allowed_capabilities:
        return "allowed", "external_endpoint_allowed_in_room_by_category"
    if capabilities & room_control_capabilities:
        return "review", "external_endpoint_can_affect_room_voice_commands"
    return "review", "unknown_external_endpoint_room_policy_requires_manual_confirmation"


def _yaml_string_set(value: Any) -> set[str]:
    return {item.casefold() for item in _yaml_string_list(value)}


def _yaml_display_categories(value: Any) -> set[str]:
    return {item.upper() for item in _yaml_string_list(value)}


def _audit_alexa_yaml_report(
    hass: HomeAssistant,
    yaml_payload: dict[str, Any],
    inventory: dict[str, Any],
    entity_registry: Any,
    device_registry: Any,
    area_registry: Any,
) -> dict[str, Any]:
    """Compare alexa.yaml Smart Home exposure config with HA state and Alexa inventory."""
    if isinstance(yaml_payload.get("smart_home"), dict):
        smart_home = yaml_payload["smart_home"]
        root_mode = "alexa_include_with_smart_home_key"
    elif any(key in yaml_payload for key in ("filter", "entity_config", "locale", "endpoint")):
        smart_home = yaml_payload
        root_mode = "smart_home_mapping"
    else:
        smart_home = {}
        root_mode = "missing_smart_home_mapping"

    filter_config = smart_home.get("filter") if isinstance(smart_home.get("filter"), dict) else {}
    entity_config = smart_home.get("entity_config") if isinstance(smart_home.get("entity_config"), dict) else {}

    include_entities = _yaml_string_list(filter_config.get("include_entities"))
    include_entity_set = set(include_entities)
    exclude_entities = _yaml_string_set(filter_config.get("exclude_entities"))
    include_domains = _yaml_string_set(filter_config.get("include_domains"))
    exclude_domains = _yaml_string_set(filter_config.get("exclude_domains"))

    endpoints_by_entity_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict) or endpoint.get("manufacturer") != "Home Assistant":
            continue
        entity_id = str(endpoint.get("entity_id") or "")
        if entity_id:
            endpoints_by_entity_id[entity_id].append(endpoint)

    rows: list[dict[str, Any]] = []
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    include_counts: dict[str, int] = defaultdict(int)
    for entity_id in include_entities:
        include_counts[entity_id] += 1

    def add_bucket(row: dict[str, Any], key: str) -> None:
        buckets[key].append(row)

    for entity_id in sorted(include_entity_set, key=str.casefold):
        domain = _entity_domain(entity_id)
        config = entity_config.get(entity_id) if isinstance(entity_config.get(entity_id), dict) else {}
        state = hass.states.get(entity_id)
        endpoints = endpoints_by_entity_id.get(entity_id, [])
        area_id, area_name, area_source = _ha_entity_area_detail(
            entity_id,
            entity_registry,
            device_registry,
            area_registry,
        )
        yaml_name = str(config.get("name") or "")
        yaml_categories = _yaml_display_categories(config.get("display_categories"))
        endpoint_names = sorted(
            {
                str(endpoint.get("name") or endpoint.get("endpoint_name") or endpoint.get("legacy_name") or "")
                for endpoint in endpoints
                if endpoint.get("name") or endpoint.get("endpoint_name") or endpoint.get("legacy_name")
            },
            key=str.casefold,
        )
        endpoint_categories = sorted(
            {category for endpoint in endpoints for category in _endpoint_categories(endpoint)},
            key=str.casefold,
        )

        issues: list[str] = []
        notes: list[str] = []
        if entity_id.casefold() in exclude_entities:
            issues.append("entity_included_and_excluded")
        if include_counts.get(entity_id, 0) > 1:
            issues.append("duplicate_include_entity")
        if not config:
            issues.append("entity_config_missing")
        if state is None:
            issues.append("ha_entity_missing")
        if not endpoints:
            issues.append("alexa_endpoint_missing")
        if yaml_name and endpoint_names and yaml_name not in endpoint_names:
            issues.append("alexa_name_mismatch")
        if yaml_categories and endpoint_categories and not yaml_categories.issubset(set(endpoint_categories)):
            issues.append("display_category_mismatch")
        if domain and domain.casefold() in exclude_domains:
            notes.append("domain_excluded_but_entity_explicitly_included")
        if domain and domain.casefold() in include_domains:
            notes.append("domain_included")

        row = {
            "entity_id": entity_id,
            "domain": domain or None,
            "status": "warning" if issues else "ok",
            "issues": issues,
            "notes": notes,
            "ha_name": state.attributes.get("friendly_name") if state is not None else None,
            "ha_state": state.state if state is not None else None,
            "ha_area_id": area_id,
            "ha_area": area_name,
            "ha_area_source": area_source,
            "yaml_name": yaml_name or None,
            "yaml_description": str(config.get("description") or "") or None,
            "yaml_display_categories": sorted(yaml_categories, key=str.casefold),
            "alexa_names": endpoint_names,
            "alexa_display_categories": endpoint_categories,
            "alexa_endpoint_count": len(endpoints),
            "alexa_endpoints": [public_endpoint(endpoint) for endpoint in endpoints],
        }
        rows.append(row)
        if not issues:
            add_bucket(row, "ok_entities")
        for issue in issues:
            add_bucket(row, issue)

    for entity_id in sorted(set(entity_config) - include_entity_set, key=str.casefold):
        domain = _entity_domain(entity_id)
        included_by_domain = domain.casefold() in include_domains if domain else False
        if included_by_domain:
            continue
        state = hass.states.get(entity_id)
        endpoints = endpoints_by_entity_id.get(entity_id, [])
        config = entity_config.get(entity_id) if isinstance(entity_config.get(entity_id), dict) else {}
        row = {
            "entity_id": entity_id,
            "domain": domain or None,
            "status": "warning",
            "issues": ["entity_config_not_in_include_entities"],
            "notes": [],
            "ha_name": state.attributes.get("friendly_name") if state is not None else None,
            "ha_state": state.state if state is not None else None,
            "yaml_name": str(config.get("name") or "") or None,
            "yaml_description": str(config.get("description") or "") or None,
            "yaml_display_categories": sorted(_yaml_display_categories(config.get("display_categories")), key=str.casefold),
            "alexa_names": sorted(
                {
                    str(endpoint.get("name") or endpoint.get("endpoint_name") or endpoint.get("legacy_name") or "")
                    for endpoint in endpoints
                    if endpoint.get("name") or endpoint.get("endpoint_name") or endpoint.get("legacy_name")
                },
                key=str.casefold,
            ),
            "alexa_endpoint_count": len(endpoints),
            "alexa_endpoints": [public_endpoint(endpoint) for endpoint in endpoints],
        }
        rows.append(row)
        add_bucket(row, "entity_config_orphans")

    counts = {
        "include_entities": len(include_entities),
        "unique_include_entities": len(include_entity_set),
        "exclude_entities": len(exclude_entities),
        "include_domains": len(include_domains),
        "exclude_domains": len(exclude_domains),
        "entity_config_entries": len(entity_config),
        "rows": len(rows),
        "ok": len(buckets["ok_entities"]),
        "warnings": len([row for row in rows if row.get("issues")]),
        "entity_config_missing": len(buckets["entity_config_missing"]),
        "entity_config_orphans": len(buckets["entity_config_orphans"]),
        "ha_entity_missing": len(buckets["ha_entity_missing"]),
        "alexa_endpoint_missing": len(buckets["alexa_endpoint_missing"]),
        "alexa_name_mismatch": len(buckets["alexa_name_mismatch"]),
        "display_category_mismatch": len(buckets["display_category_mismatch"]),
        "duplicate_include_entities": len(buckets["duplicate_include_entity"]),
        "excluded_included_entities": len(buckets["entity_included_and_excluded"]),
    }

    return {
        "root_mode": root_mode,
        "filter": {
            "include_entities": include_entities,
            "exclude_entities": sorted(exclude_entities),
            "include_domains": sorted(include_domains),
            "exclude_domains": sorted(exclude_domains),
        },
        "counts": counts,
        "rows": rows,
        "entity_config_missing": buckets["entity_config_missing"],
        "entity_config_orphans": buckets["entity_config_orphans"],
        "ha_entity_missing": buckets["ha_entity_missing"],
        "alexa_endpoint_missing": buckets["alexa_endpoint_missing"],
        "name_mismatches": buckets["alexa_name_mismatch"],
        "display_category_mismatches": buckets["display_category_mismatch"],
        "duplicate_include_entities": buckets["duplicate_include_entity"],
        "excluded_included_entities": buckets["entity_included_and_excluded"],
        "ok_entities": buckets["ok_entities"],
    }


def _build_alexa_yaml_plan_report(audit_report: dict[str, Any]) -> dict[str, Any]:
    """Build conservative YAML edit suggestions from an audit_alexa_yaml report."""
    return build_alexa_yaml_plan_payload(audit_report)


def _yaml_editor_report(audit_report: dict[str, Any], yaml_plan_report: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build report-only editor rows from Alexa YAML audit and plan reports."""
    yaml_plan_report = yaml_plan_report or {}
    action_rows: list[dict[str, Any]] = []
    actions_by_entity: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for bucket in ("safe_actions", "manual_review_actions", "blocked_actions"):
        for action in yaml_plan_report.get(bucket) or []:
            if not isinstance(action, dict):
                continue
            data = action.get("data") if isinstance(action.get("data"), dict) else {}
            entity_id = str(data.get("entity_id") or action.get("entity_id") or "")
            normalized = {
                "bucket": bucket,
                "service": action.get("service"),
                "entity_id": entity_id,
                "reason": action.get("reason") or action.get("review_reason") or action.get("blocked_reason"),
                "status": action.get("status") or bucket,
                "data": data,
            }
            action_rows.append(normalized)
            if entity_id:
                actions_by_entity[entity_id].append(normalized)

    rows: list[dict[str, Any]] = []
    status_counts: dict[str, int] = defaultdict(int)
    for source_row in audit_report.get("rows") or []:
        if not isinstance(source_row, dict):
            continue
        entity_id = str(source_row.get("entity_id") or "")
        issues = [str(item) for item in source_row.get("issues") or [] if str(item)]
        notes = [str(item) for item in source_row.get("notes") or [] if str(item)]
        action_count = len(actions_by_entity.get(entity_id, []))
        status = "needs_edit" if issues or action_count else "ok"
        if "ha_entity_missing" in issues:
            status = "missing_ha_entity"
        elif "entity_config_not_in_include_entities" in issues:
            status = "config_orphan"
        status_counts[status] += 1
        rows.append(
            {
                "status": status,
                "entity_id": entity_id,
                "domain": source_row.get("domain"),
                "ha_name": source_row.get("ha_name"),
                "ha_area": source_row.get("ha_area"),
                "yaml_name": source_row.get("yaml_name"),
                "yaml_description": source_row.get("yaml_description"),
                "yaml_display_categories": source_row.get("yaml_display_categories") or [],
                "alexa_names": source_row.get("alexa_names") or [],
                "alexa_endpoint_count": source_row.get("alexa_endpoint_count") or 0,
                "issues": issues,
                "notes": notes,
                "action_count": action_count,
                "actions": actions_by_entity.get(entity_id, []),
            }
        )

    counts = {
        "rows": len(rows),
        "ok": status_counts["ok"],
        "needs_edit": status_counts["needs_edit"],
        "missing_ha_entity": status_counts["missing_ha_entity"],
        "config_orphan": status_counts["config_orphan"],
        "actions": len(action_rows),
        "safe_actions": len(yaml_plan_report.get("safe_actions") or []),
        "manual_review_actions": len(yaml_plan_report.get("manual_review_actions") or []),
        "blocked_actions": len(yaml_plan_report.get("blocked_actions") or []),
    }
    return {
        "source_audit_path": audit_report.get("path"),
        "source_plan_path": yaml_plan_report.get("path"),
        "yaml_path": audit_report.get("yaml_path"),
        "root_mode": audit_report.get("root_mode"),
        "filter": audit_report.get("filter") if isinstance(audit_report.get("filter"), dict) else {},
        "counts": counts,
        "rows": sorted(rows, key=lambda row: str(row.get("entity_id") or "").casefold()),
        "action_rows": sorted(action_rows, key=lambda row: (str(row.get("entity_id") or ""), str(row.get("service") or ""))),
    }


def _build_semantic_yaml_plan_report(semantic_report: dict[str, Any]) -> dict[str, Any]:
    """Convert semantic device-model suggestions into guarded YAML plan buckets."""
    return build_semantic_yaml_plan_payload(semantic_report)


_APPROVABLE_YAML_ACTION_SERVICES = {
    "yaml_add_entity_config",
    "yaml_add_exclude_entity",
    "yaml_add_include_entity",
    "yaml_remove_entity_config",
    "yaml_remove_include_entity",
}


_YAML_CLEANUP_ACTION_SERVICES = {
    "yaml_remove_entity_config",
    "yaml_remove_include_entity",
}

_YAML_CLEANUP_REVIEW_DOMAINS = {"climate", "cover", "fan", "light", "lock", "switch"}


def _build_yaml_cleanup_plan_report(source_report: dict[str, Any]) -> dict[str, Any]:
    """Promote stale-entity YAML cleanup actions into an applyable plan."""
    return build_yaml_cleanup_plan_payload(source_report)


def _validated_yaml_actions(
    source_report: dict[str, Any], actions: Any, *, allow_review: bool
) -> list[dict[str, Any]]:
    """Resolve the whole selection before producing a report, diff or backup."""
    if not isinstance(actions, list) or not actions:
        raise ServiceValidationError("Select at least one YAML action from the source report.")

    def key(action: dict[str, Any]) -> str:
        # Compare all nested parameters, including their JSON types (True != 1).
        try:
            return json.dumps([action.get("service"), action.get("data")], sort_keys=True, allow_nan=False)
        except (TypeError, ValueError):
            raise ServiceValidationError("Invalid YAML action parameters.") from None

    proposals = defaultdict(list)
    for bucket, proposal in yaml_action_sources(source_report):
        proposals[key(proposal)].append((bucket, proposal))

    selected = []
    for index, action in enumerate(actions, 1):
        service = action.get("service") if isinstance(action, dict) else None
        if not isinstance(service, str) or service not in _APPROVABLE_YAML_ACTION_SERVICES:
            raise ServiceValidationError(f"YAML selection {index}: unsupported_yaml_action_for_approval")
        # Consume a unique match once. An ambiguous or mixed batch fails as a unit.
        matches = proposals.pop(key(action), [])
        if len(matches) != 1:
            raise ServiceValidationError(f"YAML selection {index} must match one distinct source action and all its parameters.")
        bucket, proposal = matches[0]
        if bucket == "blocked_actions" or yaml_action_blocked(proposal):
            raise ServiceValidationError(f"YAML selection {index} is blocked in the source report.")
        if bucket != "safe_actions" and not allow_review:
            raise ServiceValidationError(f"Approve YAML selection {index} before executing it.")
        data = proposal.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("entity_id"), str) or not data["entity_id"].strip():
            raise ServiceValidationError(f"YAML selection {index} has no target entity.")
        config = data.get("entity_config")
        if service == "yaml_add_entity_config" and (not isinstance(config, dict) or not config.get("name")):
            raise ServiceValidationError(f"YAML selection {index} lacks entity configuration metadata.")
        selected.append({**proposal, "source_bucket": bucket})
    return selected


def _build_approved_yaml_plan_report(
    source_report: dict[str, Any],
    raw_actions: Any,
    *,
    approval_note: str,
) -> dict[str, Any]:
    """Build a persistent YAML plan from explicitly selected yaml_* actions."""
    safe_actions: list[dict[str, Any]] = []
    approved_at = datetime.now().isoformat(timespec="seconds")
    actions = _validated_yaml_actions(source_report, raw_actions, allow_review=True)
    for action in actions:
        safe_actions.append({
            "service": action["service"],
            "section": action.get("section") or "approved_yaml_plan",
            "reason": action.get("reason"),
            "review_reason": action.get("review_reason"),
            "approved": True,
            "approved_at": approved_at,
            "approval_note": approval_note,
            "source_bucket": action.get("source_bucket"),
            "source_endpoint": action.get("source_endpoint") if isinstance(action.get("source_endpoint"), dict) else {},
            "data": action["data"],
        })

    return {
        "source_plan_path": source_report.get("path"),
        "source_yaml_path": source_report.get("source_yaml_path") or source_report.get("yaml_path"),
        "approval_note": approval_note,
        "counts": {
            "safe_actions": len(safe_actions),
            "manual_review_actions": 0,
            "blocked_actions": 0,
            "actions": len(safe_actions),
            "selected_actions": len(actions),
        },
        "safe_actions": safe_actions,
        "manual_review_actions": [],
        "blocked_actions": [],
    }


_DEFAULT_ALEXA_CATEGORY_BY_DOMAIN = {
    "binary_sensor": "CONTACT_SENSOR",
    "climate": "THERMOSTAT",
    "cover": "INTERIOR_BLIND",
    "fan": "FAN",
    "input_boolean": "SWITCH",
    "light": "LIGHT",
    "lock": "SMARTLOCK",
    "person": "CONTACT_SENSOR",
    "scene": "SCENE_TRIGGER",
    "script": "SCENE_TRIGGER",
    "sensor": "OTHER",
    "switch": "SWITCH",
}


def _first_text(*values: Any) -> str:
    for value in values:
        if isinstance(value, str) and value:
            return value
        if isinstance(value, (list, tuple)):
            for item in value:
                if isinstance(item, str) and item:
                    return item
    return ""


def _alexa_yaml_recommended_config(row: dict[str, Any]) -> dict[str, Any]:
    entity_id = str(row.get("entity_id") or "")
    domain = str(row.get("domain") or _entity_domain(entity_id) or "").casefold()
    name = _first_text(row.get("yaml_name"), row.get("alexa_names"), row.get("ha_name"), entity_id)
    categories = _yaml_string_list(row.get("yaml_display_categories")) or _yaml_string_list(row.get("alexa_display_categories"))
    if not categories and domain in _DEFAULT_ALEXA_CATEGORY_BY_DOMAIN:
        categories = [_DEFAULT_ALEXA_CATEGORY_BY_DOMAIN[domain]]

    config: dict[str, Any] = {"name": name}
    description = _first_text(row.get("yaml_description"))
    if description:
        config["description"] = description
    if categories:
        config["display_categories"] = categories[0].upper()
    return config


def _render_entity_config_yaml(entries: list[dict[str, Any]], *, include_header: bool = True) -> str:
    lines: list[str] = []
    entity_indent = "    " if include_header else "  "
    value_indent = "      " if include_header else "    "
    if include_header:
        lines.extend(["smart_home:", "  entity_config:"])
    else:
        lines.append("entity_config:")

    preferred_keys = ("name", "description", "display_categories")
    for entry in sorted(entries, key=lambda item: str(item.get("entity_id") or "").casefold()):
        entity_id = str(entry.get("entity_id") or "")
        config = entry.get("recommended_config") if isinstance(entry.get("recommended_config"), dict) else {}
        if not entity_id or not config:
            continue
        lines.append(f"{entity_indent}{entity_id}:")
        keys = [key for key in preferred_keys if key in config]
        keys.extend(sorted(key for key in config if key not in set(preferred_keys)))
        for key in keys:
            value = config.get(key)
            if value in (None, ""):
                continue
            lines.append(f"{value_indent}{key}: {_yaml_scalar_text(value)}")
    return "\n".join(lines) + "\n"


def _render_alexa_yaml_report(audit_report: dict[str, Any]) -> dict[str, Any]:
    """Render a conservative report-only Alexa YAML entity_config preview."""
    rows: list[dict[str, Any]] = []
    renderable_rows: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)

    for row in audit_report.get("rows", []):
        if not isinstance(row, dict):
            continue
        entity_id = str(row.get("entity_id") or "")
        if not entity_id:
            continue
        issues = {str(issue) for issue in row.get("issues") or []}
        recommended_config = _alexa_yaml_recommended_config(row)

        if "ha_entity_missing" in issues:
            status = "blocked"
            reason = "ha_entity_missing"
        elif "entity_config_not_in_include_entities" in issues:
            status = "review"
            reason = "entity_config_entry_not_explicitly_included"
        elif "entity_config_missing" in issues:
            status = "add"
            reason = "included_entity_missing_entity_config"
        elif {"alexa_name_mismatch", "display_category_mismatch"} & issues:
            status = "review"
            reason = "yaml_differs_from_alexa_inventory"
        elif "alexa_endpoint_missing" in issues:
            status = "review"
            reason = "entity_in_yaml_not_found_in_alexa_inventory"
        else:
            status = "keep"
            reason = "current_entity_config_ok"

        preview_row = {
            "entity_id": entity_id,
            "domain": row.get("domain"),
            "ha_area": row.get("ha_area"),
            "ha_name": row.get("ha_name"),
            "current_yaml_name": row.get("yaml_name"),
            "alexa_names": row.get("alexa_names") or [],
            "issues": sorted(issues, key=str.casefold),
            "status": status,
            "reason": reason,
            "recommended_config": recommended_config if status != "blocked" else None,
        }
        rows.append(preview_row)
        counts[status] += 1
        counts["rows"] += 1
        if status != "blocked" and "entity_config_not_in_include_entities" not in issues:
            renderable_rows.append(preview_row)

    rendered_yaml = _render_entity_config_yaml(renderable_rows, include_header=True)
    counts["rendered_entries"] = len(renderable_rows)
    counts["warnings"] = counts["add"] + counts["review"] + counts["blocked"]

    return {
        "source_audit_path": audit_report.get("path"),
        "source_yaml_path": audit_report.get("yaml_path"),
        "counts": dict(counts),
        "rows": rows,
        "rendered_yaml": rendered_yaml,
    }


def _semantic_policy_key(row: dict[str, Any], used_keys: set[str]) -> str:
    master_entity = str(row.get("master_entity") or "")
    base = master_entity.split(".", 1)[-1] if "." in master_entity else ""
    if not base:
        base = _slug_from_name(row.get("name")) or "semantic_device"
    key = _slug_from_name(base) or "semantic_device"
    candidate = key
    suffix = 2
    while candidate in used_keys:
        candidate = f"{key}_{suffix}"
        suffix += 1
    used_keys.add(candidate)
    return candidate


def _semantic_policy_display_name(row: dict[str, Any], master_entity: str) -> str:
    name = str(row.get("name") or "")
    if name and name != name.casefold():
        return name
    return _title_from_slug(name or master_entity.split(".", 1)[-1])


def _render_semantic_policy_report(semantic_report: dict[str, Any]) -> dict[str, Any]:
    """Render a report-only semantic_devices.yaml preview from a semantic model report."""
    rows: list[dict[str, Any]] = []
    rendered_devices: dict[str, dict[str, Any]] = {}
    used_keys: set[str] = set()
    counts: dict[str, int] = defaultdict(int)

    for source_row in semantic_report.get("rows", []):
        if not isinstance(source_row, dict):
            continue
        master_entity = str(source_row.get("master_entity") or "")
        if not master_entity:
            rows.append({"status": "blocked", "reason": "missing_master_entity"})
            counts["blocked"] += 1
            continue
        key = _semantic_policy_key(source_row, used_keys)
        entry: dict[str, Any] = {
            "name": _semantic_policy_display_name(source_row, master_entity),
            "master_entity": master_entity,
        }
        for field in ("power_entities", "feature_entities", "supported_features"):
            values = sorted(
                {str(value) for value in source_row.get(field) or [] if str(value)},
                key=str.casefold,
            )
            if values:
                entry[field] = values
        area = str(source_row.get("area") or "")
        if area:
            entry["area"] = area
        rendered_devices[key] = entry
        rows.append(
            {
                "status": "rendered",
                "key": key,
                "name": entry["name"],
                "master_entity": master_entity,
                "power_entities": entry.get("power_entities", []),
                "feature_entities": entry.get("feature_entities", []),
                "supported_features": entry.get("supported_features", []),
                "area": area,
                "source": source_row.get("source") or "",
                "source_path": source_row.get("source_path") or "",
            }
        )
        counts["rendered"] += 1

    payload = {"semantic_devices": rendered_devices}
    rendered_yaml = yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, default_flow_style=False)
    counts["rows"] = len(rows)
    counts["rendered_entries"] = len(rendered_devices)
    counts["warnings"] = counts["blocked"]
    return {
        "source_semantic_path": semantic_report.get("path"),
        "counts": dict(counts),
        "rows": rows,
        "rendered_yaml": rendered_yaml,
    }


VOICE_READY_SOURCES = (
    (SERVICE_START_DISCOVERY, "Discovery operation"),
    (SERVICE_CHECK_ALEXA_SESSION, "Alexa session"),
    (SERVICE_DIFF_INVENTORY, "Inventory drift"),
    (SERVICE_BUILD_POST_DISCOVERY_DRIFT, "Post-discovery drift"),
    (SERVICE_AUDIT_ALEXA_TO_HA, "Alexa to HA"),
    (SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR, "Room assignment"),
    (SERVICE_AUDIT_ALEXA_YAML, "Alexa YAML"),
    (SERVICE_BUILD_YAML_EDITOR, "YAML editor"),
    (SERVICE_BUILD_ALEXA_YAML_PLAN, "Alexa YAML plan"),
    (SERVICE_BUILD_YAML_CLEANUP_PLAN, "YAML cleanup plan"),
    (SERVICE_VALIDATE_POLICY, "Ignore policy"),
    (SERVICE_BUILD_POLICY_EDITOR, "Policy editor"),
    (SERVICE_VALIDATE_SEMANTIC_POLICY, "Semantic policy"),
    (SERVICE_BUILD_SEMANTIC_DEVICE_MODEL, "Semantic model"),
    (SERVICE_BUILD_MASTER_FEATURE_WIZARD, "Master wizard"),
    (SERVICE_BUILD_RENAME_ADVISOR, "Rename advisor"),
    (SERVICE_BUILD_VOICE_COMMAND_REPORT, "Voice commands"),
    (SERVICE_BUILD_HOMELESS_TRIAGE, "Homeless triage"),
)

INVENTORY_DIFF_COUNT_KEYS = (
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
)


def _voice_ready_row(
    rows: list[dict[str, Any]],
    *,
    source: str,
    source_file: str,
    severity: str,
    status: str,
    count: int,
    detail: str,
) -> None:
    if count <= 0:
        return
    rows.append(
        {
            "source": source,
            "source_file": source_file,
            "severity": severity,
            "status": status,
            "count": count,
            "detail": detail,
        }
    )


def _build_voice_ready_report(
    source_reports: dict[str, tuple[str, dict[str, Any]] | None],
    *, optional_unavailable_sources: tuple[str, ...] = (),
) -> dict[str, Any]:
    return build_diagnostic_findings(
        source_reports, VOICE_READY_SOURCES, optional_unavailable_sources=optional_unavailable_sources,
    )


def _build_attention_report(
    source_reports: dict[str, tuple[str, dict[str, Any]] | None],
    *, optional_unavailable_sources: tuple[str, ...] = (),
) -> dict[str, Any]:
    return build_attention_report_payload(
        source_reports, VOICE_READY_SOURCES, optional_unavailable_sources=optional_unavailable_sources,
    )


def _native_state_payloads(hass: HomeAssistant) -> dict[str, dict[str, Any]]:
    return {
        state.entity_id: {
            "state": state.state,
            "attributes": dict(state.attributes),
        }
        for state in hass.states.async_all()
    }


def _native_discovery_preview_report(hass: HomeAssistant, yaml_payload: dict[str, Any], *, yaml_path: str) -> dict[str, Any]:
    return native_discovery_preview_payload(
        yaml_payload,
        _native_state_payloads(hass),
        yaml_path=yaml_path,
    )


_NATIVE_STATE_ONLY_INTERFACES = {
    "Alexa",
    "Alexa.ContactSensor",
    "Alexa.EndpointHealth",
    "Alexa.MotionSensor",
    "Alexa.TemperatureSensor",
}


def _native_readiness_report(preview_report: dict[str, Any]) -> dict[str, Any]:
    """Build a report-only native bridge readiness summary from Discovery preview."""
    rows: list[dict[str, Any]] = []
    suggested_actions: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    interfaces: dict[str, dict[str, Any]] = {}
    blockers_by_reason: dict[str, int] = defaultdict(int)
    warnings_by_reason: dict[str, int] = defaultdict(int)

    for row in preview_report.get("rows") or []:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "")
        reason = str(row.get("reason") or "")
        entity_id = str(row.get("entity_id") or "")
        warnings = [str(item) for item in row.get("warnings") or [] if str(item)]
        if status == "blocked":
            blockers_by_reason[reason or "blocked"] += 1
            rows.append(
                {
                    "section": "data_blocker",
                    "status": "blocked",
                    "reason": reason or "blocked",
                    "entity_id": entity_id,
                    "name": row.get("name") or entity_id,
                    "detail": ", ".join(warnings),
                }
            )
            continue
        if status == "review":
            for warning in warnings or ["review"]:
                warnings_by_reason[warning] += 1
            rows.append(
                {
                    "section": "compatibility_review",
                    "status": "review",
                    "reason": reason or "review",
                    "entity_id": entity_id,
                    "name": row.get("name") or entity_id,
                    "detail": ", ".join(warnings),
                }
            )

        endpoint = row.get("endpoint") if isinstance(row.get("endpoint"), dict) else {}
        for capability in endpoint.get("capabilities") or []:
            if not isinstance(capability, dict):
                continue
            interface = str(capability.get("interface") or "")
            if not interface:
                continue
            entry = interfaces.setdefault(
                interface,
                {
                    "interface": interface,
                    "endpoint_count": 0,
                    "instances": set(),
                    "directives": set(NATIVE_DIRECTIVES_BY_INTERFACE.get(interface, ())),
                    "state_only": interface in _NATIVE_STATE_ONLY_INTERFACES,
                },
            )
            entry["endpoint_count"] += 1
            if capability.get("instance"):
                entry["instances"].add(str(capability.get("instance")))

    for reason, count in sorted(blockers_by_reason.items(), key=lambda item: item[0].casefold()):
        suggested_actions.append(
            {
                "service": "manual_fix_native_preview_blocker",
                "section": "native_readiness",
                "reason": reason,
                "review_reason": "native_preview_data_blocker",
                "data": {"reason": reason, "count": count},
            }
        )
    for reason, count in sorted(warnings_by_reason.items(), key=lambda item: item[0].casefold()):
        suggested_actions.append(
            {
                "service": "manual_review_native_capability_mapping",
                "section": "native_readiness",
                "reason": reason,
                "review_reason": "native_preview_compatibility_review",
                "data": {"reason": reason, "count": count},
            }
        )

    interface_rows: list[dict[str, Any]] = []
    directive_total = 0
    for interface in sorted(interfaces, key=str.casefold):
        entry = interfaces[interface]
        directives = sorted(entry["directives"], key=str.casefold)
        directive_total += len(directives)
        status = "state_only" if entry["state_only"] else "handler_needed"
        interface_row = {
            "section": "native_interface",
            "status": status,
            "interface": interface,
            "endpoint_count": entry["endpoint_count"],
            "instances": sorted(entry["instances"], key=str.casefold),
            "directives": directives,
            "detail": "state-only interface" if entry["state_only"] else "directive handler required",
        }
        interface_rows.append(interface_row)
        rows.append(interface_row)
        if directives:
            suggested_actions.append(
                {
                    "service": "manual_implement_native_directive_handler",
                    "section": "native_readiness",
                    "reason": "directive_handler_required",
                    "review_reason": "native_bridge_backend_work",
                    "data": {
                        "interface": interface,
                        "directives": directives,
                        "endpoint_count": entry["endpoint_count"],
                    },
                }
            )

    preview_counts = preview_report.get("counts") if isinstance(preview_report.get("counts"), dict) else {}
    counts.update(
        {
            "endpoints": int(preview_counts.get("endpoints") or 0),
            "ready": int(preview_counts.get("ready") or 0),
            "review": int(preview_counts.get("review") or 0),
            "blocked": int(preview_counts.get("blocked") or 0),
            "warnings": int(preview_counts.get("warnings") or 0),
            "interfaces": len(interfaces),
            "state_only_interfaces": sum(1 for item in interfaces.values() if item["state_only"]),
            "directive_interfaces": sum(1 for item in interfaces.values() if item["directives"]),
            "directive_handlers_todo": sum(1 for item in interfaces.values() if item["directives"]),
            "directives": directive_total,
            "suggested_actions": len(suggested_actions),
            "rows": len(rows),
        }
    )
    if counts["blocked"]:
        status = "blocked"
    elif counts["review"] or counts["warnings"]:
        status = "review"
    elif counts["endpoints"]:
        status = "ready"
    else:
        status = "empty"

    return {
        "status": status,
        "source_preview_path": preview_report.get("path"),
        "source_yaml_path": preview_report.get("source_yaml_path"),
        "counts": dict(counts),
        "interface_rows": interface_rows,
        "blockers_by_reason": dict(sorted(blockers_by_reason.items(), key=lambda item: item[0].casefold())),
        "warnings_by_reason": dict(sorted(warnings_by_reason.items(), key=lambda item: item[0].casefold())),
        "suggested_actions": suggested_actions,
        "rows": rows,
    }

def _native_directive_plan_report(preview_report: dict[str, Any]) -> dict[str, Any]:
    """Compatibility wrapper for the pure native bridge module."""
    return native_directive_plan_report(preview_report)


def _native_handler_fixture_report(directive_plan: dict[str, Any]) -> dict[str, Any]:
    """Compatibility wrapper for the pure native bridge module."""
    return native_handler_fixture_report(directive_plan)


def _native_state_report_preview(hass: HomeAssistant, preview_report: dict[str, Any]) -> dict[str, Any]:
    return native_state_report_preview_payload(preview_report, _native_state_payloads(hass))


def _homeless_triage_report(
    hass: HomeAssistant,
    inventory: dict[str, Any],
    entity_registry: Any,
    device_registry: Any,
    area_registry: Any,
    *,
    ignore_policy: dict[str, Any],
    include_external: bool,
) -> dict[str, Any]:
    """Classify roomless endpoints and suggest conservative cleanup actions."""
    grouped_endpoint_ids = {
        str(member.get("member_id") or "")
        for member in inventory.get("members", [])
        if isinstance(member, dict) and member.get("member_id")
    }
    room_groups = _groups_by_room_name(inventory.get("groups", []))
    room_by_id = {
        str(group["group_id"]): str(group.get("name") or "")
        for group in inventory.get("groups", [])
        if isinstance(group, dict) and group.get("group_id")
    }
    endpoints_by_id = {
        str(endpoint.get("endpoint_id") or ""): endpoint
        for endpoint in inventory.get("endpoints", [])
        if isinstance(endpoint, dict) and endpoint.get("endpoint_id")
    }
    covered_child_groups: dict[str, set[str]] = defaultdict(set)
    for member in inventory.get("members", []):
        if not isinstance(member, dict):
            continue
        endpoint = endpoints_by_id.get(str(member.get("member_id") or ""))
        group_name = room_by_id.get(str(member.get("group_id") or ""), "")
        if not endpoint or endpoint.get("manufacturer") != "Home Assistant" or not group_name:
            continue
        for child_entity_id in _ha_group_child_entities(
            hass, endpoint.get("entity_id"), entity_registry=entity_registry
        ):
            covered_child_groups[child_entity_id].add(group_name)

    rows: list[dict[str, Any]] = []
    suggested_ignore_entries: list[dict[str, Any]] = []
    action_counts: dict[str, int] = defaultdict(int)
    class_counts: dict[str, int] = defaultdict(int)

    helper_domains = {"script", "input_boolean", "input_button", "button"}
    sensor_domains = {"binary_sensor", "sensor"}

    for endpoint in sorted(inventory.get("endpoints", []), key=lambda row: str(row.get("name") or "").casefold()):
        if not isinstance(endpoint, dict):
            continue
        endpoint_id = str(endpoint.get("endpoint_id") or "")
        if endpoint_id and endpoint_id in grouped_endpoint_ids:
            continue

        manufacturer = str(endpoint.get("manufacturer") or "")
        if manufacturer != "Home Assistant" and not include_external:
            continue

        public = public_endpoint(endpoint)
        entity_id = str(endpoint.get("entity_id") or "")
        domain = _entity_domain(entity_id)
        ignore_reason = _homeless_ignore_reason(public, ignore_policy)
        area_id = area_name = area_source = None
        desired_room = None
        suggested_actions: list[dict[str, Any]] = []
        suggested_ignore = None
        covered_groups: list[str] = []

        if manufacturer == "Home Assistant" and entity_id:
            area_id, area_name, area_source = _ha_entity_area_detail(
                entity_id,
                entity_registry,
                device_registry,
                area_registry,
            )
            desired_room = _alexa_room_name_for_area(hass, area_name)
            covered_groups = sorted(covered_child_groups.get(entity_id, set()), key=str.casefold)

        destinations = room_groups.get(normalize_group_name(desired_room or ""), [])
        if ignore_reason:
            classification = "ignored"
            reason = ignore_reason
        elif manufacturer == "Home Assistant" and covered_groups:
            classification = "ignored"
            reason = "covered_by_ha_group_endpoint_in_alexa_room"
        elif manufacturer != "Home Assistant":
            classification = "external_roomless"
            reason = "external_endpoint_not_in_any_alexa_room"
        elif area_source == "entity_not_found" and hass.states.get(entity_id) is None:
            classification = "ha_entity_missing"
            reason = "entity_id_not_found_in_ha_states"
        elif domain in helper_domains:
            classification = "global_helper_review"
            reason = "helper_domain_is_often_intentionally_roomless"
            suggested_ignore = {"key": "homeless_entities", "value": entity_id}
        elif desired_room and not destinations:
            classification = "missing_alexa_room_for_area"
            reason = "desired_alexa_room_not_found"
        elif desired_room and (len(destinations) != 1 or not destinations[0].get("group_id")):
            classification = "ambiguous_alexa_room_for_area"
            reason = "desired_alexa_room_not_unique"
        elif desired_room:
            classification = "assign_to_room"
            reason = "ha_entity_has_area_but_alexa_endpoint_is_roomless"
            suggested_actions.append(
                {
                    "service": SERVICE_ADD_ENDPOINT_TO_GROUP,
                    "data": {
                        "group_name": destinations[0]["name"],
                        "entity_id": entity_id,
                        "manufacturer": manufacturer,
                    },
                    "status": "manual_review",
                    "reason": "assign_roomless_ha_endpoint_to_ha_area_room",
                }
            )
        elif domain in sensor_domains:
            classification = "sensor_without_area"
            reason = area_source or "sensor_has_no_ha_area"
        elif not entity_id:
            classification = "missing_entity_id"
            reason = "home_assistant_endpoint_without_entity_id"
        else:
            classification = "needs_area_or_ignore"
            reason = area_source or "ha_entity_has_no_area"

        if suggested_ignore:
            suggested_ignore_entries.append(
                {
                    "endpoint": public,
                    "key": suggested_ignore["key"],
                    "value": suggested_ignore["value"],
                    "reason": reason,
                }
            )

        row = {
            "classification": classification,
            "reason": reason,
            "endpoint": public,
            "name": public.get("name"),
            "entity_id": entity_id or None,
            "domain": domain or None,
            "manufacturer": manufacturer or None,
            "ha_area_id": area_id,
            "ha_area": area_name,
            "ha_area_source": area_source,
            "desired_alexa_room": desired_room,
            "covered_by_alexa_groups": covered_groups,
            "suggested_actions": suggested_actions,
            "suggested_ignore": suggested_ignore,
        }
        rows.append(row)
        class_counts[classification] += 1
        for action in suggested_actions:
            action_counts[str(action.get("service") or "unknown")] += 1

    return {
        "include_external": include_external,
        "ignore_policy": {
            "path": ignore_policy.get("path"),
            "exists": ignore_policy.get("exists", False),
        },
        "counts": {
            "rows": len(rows),
            "suggested_actions": sum(len(row.get("suggested_actions") or []) for row in rows),
            "suggested_ignore_entries": len(suggested_ignore_entries),
            "by_classification": dict(sorted(class_counts.items())),
            "by_action": dict(sorted(action_counts.items())),
        },
        "rows": rows,
        "suggested_ignore_entries": suggested_ignore_entries,
    }


def _diff_inventory_reports(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    return diff_inventory_reports(before, after)


def _inventory_drift_total(counts: dict[str, Any]) -> int:
    return sum(int(counts.get(key) or 0) for key in INVENTORY_DIFF_COUNT_KEYS)


def _build_post_discovery_drift_report(
    discovery_path: Path | None,
    discovery_report: dict[str, Any],
    diff_path: Path | None,
    diff_report: dict[str, Any],
) -> dict[str, Any]:
    counts = {
        "drift_total": 0,
        "needs_diff_after_discovery": 0,
        "discovery_failed": 0,
        "not_applicable": 0,
    }
    rows: list[dict[str, Any]] = []
    discovery_status = str(discovery_report.get("status") or "")
    discovery_execute = bool(discovery_report.get("execute", False))
    discovery_ok = discovery_report.get("ok") is True

    if discovery_path is None:
        counts["not_applicable"] = 1
        rows.append({"status": "no_discovery_report", "severity": "info", "detail": "No start_discovery report found."})
        return {"status": "not_applicable", "counts": counts, "rows": rows}

    if not discovery_execute or discovery_status == "DRY_RUN":
        counts["not_applicable"] = 1
        rows.append(
            {
                "status": "discovery_not_executed",
                "severity": "info",
                "discovery_path": str(discovery_path),
                "detail": "Latest discovery report is dry-run/report-only.",
            }
        )
        return {"status": "not_applicable", "counts": counts, "rows": rows}

    if not discovery_ok:
        counts["discovery_failed"] = 1
        rows.append(
            {
                "status": "discovery_failed",
                "severity": "critical",
                "discovery_path": str(discovery_path),
                "detail": "Latest executed discovery did not complete cleanly.",
            }
        )
        return {"status": "critical", "counts": counts, "rows": rows}

    if diff_path is None:
        counts["needs_diff_after_discovery"] = 1
        rows.append(
            {
                "status": "missing_post_discovery_diff",
                "severity": "warning",
                "discovery_path": str(discovery_path),
                "detail": "No inventory diff report found after executed discovery.",
            }
        )
        return {"status": "warning", "counts": counts, "rows": rows}

    if diff_path.stat().st_mtime < discovery_path.stat().st_mtime:
        counts["needs_diff_after_discovery"] = 1
        rows.append(
            {
                "status": "diff_before_discovery",
                "severity": "warning",
                "discovery_path": str(discovery_path),
                "diff_path": str(diff_path),
                "detail": "Latest inventory diff is older than latest executed discovery.",
            }
        )
        return {"status": "warning", "counts": counts, "rows": rows}

    drift_total = _inventory_drift_total(structural_diff_counts(diff_report))
    counts["drift_total"] = drift_total
    rows.append(
        {
            "status": "post_discovery_drift" if drift_total else "post_discovery_no_drift",
            "severity": "warning" if drift_total else "ok",
            "discovery_path": str(discovery_path),
            "diff_path": str(diff_path),
            "drift_total": drift_total,
            "detail": "Inventory drift after discovery." if drift_total else "No inventory drift after discovery.",
        }
    )
    return {"status": "warning" if drift_total else "ok", "counts": counts, "rows": rows}


def _public_inventory_snapshot(inventory: dict[str, Any]) -> dict[str, Any]:
    return {
        "generated_at": inventory.get("generated_at"),
        "counts": inventory.get("counts") or {},
        "query_status": inventory.get("query_status") or {},
        "endpoints": [public_endpoint(endpoint) for endpoint in inventory.get("endpoints", []) if isinstance(endpoint, dict)],
        "groups": [public_group(group) for group in inventory.get("groups", []) if isinstance(group, dict)],
        "members": [public_member(member) for member in inventory.get("members", []) if isinstance(member, dict)],
    }


def _inventory_change_report(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    public_before = _public_inventory_snapshot(before)
    public_after = _public_inventory_snapshot(after)
    return {
        "before_generated_at": before.get("generated_at"),
        "after_generated_at": after.get("generated_at"),
        "before_counts": before.get("counts") or {},
        "after_counts": after.get("counts") or {},
        "diff": _diff_inventory_reports(public_before, public_after),
    }


async def _fetch_inventory_before_execute(client: AlexaCloudClient, execute: bool) -> dict[str, Any] | None:
    if not execute:
        return None
    try:
        return await client.async_fetch_inventory()
    except Exception as err:  # noqa: BLE001
        return {"snapshot_error": str(err), "snapshot_stage": "before"}


async def _inventory_change_after_execute(
    client: AlexaCloudClient,
    before_inventory: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if before_inventory is None:
        return None
    if before_inventory.get("snapshot_error"):
        return {
            "error": before_inventory.get("snapshot_error"),
            "stage": before_inventory.get("snapshot_stage") or "before",
        }
    try:
        after_inventory = await client.async_fetch_inventory()
        return _inventory_change_report(before_inventory, after_inventory)
    except Exception as err:  # noqa: BLE001
        return {"error": str(err), "stage": "after"}


def _rooms_report_from_inventory(inventory: dict[str, Any]) -> dict[str, Any]:
    members_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for member in inventory.get("members", []):
        if isinstance(member, dict):
            members_by_group[str(member.get("group_id_masked") or member.get("group_name") or "")].append(public_member(member))

    groups = []
    duplicate_names: dict[str, int] = defaultdict(int)
    for group in inventory.get("groups", []):
        if not isinstance(group, dict):
            continue
        name = str(group.get("name") or "")
        duplicate_names[name.casefold()] += 1
        group_key = str(group.get("group_id_masked") or name)
        groups.append(
            {
                **public_group(group),
                "members": sorted(members_by_group.get(group_key, []), key=lambda row: str(row.get("member_name") or "").casefold()),
                "is_empty": not int(group.get("member_count") or 0) and not int(group.get("child_group_count") or 0),
                "can_delete_safely": not int(group.get("member_count") or 0) and not int(group.get("child_group_count") or 0),
            }
        )
    duplicate_group_names = sorted(
        name for name, count in duplicate_names.items() if name and count > 1
    )
    empty_groups = [group for group in groups if group["is_empty"]]
    return {
        "counts": {
            "groups": len(groups),
            "empty_groups": len(empty_groups),
            "duplicate_group_names": len(duplicate_group_names),
        },
        "groups": sorted(groups, key=lambda row: str(row.get("name") or "").casefold()),
        "empty_groups": empty_groups,
        "duplicate_group_names": duplicate_group_names,
    }


def _room_membership_editor_report(inventory: dict[str, Any]) -> dict[str, Any]:
    """Build a room/member matrix for visual membership editing."""
    endpoints_by_id = {
        str(endpoint.get("endpoint_id") or ""): endpoint
        for endpoint in inventory.get("endpoints", [])
        if isinstance(endpoint, dict) and endpoint.get("endpoint_id")
    }
    groups_by_key: dict[str, dict[str, Any]] = {}
    for group in inventory.get("groups", []):
        if not isinstance(group, dict):
            continue
        group_key = str(group.get("group_id_masked") or group.get("name") or "")
        groups_by_key[group_key] = group

    rows: list[dict[str, Any]] = []
    action_counts: dict[str, int] = defaultdict(int)
    manufacturer_counts: dict[str, int] = defaultdict(int)
    for member in inventory.get("members", []):
        if not isinstance(member, dict):
            continue
        group_key = str(member.get("group_id_masked") or member.get("group_name") or "")
        group = groups_by_key.get(group_key, {})
        endpoint = endpoints_by_id.get(str(member.get("member_id") or ""), {})
        manufacturer = str(endpoint.get("manufacturer") or member.get("manufacturer") or "")
        entity_id = str(endpoint.get("entity_id") or "")
        row = {
            "status": "member",
            "group_name": member.get("group_name"),
            "group": public_group(group) if group else {},
            "member_name": member.get("member_name"),
            "member": public_member(member),
            "endpoint": public_endpoint(endpoint) if endpoint else {},
            "entity_id": entity_id or None,
            "manufacturer": manufacturer or None,
            "can_remove": bool(member.get("group_name") and (entity_id or member.get("member_name"))),
            "suggested_actions": [],
        }
        if row["can_remove"]:
            row["suggested_actions"].append(
                {
                    "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                    "section": "room_membership_editor",
                    "reason": "remove_endpoint_from_room_membership",
                    "status": "manual_review",
                    "data": {
                        "group_name": member.get("group_name"),
                        "entity_id": entity_id,
                        "name": member.get("member_name"),
                        "manufacturer": manufacturer,
                    },
                }
            )
            action_counts[SERVICE_REMOVE_ENDPOINT_FROM_GROUP] += 1
        manufacturer_counts[manufacturer.casefold() or "unknown"] += 1
        rows.append(row)

    rows.sort(
        key=lambda row: (
            str(row.get("group_name") or "").casefold(),
            str(row.get("member_name") or "").casefold(),
        )
    )
    groups = _rooms_report_from_inventory(inventory)
    return {
        "counts": {
            "groups": groups["counts"]["groups"],
            "memberships": len(rows),
            "removable_memberships": sum(1 for row in rows if row.get("can_remove")),
            "empty_groups": groups["counts"]["empty_groups"],
            "duplicate_group_names": groups["counts"]["duplicate_group_names"],
            "actions_by_service": dict(sorted(action_counts.items())),
            "members_by_manufacturer": dict(sorted(manufacturer_counts.items())),
        },
        "groups": groups["groups"],
        "rows": rows,
    }


def _room_assignment_status(statuses: set[str]) -> str:
    if not statuses:
        return "unknown"
    priority = (
        "ha_entity_missing",
        "area_mismatch",
        "ha_area_missing",
        "unknown_member",
        "external_endpoint",
        "homeless",
        "external_endpoint_allowed",
        "skipped_domain",
        "ok",
    )
    for status in priority:
        if status in statuses:
            return status
    return sorted(statuses)[0]


def _room_assignment_editor_report(audit_report: dict[str, Any]) -> dict[str, Any]:
    """Build endpoint-centric room assignment rows from an Alexa-to-HA audit."""
    assignments: dict[str, dict[str, Any]] = {}

    def assignment_key(endpoint: dict[str, Any], fallback_name: str = "") -> str:
        return str(
            endpoint.get("entity_id")
            or endpoint.get("endpoint_id_masked")
            or endpoint.get("endpoint_id")
            or fallback_name
            or endpoint.get("name")
            or "unknown"
        )

    def ensure_assignment(endpoint: dict[str, Any], fallback_name: str = "") -> dict[str, Any]:
        key = assignment_key(endpoint, fallback_name)
        if key not in assignments:
            assignments[key] = {
                "key": key,
                "status": "unknown",
                "statuses": set(),
                "name": endpoint.get("name") or fallback_name,
                "entity_id": endpoint.get("entity_id"),
                "domain": _entity_domain(endpoint.get("entity_id")),
                "manufacturer": endpoint.get("manufacturer"),
                "display_categories": endpoint.get("display_categories") or [],
                "model": endpoint.get("model"),
                "endpoint": endpoint,
                "ha_area": "",
                "ha_area_source": "",
                "desired_alexa_room": "",
                "current_groups": set(),
                "reasons": set(),
                "suggested_actions": [],
                "rows": [],
            }
        return assignments[key]

    for row in audit_report.get("rows") or []:
        if not isinstance(row, dict):
            continue
        endpoint = row.get("endpoint") if isinstance(row.get("endpoint"), dict) else {}
        member = row.get("member") if isinstance(row.get("member"), dict) else {}
        assignment = ensure_assignment(endpoint, str(row.get("member_name") or member.get("member_name") or ""))
        status = str(row.get("status") or "unknown")
        assignment["statuses"].add(status)
        assignment["rows"].append(row)
        assignment["name"] = assignment.get("name") or endpoint.get("name") or row.get("member_name")
        assignment["entity_id"] = assignment.get("entity_id") or row.get("entity_id") or endpoint.get("entity_id")
        assignment["domain"] = assignment.get("domain") or row.get("domain") or _entity_domain(assignment.get("entity_id"))
        assignment["manufacturer"] = assignment.get("manufacturer") or row.get("manufacturer") or endpoint.get("manufacturer")
        assignment["ha_area"] = assignment.get("ha_area") or row.get("ha_area") or ""
        assignment["ha_area_source"] = assignment.get("ha_area_source") or row.get("ha_area_source") or ""
        assignment["desired_alexa_room"] = assignment.get("desired_alexa_room") or row.get("desired_alexa_room") or ""
        for group_name in row.get("all_alexa_groups") or []:
            if group_name:
                assignment["current_groups"].add(str(group_name))
        if row.get("group_name"):
            assignment["current_groups"].add(str(row.get("group_name")))
        if row.get("reason"):
            assignment["reasons"].add(str(row.get("reason")))
        for action in row.get("suggested_actions") or []:
            if not isinstance(action, dict):
                continue
            service = str(action.get("service") or "")
            if service not in {SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP}:
                continue
            assignment["suggested_actions"].append(
                _annotate_action(
                    {
                        "section": "room_assignment_editor",
                        "reason": row.get("reason"),
                        "review_reason": "room_assignment_change",
                        "service": service,
                        "data": action.get("data") or {},
                        "source_endpoint": endpoint,
                        "source_group": row.get("group") if isinstance(row.get("group"), dict) else {},
                    }
                )
            )

    for endpoint in audit_report.get("homeless_endpoints") or []:
        if not isinstance(endpoint, dict):
            continue
        assignment = ensure_assignment(endpoint)
        assignment["statuses"].add("homeless")
        assignment["reasons"].add("endpoint_has_no_alexa_room")

    for endpoint in audit_report.get("ignored_homeless_endpoints") or []:
        if not isinstance(endpoint, dict):
            continue
        assignment = ensure_assignment(endpoint)
        assignment["statuses"].add("ignored_homeless")
        if endpoint.get("ignored_reason"):
            assignment["reasons"].add(str(endpoint.get("ignored_reason")))

    rows: list[dict[str, Any]] = []
    status_counts: dict[str, int] = defaultdict(int)
    action_counts: dict[str, int] = defaultdict(int)
    for assignment in assignments.values():
        status = "ignored_homeless" if "ignored_homeless" in assignment["statuses"] else _room_assignment_status(assignment["statuses"])
        current_groups = sorted(assignment["current_groups"], key=str.casefold)
        actions = sorted(
            assignment["suggested_actions"],
            key=lambda action: (
                str(action.get("service") or ""),
                str((action.get("data") or {}).get("group_name") or "").casefold(),
            ),
        )
        for action in actions:
            action_counts[str(action.get("service") or "unknown")] += 1
        status_counts[status] += 1
        rows.append(
            {
                "status": status,
                "statuses": sorted(assignment["statuses"]),
                "name": assignment.get("name") or assignment.get("key"),
                "entity_id": assignment.get("entity_id"),
                "domain": assignment.get("domain"),
                "manufacturer": assignment.get("manufacturer"),
                "display_categories": assignment.get("display_categories") or [],
                "model": assignment.get("model"),
                "ha_area": assignment.get("ha_area") or "",
                "ha_area_source": assignment.get("ha_area_source") or "",
                "desired_alexa_room": assignment.get("desired_alexa_room") or "",
                "current_groups": current_groups,
                "current_group_count": len(current_groups),
                "reasons": sorted(assignment["reasons"]),
                "suggested_actions": actions,
                "endpoint": assignment.get("endpoint") or {},
                "source_rows": len(assignment["rows"]),
            }
        )

    return {
        "source_audit_path": audit_report.get("path"),
        "counts": {
            "rows": len(rows),
            "needs_action": sum(1 for row in rows if row["suggested_actions"]),
            "homeless": status_counts.get("homeless", 0),
            "ignored_homeless": status_counts.get("ignored_homeless", 0),
            "area_mismatch": status_counts.get("area_mismatch", 0),
            "ha_area_missing": status_counts.get("ha_area_missing", 0),
            "ha_entity_missing": status_counts.get("ha_entity_missing", 0),
            "external_review": status_counts.get("external_endpoint", 0),
            "actions_by_service": dict(sorted(action_counts.items())),
        },
        "status_counts": dict(sorted(status_counts.items())),
        "rows": sorted(
            rows,
            key=lambda row: (
                0 if row.get("suggested_actions") else 1,
                str(row.get("desired_alexa_room") or row.get("ha_area") or "").casefold(),
                str(row.get("name") or "").casefold(),
            ),
        ),
    }


def _normalize_device_name(name: Any) -> str:
    text = str(name or "").casefold()
    for token in ("luce ", "luci ", "lampadina ", "lampada ", "faretti ", "faretto "):
        text = text.replace(token, "")
    return " ".join(text.replace("_", " ").split())


_ENTITY_REF_RE = re.compile(
    r"\b(?:binary_sensor|button|climate|cover|fan|input_boolean|light|lock|number|select|sensor|script|switch)\."
    r"[A-Za-z0-9_]+\b"
)
_ENTITY_REF_SERVICE_OBJECTS = {
    "close_cover",
    "open_cover",
    "reload",
    "select_option",
    "set_value",
    "stop_cover",
    "toggle",
    "turn_off",
    "turn_on",
}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _walk_values(value: Any) -> list[Any]:
    values = [value]
    if isinstance(value, dict):
        for item in value.values():
            values.extend(_walk_values(item))
    elif isinstance(value, list):
        for item in value:
            values.extend(_walk_values(item))
    return values


def _entity_refs_from_value(value: Any) -> set[str]:
    refs: set[str] = set()
    for item in _walk_values(value):
        if isinstance(item, str):
            for match in _ENTITY_REF_RE.finditer(item):
                ref = match.group(0)
                object_id = ref.split(".", 1)[1]
                if object_id in _ENTITY_REF_SERVICE_OBJECTS:
                    continue
                refs.add(ref)
    return refs


def _entity_refs_for_keys(value: Any, keys: set[str]) -> set[str]:
    refs: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) in keys:
                refs.update(_entity_refs_from_value(item))
            refs.update(_entity_refs_for_keys(item, keys))
    elif isinstance(value, list):
        for item in value:
            refs.update(_entity_refs_for_keys(item, keys))
    return refs


def _script_services_from_value(value: Any) -> set[str]:
    services: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) == "service" and isinstance(item, str) and item.startswith("script."):
                services.add(item)
            services.update(_script_services_from_value(item))
    elif isinstance(value, list):
        for item in value:
            services.update(_script_services_from_value(item))
    return services


def _slug_from_name(value: Any) -> str:
    text = str(value or "").casefold()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def _template_light_master_entity(light_config: dict[str, Any]) -> str:
    default_entity_id = str(light_config.get("default_entity_id") or "")
    if default_entity_id:
        return default_entity_id
    slug = _slug_from_name(light_config.get("name"))
    return f"light.{slug}" if slug else ""


def _script_payload_by_service(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        f"script.{key}": value
        for key, value in payload.items()
        if isinstance(value, dict) and isinstance(key, str)
    }


def _load_optional_yaml_mapping(path: Path, *, label: str) -> tuple[dict[str, Any], str | None]:
    if not path.exists():
        return {}, f"{label} not found: {path}"
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as err:  # noqa: BLE001
        return {}, f"{label} parse failed: {err}"
    if payload is None:
        return {}, None
    if not isinstance(payload, dict):
        return {}, f"{label} must contain a mapping: {path}"
    return payload, None


def _semantic_models_from_package_payload(
    payload: dict[str, Any],
    *,
    source_path: str,
    scripts_by_service: dict[str, Any],
) -> list[dict[str, Any]]:
    models: list[dict[str, Any]] = []
    for template_block in _as_list(payload.get("template")):
        if not isinstance(template_block, dict):
            continue
        for light_config in _as_list(template_block.get("light")):
            if not isinstance(light_config, dict):
                continue
            unique_id = str(light_config.get("unique_id") or "")
            name = str(light_config.get("name") or "")
            master_entity = _template_light_master_entity(light_config)
            if not master_entity:
                continue

            script_services = _script_services_from_value(light_config)
            script_payloads = [scripts_by_service[service] for service in sorted(script_services) if service in scripts_by_service]
            direct_refs = _entity_refs_from_value(light_config)
            script_refs = {ref for payload_item in script_payloads for ref in _entity_refs_from_value(payload_item)}
            all_refs = (direct_refs | script_refs) - {master_entity}
            explicit_power = _entity_refs_for_keys(light_config, {"power_entity"})
            explicit_feature = _entity_refs_for_keys(light_config, {"bulb_entity", "feature_entity", "color_entity", "cct_entity"})
            explicit_power.update(
                ref
                for payload_item in script_payloads
                for ref in _entity_refs_for_keys(payload_item, {"power_entity"})
            )
            explicit_feature.update(
                ref
                for payload_item in script_payloads
                for ref in _entity_refs_for_keys(payload_item, {"bulb_entity", "feature_entity", "color_entity", "cct_entity"})
            )

            switch_refs = {ref for ref in all_refs if ref.startswith("switch.")}
            shelly_light_refs = {
                ref for ref in all_refs if ref.startswith("light.") and "shelly" in ref.casefold()
            }
            power_entities = sorted(explicit_power | switch_refs | shelly_light_refs, key=str.casefold)
            feature_entities = sorted(
                (
                    explicit_feature
                    | {
                        ref
                        for ref in all_refs
                        if ref.startswith("light.")
                        and ref != master_entity
                        and ref not in shelly_light_refs
                    }
                )
                - set(power_entities),
                key=str.casefold,
            )

            supported_features = []
            if "level" in light_config or "set_level" in light_config:
                supported_features.append("brightness")
            if "temperature" in light_config or "set_temperature" in light_config:
                supported_features.append("color_temperature")
            if any(key in light_config for key in ("hs", "rgb", "xy", "set_hs", "set_rgb", "set_xy")):
                supported_features.append("color")

            if not (power_entities or feature_entities or unique_id.endswith("_master") or "master" in unique_id):
                continue

            models.append(
                {
                    "source": "template_light_package",
                    "source_path": source_path,
                    "name": name,
                    "unique_id": unique_id or None,
                    "master_entity": master_entity,
                    "power_entities": power_entities,
                    "feature_entities": feature_entities,
                    "script_services": sorted(script_services, key=str.casefold),
                    "supported_features": sorted(set(supported_features), key=str.casefold),
                }
            )
    return models


def _semantic_policy_entries(payload: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    raw_devices = payload.get("semantic_devices", payload.get("devices", []))
    if isinstance(raw_devices, dict):
        return [
            (str(key), value)
            for key, value in raw_devices.items()
            if isinstance(value, dict)
        ]
    return [
        (str(index), value)
        for index, value in enumerate(_as_list(raw_devices))
        if isinstance(value, dict)
    ]


def _semantic_models_from_policy_payload(payload: dict[str, Any], *, source_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    models: list[dict[str, Any]] = []
    errors: list[str] = []
    for entry_key, entry in _semantic_policy_entries(payload):
        master_entity = str(entry.get("master_entity") or entry.get("entity_id") or "")
        if not master_entity:
            errors.append(f"Semantic policy {source_path} entry {entry_key} missing master_entity")
            continue
        if not master_entity.startswith("light."):
            errors.append(f"Semantic policy {source_path} entry {entry_key} master_entity must be a light: {master_entity}")
            continue

        power_entities = sorted(
            set(_yaml_string_list(entry.get("power_entities") or entry.get("power_entity"))),
            key=str.casefold,
        )
        feature_entities = sorted(
            set(_yaml_string_list(entry.get("feature_entities") or entry.get("feature_entity") or entry.get("bulb_entity"))),
            key=str.casefold,
        )
        supported_features = sorted(
            {
                str(feature).strip().casefold()
                for feature in _yaml_string_list(entry.get("supported_features") or entry.get("features"))
                if str(feature).strip()
            },
            key=str.casefold,
        )
        models.append(
            {
                "source": "semantic_policy",
                "source_path": source_path,
                "name": str(entry.get("name") or _title_from_slug(master_entity.split(".", 1)[-1])),
                "area": str(entry.get("area") or ""),
                "unique_id": str(entry.get("unique_id") or entry_key) or None,
                "master_entity": master_entity,
                "power_entities": power_entities,
                "feature_entities": feature_entities,
                "script_services": [],
                "supported_features": supported_features,
                "policy_note": str(entry.get("note") or ""),
            }
        )
    return models, errors


def _semantic_policy_shape_errors(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if "semantic_devices" not in payload and "devices" not in payload:
        if payload:
            return [
                {
                    "status": "missing_semantic_devices_key",
                    "message": "Expected top-level semantic_devices mapping or devices list.",
                }
            ]
        return []
    raw_devices = payload.get("semantic_devices", payload.get("devices"))
    if raw_devices in (None, ""):
        return []
    if isinstance(raw_devices, dict):
        return [
            {
                "status": "invalid_entry_type",
                "entry_key": str(key),
                "expected": "mapping",
                "actual": type(value).__name__,
            }
            for key, value in raw_devices.items()
            if not isinstance(value, dict)
        ]
    if isinstance(raw_devices, list):
        return [
            {
                "status": "invalid_entry_type",
                "entry_key": str(index),
                "expected": "mapping",
                "actual": type(value).__name__,
            }
            for index, value in enumerate(raw_devices)
            if not isinstance(value, dict)
        ]
    return [
        {
            "status": "invalid_semantic_devices_type",
            "expected": "mapping_or_list",
            "actual": type(raw_devices).__name__,
        }
    ]


def _semantic_policy_validation_report(config_path: Path, raw_path: Any = None) -> dict[str, Any]:
    try:
        path = _config_child_path(
            config_path,
            raw_path,
            default_name="alexa_surface_manager/semantic_devices.yaml",
            label="Semantic policy YAML",
        )
    except HomeAssistantError as err:
        errors = [{"status": "invalid_path", "message": str(err)}]
        return {
            "policy": {"path": "", "exists": False},
            "ok": False,
            "counts": {"policy_exists": 0, "rows": 0, "ok": 0, "warnings": 0, "errors": len(errors)},
            "rows": [],
            "errors": errors,
            "warnings": [],
        }

    if not path.exists():
        return {
            "policy": {"path": str(path), "exists": False},
            "ok": True,
            "counts": {"policy_exists": 0, "rows": 0, "ok": 0, "warnings": 0, "errors": 0},
            "rows": [],
            "errors": [],
            "warnings": [],
        }

    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as err:
        errors = [{"status": "read_error", "message": str(err)}]
        return {
            "policy": {"path": str(path), "exists": True},
            "ok": False,
            "counts": {"policy_exists": 1, "rows": 0, "ok": 0, "warnings": 0, "errors": len(errors)},
            "rows": [],
            "errors": errors,
            "warnings": [],
        }
    except yaml.YAMLError as err:
        errors = [{"status": "yaml_error", "message": str(err)}]
        return {
            "policy": {"path": str(path), "exists": True},
            "ok": False,
            "counts": {"policy_exists": 1, "rows": 0, "ok": 0, "warnings": 0, "errors": len(errors)},
            "rows": [],
            "errors": errors,
            "warnings": [],
        }

    if not isinstance(payload, dict):
        errors = [{"status": "invalid_root", "message": "semantic policy must contain a YAML mapping"}]
        return {
            "policy": {"path": str(path), "exists": True},
            "ok": False,
            "counts": {"policy_exists": 1, "rows": 0, "ok": 0, "warnings": 0, "errors": len(errors)},
            "rows": [],
            "errors": errors,
            "warnings": [],
        }

    errors = _semantic_policy_shape_errors(payload)
    models, parser_errors = _semantic_models_from_policy_payload(payload, source_path=str(path))
    errors.extend({"status": "invalid_entry", "message": message} for message in parser_errors)

    master_counts: dict[str, int] = defaultdict(int)
    for model in models:
        master_counts[str(model.get("master_entity") or "")] += 1
    duplicate_masters = {
        master_entity
        for master_entity, count in master_counts.items()
        if master_entity and count > 1
    }
    rows = []
    warnings = []
    for model in sorted(models, key=lambda row: str(row.get("master_entity") or "").casefold()):
        issues = []
        master_entity = str(model.get("master_entity") or "")
        if master_entity in duplicate_masters:
            issues.append("duplicate_master_entity")
        if not model.get("power_entities"):
            issues.append("missing_power_entities")
        if not model.get("feature_entities"):
            issues.append("missing_feature_entities")
        if not model.get("supported_features"):
            issues.append("missing_supported_features")
        row = {
            "status": "warning" if issues else "ok",
            "name": model.get("name") or _title_from_slug(master_entity.split(".", 1)[-1]),
            "master_entity": master_entity,
            "power_entities": model.get("power_entities") or [],
            "feature_entities": model.get("feature_entities") or [],
            "supported_features": model.get("supported_features") or [],
            "area": model.get("area") or "",
            "source_path": str(path),
            "policy_note": model.get("policy_note") or "",
            "issues": issues,
        }
        rows.append(row)
        for issue in issues:
            warnings.append({"status": issue, "master_entity": master_entity, "message": issue})

    ok_count = sum(1 for row in rows if row["status"] == "ok")
    warning_count = len(warnings)
    counts = {
        "policy_exists": 1,
        "rows": len(rows),
        "semantic_devices": len(rows),
        "ok": ok_count,
        "warnings": warning_count,
        "errors": len(errors),
    }
    return {
        "policy": {"path": str(path), "exists": True},
        "ok": not errors,
        "counts": counts,
        "rows": rows,
        "errors": errors,
        "warnings": warnings,
    }


def _dedupe_semantic_models(models: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    by_master: dict[str, dict[str, Any]] = {}
    duplicate_notes: list[str] = []
    for model in models:
        master_entity = str(model.get("master_entity") or "")
        if not master_entity:
            continue
        if master_entity in by_master:
            duplicate_notes.append(
                "Semantic model duplicate master_entity "
                f"{master_entity}: {by_master[master_entity].get('source')} overridden by {model.get('source')}"
            )
        by_master[master_entity] = model
    return list(by_master.values()), duplicate_notes


def _memberships_for_endpoint(endpoint: dict[str, Any], members_by_endpoint_id: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    endpoint_id = str(endpoint.get("endpoint_id") or "")
    return sorted(
        [public_member(member) for member in members_by_endpoint_id.get(endpoint_id, [])],
        key=lambda row: (
            str(row.get("group_name") or "").casefold(),
            str(row.get("member_name") or "").casefold(),
        ),
    )


def _endpoint_for_entity(entity_id: str, endpoints_by_entity_id: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    endpoints = endpoints_by_entity_id.get(entity_id) or []
    return endpoints[0] if endpoints else None


def _endpoint_capability_set(endpoint: dict[str, Any] | None) -> set[str]:
    if not endpoint:
        return set()
    return {str(capability) for capability in endpoint.get("capabilities", [])}


def _semantic_device_model_report(
    hass: HomeAssistant,
    inventory: dict[str, Any],
    yaml_payload: dict[str, Any],
    package_payloads: list[tuple[str, dict[str, Any]]],
    policy_payload: dict[str, Any],
    policy_path: str | None,
    scripts_payload: dict[str, Any],
    read_errors: list[str],
) -> dict[str, Any]:
    """Build the HA semantic model for Shelly-powered smart lights and Alexa exposure rules."""
    return build_semantic_device_model_payload(
        inventory,
        yaml_payload,
        package_payloads,
        policy_payload,
        policy_path,
        scripts_payload,
        read_errors,
        state_lookup=hass.states.get,
    )


def _complex_device_policy_report(inventory: dict[str, Any]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    by_normalized_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    members_by_endpoint_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for member in inventory.get("members", []):
        if isinstance(member, dict) and member.get("member_id"):
            members_by_endpoint_id[str(member["member_id"])].append(member)

    for endpoint in inventory.get("endpoints", []):
        if isinstance(endpoint, dict):
            by_normalized_name[_normalize_device_name(endpoint.get("name"))].append(endpoint)

    def endpoint_memberships(endpoint: dict[str, Any]) -> list[dict[str, Any]]:
        endpoint_id = endpoint.get("endpoint_id")
        if not endpoint_id:
            return []
        return sorted(
            [public_member(member) for member in members_by_endpoint_id.get(str(endpoint_id), [])],
            key=lambda row: (
                str(row.get("group_name") or "").casefold(),
                str(row.get("member_name") or "").casefold(),
            ),
        )

    for normalized_name, endpoints in sorted(by_normalized_name.items()):
        if not normalized_name or len(endpoints) < 2:
            continue
        ha_rows = [endpoint for endpoint in endpoints if endpoint.get("manufacturer") == "Home Assistant"]
        external_rows = [endpoint for endpoint in endpoints if endpoint.get("manufacturer") != "Home Assistant"]
        if not ha_rows or not external_rows:
            continue
        external_memberships = [
            {
                "endpoint": public_endpoint(external),
                "memberships": endpoint_memberships(external),
            }
            for external in external_rows
        ]
        suggested_actions = [
            {
                "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                "data": {
                    "group_name": membership.get("group_name"),
                    "name": external.get("name"),
                    "manufacturer": external.get("manufacturer"),
                },
                "status": "manual_review",
                "reason": "remove_external_duplicate_from_real_room",
            }
            for external in external_rows
            for membership in endpoint_memberships(external)
            if membership.get("group_name")
        ]
        rows.append(
            {
                "normalized_name": normalized_name,
                "reason": "same_logical_name_exposed_by_home_assistant_and_external_skill",
                "home_assistant_endpoints": [public_endpoint(endpoint) for endpoint in ha_rows],
                "external_endpoints": [public_endpoint(endpoint) for endpoint in external_rows],
                "external_room_memberships": external_memberships,
                "recommended_policy": "keep_home_assistant_wrapper_in_rooms_remove_external_skill_endpoint_from_real_rooms",
                "suggested_actions": suggested_actions,
            }
        )

    color_like = []
    color_policy_rows = []
    color_by_manufacturer: dict[str, int] = defaultdict(int)
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict):
            continue
        capabilities = {str(capability) for capability in endpoint.get("capabilities", [])}
        categories = {str(category) for category in endpoint.get("display_categories", [])}
        if "LIGHT" in categories and any("Color" in capability for capability in capabilities):
            public = public_endpoint(endpoint)
            color_like.append(public)
            manufacturer = str(endpoint.get("manufacturer") or "unknown")
            color_by_manufacturer[manufacturer] += 1
            color_policy_rows.append(
                {
                    "endpoint": public,
                    "manufacturer": manufacturer,
                    "policy": "preferred_voice_wrapper"
                    if manufacturer == "Home Assistant"
                    else "external_color_endpoint_keep_out_of_real_rooms_when_wrapped_by_ha",
                    "risk": "low" if manufacturer == "Home Assistant" else "medium",
                    "reason": "ha_controls_voice_surface"
                    if manufacturer == "Home Assistant"
                    else "external_color_or_cct_endpoint_can_conflict_with_shelly_master_or_ha_wrapper",
                }
            )

    return {
        "counts": {
            "duplicate_logical_devices": len(rows),
            "color_capable_lights": len(color_like),
            "external_color_capable_lights": sum(
                1 for row in color_policy_rows if row.get("manufacturer") != "Home Assistant"
            ),
            "home_assistant_color_capable_lights": sum(
                1 for row in color_policy_rows if row.get("manufacturer") == "Home Assistant"
            ),
        },
        "duplicate_logical_devices": rows,
        "color_capable_lights": sorted(color_like, key=lambda row: str(row.get("name") or "").casefold()),
        "color_capable_policy": sorted(
            color_policy_rows,
            key=lambda row: (
                str(row.get("policy") or "").casefold(),
                str((row.get("endpoint") or {}).get("name") or "").casefold(),
            ),
        ),
        "color_capable_by_manufacturer": dict(sorted(color_by_manufacturer.items())),
        "policies": [
            "Expose one Alexa-controllable endpoint per logical lamp/group.",
            "Prefer the Home Assistant wrapper when HA controls master power plus color/CCT.",
            "Keep vendor/Matter/Tuya endpoints out of real Alexa rooms when they duplicate a HA wrapper.",
            "Do not delete external endpoints automatically; remove them from rooms first and verify voice behavior.",
        ],
    }


def _voice_surface_report(inventory: dict[str, Any], *, domains: set[str], include_external: bool) -> dict[str, Any]:
    """Build the Alexa voice-control surface by room and endpoint."""
    room_by_id = {
        str(group["group_id"]): str(group.get("name") or "")
        for group in inventory.get("groups", [])
        if isinstance(group, dict) and group.get("group_id")
    }
    memberships_by_endpoint: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for member in inventory.get("members", []):
        if isinstance(member, dict) and member.get("member_id"):
            memberships_by_endpoint[str(member["member_id"])].append(member)

    rows: list[dict[str, Any]] = []
    homeless: list[dict[str, Any]] = []
    domain_counts: dict[str, int] = defaultdict(int)
    room_counts: dict[str, int] = defaultdict(int)
    manufacturer_counts: dict[str, int] = defaultdict(int)
    source_counts: dict[str, int] = defaultdict(int)

    for endpoint in sorted(inventory.get("endpoints", []), key=lambda row: str(row.get("name") or "").casefold()):
        if not isinstance(endpoint, dict):
            continue
        entity_id = endpoint.get("entity_id")
        manufacturer = str(endpoint.get("manufacturer") or "unknown")
        source = "home_assistant" if manufacturer == "Home Assistant" else "external"
        domain = (_entity_domain(entity_id) or "unknown") if source == "home_assistant" else "external"
        if source == "home_assistant" and domains and domain not in domains:
            continue
        if source == "external" and not include_external:
            continue

        memberships = memberships_by_endpoint.get(str(endpoint.get("endpoint_id") or ""), [])
        if not memberships:
            homeless.append(
                {
                    "endpoint": public_endpoint(endpoint),
                    "domain": domain,
                    "source": source,
                    "manufacturer": manufacturer,
                    "reason": "not_in_any_alexa_room",
                }
            )
            continue

        for member in sorted(memberships, key=lambda row: str(row.get("group_name") or "").casefold()):
            room = room_by_id.get(str(member.get("group_id") or "")) or str(member.get("group_name") or "")
            row = {
                "room": room,
                "endpoint": public_endpoint(endpoint),
                "member": public_member(member),
                "name": endpoint.get("name") or member.get("member_name"),
                "entity_id": entity_id,
                "domain": domain,
                "source": source,
                "manufacturer": manufacturer,
                "display_categories": endpoint.get("display_categories") or member.get("display_categories") or [],
                "capabilities": endpoint.get("capabilities") or [],
            }
            rows.append(row)
            domain_counts[domain] += 1
            room_counts[room] += 1
            manufacturer_counts[manufacturer] += 1
            source_counts[source] += 1

    rooms = [
        {"room": room, "member_count": count}
        for room, count in sorted(room_counts.items(), key=lambda item: item[0].casefold())
    ]
    return {
        "domains": sorted(domains),
        "include_external": include_external,
        "counts": {
            "rows": len(rows),
            "rooms": len(room_counts),
            "homeless_endpoints": len(homeless),
            "by_domain": dict(sorted(domain_counts.items())),
            "by_source": dict(sorted(source_counts.items())),
            "by_manufacturer": dict(sorted(manufacturer_counts.items())),
        },
        "rooms": rooms,
        "rows": sorted(
            rows,
            key=lambda row: (
                str(row.get("room") or "").casefold(),
                str(row.get("domain") or "").casefold(),
                str(row.get("name") or "").casefold(),
            ),
        ),
        "homeless_endpoints": sorted(homeless, key=lambda row: str((row.get("endpoint") or {}).get("name") or "").casefold()),
    }


def _endpoint_domain(endpoint: dict[str, Any]) -> str:
    return _entity_domain(endpoint.get("entity_id")) or "external"


def _endpoint_categories(endpoint: dict[str, Any]) -> set[str]:
    return {str(category).upper() for category in endpoint.get("display_categories") or []}


def _endpoint_capabilities(endpoint: dict[str, Any]) -> set[str]:
    return {str(capability) for capability in endpoint.get("capabilities") or []}


def _has_capability(endpoint: dict[str, Any], capability: str) -> bool:
    return capability in _endpoint_capabilities(endpoint)


def _is_light_voice_target(endpoint: dict[str, Any]) -> bool:
    return _endpoint_domain(endpoint) == "light" or "LIGHT" in _endpoint_categories(endpoint)


def _is_cover_voice_target(endpoint: dict[str, Any]) -> bool:
    categories = _endpoint_categories(endpoint)
    return _endpoint_domain(endpoint) == "cover" or bool(categories & {"INTERIOR_BLIND", "EXTERIOR_BLIND"})


def _is_power_voice_target(endpoint: dict[str, Any]) -> bool:
    domain = _endpoint_domain(endpoint)
    if domain in {"binary_sensor", "sensor"}:
        return False
    return _has_capability(endpoint, "Alexa.PowerController")


def _voice_command_matches(endpoint: dict[str, Any], command: str) -> bool:
    if command == "lights_power":
        return _is_light_voice_target(endpoint) and _is_power_voice_target(endpoint)
    if command == "room_power":
        return _is_power_voice_target(endpoint) and _endpoint_domain(endpoint) in {"light", "switch", "fan", "external"}
    if command == "covers":
        return _is_cover_voice_target(endpoint) and bool(
            _endpoint_capabilities(endpoint) & {"Alexa.RangeController", "Alexa.ModeController"}
        )
    if command == "color":
        return _is_light_voice_target(endpoint) and _has_capability(endpoint, "Alexa.ColorController")
    if command == "color_temperature":
        return _is_light_voice_target(endpoint) and _has_capability(endpoint, "Alexa.ColorTemperatureController")
    return False


def _voice_command_phrase(command: str, room: str) -> str:
    phrases = {
        "lights_power": f"accendi/spegni luci {room}",
        "room_power": f"accendi/spegni {room}",
        "covers": f"apri/chiudi tapparelle {room}",
        "color": f"cambia colore luci {room}",
        "color_temperature": f"cambia temperatura luci {room}",
    }
    return phrases.get(command, f"{command} {room}")


def _ha_group_child_entities(
    hass: HomeAssistant, entity_id: Any, *, entity_registry: Any = None
) -> set[str]:
    """Read explicit HA membership; unavailable UI groups can omit state attributes."""
    def members(raw: Any) -> set[str]:
        values = [raw] if isinstance(raw, str) else raw
        if not isinstance(values, (list, tuple, set)):
            return set()
        return {
            item for item in values
            if isinstance(item, str)
            and re.fullmatch(r"[a-z][a-z0-9_]*\.[a-z0-9_]+", item)
            and item != entity_id
        }

    state = hass.states.get(str(entity_id or ""))
    if state is not None and "entity_id" in state.attributes:
        # An explicit empty live membership takes precedence over saved options.
        return members(state.attributes["entity_id"])
    if entity_registry is None:
        return set()
    entity = _registry_item(entity_registry, "async_get", "entities", str(entity_id or ""))
    if _registry_value(entity, "platform") != "group":
        return set()
    get_entry = getattr(getattr(hass, "config_entries", None), "async_get_entry", None)
    entry_id = _registry_value(entity, "config_entry_id")
    entry = get_entry(entry_id) if callable(get_entry) and entry_id else None
    if entry is None or _registry_value(entry, "domain") != "group":
        return set()
    return members((_registry_value(entry, "options") or {}).get("entities"))


def _voice_command_report(
    hass: HomeAssistant,
    inventory: dict[str, Any],
    *,
    commands: set[str],
    rooms: set[str],
    include_external: bool,
) -> dict[str, Any]:
    """Simulate room-scoped Alexa voice commands from inventory and HA areas."""
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)

    room_scopes = build_voice_room_scopes(inventory)
    selected_rooms = {normalize_group_name(name) for name in rooms}

    expected_ha_by_room: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict) or endpoint.get("manufacturer") != "Home Assistant":
            continue
        entity_id = str(endpoint.get("entity_id") or "")
        area_id, area_name, area_source = _ha_entity_area_detail(entity_id, entity_registry, device_registry, area_registry)
        desired_room = _alexa_room_name_for_area(hass, area_name)
        if not desired_room:
            continue
        expected = dict(endpoint)
        expected["_ha_area_id"] = area_id
        expected["_ha_area"] = area_name
        expected["_ha_area_source"] = area_source
        expected["_desired_alexa_room"] = desired_room
        expected_ha_by_room[normalize_group_name(desired_room)].append(expected)

    rows: list[dict[str, Any]] = []
    room_summaries: list[dict[str, Any]] = []
    command_counts: dict[str, int] = defaultdict(int)
    command_status_counts: dict[str, int] = defaultdict(int)
    warning_counts: dict[str, int] = defaultdict(int)
    note_counts: dict[str, int] = defaultdict(int)

    for scope in room_scopes:
        room = scope["room"]
        if selected_rooms and normalize_group_name(room) not in selected_rooms:
            continue
        room_endpoints = [
            endpoint for endpoint in scope["endpoints"]
            if include_external or endpoint.get("manufacturer") == "Home Assistant"
        ]
        scoped_expected = {
            str(endpoint.get("endpoint_id") or ""): endpoint
            for included_room in scope["included_rooms"]
            for endpoint in expected_ha_by_room.get(normalize_group_name(included_room), [])
        }
        summary_warnings: set[str] = set()
        for command in sorted(commands):
            matched = [endpoint for endpoint in room_endpoints if _voice_command_matches(endpoint, command)]
            matched_ids = {str(endpoint.get("endpoint_id") or "") for endpoint in matched}
            sources = {
                "home_assistant" if endpoint.get("manufacturer") == "Home Assistant" else "external"
                for endpoint in matched
            }
            external = [endpoint for endpoint in matched if endpoint.get("manufacturer") != "Home Assistant"]
            switch_as_light = [
                endpoint
                for endpoint in matched
                if _endpoint_domain(endpoint) == "switch" and "LIGHT" in _endpoint_categories(endpoint)
            ]
            names = [str(endpoint.get("name") or "") for endpoint in matched]
            duplicate_names = sorted({name for name in names if name and names.count(name) > 1}, key=str.casefold)
            group_members = {
                str(endpoint.get("entity_id") or ""): _ha_group_child_entities(
                    hass, endpoint.get("entity_id"), entity_registry=entity_registry
                )
                for endpoint in matched
                if endpoint.get("manufacturer") == "Home Assistant"
            }
            group_child_entity_ids = {
                child
                for children in group_members.values()
                for child in children
            }
            expected_candidates = [
                endpoint
                for endpoint in scoped_expected.values()
                if _voice_command_matches(endpoint, command)
            ]
            expected = [
                endpoint for endpoint in expected_candidates
                if str(endpoint.get("entity_id") or "") not in group_child_entity_ids
            ]
            missing_expected = [
                endpoint
                for endpoint in expected
                if str(endpoint.get("endpoint_id") or "") not in matched_ids
            ]
            group_overlap_endpoints = [
                endpoint for endpoint in matched if endpoint.get("manufacturer") == "Home Assistant"
                and str(endpoint.get("entity_id") or "") in group_child_entity_ids
            ]
            covered_group_members = [
                {"entity_id": endpoint.get("entity_id"), "group_entity_id": group_entity_id}
                for endpoint in expected_candidates
                for group_entity_id, children in group_members.items()
                if str(endpoint.get("entity_id") or "") in children
            ]
            health_targets = {
                str(endpoint.get("entity_id")): endpoint
                for endpoint in [*matched, *expected_candidates]
                if endpoint.get("manufacturer") == "Home Assistant" and endpoint.get("entity_id")
            }
            # A room command reaches every explicit HA group member, including
            # members without their own Alexa endpoint or with a different area.
            for entity_id in sorted(group_child_entity_ids - health_targets.keys()):
                state = hass.states.get(entity_id)
                entity = _registry_item(entity_registry, "async_get", "entities", entity_id)
                health_targets[entity_id] = {
                    "entity_id": entity_id,
                    "name": (
                        (state.attributes.get("friendly_name") if state is not None else None)
                        or _registry_value(entity, "name")
                        or _registry_value(entity, "original_name")
                        or entity_id
                    ),
                }
            unavailable_targets = []
            unknown_targets = []
            for entity_id, endpoint in sorted(health_targets.items()):
                state = hass.states.get(entity_id)
                ha_state = getattr(state, "state", None) if state is not None else None
                evidence = {
                    "entity_id": entity_id,
                    "name": endpoint.get("name"),
                    "ha_state": ha_state if ha_state is not None else "missing",
                }
                if ha_state == "unavailable":
                    unavailable_targets.append(evidence)
                elif ha_state in {None, "unknown"}:
                    unknown_targets.append(evidence)

            warnings: list[str] = list(scope["warnings"])
            notes: list[str] = ["alexa_room_includes_child_groups"] if scope["is_aggregate"] else []
            if command == "covers" and any(
                _is_cover_voice_target(endpoint) and not _voice_command_matches(endpoint, command)
                for endpoint in [*room_endpoints, *scoped_expected.values()]
            ):
                warnings.append("cover_controller_unverified")
            if missing_expected:
                warnings.append("ha_expected_endpoint_missing_from_alexa_room")
            if external:
                warnings.append("external_endpoint_in_voice_target")
            if len(sources) > 1:
                warnings.append("mixed_home_assistant_and_external_targets")
            if switch_as_light:
                notes.append("switch_backed_light")
            if duplicate_names:
                warnings.append("duplicate_endpoint_names")
            if command == "lights_power" and group_overlap_endpoints:
                if scope["is_aggregate"]:
                    notes.append("aggregate_light_paths_overlap")
                else:
                    warnings.append("group_and_individual_light_targets_overlap")
            if unavailable_targets:
                warnings.append("ha_voice_target_unavailable")
            if unknown_targets:
                warnings.append("ha_voice_target_state_unknown")
            if covered_group_members:
                notes.append("ha_members_covered_by_group")

            for warning in warnings:
                warning_counts[warning] += 1
                summary_warnings.add(warning)
            for note in notes:
                note_counts[note] += 1

            suggested_actions = [
                {
                    "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                    "data": {
                        "endpoint_id": endpoint.get("endpoint_id"),
                        "group_name": room,
                    },
                    "source_endpoint": public_endpoint(endpoint),
                    "status": "manual_review",
                    "risk_level": "medium",
                    "reason": "external_endpoint_can_affect_room_power_voice_command",
                }
                for endpoint in external
            ]
            if command == "lights_power":
                suggested_actions.extend(
                    {
                        "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                        "data": {
                            "entity_id": endpoint.get("entity_id"),
                            "group_name": room,
                        },
                        "source_endpoint": public_endpoint(endpoint),
                        "status": "manual_review",
                        "risk_level": "low",
                        "reason": "individual_light_duplicates_ha_group_in_room_voice_command",
                    }
                    for endpoint in group_overlap_endpoints
                )
            # Aggregate targets originate in child rooms. A parent-name removal
            # cannot repair those memberships; ambiguous scopes cannot select safely.
            if scope["is_aggregate"] or not scope["scope_complete"]:
                suggested_actions = []

            status = "warning" if warnings else "ok"
            if not matched and not expected and not warnings:
                status = "command_not_applicable"
            command_status_counts[status] += 1

            row = {
                "room": room,
                "group": public_group(scope["group"]),
                "included_rooms": scope["included_rooms"],
                "hierarchy_issues": scope["hierarchy_issues"],
                "scope_complete": scope["scope_complete"],
                "command": command,
                "phrase": _voice_command_phrase(command, room),
                "status": status,
                "matched_count": len(matched),
                "home_assistant_count": sum(1 for endpoint in matched if endpoint.get("manufacturer") == "Home Assistant"),
                "external_count": len(external),
                "expected_ha_count": len(expected),
                "missing_expected_count": len(missing_expected),
                "covered_ha_group_members": covered_group_members,
                "unavailable_ha_targets": unavailable_targets,
                "unknown_ha_targets": unknown_targets,
                "warnings": warnings,
                "notes": notes,
                "suggested_actions": suggested_actions,
                "matched_endpoints": [public_endpoint(endpoint) for endpoint in matched],
                "missing_expected_ha_endpoints": [
                    {
                        **public_endpoint(endpoint),
                        "ha_area_id": endpoint.get("_ha_area_id"),
                        "ha_area": endpoint.get("_ha_area"),
                        "ha_area_source": endpoint.get("_ha_area_source"),
                        "desired_alexa_room": endpoint.get("_desired_alexa_room"),
                    }
                    for endpoint in missing_expected
                ],
                "duplicate_names": duplicate_names,
            }
            rows.append(row)
            command_counts[command] += 1

        room_light_targets = [endpoint for endpoint in room_endpoints if _voice_command_matches(endpoint, "lights_power")]
        room_light_group_children = {
            child
            for endpoint in room_light_targets
            if endpoint.get("manufacturer") == "Home Assistant"
            for child in _ha_group_child_entities(
                hass, endpoint.get("entity_id"), entity_registry=entity_registry
            )
        }
        room_summaries.append({
            "room": room,
            "group": public_group(scope["group"]),
            "included_rooms": scope["included_rooms"],
            "hierarchy_issues": scope["hierarchy_issues"],
            "scope_complete": scope["scope_complete"],
            "light_targets": len(room_light_targets),
            "home_assistant_light_targets": sum(
                1 for endpoint in room_light_targets if endpoint.get("manufacturer") == "Home Assistant"
            ),
            "external_light_targets": sum(
                1 for endpoint in room_light_targets if endpoint.get("manufacturer") != "Home Assistant"
            ),
            "expected_ha_light_targets": sum(
                1 for endpoint in scoped_expected.values()
                if _voice_command_matches(endpoint, "lights_power")
                and str(endpoint.get("entity_id") or "") not in room_light_group_children
            ),
            "warnings": sorted(summary_warnings),
        })

    return {
        "analysis_kind": "inventory_and_ha_state_simulation",
        "physical_commands_executed": False,
        "echo_context_verified": False,
        "commands": sorted(commands),
        "include_external": include_external,
        "counts": {
            "rows": len(rows),
            "rooms": len(room_summaries),
            "rows_with_warnings": sum(1 for row in rows if row.get("warnings")),
            "missing_expected_ha_endpoints": sum(int(row.get("missing_expected_count") or 0) for row in rows),
            "external_targets": sum(int(row.get("external_count") or 0) for row in rows),
            "unavailable_ha_targets": len({
                target["entity_id"] for row in rows for target in row["unavailable_ha_targets"]
            }),
            "unknown_ha_targets": len({
                target["entity_id"] for row in rows for target in row["unknown_ha_targets"]
            }),
            "by_command": dict(sorted(command_counts.items())),
            "by_status": dict(sorted(command_status_counts.items())),
            "by_note": dict(sorted(note_counts.items())),
            "by_warning": dict(sorted(warning_counts.items())),
            "suggested_actions": sum(len(row.get("suggested_actions") or []) for row in rows),
        },
        "room_summaries": sorted(room_summaries, key=lambda row: str(row.get("room") or "").casefold()),
        "rows": sorted(
            rows,
            key=lambda row: (
                str(row.get("room") or "").casefold(),
                str(row.get("command") or "").casefold(),
            ),
        ),
    }


def _title_from_slug(value: str) -> str:
    text = value.replace("_", " ").replace("-", " ").replace(".", " ")
    return " ".join(part.capitalize() for part in text.split() if part)


def _looks_like_hex_token(token: str) -> bool:
    if len(token) < 6:
        return False
    return all(char.lower() in "0123456789abcdef" for char in token)


def _endpoint_name_warnings(endpoint: dict[str, Any]) -> list[str]:
    name = str(endpoint.get("name") or "")
    lower = name.casefold()
    entity_id = str(endpoint.get("entity_id") or "")
    warnings = []
    if "_" in name:
        warnings.append("contains_underscore")
    if any(token in lower for token in ("shelly", " output ", " channel ", "channel_", "plus2pm", "1pm", "pmmini")):
        warnings.append("technical_device_name")
    if _shelly_output_number(name, entity_id) is not None:
        warnings.append("shelly_multi_output_needs_load_label")
    if any(_looks_like_hex_token(part.strip("-_:")) for part in lower.replace("_", " ").split()):
        warnings.append("contains_hex_id")
    if "." in name or "#" in name:
        warnings.append("looks_like_entity_or_endpoint_id")
    if len(name) > 42:
        warnings.append("long_name")
    return sorted(set(warnings))


def _shelly_output_number(name: str, entity_id: str) -> int | None:
    text = f"{entity_id} {name}".casefold()
    match = re.search(r"\b(output|channel)[ _-]?(\d+)\b", text)
    if not match:
        return None
    number = int(match.group(2))
    if match.group(1) == "output":
        return number + 1
    return number


def _suggest_endpoint_name(endpoint: dict[str, Any], area_name: str | None = None) -> str:
    entity_id = str(endpoint.get("entity_id") or "")
    name = str(endpoint.get("name") or "")
    output_number = _shelly_output_number(name, entity_id)
    if area_name and output_number is not None:
        domain = _entity_domain(entity_id)
        prefix = {
            "cover": "Tapparella",
            "light": "Luce",
            "switch": "Uscita",
        }.get(domain, "Uscita")
        return f"{prefix} {area_name} {output_number}"
    if entity_id and "." in entity_id:
        return _title_from_slug(entity_id.split(".", 1)[1])
    clean = name
    for token in ("shellyplus2pm", "shellyplus1pm", "shelly1pmminig3", "shellypmminig3", "shellyswitch25"):
        clean = clean.replace(token, " ").replace(token.upper(), " ")
    clean = clean.replace(" Output ", " ").replace(" Channel ", " ").replace("_", " ").replace("-", " ")
    parts = [part for part in clean.split() if not _looks_like_hex_token(part)]
    return _title_from_slug(" ".join(parts)) or name


def _master_feature_wizard_report(semantic_report: dict[str, Any]) -> dict[str, Any]:
    """Convert semantic model rows into a guided master/feature checklist."""
    suggested_actions = [
        action
        for action in semantic_report.get("suggested_actions", [])
        if isinstance(action, dict)
    ]
    rows: list[dict[str, Any]] = []
    status_counts: dict[str, int] = defaultdict(int)
    for source_row in semantic_report.get("rows", []):
        if not isinstance(source_row, dict):
            continue
        master_entity = str(source_row.get("master_entity") or "")
        raw_entities = {str(entity) for entity in source_row.get("raw_entities") or [] if str(entity)}
        related_entities = {master_entity, *raw_entities}
        rules = {
            str(rule.get("rule") or ""): str(rule.get("status") or "")
            for rule in source_row.get("rules") or []
            if isinstance(rule, dict)
        }

        def step(key: str, label: str, status: str, detail: Any = "") -> dict[str, Any]:
            return {"key": key, "label": label, "status": status, "detail": detail}

        steps = [
            step("master", "Master HA light", rules.get("master_entity_exists", "warn"), master_entity),
            step("power", "Power relay", "pass" if source_row.get("power_entities") else "warn", source_row.get("power_entities") or []),
            step("features", "Feature light", "pass" if source_row.get("feature_entities") else "warn", source_row.get("feature_entities") or []),
            step("yaml", "Alexa YAML exposure", rules.get("master_exposed_in_alexa_yaml", "warn"), source_row.get("master_exposed_in_yaml")),
            step("raw_exposure", "Raw entities hidden", rules.get("raw_entities_excluded_or_absent", "warn"), source_row.get("raw_entities_in_include") or []),
            step("rooms", "Alexa room membership", rules.get("master_in_room", "warn"), source_row.get("master_memberships") or []),
            step(
                "raw_rooms",
                "Raw endpoints out of rooms",
                rules.get("raw_endpoints_not_in_rooms", "warn"),
                source_row.get("raw_endpoint_memberships") or [],
            ),
            step(
                "capabilities",
                "Color/CCT capabilities",
                "pass"
                if rules.get("master_color_capability", "pass") == "pass"
                and rules.get("master_color_temperature_capability", "pass") == "pass"
                else "warn",
                source_row.get("supported_features") or [],
            ),
        ]
        next_actions = []
        for action in suggested_actions:
            data = action.get("data") if isinstance(action.get("data"), dict) else {}
            entity_id = str(data.get("entity_id") or "")
            covered_by_master = str(data.get("covered_by_master") or "")
            if entity_id in related_entities or covered_by_master == master_entity:
                next_actions.append(action)
        status = str(source_row.get("status") or "review")
        status_counts[status] += 1
        rows.append(
            {
                "status": status,
                "name": source_row.get("name"),
                "area": source_row.get("area"),
                "master_entity": master_entity,
                "power_entities": source_row.get("power_entities") or [],
                "feature_entities": source_row.get("feature_entities") or [],
                "supported_features": source_row.get("supported_features") or [],
                "steps": steps,
                "next_actions": next_actions,
                "recommended_voice_endpoint": master_entity,
            }
        )

    return {
        "source_semantic_path": semantic_report.get("path"),
        "source_yaml_path": semantic_report.get("yaml_path"),
        "counts": {
            "devices": len(rows),
            "ok": status_counts["ok"],
            "review": status_counts["review"],
            "needs_fix": status_counts["needs_fix"],
            "next_actions": sum(len(row.get("next_actions") or []) for row in rows),
        },
        "rows": sorted(rows, key=lambda row: str(row.get("master_entity") or "").casefold()),
    }


_FEATURE_ALIASES = {
    "brightness": "brightness",
    "level": "brightness",
    "dimmer": "brightness",
    "color_temperature": "color_temperature",
    "colour_temperature": "color_temperature",
    "temperature": "color_temperature",
    "cct": "color_temperature",
    "color_temp": "color_temperature",
    "color": "color",
    "colour": "color",
    "rgb": "color",
    "hs": "color",
    "xy": "color",
}


def _normalized_supported_features(values: Any) -> list[str]:
    features: set[str] = set()
    for value in _yaml_string_list(values):
        normalized = _FEATURE_ALIASES.get(value.strip().casefold().replace("-", "_"))
        if normalized:
            features.add(normalized)
    return [feature for feature in ("brightness", "color_temperature", "color") if feature in features]


def _supported_features_from_light_attrs(attrs: dict[str, Any]) -> list[str]:
    modes = {
        str(mode).strip().casefold()
        for mode in attrs.get("supported_color_modes") or []
        if str(mode).strip()
    }
    features: set[str] = set()
    # HA can derive RGB/HS values for a white-only lamp. Prefer its declared
    # modes over converted state attributes when detecting capabilities.
    if modes - {"onoff", "unknown"} or (not modes and attrs.get("brightness") is not None):
        features.add("brightness")
    if "color_temp" in modes or (
        not modes and any(attrs.get(key) is not None for key in ("color_temp", "color_temp_kelvin"))
    ):
        features.add("color_temperature")
    if modes & {"hs", "rgb", "rgbw", "rgbww", "xy"} or (
        not modes and any(attrs.get(key) is not None for key in ("hs_color", "rgb_color"))
    ):
        features.add("color")
    return [feature for feature in ("brightness", "color_temperature", "color") if feature in features]


def _quoted_template(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _master_feature_template_snippet(
    *,
    name: str,
    unique_id: str,
    master_entity: str,
    power_entity: str,
    feature_entity: str,
    supported_features: list[str],
    verified_matter: bool = False,
) -> str:
    lines = [
        "template:",
        "  - light:",
        f"      - name: {_quoted_template(name)}",
        f"        unique_id: {unique_id}",
        f"        default_entity_id: {master_entity}",
        f"        state: \"{{{{ is_state('{power_entity}', 'on') }}}}\"",
    ]
    if "brightness" in supported_features:
        lines.append(f"        level: \"{{{{ state_attr('{feature_entity}', 'brightness') | int(255) }}}}\"")
    if "color_temperature" in supported_features:
        lines.extend(
            [
                "        temperature: >-",
                f"          {{% set kelvin = state_attr('{feature_entity}', 'color_temp_kelvin') | int(0) %}}",
                f"          {{{{ ((1000000 / kelvin) | round(0) | int) if state_attr('{feature_entity}', 'color_mode') == 'color_temp' and kelvin > 0 else none }}}}",
                "        min_mireds: \"{{ (1000000 / 6535) | round(0) | int }}\"",
                "        max_mireds: \"{{ (1000000 / 1801) | round(0) | int }}\"",
            ]
        )
    if "color" in supported_features:
        lines.extend(
            [
                "        hs: >-",
                f"          {{% set hs_color = state_attr('{feature_entity}', 'hs_color') %}}",
                f"          {{{{ hs_color if state_attr('{feature_entity}', 'color_mode') in ['hs', 'rgb', 'rgbw', 'rgbww', 'xy'] else none }}}}",
                "        rgb: >-",
                f"          {{% set rgb_color = state_attr('{feature_entity}', 'rgb_color') %}}",
                f"          {{{{ rgb_color if state_attr('{feature_entity}', 'color_mode') in ['hs', 'rgb', 'rgbw', 'rgbww', 'xy'] else none }}}}",
            ]
        )
    lines.extend(
        [
            "        turn_on:",
            "          - service: script.matter_shelly_master_on",
            "            data:",
            f"              power_entity: {power_entity}",
            f"              bulb_entity: {feature_entity}",
            "              brightness: \"{{ brightness | default(0) | int(0) }}\"",
            "        turn_off:",
            "          - service: script.matter_shelly_master_off",
            "            data:",
            f"              power_entity: {power_entity}",
            f"              bulb_entity: {feature_entity}",
        ]
    )
    if "brightness" in supported_features:
        lines.extend(
            [
                "        set_level:",
                "          - service: script.matter_shelly_master_set_level",
                "            data:",
                f"              power_entity: {power_entity}",
                f"              bulb_entity: {feature_entity}",
                "              brightness: \"{{ brightness | int(255) }}\"",
            ]
        )
    if "color_temperature" in supported_features:
        lines.extend(
            [
                "        set_temperature:",
                "          - service: script.matter_shelly_master_set_temperature",
                "            data:",
                f"              power_entity: {power_entity}",
                f"              bulb_entity: {feature_entity}",
                "              color_temp: \"{{ color_temp | default(0) | int(0) }}\"",
                "              color_temp_kelvin: \"{{ color_temp_kelvin | default(0) | int(0) }}\"",
                "              brightness: \"{{ brightness | default(0) | int(0) }}\"",
            ]
        )
    if "color" in supported_features:
        lines.extend(
            [
                "        set_hs:",
                "          - service: script.matter_shelly_master_set_hs",
                "            data:",
                f"              power_entity: {power_entity}",
                f"              bulb_entity: {feature_entity}",
                "              hue: \"{{ h | float(0) }}\"",
                "              saturation: \"{{ s | float(0) }}\"",
                "              brightness: \"{{ brightness | default(0) | int(0) }}\"",
                "        set_rgb:",
                "          - service: script.matter_shelly_master_set_rgb",
                "            data:",
                f"              power_entity: {power_entity}",
                f"              bulb_entity: {feature_entity}",
                "              red: \"{{ r | int(255) }}\"",
                "              green: \"{{ g | int(255) }}\"",
                "              blue: \"{{ b | int(255) }}\"",
                "              brightness: \"{{ brightness | default(0) | int(0) }}\"",
            ]
        )
    snippet = "\n".join(lines) + "\n"
    if not verified_matter:
        return snippet

    payload = yaml.safe_load(snippet)
    light = payload["template"][0]["light"][0]
    binding = {
        "master_entity": master_entity,
        "power_entity": power_entity,
        "feature_entity": feature_entity,
        "execute": True,
        "confirm": True,
    }

    def action(operation: str, **values: Any) -> list[dict[str, Any]]:
        return [{
            "service": "alexa_surface_manager.control_master_light",
            "data": {**binding, "operation": operation, **values},
        }]

    optional_brightness = "{{ brightness | default(none) }}"
    light["turn_on"] = action("turn_on", brightness=optional_brightness)
    light["turn_off"] = action("turn_off")
    if "brightness" in supported_features:
        light["set_level"] = action("turn_on", brightness="{{ brightness }}")
    if "color_temperature" in supported_features:
        # A higher kelvin bound corresponds to a lower mired bound. Keep
        # the previous pair while a powered-down lamp has no valid range.
        limits = (
            f"{{% set low = state_attr('{feature_entity}', 'min_color_temp_kelvin') | int(0) %}}"
            f"{{% set high = state_attr('{feature_entity}', 'max_color_temp_kelvin') | int(0) %}}"
        )
        light["min_mireds"] = limits + "{{ (1000000 / high) | round(0) | int if 0 < low <= high else 153 }}"
        light["max_mireds"] = limits + "{{ (1000000 / low) | round(0) | int if 0 < low <= high else 555 }}"
        light["set_temperature"] = action(
            "turn_on", color_temp_kelvin="{{ color_temp_kelvin | default(none) }}",
            brightness=optional_brightness,
        )
    if "color" in supported_features:
        light["set_hs"] = action(
            "turn_on", hs_color=["{{ h }}", "{{ s }}"], brightness=optional_brightness,
        )
        light["set_rgb"] = action(
            "turn_on", rgb_color=["{{ r }}", "{{ g }}", "{{ b }}"], brightness=optional_brightness,
        )
    return yaml.safe_dump(payload, allow_unicode=False, sort_keys=False)


def _semantic_policy_snippet(
    *,
    key: str,
    name: str,
    master_entity: str,
    power_entity: str,
    feature_entity: str,
    supported_features: list[str],
    area: str,
) -> str:
    payload: dict[str, Any] = {
        "semantic_devices": {
            key: {
                "name": name,
                "master_entity": master_entity,
                "power_entities": [power_entity],
                "feature_entities": [feature_entity],
                "supported_features": supported_features,
            }
        }
    }
    if area:
        payload["semantic_devices"][key]["area"] = area
    return yaml.safe_dump(payload, allow_unicode=False, sort_keys=False)


def _alexa_master_feature_yaml_snippet(
    *,
    master_entity: str,
    power_entity: str,
    feature_entity: str,
    name: str,
    description: str,
    display_category: str,
) -> str:
    payload = {
        "smart_home": {
            "filter": {
                "include_entities": [master_entity],
                "exclude_entities": [power_entity, feature_entity],
            },
            "entity_config": {
                master_entity: {
                    "name": name,
                    "description": description,
                    "display_categories": display_category,
                }
            },
        }
    }
    return yaml.safe_dump(payload, allow_unicode=False, sort_keys=False)


def _master_feature_create_plan_report(
    *,
    name: str,
    master_entity: str,
    power_entity: str,
    feature_entity: str,
    area: str,
    supported_features: list[str],
    inferred_supported_features: list[str],
    entity_exists: dict[str, bool],
    package_path: str,
    yaml_path: str,
    semantic_policy_path: str,
    display_category: str,
    verified_matter: bool = False,
    feature_platform: str = "",
) -> dict[str, Any]:
    """Build a report-only creation plan for a Shelly master plus feature light."""
    normalized_features = supported_features or inferred_supported_features
    slug = _slug_from_name(master_entity.split(".", 1)[-1] if "." in master_entity else name)
    unique_id = f"master_feature_{slug}_master" if slug else "master_feature_new_master"
    policy_key = slug or "new_master_feature_device"
    description = f"Master Shelly + feature light via Home Assistant"

    errors: list[str] = []
    warnings: list[str] = []
    if verified_matter and feature_platform != "matter":
        errors.append("verified_matter_requires_matter_feature")
    if not name:
        errors.append("missing_name")
    if not master_entity:
        errors.append("missing_master_entity")
    elif not re.fullmatch(r"light\.[a-z0-9_]+", master_entity):
        errors.append("master_entity_must_be_light")
    if not power_entity:
        errors.append("missing_power_entity")
    elif not re.fullmatch(r"(?:switch|light)\.[a-z0-9_]+", power_entity):
        errors.append("power_entity_is_not_switch_or_light")
    if not feature_entity:
        errors.append("missing_feature_entity")
    elif not re.fullmatch(r"light\.[a-z0-9_]+", feature_entity):
        errors.append("feature_entity_is_not_light")
    if all((master_entity, power_entity, feature_entity)) and len({master_entity, power_entity, feature_entity}) != 3:
        errors.append("distinct_entities_required")
    if not normalized_features:
        warnings.append("supported_features_not_detected")

    for entity_id, exists in entity_exists.items():
        if entity_id and not exists:
            warnings.append(f"{entity_id}_not_currently_in_state_machine")

    row_status = "blocked" if errors else "ready"
    snippets: dict[str, str] = {}
    suggested_actions: list[dict[str, Any]] = []
    if row_status == "ready":
        template_yaml = _master_feature_template_snippet(
            name=name,
            unique_id=unique_id,
            master_entity=master_entity,
            power_entity=power_entity,
            feature_entity=feature_entity,
            supported_features=normalized_features,
            verified_matter=verified_matter,
        )
        alexa_yaml = _alexa_master_feature_yaml_snippet(
            master_entity=master_entity,
            power_entity=power_entity,
            feature_entity=feature_entity,
            name=name,
            description=description,
            display_category=display_category,
        )
        semantic_policy_yaml = _semantic_policy_snippet(
            key=policy_key,
            name=name,
            master_entity=master_entity,
            power_entity=power_entity,
            feature_entity=feature_entity,
            supported_features=normalized_features,
            area=area,
        )
        snippets = {
            "package_yaml": template_yaml,
            "alexa_yaml": alexa_yaml,
            "semantic_policy_yaml": semantic_policy_yaml,
        }
        source_endpoint = {"entity_id": master_entity, "name": name, "manufacturer": "Home Assistant"}
        suggested_actions.extend(
            [
                {
                    "service": "manual_append_package_yaml",
                    "reason": "create_template_light_master_wrapper",
                    "review_reason": "manual_package_edit_required",
                    "section": "master_feature_create_plan",
                    "source_endpoint": source_endpoint,
                    "data": {"path": package_path, "snippet": template_yaml, "entity_id": master_entity, "name": name},
                },
                {
                    "service": "yaml_add_include_entity",
                    "reason": "expose_master_light_to_alexa",
                    "review_reason": "new_voice_endpoint_requires_review",
                    "section": "master_feature_create_plan",
                    "source_endpoint": source_endpoint,
                    "data": {"entity_id": master_entity, "name": name},
                },
                {
                    "service": "yaml_add_entity_config",
                    "reason": "add_master_light_alexa_metadata",
                    "section": "master_feature_create_plan",
                    "source_endpoint": source_endpoint,
                    "data": {
                        "entity_id": master_entity,
                        "entity_config": {
                            "name": name,
                            "description": description,
                            "display_categories": display_category,
                        },
                    },
                },
                {
                    "service": "yaml_add_exclude_entity",
                    "reason": "hide_raw_power_entity_from_alexa",
                    "section": "master_feature_create_plan",
                    "source_endpoint": {"entity_id": power_entity, "name": power_entity, "manufacturer": "Home Assistant"},
                    "data": {"entity_id": power_entity, "covered_by_master": master_entity},
                },
                {
                    "service": "yaml_add_exclude_entity",
                    "reason": "hide_raw_feature_entity_from_alexa",
                    "section": "master_feature_create_plan",
                    "source_endpoint": {"entity_id": feature_entity, "name": feature_entity, "manufacturer": "Home Assistant"},
                    "data": {"entity_id": feature_entity, "covered_by_master": master_entity},
                },
                {
                    "service": "manual_append_semantic_policy",
                    "reason": "register_master_feature_relationship",
                    "review_reason": "manual_semantic_policy_edit_required",
                    "section": "master_feature_create_plan",
                    "source_endpoint": source_endpoint,
                    "data": {
                        "path": semantic_policy_path,
                        "key": policy_key,
                        "snippet": semantic_policy_yaml,
                        "entity_id": master_entity,
                        "name": name,
                    },
                },
                {
                    "service": "start_discovery",
                    "reason": "run_alexa_discovery_after_yaml_and_ha_reload",
                    "review_reason": "discovery_after_manual_file_changes",
                    "section": "master_feature_create_plan",
                    "source_endpoint": source_endpoint,
                    "data": {"skill_stage": "development"},
                },
            ]
        )

    row = {
        "status": row_status,
        "name": name,
        "area": area,
        "master_entity": master_entity,
        "power_entity": power_entity,
        "feature_entity": feature_entity,
        "supported_features": normalized_features,
        "inferred_supported_features": inferred_supported_features,
        "master_exists": bool(entity_exists.get(master_entity)),
        "verified_matter": verified_matter,
        "template_type": "verified_matter" if verified_matter else "scripts",
        "required_scripts": sorted(set(re.findall(
            r"(?m)^\s*- service: (script\.matter_shelly_master_[a-z_]+)$", snippets.get("package_yaml", "")
        ))),
        "package_path": package_path,
        "yaml_path": yaml_path,
        "semantic_policy_path": semantic_policy_path,
        "errors": errors,
        "warnings": sorted(set(warnings), key=str.casefold),
        "snippets": snippets,
        "suggested_actions": suggested_actions,
    }
    return {
        "status": "blocked" if errors else "preview",
        "source_yaml_path": yaml_path,
        "source_package_path": package_path,
        "source_semantic_policy_path": semantic_policy_path,
        "counts": {
            "rows": 1,
            "ready": 1 if row_status == "ready" else 0,
            "blocked": 1 if row_status == "blocked" else 0,
            "warnings": len(row["warnings"]),
            "suggested_actions": len(suggested_actions),
            "snippets": len(snippets),
        },
        "rows": [row],
    }


def _rename_advisor_report(
    inventory: dict[str, Any],
    *,
    group_rename: dict[str, str] | None = None,
    manufacturer: str,
    include_external: bool,
    entity_registry: Any | None = None,
    device_registry: Any | None = None,
    area_registry: Any | None = None,
) -> dict[str, Any]:
    """Build conservative rename suggestions for Alexa endpoints and groups."""
    endpoint_rows: list[dict[str, Any]] = []
    group_rows: list[dict[str, Any]] = []
    name_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict):
            continue
        endpoint_manufacturer = str(endpoint.get("manufacturer") or "")
        if manufacturer and endpoint_manufacturer != manufacturer:
            continue
        if endpoint_manufacturer != "Home Assistant" and not include_external:
            continue
        name_buckets[str(endpoint.get("name") or "").casefold()].append(endpoint)

    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict):
            continue
        endpoint_manufacturer = str(endpoint.get("manufacturer") or "")
        if manufacturer and endpoint_manufacturer != manufacturer:
            continue
        if endpoint_manufacturer != "Home Assistant" and not include_external:
            continue
        warnings = _endpoint_name_warnings(endpoint)
        duplicate_count = len(name_buckets[str(endpoint.get("name") or "").casefold()])
        if duplicate_count > 1:
            warnings.append("duplicate_endpoint_name")
        if not warnings:
            continue
        area_name = None
        area_source = ""
        if entity_registry is not None and device_registry is not None and area_registry is not None:
            _, area_name, area_source = _ha_entity_area_detail(
                str(endpoint.get("entity_id") or "") or None,
                entity_registry,
                device_registry,
                area_registry,
            )
        suggested_name = _suggest_endpoint_name(endpoint, area_name)
        current_name = str(endpoint.get("name") or "")
        action = None
        if suggested_name and suggested_name != current_name:
            action = {
                "service": SERVICE_RENAME_ENDPOINT,
                "data": {
                    "entity_id": endpoint.get("entity_id"),
                    "name": current_name,
                    "manufacturer": endpoint_manufacturer,
                    "expected_current_name": current_name,
                    "new_name": suggested_name,
                },
                "status": "manual_review",
            }
        endpoint_rows.append(
            {
                "endpoint": public_endpoint(endpoint),
                "name": current_name,
                "entity_id": endpoint.get("entity_id"),
                "ha_area": area_name,
                "ha_area_source": area_source or None,
                "manufacturer": endpoint_manufacturer,
                "warnings": sorted(set(warnings)),
                "suggested_name": suggested_name,
                "suggested_actions": [action] if action else [],
            }
        )

    if group_rename:
        check_group_rename(inventory, group_rename["name"], group_rename["new_name"], group_rename["group_id_masked"])
    groups_by_name: dict[str, int] = defaultdict(int)
    for group in inventory.get("groups", []):
        if isinstance(group, dict):
            groups_by_name[normalize_group_name(str(group.get("name") or ""))] += 1
    for group in inventory.get("groups", []):
        if not isinstance(group, dict):
            continue
        name = str(group.get("name") or "")
        warnings = []
        if groups_by_name[normalize_group_name(name)] > 1:
            warnings.append("duplicate_group_name")
        if "_" in name or any(_looks_like_hex_token(part) for part in name.casefold().replace("_", " ").split()):
            warnings.append("technical_group_name")
        selected = bool(group_rename and name == group_rename["name"])
        if not warnings and not selected:
            continue
        suggestion = group_rename["new_name"] if selected else _title_from_slug(name)
        actions = []
        if selected or (not group_rename and "duplicate_group_name" not in warnings):
            try:
                if not selected:
                    check_group_rename(inventory, name, suggestion, group.get("group_id_masked"))
            except PanelRejected:
                suggestion = ""
            else:
                actions.append({
                    "service": SERVICE_RENAME_GROUP,
                    "status": "manual_review",
                    "review_reason": "rename_group_requires_manual_review",
                    "data": {"group_name": name, "expected_current_name": name, "new_name": suggestion},
                })
        group_rows.append(
            {
                "group": public_group(group),
                "name": name,
                "warnings": sorted(set(warnings)),
                "suggested_name": suggestion if actions else "",
                "suggested_actions": actions,
            }
        )

    warning_counts: dict[str, int] = defaultdict(int)
    for row in [*endpoint_rows, *group_rows]:
        for warning in row.get("warnings", []):
            warning_counts[str(warning)] += 1

    return {
        "manufacturer": manufacturer or None,
        "include_external": include_external,
        "counts": {
            "endpoint_rows": len(endpoint_rows),
            "group_rows": len(group_rows),
            "suggested_actions": sum(len(row["suggested_actions"]) for row in [*endpoint_rows, *group_rows]),
            "warnings": dict(sorted(warning_counts.items())),
        },
        "endpoint_rows": sorted(endpoint_rows, key=lambda row: str(row.get("name") or "").casefold()),
        "group_rows": sorted(group_rows, key=lambda row: str(row.get("name") or "").casefold()),
    }


def _alexa_to_ha_audit_report(
    hass: HomeAssistant,
    inventory: dict[str, Any],
    entity_registry: Any,
    device_registry: Any,
    area_registry: Any,
    *,
    domains: set[str],
    manufacturer: str,
    include_external: bool,
    ignore_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ignore_policy = ignore_policy or {}
    endpoints_by_id = {
        str(endpoint["endpoint_id"]): endpoint
        for endpoint in inventory.get("endpoints", [])
        if isinstance(endpoint, dict) and endpoint.get("endpoint_id")
    }
    group_ids_by_endpoint: dict[str, set[str]] = defaultdict(set)
    members_by_group_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for member in inventory.get("members", []):
        if not isinstance(member, dict):
            continue
        group_id = str(member.get("group_id") or "")
        member_id = str(member.get("member_id") or "")
        if group_id:
            members_by_group_id[group_id].append(member)
        if member_id and group_id:
            group_ids_by_endpoint[member_id].add(group_id)

    room_areas = _areas_by_room_name(
        _registry_values(area_registry, "areas", "async_list_areas"),
        lambda name: _alexa_room_name_for_area(hass, name),
    )
    room_groups = _groups_by_room_name(inventory.get("groups", []))
    group_by_id = {
        str(group["group_id"]): group
        for group in inventory.get("groups", [])
        if isinstance(group, dict) and group.get("group_id")
    }

    rows: list[dict[str, Any]] = []
    rooms: list[dict[str, Any]] = []
    ha_area_mismatches: list[dict[str, Any]] = []
    ha_area_missing: list[dict[str, Any]] = []
    ha_entity_missing: list[dict[str, Any]] = []
    external_endpoints: list[dict[str, Any]] = []
    allowed_external_endpoints: list[dict[str, Any]] = []
    unknown_members: list[dict[str, Any]] = []
    meta_groups: list[dict[str, Any]] = []
    empty_groups: list[dict[str, Any]] = []
    status_counts: dict[str, int] = defaultdict(int)

    def row_sort_key(row: dict[str, Any]) -> tuple[str, str, str]:
        return (
            str(row.get("group_name") or "").casefold(),
            str(row.get("status") or "").casefold(),
            str((row.get("endpoint") or {}).get("name") or row.get("member_name") or "").casefold(),
        )

    def append_row(row: dict[str, Any], room_status_counts: dict[str, int]) -> None:
        status = str(row.get("status") or "unknown")
        rows.append(row)
        room_status_counts[status] += 1
        status_counts[status] += 1
        if status == "area_mismatch":
            ha_area_mismatches.append(row)
        elif status == "ha_area_missing":
            ha_area_missing.append(row)
        elif status == "ha_entity_missing":
            ha_entity_missing.append(row)
        elif status == "external_endpoint":
            external_endpoints.append(row)
        elif status == "external_endpoint_allowed":
            allowed_external_endpoints.append(row)
        elif status == "unknown_member":
            unknown_members.append(row)

    groups = [group for group in inventory.get("groups", []) if isinstance(group, dict)]
    for group in sorted(groups, key=lambda item: str(item.get("name") or "").casefold()):
        group_id = str(group.get("group_id") or "")
        group_name = str(group.get("name") or "")
        group_members = sorted(members_by_group_id.get(group_id, []), key=lambda item: str(item.get("member_name") or "").casefold())
        is_meta_group = bool(group.get("child_group_ids") or group.get("child_group_count"))
        is_empty = not group_members and not group.get("member_count") and not is_meta_group
        if is_meta_group:
            meta_groups.append(public_group(group))
        if is_empty:
            empty_groups.append(public_group(group))

        room_status_counts: dict[str, int] = defaultdict(int)
        room_rows: list[dict[str, Any]] = []
        room_key = normalize_group_name(group_name)
        unique_group = bool(group_id) and len(room_groups.get(room_key, [])) == 1
        candidates = room_areas.get(room_key, {})
        group_area = next(iter(candidates.values())) if len(candidates) == 1 else None
        group_area_name = str(_registry_value(group_area, "name") or "") if group_area is not None else ""
        for member in group_members:
            member_id = str(member.get("member_id") or "")
            endpoint = endpoints_by_id.get(member_id)
            if endpoint is None:
                row = {
                    "group": public_group(group),
                    "group_name": group_name,
                    "group_matches_ha_area": bool(group_area),
                    "ha_area_for_group": group_area_name or None,
                    "member": public_member(member),
                    "member_name": member.get("member_name"),
                    "status": "unknown_member",
                    "reason": "member_not_found_in_endpoint_inventory",
                    "suggested_actions": [],
                }
                append_row(row, room_status_counts)
                room_rows.append(row)
                continue

            endpoint_manufacturer = str(endpoint.get("manufacturer") or member.get("manufacturer") or "")
            if manufacturer and endpoint_manufacturer != manufacturer:
                continue

            public = public_endpoint(endpoint)
            entity_id = endpoint.get("entity_id")
            domain = _entity_domain(entity_id)
            endpoint_group_ids = group_ids_by_endpoint.get(member_id, set())
            endpoint_group_names = sorted(
                [
                    str(group_by_id[item].get("name") or "")
                    for item in endpoint_group_ids
                    if item in group_by_id and group_by_id[item].get("name")
                ],
                key=str.casefold,
            )
            base_row = {
                "group": public_group(group),
                "group_name": group_name,
                "group_matches_ha_area": bool(group_area),
                "ha_area_for_group": group_area_name or None,
                "endpoint": public,
                "entity_id": entity_id,
                "domain": domain or None,
                "manufacturer": endpoint_manufacturer or None,
                "all_alexa_groups": endpoint_group_names,
                "status": "",
                "reason": "",
                "suggested_actions": [],
            }

            if endpoint_manufacturer != "Home Assistant":
                if not include_external:
                    continue
                external_policy, external_reason = _external_room_policy(endpoint, ignore_policy)
                suggested_actions = []
                if external_policy == "review" and unique_group and group_area is not None:
                    suggested_actions = [
                        {
                            "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                            "data": {
                                "group_name": group_name,
                                "name": endpoint.get("name"),
                                "manufacturer": endpoint_manufacturer,
                            },
                            "status": "manual_review",
                        }
                    ]
                row = {
                    **base_row,
                    "status": "external_endpoint" if external_policy == "review" else "external_endpoint_allowed",
                    "reason": external_reason,
                    "external_room_policy": external_policy,
                    "suggested_actions": suggested_actions,
                }
                append_row(row, room_status_counts)
                room_rows.append(row)
                continue

            if domains and domain not in domains:
                row = {**base_row, "status": "skipped_domain", "reason": "domain_not_selected"}
                append_row(row, room_status_counts)
                room_rows.append(row)
                continue

            area_id, area_name, area_source = _ha_entity_area_detail(
                str(entity_id) if entity_id else None,
                entity_registry,
                device_registry,
                area_registry,
            )
            if area_source == "entity_not_found" and entity_id and hass.states.get(str(entity_id)) is not None:
                area_source = "entity_not_in_registry"
            desired_room_name = _alexa_room_name_for_area(hass, area_name)
            desired_key = normalize_group_name(desired_room_name or "")
            is_in_desired_room = bool(desired_key and desired_key == room_key)
            destinations = room_groups.get(desired_key, [])
            suggested_actions: list[dict[str, Any]] = []
            if (desired_room_name and not is_in_desired_room and unique_group
                    and len(destinations) == 1 and destinations[0].get("group_id")):
                destination = destinations[0]
                if str(destination["group_id"]) not in endpoint_group_ids:
                    suggested_actions.append(
                        {
                            "service": SERVICE_ADD_ENDPOINT_TO_GROUP,
                            "data": {
                                "group_name": destination["name"],
                                "entity_id": entity_id,
                                "manufacturer": endpoint_manufacturer,
                            },
                        }
                    )
                suggested_actions.append(
                    {
                        "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                        "data": {
                            "group_name": group_name,
                            "entity_id": entity_id,
                            "manufacturer": endpoint_manufacturer,
                        },
                    }
                )
            elif (
                not area_name
                and group_area is not None
                and entity_id
                and area_source == "no_area"
                and len({
                    candidate_id
                    for name in endpoint_group_names
                    for candidate_id in room_areas.get(normalize_group_name(name), {})
                }) == 1
            ):
                suggested_actions.append(
                    {
                        "service": "config/entity_registry/update",
                        "data": {"entity_id": entity_id, "area_id": _area_id(group_area)},
                    }
                )

            if not entity_id or area_source == "entity_not_found":
                status = "ha_entity_missing"
                reason = "missing_ha_entity_id" if not entity_id else "entity_not_found_in_ha_registry"
            elif not area_name:
                if group_area is not None and area_source == "entity_not_in_registry":
                    status = "ok"
                    reason = "alexa_room_used_for_entity_not_in_registry"
                else:
                    status = "ha_area_missing"
                    reason = area_source
            elif is_in_desired_room:
                status = "ok"
                reason = "alexa_room_matches_mapped_ha_area"
            else:
                status = "area_mismatch"
                reason = "alexa_room_differs_from_mapped_ha_area"

            row = {
                **base_row,
                "ha_area_id": area_id,
                "ha_area": area_name,
                "ha_area_source": area_source,
                "desired_alexa_room": desired_room_name,
                "status": status,
                "reason": reason,
                "suggested_actions": suggested_actions,
            }
            append_row(row, room_status_counts)
            room_rows.append(row)

        rooms.append(
            {
                **public_group(group),
                "group_matches_ha_area": bool(group_area),
                "ha_area_for_group": group_area_name or None,
                "is_meta_group": is_meta_group,
                "is_empty": is_empty,
                "status_counts": dict(sorted(room_status_counts.items())),
                "members": sorted(room_rows, key=row_sort_key),
            }
        )

    covered_child_groups: dict[str, set[str]] = defaultdict(set)
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict) or endpoint.get("manufacturer") != "Home Assistant":
            continue
        endpoint_id = str(endpoint.get("endpoint_id") or "")
        if not endpoint_id:
            continue
        endpoint_group_names = {
            str(group_by_id[group_id].get("name") or "")
            for group_id in group_ids_by_endpoint.get(endpoint_id, set())
            if group_id in group_by_id and group_by_id[group_id].get("name")
        }
        if not endpoint_group_names:
            continue
        for child_entity_id in _ha_group_child_entities(
            hass, endpoint.get("entity_id"), entity_registry=entity_registry
        ):
            covered_child_groups[child_entity_id].update(endpoint_group_names)

    endpoint_ids_with_groups = set(group_ids_by_endpoint)
    homeless_endpoints = []
    ignored_homeless_endpoints = []
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict):
            continue
        endpoint_manufacturer = str(endpoint.get("manufacturer") or "")
        if manufacturer and endpoint_manufacturer != manufacturer:
            continue
        if endpoint_manufacturer != "Home Assistant" and not include_external:
            continue
        entity_id = endpoint.get("entity_id")
        domain = _entity_domain(entity_id)
        if endpoint_manufacturer == "Home Assistant" and domains and domain not in domains:
            continue
        endpoint_id = str(endpoint.get("endpoint_id") or "")
        if endpoint_id and endpoint_id not in endpoint_ids_with_groups:
            public = public_endpoint(endpoint)
            ignore_reason = _homeless_ignore_reason(public, ignore_policy)
            covered_groups = sorted(covered_child_groups.get(str(entity_id or ""), set()), key=str.casefold)
            if ignore_reason:
                ignored_homeless_endpoints.append({**public, "ignored_reason": ignore_reason})
            elif endpoint_manufacturer == "Home Assistant" and covered_groups:
                ignored_homeless_endpoints.append(
                    {
                        **public,
                        "ignored_reason": "covered_by_ha_group_endpoint_in_alexa_room",
                        "covered_by_alexa_groups": covered_groups,
                    }
                )
            else:
                homeless_endpoints.append(public)

    counts = {
        "groups": len([group for group in inventory.get("groups", []) if isinstance(group, dict)]),
        "rooms": len(rooms),
        "rows": len(rows),
        "ok": status_counts.get("ok", 0),
        "area_mismatch": len(ha_area_mismatches),
        "ha_area_missing": len(ha_area_missing),
        "ha_entity_missing": len(ha_entity_missing),
        "external_endpoints_in_rooms": len(external_endpoints),
        "allowed_external_endpoints_in_rooms": len(allowed_external_endpoints),
        "unknown_members": len(unknown_members),
        "skipped_domain": status_counts.get("skipped_domain", 0),
        "homeless_endpoints": len(homeless_endpoints),
        "ignored_homeless_endpoints": len(ignored_homeless_endpoints),
        "meta_groups": len(meta_groups),
        "empty_groups": len(empty_groups),
    }
    return {
        "counts": counts,
        "status_counts": dict(sorted(status_counts.items())),
        "rooms": sorted(rooms, key=lambda row: str(row.get("name") or "").casefold()),
        "ha_area_mismatches": sorted(ha_area_mismatches, key=row_sort_key),
        "ha_area_missing": sorted(ha_area_missing, key=row_sort_key),
        "ha_entity_missing": sorted(ha_entity_missing, key=row_sort_key),
        "external_endpoints_in_rooms": sorted(external_endpoints, key=row_sort_key),
        "allowed_external_endpoints_in_rooms": sorted(allowed_external_endpoints, key=row_sort_key),
        "unknown_members": sorted(unknown_members, key=row_sort_key),
        "homeless_endpoints": sorted(homeless_endpoints, key=lambda row: str(row.get("name") or "").casefold()),
        "ignored_homeless_endpoints": sorted(
            ignored_homeless_endpoints,
            key=lambda row: str(row.get("name") or "").casefold(),
        ),
        "meta_groups": sorted(meta_groups, key=lambda row: str(row.get("name") or "").casefold()),
        "empty_groups": sorted(empty_groups, key=lambda row: str(row.get("name") or "").casefold()),
        "rows": sorted(rows, key=row_sort_key),
    }


def _action_direction(service: str) -> str:
    if service in {SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP, SERVICE_RENAME_ENDPOINT, SERVICE_RENAME_GROUP}:
        return "alexa"
    if service in {"config/entity_registry/update", "config/device_registry/update"}:
        return "ha"
    if service in {SERVICE_DELETE_ENDPOINT, SERVICE_DELETE_GROUP}:
        return "delete"
    return "unknown"


def _action_risk(entry: dict[str, Any]) -> dict[str, Any]:
    service = str(entry.get("service") or "")
    data = entry.get("data") if isinstance(entry.get("data"), dict) else {}
    source_endpoint = entry.get("source_endpoint") if isinstance(entry.get("source_endpoint"), dict) else {}
    manufacturer = str(data.get("manufacturer") or source_endpoint.get("manufacturer") or "")
    reasons: list[str] = []
    level = "low"

    if service in {SERVICE_DELETE_ENDPOINT, SERVICE_DELETE_GROUP}:
        return {"risk_level": "blocked", "risk_reasons": ["destructive_delete"]}

    if service == SERVICE_REMOVE_ENDPOINT_FROM_GROUP:
        level = "medium"
        reasons.append("removes_alexa_room_membership")
    elif service in {"config/entity_registry/update", "config/device_registry/update"}:
        level = "medium"
        reasons.append("changes_home_assistant_registry")

    if manufacturer and manufacturer != "Home Assistant":
        level = "high"
        reasons.append("external_skill_or_native_endpoint")

    if service in {SERVICE_RENAME_ENDPOINT, SERVICE_RENAME_GROUP} and not data.get("expected_current_name"):
        level = "medium" if level == "low" else level
        reasons.append("missing_expected_current_name")

    if service in {SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP}:
        if not data.get("entity_id") and not data.get("endpoint_id") and not data.get("name"):
            level = "high"
            reasons.append("weak_endpoint_selector")
        if not data.get("group_name") and not data.get("group_id"):
            level = "high"
            reasons.append("weak_group_selector")

    if not reasons:
        reasons.append("direct_safe_selector")
    return {"risk_level": level, "risk_reasons": sorted(set(reasons))}


def _annotate_action(entry: dict[str, Any]) -> dict[str, Any]:
    service = str(entry.get("service") or "")
    risk = _action_risk(entry)
    return {
        **entry,
        "direction": _action_direction(service),
        **risk,
    }


def _bucket_annotated_action(
    action: dict[str, Any],
    safe_actions: list[dict[str, Any]],
    manual_review_actions: list[dict[str, Any]],
    blocked_actions: list[dict[str, Any]],
) -> None:
    risk_level = str(action.get("risk_level") or "")
    if risk_level == "blocked":
        blocked_actions.append(action)
    elif risk_level in {"medium", "high"}:
        manual_review_actions.append(action)
    else:
        safe_actions.append(action)


def _build_room_sync_plan_from_audit(
    audit_report: dict[str, Any],
    *,
    include_external: bool,
    include_empty_groups: bool,
) -> dict[str, Any]:
    safe_actions: list[dict[str, Any]] = []
    manual_review_actions: list[dict[str, Any]] = []
    blocked_actions: list[dict[str, Any]] = []

    for section in ("ha_area_mismatches", "ha_area_missing", "ha_entity_missing", "unknown_members"):
        rows = audit_report.get(section)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            for action in row.get("suggested_actions") or []:
                if not isinstance(action, dict):
                    continue
                entry = _annotate_action(
                    {
                        "section": section,
                        "reason": row.get("reason"),
                        "service": action.get("service"),
                        "data": action.get("data") or {},
                        "source_endpoint": row.get("endpoint"),
                        "source_group": row.get("group"),
                    }
                )
                _bucket_annotated_action(entry, safe_actions, manual_review_actions, blocked_actions)

    if include_external:
        for row in audit_report.get("external_endpoints_in_rooms", []):
            if not isinstance(row, dict):
                continue
            for action in row.get("suggested_actions") or []:
                if not isinstance(action, dict):
                    continue
                manual_review_actions.append(
                    _annotate_action(
                        {
                            "section": "external_endpoints_in_rooms",
                            "reason": row.get("reason"),
                            "service": action.get("service"),
                            "data": action.get("data") or {},
                            "source_endpoint": row.get("endpoint"),
                            "source_group": row.get("group"),
                            "review_reason": "external_endpoint_room_policy_requires_manual_confirmation",
                        }
                    )
                )

    for group in audit_report.get("empty_groups", []):
        if not isinstance(group, dict):
            continue
        entry = _annotate_action(
            {
                "section": "empty_groups",
                "reason": "empty_alexa_group",
                "service": SERVICE_DELETE_GROUP,
                "data": {
                    "group_name": group.get("name"),
                    "expected_current_name": group.get("name"),
                    "confirm": True,
                },
                "source_group": group,
            }
        )
        if include_empty_groups:
            manual_review_actions.append({**entry, "review_reason": "delete_group_requires_explicit_execute"})
        else:
            blocked_actions.append({**entry, "blocked_reason": "include_empty_groups_false"})

    actions_by_direction: dict[str, int] = defaultdict(int)
    for action in [*safe_actions, *manual_review_actions, *blocked_actions]:
        actions_by_direction[str(action.get("direction") or "unknown")] += 1

    return {
        "counts": {
            "safe_actions": len(safe_actions),
            "manual_review_actions": len(manual_review_actions),
            "blocked_actions": len(blocked_actions),
            "actions_by_direction": dict(sorted(actions_by_direction.items())),
        },
        "safe_actions": safe_actions,
        "manual_review_actions": manual_review_actions,
        "blocked_actions": blocked_actions,
    }


def _async_register_services(hass: HomeAssistant) -> None:
    runtime = hass.data[DOMAIN]
    if runtime.get(DATA_SERVICES_REGISTERED):
        return
    registered = runtime[_REGISTERED_SERVICES] = []

    async def start_discovery(call: ServiceCall) -> None:
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))
        skill_id = str(call.data.get("skill_id") or "")
        skill_stage = str(call.data.get("skill_stage") or "LIVE")
        if not skill_id:
            report = {
                "execute": execute,
                "status": "BLOCKED",
                "ok": False,
                "reason": "missing_skill_id",
                "message": "Pass the production AASKA/Home Assistant skill_id explicitly.",
            }
        elif execute and not confirm:
            report = {
                "execute": execute,
                "skill_id_masked": "provided",
                "skill_stage": skill_stage,
                "status": "BLOCKED",
                "ok": False,
                "reason": "execute_requires_confirm_true",
            }
        else:
            report = await client.async_start_discovery(
                skill_id=skill_id,
                skill_stage=skill_stage,
                request_id=call.data.get("request_id"),
                pams_partner_id=call.data.get("pams_partner_id"),
                execute=execute,
            )
        path = await client.async_write_report(SERVICE_START_DISCOVERY, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_start_discovery"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {"service": SERVICE_START_DISCOVERY, "path": path, "report": report},
        )

    _native_ctx = NativeHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        report_path_from_call=_report_path_from_call,
        report_path_from_raw=_report_path_from_raw,
        load_yaml_mapping=_load_yaml_mapping,
        native_discovery_preview_report=_native_discovery_preview_report,
        native_readiness_report=_native_readiness_report,
        native_directive_plan_report=_native_directive_plan_report,
        native_handler_fixture_report=_native_handler_fixture_report,
        native_state_report_preview=_native_state_report_preview,
    )
    _voice_ctx = VoiceHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        voice_ready_sources=VOICE_READY_SOURCES,
        build_voice_ready_report=_build_voice_ready_report,
        build_attention_report=_build_attention_report,
        voice_surface_report=_voice_surface_report,
        voice_command_report=_voice_command_report,
    )
    _reports_ctx = ReportsHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        report_path_from_raw=_report_path_from_raw,
        inventory_diff_count_keys=INVENTORY_DIFF_COUNT_KEYS,
        diff_inventory_reports=_diff_inventory_reports,
        build_post_discovery_drift_report=_build_post_discovery_drift_report,
        rooms_report_from_inventory=_rooms_report_from_inventory,
        room_membership_editor_report=_room_membership_editor_report,
        complex_device_policy_report=_complex_device_policy_report,
        rename_advisor_report=_rename_advisor_report,
        homeless_triage_report=_homeless_triage_report,
        load_ignore_policy=partial(_load_configured_ignore_policy, hass),
    )
    _policy_ctx = PolicyHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        report_path_from_raw=_report_path_from_raw,
        report_path_from_call=_report_path_from_call,
        read_ignore_policy_for_validation=partial(_read_configured_ignore_policy_for_validation, hass),
        validate_ignore_policy_report=_validate_ignore_policy_report,
        policy_editor_report=_policy_editor_report,
        build_approved_policy_plan_report=_build_approved_policy_plan_report,
    )
    _yaml_ctx = YamlHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        report_path_from_call=_report_path_from_call,
        report_path_from_raw=_report_path_from_raw,
        load_yaml_mapping=_load_yaml_mapping,
        audit_alexa_yaml_report=_audit_alexa_yaml_report,
        build_alexa_yaml_plan_report=_build_alexa_yaml_plan_report,
        yaml_editor_report=_yaml_editor_report,
        build_yaml_cleanup_plan_report=_build_yaml_cleanup_plan_report,
        build_semantic_yaml_plan_report=_build_semantic_yaml_plan_report,
        build_approved_yaml_plan_report=_build_approved_yaml_plan_report,
        render_alexa_yaml_report=_render_alexa_yaml_report,
    )
    _semantic_ctx = SemanticHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        report_path_from_call=_report_path_from_call,
        load_yaml_mapping=_load_yaml_mapping,
        load_optional_yaml_mapping=_load_optional_yaml_mapping,
        semantic_policy_validation_report=_semantic_policy_validation_report,
        semantic_device_model_report=_semantic_device_model_report,
        master_feature_wizard_report=_master_feature_wizard_report,
        master_feature_create_plan_report=_master_feature_create_plan_report,
        render_semantic_policy_report=_render_semantic_policy_report,
        title_from_slug=_title_from_slug,
        supported_features_from_light_attrs=_supported_features_from_light_attrs,
        normalized_supported_features=_normalized_supported_features,
    )
    _rooms_ctx = RoomsHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        load_ignore_policy=partial(_load_configured_ignore_policy, hass),
        alexa_to_ha_audit_report=_alexa_to_ha_audit_report,
        build_room_sync_plan_from_audit=_build_room_sync_plan_from_audit,
        room_assignment_editor_report=_room_assignment_editor_report,
        alexa_room_name_for_area=_alexa_room_name_for_area,
        registry_value=_registry_value,
        registry_values=_registry_values,
        ha_entity_area_detail=_ha_entity_area_detail,
        area_id=_area_id,
    )
    _planning_ctx = PlanningHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        report_path_from_call=_report_path_from_call,
        rooms_report_from_inventory=_rooms_report_from_inventory,
        complex_device_policy_report=_complex_device_policy_report,
        annotate_action=_annotate_action,
        bucket_annotated_action=_bucket_annotated_action,
    )
    _repair_ctx = RepairHandlerContext(
        get_client=_client,
        output_dir=_output_dir,
        alexa_room_name_for_area=_alexa_room_name_for_area,
        area_id=_area_id,
        entity_domain=_entity_domain,
        ha_entity_area_detail=_ha_entity_area_detail,
        registry_item=_registry_item,
        registry_value=_registry_value,
        registry_values=_registry_values,
        public_area=_public_area,
    )

    async def apply_semantic_policy(call: ServiceCall) -> None:
        client = _client(hass)
        render_path = _report_path_from_call(client, call, SERVICE_RENDER_SEMANTIC_POLICY)
        config_path = client.config_path.resolve()
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))

        def read_render_and_apply() -> dict[str, Any]:
            render_report = _read_json_path(render_path)
            render_report["path"] = str(render_path)
            return _apply_semantic_policy_report(
                render_report,
                config_path,
                resolve_policy_path(hass, call.data.get("semantic_policy_path"), "semantic_devices.yaml"),
                execute=execute,
                confirm=confirm,
            )

        report = await hass.async_add_executor_job(read_render_and_apply)
        path = await client.async_write_report(SERVICE_APPLY_SEMANTIC_POLICY, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_apply_semantic_policy"] = report
        hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_APPLY_SEMANTIC_POLICY, "path": path, "counts": report["counts"]})
        _observe_apply_result(SERVICE_APPLY_SEMANTIC_POLICY, execute, report["counts"], path)

    async def apply_alexa_yaml_plan(call: ServiceCall) -> None:
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))
        max_actions = int(call.data.get("max_actions", 10))
        config_path = client.config_path.resolve()

        def apply_plan() -> dict[str, Any]:
            if call.data.get("plan_path") or call.data.get("report_path"):
                plan_path = _report_path_from_call(client, call, SERVICE_BUILD_ALEXA_YAML_PLAN)
            else:
                output_dir = _output_dir(hass, call)
                candidates = [
                    *_latest_report_paths(config_path, output_dir, SERVICE_BUILD_APPROVED_YAML_PLAN, 1),
                    *_latest_report_paths(config_path, output_dir, SERVICE_BUILD_ALEXA_YAML_PLAN, 1),
                ]
                if not candidates:
                    raise HomeAssistantError(
                        f"No {SERVICE_BUILD_ALEXA_YAML_PLAN} or {SERVICE_BUILD_APPROVED_YAML_PLAN} report found"
                    )
                plan_path = max(candidates, key=lambda path: path.stat().st_mtime)
            plan_report, source_report = _read_apply_source(plan_path, call)
            plan_report["path"] = str(plan_path)
            raw_selected_actions = call.data.get("actions", [])
            selected_actions = []
            if raw_selected_actions != []:
                selected_actions = _selected_yaml_actions(
                    _validated_yaml_actions(plan_report, raw_selected_actions, allow_review=not execute)
                )
            elif plan_report.get("safe_actions") != []:
                _validated_yaml_actions(plan_report, plan_report.get("safe_actions"), allow_review=False)
            raw_yaml_path = call.data.get("yaml_path") or plan_report.get("source_yaml_path") or plan_report.get("yaml_path") or "alexa.yaml"
            yaml_path = _config_child_path(config_path, raw_yaml_path, default_name="alexa.yaml", label="Alexa YAML")
            original_bytes, original_text = _read_original(yaml_path)
            updated_text, results = _apply_alexa_yaml_plan_to_text(
                original_text,
                plan_report,
                max_actions=max_actions,
                selected_actions=selected_actions if raw_selected_actions != [] else None,
            )
            changed = updated_text != original_text
            diff = list(
                difflib.unified_diff(
                    original_text.splitlines(),
                    updated_text.splitlines(),
                    fromfile=str(yaml_path),
                    tofile=f"{yaml_path} (planned)",
                    lineterm="",
                )
            )
            backup_path = None
            status = "DRY_RUN"
            if execute and not confirm:
                status = "BLOCKED"
                for result in results:
                    if result.get("status") == "PLANNED":
                        result["status"] = "BLOCKED"
                        result["reason"] = "execute_requires_confirm_true"
            elif execute and confirm:
                status = "EXECUTED" if changed else "NO_CHANGE"
                if changed:
                    backup_path = _backup_before_write(yaml_path, original_bytes)
                    _atomic_write_text(yaml_path, updated_text)
                for result in results:
                    if result.get("status") == "PLANNED":
                        result["status"] = "EXECUTED" if changed else "NO_CHANGE"
            else:
                for result in results:
                    if result.get("status") == "PLANNED":
                        result["status"] = "DRY_RUN"

            counts = {
                "results": len(results),
                "planned": sum(1 for result in results if result.get("status") in {"DRY_RUN", "EXECUTED", "NO_CHANGE"}),
                "applied": sum(1 for result in results if result.get("status") == "EXECUTED"),
                "blocked": sum(1 for result in results if result.get("status") == "BLOCKED"),
                "skipped": sum(1 for result in results if result.get("status") == "SKIPPED"),
                "changed": 1 if changed else 0,
            }
            return {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "execute": execute,
                "confirm": confirm,
                "selected_actions": len(selected_actions),
                "selected_actions_requested": len(raw_selected_actions) if isinstance(raw_selected_actions, list) else 0,
                "status": status,
                "plan_path": str(plan_path),
                "source_report": source_report,
                "recommended_expected_source_hash": source_report["sha256"],
                "yaml_path": str(yaml_path),
                "backup_path": backup_path,
                "changed": changed,
                "counts": counts,
                "results": results,
                "unified_diff": diff,
            }

        report = await hass.async_add_executor_job(apply_plan)
        path = await client.async_write_report(SERVICE_APPLY_ALEXA_YAML_PLAN, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_apply_alexa_yaml_plan"] = report
        hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_APPLY_ALEXA_YAML_PLAN, "path": path, "counts": report["counts"], "source_sha256": report.get("source_report", {}).get("sha256")})

    async def apply_repair_plan(call: ServiceCall) -> None:
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))
        allow_delete = bool(call.data.get("allow_delete", False))
        sections = {str(section) for section in call.data.get("sections", [])}
        max_actions = int(call.data.get("max_actions", 50))
        if max_actions < 1:
            raise HomeAssistantError("max_actions must be at least 1")
        if execute and not confirm:
            raise HomeAssistantError("apply_repair_plan requires confirm=true when execute=true")

        path = _report_path_from_call(client, call, SERVICE_BUILD_REPAIR_PLAN)

        plan, source = await hass.async_add_executor_job(_read_apply_source, path, call)
        if "physical_contract_version" in plan:
            from .physical_plan import apply_physical_plan
            if sections != {"physical_changes"}:
                raise HomeAssistantError("Physical corrections require sections=['physical_changes'] explicitly")
            if execute and not call.data.get("expected_source_hash"):
                raise HomeAssistantError("Physical corrections require the reviewed expected_source_hash")
            report = await apply_physical_plan(hass, client, plan, execute=execute, max_actions=max_actions)
            report.update(plan_path=str(path), source_report=source, sections=["physical_changes"])
            report_path = await client.async_write_report(SERVICE_APPLY_REPAIR_PLAN, report, _output_dir(hass, call))
            hass.data[DOMAIN]["last_apply_repair_plan"] = report
            hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_APPLY_REPAIR_PLAN, "path": report_path, "counts": report["counts"]})
            _observe_apply_result(SERVICE_APPLY_REPAIR_PLAN, execute, report["counts"], report_path)
            return
        findings = plan.get("findings") if isinstance(plan.get("findings"), dict) else {}
        if not sections:
            sections = set(findings)

        # Two directions can be valid alternatives for the same mismatch.
        # Check the whole selection before max_actions or iteration order can pick one.
        conflicts = _conflicting_room_repairs(findings, sections)
        if conflicts and execute:
            raise ServiceValidationError(
                "Conflicting repair directions. Select either room_membership or ha_area_suggestions."
            )

        entity_registry = er.async_get(hass)
        results: list[dict[str, Any]] = []
        planned = 0
        applied = 0
        skipped = 0
        failed = 0
        before_inventory = await _fetch_inventory_before_execute(client, execute)
        attempted_group_creations: set[str] = set()
        failed_room_adds: set[str] = set()

        async def run_action(section: str, row: dict[str, Any], action: dict[str, Any]) -> dict[str, Any]:
            service = str(action.get("service") or "")
            data = dict(action.get("data") or {})
            base = {
                "section": section,
                "service": service,
                "data": data,
                "source_endpoint": row.get("endpoint"),
                "status": "DRY_RUN",
                "ok": False,
                "errors": [],
            }
            rollback_action = _rollback_action_for_plan_action(section, row, service, data)
            if rollback_action:
                base["rollback_action"] = rollback_action

            if service == SERVICE_DELETE_ENDPOINT and not allow_delete:
                return {**base, "status": "SKIPPED", "reason": "delete_not_allowed"}
            if section in {"room_membership", "ha_area_suggestions"} and row.get("entity_id") in conflicts:
                return {**base, "status": "SKIPPED", "reason": "conflicting_repair_directions"}

            endpoint_id, group_id = data.get("endpoint_id"), data.get("group_id")
            if section in {"orphan_home_assistant_endpoints", "room_membership", "ha_area_suggestions"}:
                entity_id = data.get("entity_id")
                if not entity_id or entity_id != row.get("entity_id"):
                    return {**base, "status": "SKIPPED", "reason": "repair_endpoint_changed"}
                if service == SERVICE_REMOVE_ENDPOINT_FROM_GROUP and entity_id in failed_room_adds:
                    return {**base, "status": "SKIPPED", "reason": "target_group_add_failed_or_uncertain"}
                if execute:
                    try:
                        inventory = await client.async_fetch_inventory()
                    except Exception as err:  # noqa: BLE001
                        return {**base, "status": "ERROR", "errors": [f"repair_inventory_failed:{type(err).__name__}"]}
                    try:
                        endpoint_id, group_id = _repair_room_selectors(
                            inventory, section, row, data, remove=service == SERVICE_REMOVE_ENDPOINT_FROM_GROUP
                        )
                    except ValueError as err:
                        return {**base, "status": "SKIPPED", "reason": str(err)}

                if section == "orphan_home_assistant_endpoints":
                    if (_registry_item(entity_registry, "async_get", "entities", entity_id) is not None
                            or hass.states.get(entity_id) is not None):
                        return {**base, "status": "SKIPPED", "reason": "ha_entity_present"}
                elif section == "room_membership":
                    area_id, area_name, _ = _ha_entity_area_detail(
                        entity_id, entity_registry, dr.async_get(hass), ar.async_get(hass)
                    )
                    desired = _alexa_room_name_for_area(hass, area_name)
                    if (not desired or area_id != row.get("ha_area_id") or normalize_group_name(desired)
                            != normalize_group_name(str((row.get("desired_group") or {}).get("name") or ""))):
                        return {**base, "status": "SKIPPED", "reason": "repair_area_mapping_changed"}
                else:
                    current = _ha_area_assignment_snapshot(entity_registry, dr.async_get(hass), entity_id)
                    candidates = _matching_ha_area_candidates(
                        hass, _rooms_ctx, ar.async_get(hass), row.get("alexa_groups") or []
                    )
                    if (not current["entity_exists"] or current != row.get("area_preconditions")
                            or _ha_area_assignment_target(current) != "entity" or len(candidates) != 1
                            or _area_id(candidates[0]) != data.get("area_id")
                            or (row.get("suggested_area") or {}).get("area_id") != data.get("area_id")):
                        return {**base, "status": "SKIPPED", "reason": "stale_area_suggestion"}
                    base.update(entity_id=entity_id, assignment_target="entity", current_area_preconditions=current,
                                suggested_area_id=data["area_id"])
                    base["rollback_action"] = {
                        "service": "config/entity_registry/update",
                        "data": {"entity_id": entity_id, "area_id": current["entity_area_id"]},
                    }
            if service == "create_group":
                if section != "missing_alexa_groups" or "missing_alexa_groups" not in (call.data.get("sections") or []):
                    return {**base, "status": "SKIPPED", "reason": "create_group_requires_explicit_section"}
                if action.get("creation_contract_version") != 1:
                    return {**base, "status": "SKIPPED", "reason": "create_group_requires_fresh_plan"}
                group_name = data.get("group_name")
                entity_id = row.get("entity_id")
                if not isinstance(group_name, str) or not group_name.strip() or not entity_id or row.get("desired_alexa_group") != group_name:
                    return {**base, "status": "SKIPPED", "reason": "create_group_invalid_plan_target"}
                area_id, area_name, _ = _ha_entity_area_detail(
                    str(entity_id), entity_registry, dr.async_get(hass), ar.async_get(hass)
                )
                if not area_id or area_id != row.get("ha_area_id") or _alexa_room_name_for_area(hass, area_name) != group_name:
                    return {**base, "status": "SKIPPED", "reason": "create_group_stale_area_mapping"}
                group_key = normalize_group_name(group_name)
                if group_key in attempted_group_creations:
                    return {**base, "status": "SKIPPED", "reason": "create_group_already_attempted_in_apply"}
                # An uncertain write may already have succeeded remotely. Mark
                # the name before any await; a later plan row must never retry it.
                attempted_group_creations.add(group_key)
                try:
                    report = await client.async_create_group(group_name, execute=execute)
                except Exception as err:  # noqa: BLE001
                    return {**base, "status": "ERROR", "errors": [f"create_group_failed:{type(err).__name__}"],
                            "outcome": "unverified_do_not_retry"}
                return {**base, "status": report.get("status", "ERROR"), "ok": report.get("ok") is True,
                        "errors": report.get("errors") or [], "reason": report.get("reason"), "result": report}

            try:
                if service == SERVICE_RENAME_ENDPOINT:
                    if not data.get("new_name"):
                        return {**base, "status": "SKIPPED", "reason": "missing_new_name"}
                    if not execute:
                        return base
                    report = await client.async_rename_endpoint(
                        {
                            "entity_id": data.get("entity_id"),
                            "name": data.get("name"),
                            "endpoint_id": data.get("endpoint_id"),
                            "manufacturer": data.get("manufacturer"),
                        },
                        str(data["new_name"]),
                        expected_current_name=data.get("expected_current_name"),
                        execute=True,
                        allow_multiple=False,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service == SERVICE_RENAME_GROUP:
                    if not data.get("new_name"):
                        return {**base, "status": "SKIPPED", "reason": "missing_new_name"}
                    if not execute:
                        return base
                    report = await client.async_rename_group(
                        {"group_id": data.get("group_id"), "group_name": data.get("group_name")},
                        str(data["new_name"]),
                        expected_current_name=data.get("expected_current_name"),
                        execute=True,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service in {SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP}:
                    operation = "ADD" if service == SERVICE_ADD_ENDPOINT_TO_GROUP else "REMOVE"
                    if not data.get("group_name") and not data.get("group_id"):
                        return {**base, "status": "SKIPPED", "reason": "missing_group_selector"}
                    if not data.get("entity_id") and not data.get("name") and not data.get("endpoint_id"):
                        return {**base, "status": "SKIPPED", "reason": "missing_endpoint_selector"}
                    if not execute:
                        return base
                    report = await client.async_update_group_membership(
                        {"group_id": group_id, "group_name": data.get("group_name")},
                        {
                            "entity_id": data.get("entity_id"),
                            "name": data.get("name"),
                            "endpoint_id": endpoint_id,
                            "manufacturer": data.get("manufacturer"),
                        },
                        operation,
                        execute=True,
                        allow_multiple_endpoints=False,
                    )
                    ok = bool(report.get("rows")) and all(item.get("ok") and not item.get("errors") for item in report["rows"])
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service == SERVICE_DELETE_ENDPOINT:
                    if not data.get("expected_current_name"):
                        return {**base, "status": "SKIPPED", "reason": "missing_expected_current_name"}
                    if not execute:
                        return base
                    report = await client.async_delete_endpoint(
                        {
                            "entity_id": data.get("entity_id"),
                            "name": data.get("name"),
                            "endpoint_id": endpoint_id,
                            "manufacturer": data.get("manufacturer"),
                        },
                        expected_current_name=data.get("expected_current_name"),
                        confirm=confirm,
                        execute=True,
                        allow_multiple=False,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service == "config/entity_registry/update":
                    entity_id = data.get("entity_id")
                    if not entity_id or "area_id" not in data or data.get("area_id") == "":
                        return {**base, "status": "SKIPPED", "reason": "missing_entity_or_area"}
                    if not execute:
                        return base
                    area_id = data.get("area_id")
                    entity_registry.async_update_entity(
                        str(entity_id),
                        area_id=str(area_id) if area_id is not None else None,
                    )
                    if section == "ha_area_suggestions" and _ha_area_assignment_snapshot(
                        entity_registry, dr.async_get(hass), entity_id
                    ) != {**current, "entity_area_id": area_id}:
                        return {**base, "status": "ERROR", "errors": ["repair_area_update_not_verified"]}
                    return {**base, "status": "EXECUTED", "ok": True}

                return {**base, "status": "SKIPPED", "reason": "unsupported_service"}
            except Exception as err:  # noqa: BLE001
                return {**base, "status": "ERROR", "errors": [str(err)]}

        for section, rows in findings.items():
            if section not in sections:
                continue
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                for action in row.get("suggested_actions") or []:
                    if planned >= max_actions:
                        results.append(
                            {
                                "section": section,
                                "service": str((action or {}).get("service") or ""),
                                "status": "SKIPPED",
                                "reason": "max_actions_reached",
                                "ok": False,
                            }
                        )
                        skipped += 1
                        continue
                    if not isinstance(action, dict):
                        continue
                    planned += 1
                    result = await run_action(section, row, action)
                    results.append(result)
                    if (execute and section == "room_membership" and action.get("service") == SERVICE_ADD_ENDPOINT_TO_GROUP
                            and not result.get("ok")):
                        failed_room_adds.add(row.get("entity_id"))
                    if result.get("status") == "EXECUTED" and result.get("ok"):
                        applied += 1
                    elif result.get("status") == "ERROR" or (result.get("status") == "EXECUTED" and not result.get("ok")):
                        failed += 1
                    elif result.get("status") == "SKIPPED":
                        skipped += 1

        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        report = {
            "execute": execute,
            "allow_delete": allow_delete,
            "plan_path": str(path),
            "sections": sorted(sections),
            "counts": {
                "planned": planned,
                "applied": applied,
                "skipped": skipped,
                "failed": failed,
                "results": len(results),
            },
            "results": results,
        }
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        output_path = await client.async_write_report(SERVICE_APPLY_REPAIR_PLAN, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_apply_repair_plan"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {"service": SERVICE_APPLY_REPAIR_PLAN, "path": output_path, "counts": report["counts"]},
        )
        _observe_apply_result(SERVICE_APPLY_REPAIR_PLAN, execute, report["counts"], output_path)

    async def rollback_apply_report(call: ServiceCall) -> None:
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        sections = {str(section) for section in call.data.get("sections", [])}
        max_actions = int(call.data.get("max_actions", 50))
        if max_actions < 1:
            raise HomeAssistantError("max_actions must be at least 1")

        path = _report_path_from_call(client, call, SERVICE_APPLY_REPAIR_PLAN)

        def read_report() -> dict[str, Any]:
            return json.loads(path.read_text(encoding="utf-8"))

        apply_report = await hass.async_add_executor_job(read_report)
        source_results = apply_report.get("results") if isinstance(apply_report.get("results"), list) else []
        if not sections:
            sections = {
                str(result.get("section"))
                for result in source_results
                if isinstance(result, dict) and result.get("section")
            }

        entity_registry = er.async_get(hass)
        results: list[dict[str, Any]] = []
        planned = 0
        applied = 0
        skipped = 0
        failed = 0
        before_inventory = await _fetch_inventory_before_execute(client, execute)

        async def run_action(source: dict[str, Any], action: dict[str, Any], action_source: str) -> dict[str, Any]:
            service = str(action.get("service") or "")
            data = dict(action.get("data") or {})
            section = str(source.get("section") or "")
            base = {
                "section": section,
                "service": service,
                "data": data,
                "rollback_action_source": action_source,
                "source_service": source.get("service"),
                "source_status": source.get("status"),
                "status": "DRY_RUN",
                "ok": False,
                "errors": [],
            }

            if source.get("status") != "EXECUTED" or not source.get("ok"):
                return {**base, "status": "SKIPPED", "reason": "source_not_successfully_executed"}

            try:
                if service == SERVICE_RENAME_ENDPOINT:
                    if not data.get("new_name"):
                        return {**base, "status": "SKIPPED", "reason": "missing_new_name"}
                    if not execute:
                        return base
                    report = await client.async_rename_endpoint(
                        {
                            "entity_id": data.get("entity_id"),
                            "endpoint_id": data.get("endpoint_id"),
                            "manufacturer": data.get("manufacturer"),
                        },
                        str(data["new_name"]),
                        expected_current_name=data.get("expected_current_name"),
                        execute=True,
                        allow_multiple=False,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service == SERVICE_RENAME_GROUP:
                    if not data.get("new_name"):
                        return {**base, "status": "SKIPPED", "reason": "missing_new_name"}
                    if not execute:
                        return base
                    report = await client.async_rename_group(
                        {"group_id": data.get("group_id"), "group_name": data.get("group_name")},
                        str(data["new_name"]),
                        expected_current_name=data.get("expected_current_name"),
                        execute=True,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service in {SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP}:
                    operation = "ADD" if service == SERVICE_ADD_ENDPOINT_TO_GROUP else "REMOVE"
                    if not data.get("group_name") and not data.get("group_id"):
                        return {**base, "status": "SKIPPED", "reason": "missing_group_selector"}
                    if not data.get("entity_id") and not data.get("name") and not data.get("endpoint_id"):
                        return {**base, "status": "SKIPPED", "reason": "missing_endpoint_selector"}
                    if not execute:
                        return base
                    report = await client.async_update_group_membership(
                        {"group_id": data.get("group_id"), "group_name": data.get("group_name")},
                        {
                            "entity_id": data.get("entity_id"),
                            "name": data.get("name"),
                            "endpoint_id": data.get("endpoint_id"),
                            "manufacturer": data.get("manufacturer"),
                        },
                        operation,
                        execute=True,
                        allow_multiple_endpoints=False,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service == "config/entity_registry/update":
                    entity_id = data.get("entity_id")
                    if not entity_id or "area_id" not in data or data.get("area_id") == "":
                        return {**base, "status": "SKIPPED", "reason": "missing_entity_or_area"}
                    area_id = data.get("area_id")
                    if section == "ha_area_suggestions":
                        # The apply report already records the explicit area and device inheritance.
                        previous = source.get("current_area_preconditions")
                        if (
                            source.get("assignment_target") != "entity"
                            or source.get("entity_id") != entity_id
                            or not source.get("suggested_area_id")
                            or not isinstance(previous, dict)
                            or previous.get("version") != 2 or not previous.get("entity_exists")
                            or previous.get("entity_area_id") != area_id
                        ):
                            return {**base, "status": "SKIPPED", "reason": "entity_area_rollback_preconditions_missing"}
                        device_registry = dr.async_get(hass)
                        current = _ha_area_assignment_snapshot(entity_registry, device_registry, entity_id)
                        if current != {**previous, "entity_area_id": source["suggested_area_id"]}:
                            return {**base, "status": "SKIPPED", "reason": "stale_entity_area_rollback"}
                        if area_id is not None and _registry_item(
                            ar.async_get(hass), "async_get_area", "areas", str(area_id)
                        ) is None:
                            return {**base, "status": "SKIPPED", "reason": "suggested_ha_area_not_found"}
                    if not execute:
                        return base
                    entity_registry.async_update_entity(
                        str(entity_id),
                        area_id=str(area_id) if area_id is not None else None,
                    )
                    if section == "ha_area_suggestions" and _ha_area_assignment_snapshot(
                        entity_registry, device_registry, entity_id
                    ) != previous:
                        raise HomeAssistantError("HA entity area rollback could not be verified")
                    return {**base, "status": "EXECUTED", "ok": True}

                if service == "config/device_registry/update":
                    device_id = str(data.get("device_id") or "")
                    expected = action.get("expected_device_state")
                    if (
                        not device_id or "area_id" not in data or data.get("area_id") == ""
                        or source.get("assignment_target") != "device"
                        or source.get("target_device_id") != device_id
                        or not isinstance(expected, dict) or expected.get("device_id") != device_id
                    ):
                        return {**base, "status": "SKIPPED", "reason": "device_area_rollback_preconditions_missing"}
                    device_registry = dr.async_get(hass)
                    current = _ha_device_area_snapshot(entity_registry, device_registry, device_id)
                    if current != expected:
                        return {**base, "status": "SKIPPED", "reason": "stale_device_area_rollback"}
                    if not current["main_device"] or current["child_device_ids"]:
                        return {**base, "status": "SKIPPED", "reason": "device_area_assignment_unsupported"}
                    area_id = data.get("area_id")
                    if area_id is not None and _registry_item(
                        ar.async_get(hass), "async_get_area", "areas", str(area_id)
                    ) is None:
                        return {**base, "status": "SKIPPED", "reason": "suggested_ha_area_not_found"}
                    if not execute:
                        return base
                    device_registry.async_update_device(device_id, area_id=str(area_id) if area_id is not None else None)
                    after = _ha_device_area_snapshot(entity_registry, device_registry, device_id)
                    if after != {**expected, "area_id": area_id}:
                        raise HomeAssistantError("HA device area rollback could not be verified")
                    return {**base, "status": "EXECUTED", "ok": True}

                if service == SERVICE_DELETE_ENDPOINT:
                    return {**base, "status": "SKIPPED", "reason": "delete_rollback_not_supported"}

                return {**base, "status": "SKIPPED", "reason": "unsupported_service"}
            except Exception as err:  # noqa: BLE001
                return {**base, "status": "ERROR", "errors": [str(err)]}

        for source in source_results:
            if not isinstance(source, dict):
                continue
            section = str(source.get("section") or "")
            if section not in sections:
                continue
            action, action_source = _rollback_action_from_apply_result(source)
            if not isinstance(action, dict):
                continue
            if planned >= max_actions:
                results.append(
                    {
                        "section": section,
                        "service": str(action.get("service") or ""),
                        "status": "SKIPPED",
                        "reason": "max_actions_reached",
                        "ok": False,
                    }
                )
                skipped += 1
                continue
            planned += 1
            result = await run_action(source, action, action_source)
            results.append(result)
            if result.get("status") == "EXECUTED" and result.get("ok"):
                applied += 1
            elif result.get("status") == "ERROR" or (result.get("status") == "EXECUTED" and not result.get("ok")):
                failed += 1
            elif result.get("status") == "SKIPPED":
                skipped += 1

        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        report = {
            "execute": execute,
            "apply_report_path": str(path),
            "sections": sorted(sections),
            "counts": {
                "planned": planned,
                "applied": applied,
                "skipped": skipped,
                "failed": failed,
                "results": len(results),
            },
            "results": results,
        }
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        output_path = await client.async_write_report(SERVICE_ROLLBACK_APPLY_REPORT, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_rollback_apply_report"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {"service": SERVICE_ROLLBACK_APPLY_REPORT, "path": output_path, "counts": report["counts"]},
        )

    async def apply_autofix_plan(call: ServiceCall) -> None:
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))
        include_manual_review = bool(call.data.get("include_manual_review", False))
        allow_delete_groups = bool(call.data.get("allow_delete_groups", False))
        max_actions = int(call.data.get("max_actions", 50))
        if max_actions < 1:
            raise HomeAssistantError("max_actions must be at least 1")
        if execute and not confirm:
            raise HomeAssistantError("apply_autofix_plan requires confirm=true when execute=true")

        plan_path = _report_path_from_call(client, call, SERVICE_BUILD_AUTOFIX_PLAN)

        def read_plan() -> dict[str, Any]:
            return _read_json_path(plan_path)

        plan = await hass.async_add_executor_job(read_plan)
        source_actions = list(plan.get("safe_actions") or [])
        if include_manual_review:
            source_actions.extend(plan.get("manual_review_actions") or [])

        entity_registry = er.async_get(hass)
        results: list[dict[str, Any]] = []
        applied = skipped = failed = planned = 0
        before_inventory = await _fetch_inventory_before_execute(client, execute)

        async def run_action(action: dict[str, Any]) -> dict[str, Any]:
            service = str(action.get("service") or "")
            data = dict(action.get("data") or {})
            base = {
                "section": action.get("section"),
                "service": service,
                "data": data,
                "status": "DRY_RUN",
                "ok": False,
                "errors": [],
            }
            try:
                if service == SERVICE_RENAME_ENDPOINT:
                    if not data.get("new_name"):
                        return {**base, "status": "SKIPPED", "reason": "missing_new_name"}
                    if not execute:
                        return base
                    report = await client.async_rename_endpoint(
                        {
                            "entity_id": data.get("entity_id"),
                            "name": data.get("name"),
                            "endpoint_id": data.get("endpoint_id"),
                            "manufacturer": data.get("manufacturer"),
                        },
                        str(data["new_name"]),
                        expected_current_name=data.get("expected_current_name"),
                        execute=True,
                        allow_multiple=False,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service in {SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP}:
                    operation = "ADD" if service == SERVICE_ADD_ENDPOINT_TO_GROUP else "REMOVE"
                    if not data.get("group_name") and not data.get("group_id"):
                        return {**base, "status": "SKIPPED", "reason": "missing_group_selector"}
                    if not data.get("entity_id") and not data.get("name") and not data.get("endpoint_id"):
                        return {**base, "status": "SKIPPED", "reason": "missing_endpoint_selector"}
                    if not execute:
                        return base
                    report = await client.async_update_group_membership(
                        {"group_id": data.get("group_id"), "group_name": data.get("group_name")},
                        {
                            "entity_id": data.get("entity_id"),
                            "name": data.get("name"),
                            "endpoint_id": data.get("endpoint_id"),
                            "manufacturer": data.get("manufacturer"),
                        },
                        operation,
                        execute=True,
                        allow_multiple_endpoints=False,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                if service == "config/entity_registry/update":
                    entity_id = data.get("entity_id")
                    if not entity_id or "area_id" not in data or data.get("area_id") == "":
                        return {**base, "status": "SKIPPED", "reason": "missing_entity_or_area"}
                    if not execute:
                        return base
                    area_id = data.get("area_id")
                    entity_registry.async_update_entity(
                        str(entity_id),
                        area_id=str(area_id) if area_id is not None else None,
                    )
                    return {**base, "status": "EXECUTED", "ok": True}

                if service == SERVICE_DELETE_GROUP:
                    if not allow_delete_groups:
                        return {**base, "status": "SKIPPED", "reason": "delete_group_not_allowed"}
                    if not execute:
                        return base
                    report = await client.async_delete_group(
                        {"group_id": data.get("group_id"), "group_name": data.get("group_name")},
                        expected_current_name=data.get("expected_current_name"),
                        confirm=confirm,
                        execute=True,
                    )
                    ok = all(bool(item.get("ok")) for item in report.get("rows", []))
                    return {**base, "status": "EXECUTED", "ok": ok, "result": report}

                return {**base, "status": "SKIPPED", "reason": "unsupported_service"}
            except Exception as err:  # noqa: BLE001
                return {**base, "status": "ERROR", "errors": [str(err)]}

        for action in source_actions:
            if not isinstance(action, dict):
                continue
            if planned >= max_actions:
                results.append(
                    {
                        "section": action.get("section"),
                        "service": str(action.get("service") or ""),
                        "status": "SKIPPED",
                        "reason": "max_actions_reached",
                        "ok": False,
                    }
                )
                skipped += 1
                continue
            planned += 1
            result = await run_action(action)
            results.append(result)
            if result.get("status") == "EXECUTED" and result.get("ok"):
                applied += 1
            elif result.get("status") == "ERROR" or (result.get("status") == "EXECUTED" and not result.get("ok")):
                failed += 1
            elif result.get("status") == "SKIPPED":
                skipped += 1

        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        report = {
            "execute": execute,
            "autofix_plan_path": str(plan_path),
            "include_manual_review": include_manual_review,
            "allow_delete_groups": allow_delete_groups,
            "counts": {"planned": planned, "applied": applied, "skipped": skipped, "failed": failed, "results": len(results)},
            "results": results,
        }
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        output_path = await client.async_write_report(SERVICE_APPLY_AUTOFIX_PLAN, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_apply_autofix_plan"] = report
        hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_APPLY_AUTOFIX_PLAN, "path": output_path, "counts": report["counts"]})
        _observe_apply_result(SERVICE_APPLY_AUTOFIX_PLAN, execute, report["counts"], output_path)

    async def rename_endpoint(call: ServiceCall) -> None:
        if not any(call.data.get(key) for key in ("endpoint_id", "entity_id", "name")):
            raise HomeAssistantError("Pass at least one selector: endpoint_id, entity_id or name")
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        before_inventory = await _fetch_inventory_before_execute(client, execute)
        report = await client.async_rename_endpoint(
            _selector_from_call(call),
            str(call.data["new_name"]),
            expected_current_name=call.data.get("expected_current_name"),
            execute=execute,
            allow_multiple=bool(call.data.get("allow_multiple", False)),
        )
        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        path = await client.async_write_report("rename_endpoint", report, _output_dir(hass, call))
        hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_RENAME_ENDPOINT, "path": path, "report": report})

    async def rename_group(call: ServiceCall) -> None:
        if not any(call.data.get(key) for key in ("group_id", "group_name")):
            raise HomeAssistantError("Pass group_id or group_name")
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        before_inventory = await _fetch_inventory_before_execute(client, execute)
        report = await client.async_rename_group(
            _group_selector_from_call(call),
            str(call.data["new_name"]),
            expected_current_name=call.data.get("expected_current_name"),
            execute=execute,
        )
        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        path = await client.async_write_report("rename_group", report, _output_dir(hass, call))
        hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_RENAME_GROUP, "path": path, "report": report})

    async def delete_group(call: ServiceCall) -> None:
        if not any(call.data.get(key) for key in ("group_id", "group_name")):
            raise HomeAssistantError("Pass group_id or group_name")
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        before_inventory = await _fetch_inventory_before_execute(client, execute)
        report = await client.async_delete_group(
            _group_selector_from_call(call),
            expected_current_name=call.data.get("expected_current_name"),
            confirm=bool(call.data.get("confirm", False)),
            execute=execute,
        )
        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        path = await client.async_write_report(SERVICE_DELETE_GROUP, report, _output_dir(hass, call))
        hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_DELETE_GROUP, "path": path, "report": report})

    async def add_endpoint_to_group(call: ServiceCall) -> None:
        await _group_membership(call, "ADD", SERVICE_ADD_ENDPOINT_TO_GROUP)

    async def remove_endpoint_from_group(call: ServiceCall) -> None:
        await _group_membership(call, "REMOVE", SERVICE_REMOVE_ENDPOINT_FROM_GROUP)

    async def _group_membership(call: ServiceCall, operation: str, service_name: str) -> None:
        if not any(call.data.get(key) for key in ("group_id", "group_name")):
            raise HomeAssistantError("Pass group_id or group_name")
        if not any(call.data.get(key) for key in ("endpoint_id", "entity_id", "name")):
            raise HomeAssistantError("Pass at least one endpoint selector: endpoint_id, entity_id or name")
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        before_inventory = await _fetch_inventory_before_execute(client, execute)
        report = await client.async_update_group_membership(
            _group_selector_from_call(call),
            _selector_from_call(call),
            operation,
            execute=execute,
            allow_multiple_endpoints=bool(call.data.get("allow_multiple", False)),
        )
        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        path = await client.async_write_report(service_name, report, _output_dir(hass, call))
        hass.bus.async_fire(EVENT_REPORT, {"service": service_name, "path": path, "report": report})

    async def delete_endpoint(call: ServiceCall) -> None:
        if not any(call.data.get(key) for key in ("endpoint_id", "entity_id", "name")):
            raise HomeAssistantError("Pass at least one selector: endpoint_id, entity_id or name")
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        before_inventory = await _fetch_inventory_before_execute(client, execute)
        report = await client.async_delete_endpoint(
            _selector_from_call(call),
            expected_current_name=call.data.get("expected_current_name"),
            confirm=bool(call.data.get("confirm", False)),
            execute=execute,
            allow_multiple=bool(call.data.get("allow_multiple", False)),
        )
        inventory_change = await _inventory_change_after_execute(client, before_inventory)
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        path = await client.async_write_report("delete_endpoint", report, _output_dir(hass, call))
        hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_DELETE_ENDPOINT, "path": path, "report": report})

    async def sync_rooms_from_ha_areas(call: ServiceCall) -> None:
        if call.data.get(CONF_IGNORE_PATH):
            raise ServiceValidationError(
                "sync_rooms_from_ha_areas does not apply exclusions. "
                "Review a dry run without ignore_path before proceeding."
            )
        client = _client(hass)
        if bool(call.data.get("execute", False)) and not bool(call.data.get("confirm", False)):
            raise HomeAssistantError("sync_rooms_from_ha_areas requires confirm=true when execute=true")
        max_actions = int(call.data.get("max_actions", 50))
        if max_actions < 1:
            raise HomeAssistantError("max_actions must be at least 1")
        inventory = await client.async_fetch_inventory()
        entity_registry = er.async_get(hass)
        device_registry = dr.async_get(hass)
        area_registry = ar.async_get(hass)

        domains = {str(domain).lower() for domain in call.data.get("domains", DEFAULT_ROOM_SYNC_DOMAINS)}
        manufacturer = str(call.data.get("manufacturer") or "")
        execute = bool(call.data.get("execute", False))
        remove_wrong_groups = bool(call.data.get("remove_wrong_groups", False))

        room_groups = _groups_by_room_name(inventory["groups"])
        group_by_id = {str(group["group_id"]): group for group in inventory["groups"] if group.get("group_id")}

        ha_area_names = {
            str(_registry_value(area, "name"))
            for area in _registry_values(area_registry, "areas", "async_list_areas")
            if _registry_value(area, "name")
        }
        ha_area_names_casefold = {
            str(_alexa_room_name_for_area(hass, name) or name).casefold()
            for name in ha_area_names
        }

        current_group_ids_by_endpoint: dict[str, set[str]] = defaultdict(set)
        for member in inventory["members"]:
            member_id = member.get("member_id")
            group_id = member.get("group_id")
            if member_id and group_id:
                current_group_ids_by_endpoint[str(member_id)].add(str(group_id))

        rows: list[dict[str, Any]] = []
        operation_plans: list[dict[str, Any]] = []
        action_counts: dict[str, int] = defaultdict(int)

        for endpoint in inventory["endpoints"]:
            entity_id = endpoint.get("entity_id")
            domain = str(entity_id).split(".", 1)[0] if entity_id and "." in str(entity_id) else ""
            endpoint_id = endpoint.get("endpoint_id")
            if manufacturer and endpoint.get("manufacturer") != manufacturer:
                continue
            if domain not in domains:
                continue

            area_name, area_source = _ha_area_for_entity(str(entity_id) if entity_id else None, entity_registry, device_registry, area_registry)
            current_group_ids = current_group_ids_by_endpoint.get(str(endpoint_id), set()) if endpoint_id else set()
            current_groups = [
                group_by_id[group_id]["name"]
                for group_id in sorted(current_group_ids)
                if group_id in group_by_id and group_by_id[group_id].get("name")
            ]
            desired_room_name = _alexa_room_name_for_area(hass, area_name)
            row = {
                "endpoint": public_endpoint(endpoint),
                "entity_id": entity_id,
                "domain": domain,
                "ha_area": area_name,
                "ha_area_source": area_source,
                "current_groups": sorted(current_groups, key=str.casefold),
                "desired_group": desired_room_name,
                "desired_group_match": "",
                "action": "skipped",
                "reason": "",
                "operations": [],
            }

            if not endpoint_id:
                row["reason"] = "missing_alexa_endpoint_id"
                rows.append(row)
                action_counts[row["action"]] += 1
                continue
            if area_name is None:
                row["reason"] = area_source
                rows.append(row)
                action_counts[row["action"]] += 1
                continue

            desired_groups = room_groups.get(normalize_group_name(str(desired_room_name)), [])
            if len(desired_groups) > 1:
                row["reason"] = "duplicate_matching_alexa_group"
                rows.append(row)
                action_counts[row["action"]] += 1
                continue
            # Normalization detects collisions. Preserve the existing exact or
            # case-insensitive selector requirement for a real membership change.
            if not desired_groups or desired_groups[0]["name"].casefold() != str(desired_room_name).casefold():
                row["reason"] = "missing_matching_alexa_group"
                rows.append(row)
                action_counts[row["action"]] += 1
                continue
            desired_group = desired_groups[0]
            if not desired_group.get("group_id"):
                row["reason"] = "missing_matching_alexa_group_id"
                rows.append(row)
                action_counts[row["action"]] += 1
                continue
            desired_group_id = str(desired_group["group_id"])
            row["desired_group"] = desired_group.get("name")
            row["desired_group_match"] = "exact" if desired_group["name"] == desired_room_name else "case_insensitive"
            has_desired_group = desired_group_id in current_group_ids
            wrong_groups = [
                group_by_id[group_id]
                for group_id in sorted(current_group_ids)
                if group_id in group_by_id
                and group_id != desired_group_id
                and str(group_by_id[group_id].get("name") or "").casefold() in ha_area_names_casefold
            ]
            if remove_wrong_groups and any(
                len(room_groups.get(normalize_group_name(str(group.get("name") or "")), [])) != 1
                for group in wrong_groups
            ):
                row["reason"] = "duplicate_matching_alexa_group"
                rows.append(row)
                action_counts[row["action"]] += 1
                continue

            if not has_desired_group and (remove_wrong_groups or not wrong_groups):
                op_entry = {
                    "operation": "ADD",
                    "group_name": desired_group.get("name"),
                    "group_id_masked": desired_group.get("group_id_masked"),
                    "status": "DRY_RUN",
                    "ok": False,
                    "errors": [],
                }
                row["operations"].append(op_entry)
                operation_plans.append(
                    {
                        "operation": "ADD",
                        "group_id": desired_group_id,
                        "endpoint_id": str(endpoint_id),
                        "entry": op_entry,
                    }
                )

            if remove_wrong_groups:
                for wrong_group in wrong_groups:
                    op_entry = {
                        "operation": "REMOVE",
                        "group_name": wrong_group.get("name"),
                        "group_id_masked": wrong_group.get("group_id_masked"),
                        "status": "DRY_RUN",
                        "ok": False,
                        "errors": [],
                    }
                    row["operations"].append(op_entry)
                    operation_plans.append(
                        {
                            "operation": "REMOVE",
                            "group_id": str(wrong_group["group_id"]),
                            "endpoint_id": str(endpoint_id),
                            "target_group_id": desired_group_id,
                            "entry": op_entry,
                        }
                    )

            if has_desired_group and not wrong_groups:
                row["action"] = "ok"
                row["reason"] = "already_in_desired_group"
            elif has_desired_group and wrong_groups and not remove_wrong_groups:
                row["action"] = "wrong_groups"
                row["reason"] = "already_in_desired_group_but_also_in_other_area_groups"
            elif has_desired_group and wrong_groups:
                row["action"] = "remove_wrong_groups"
                row["reason"] = "already_in_desired_group"
            elif wrong_groups and not remove_wrong_groups:
                row["action"] = "conflict_wrong_groups"
                row["reason"] = "missing_desired_group_but_already_in_other_area_groups"
            elif wrong_groups and remove_wrong_groups:
                row["action"] = "move"
                row["reason"] = "missing_desired_group_and_wrong_groups_found"
            else:
                row["action"] = "add"
                row["reason"] = "missing_desired_group"

            rows.append(row)
            action_counts[row["action"]] += 1

        attempted_ops: list[dict[str, Any]] = []
        add_succeeded: dict[str, bool] = {}
        verified_targets: dict[str, bool] = {}
        verification_errors = 0
        if execute and operation_plans:
            for plan in operation_plans:
                endpoint_id = plan["endpoint_id"]
                entry = plan["entry"]
                if plan["operation"] == "REMOVE" and add_succeeded.get(endpoint_id) is False:
                    entry["status"] = "SKIPPED"
                    entry["reason"] = "target_group_add_failed_or_uncertain"
                    continue
                if len(attempted_ops) >= max_actions:
                    plan["entry"]["status"] = "SKIPPED"
                    plan["entry"]["reason"] = "max_actions_reached"
                    continue
                if plan["operation"] == "REMOVE":
                    # An accepted ADD is not proof that Alexa adopted it. Read
                    # a fresh complete inventory before this endpoint's first
                    # REMOVE and reuse that check for its other old rooms.
                    if endpoint_id not in verified_targets:
                        try:
                            current_inventory = await client.async_fetch_inventory()
                            target_exists = any(
                                str(group.get("group_id") or "") == plan["target_group_id"]
                                for group in current_inventory["groups"]
                            )
                            target_member = any(
                                str(member.get("member_id") or "") == endpoint_id
                                and str(member.get("group_id") or "") == plan["target_group_id"]
                                for member in current_inventory["members"]
                            )
                            verified_targets[endpoint_id] = target_exists and target_member
                        except Exception as err:  # noqa: BLE001
                            verified_targets[endpoint_id] = False
                            entry["errors"] = [f"target_membership_verification_failed:{type(err).__name__}"]
                        if not verified_targets[endpoint_id]:
                            verification_errors += 1
                    entry["target_membership_verified"] = verified_targets[endpoint_id]
                    if not verified_targets[endpoint_id]:
                        entry["status"] = "SKIPPED"
                        entry["reason"] = "target_group_membership_not_verified"
                        continue
                attempted_ops.append(entry)
                try:
                    result = await client.async_update_group_membership_by_ids(
                        plan["group_id"],
                        [endpoint_id],
                        plan["operation"],
                        execute=True,
                    )
                    entry.update(result)
                    entry["ok"] = bool(result.get("ok")) and not result.get("errors")
                except Exception as err:  # noqa: BLE001
                    entry.update({"status": "ERROR", "ok": False,
                                  "errors": [f"group_membership_mutation_failed:{type(err).__name__}"]})
                if plan["operation"] == "ADD":
                    add_succeeded[endpoint_id] = bool(entry["ok"])

        sync_applied = sum(1 for entry in attempted_ops if entry.get("ok"))
        sync_failed = sum(1 for entry in attempted_ops if not entry.get("ok"))

        inventory_change = await _inventory_change_after_execute(client, inventory if execute else None)
        report = {
            "execute": execute,
            "manufacturer": manufacturer or None,
            "domains": sorted(domains),
            "remove_wrong_groups": remove_wrong_groups,
            "counts": {
                "evaluated": len(rows),
                "planned_operations": len(operation_plans),
                "planned_adds": sum(1 for plan in operation_plans if plan["operation"] == "ADD"),
                "planned_removes": sum(1 for plan in operation_plans if plan["operation"] == "REMOVE"),
                "applied": sync_applied,
                "failed": sync_failed,
                "errors": verification_errors,
                "attempted": len(attempted_ops),
                "skipped": sum(1 for plan in operation_plans if plan["entry"]["status"] == "SKIPPED"),
                "actions": dict(sorted(action_counts.items())),
            },
            "rows": sorted(
                rows,
                key=lambda row: (
                    str(row.get("ha_area") or "").casefold(),
                    str((row.get("endpoint") or {}).get("name") or "").casefold(),
                ),
            ),
        }
        if inventory_change is not None:
            report["inventory_change"] = inventory_change
        path = await client.async_write_report(SERVICE_SYNC_ROOMS_FROM_HA_AREAS, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_room_sync"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {"service": SERVICE_SYNC_ROOMS_FROM_HA_AREAS, "path": path, "counts": report["counts"]},
        )
        _observe_apply_result(SERVICE_SYNC_ROOMS_FROM_HA_AREAS, execute, report["counts"], path)

    async def apply_ha_area_suggestions(call: ServiceCall) -> None:
        client = _client(hass)
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))
        allowed_actions = {str(action) for action in call.data.get("actions", ["suggest_set_area"]) if str(action)}
        max_actions = int(call.data.get("max_actions", 50))
        if max_actions < 1:
            raise HomeAssistantError("max_actions must be at least 1")
        path = _report_path_from_call(client, call, SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA)

        def read_report() -> dict[str, Any]:
            return _read_json_path(path)

        source_report = await hass.async_add_executor_job(read_report)
        source_rows = source_report.get("rows") if isinstance(source_report.get("rows"), list) else []
        entity_registry = er.async_get(hass)
        device_registry = dr.async_get(hass)
        area_registry = ar.async_get(hass)
        results: list[dict[str, Any]] = []
        planned = applied = skipped = failed = blocked = 0
        processed_devices: set[str] = set()
        device_destinations: dict[str, set[str]] = defaultdict(set)
        for source in source_rows:
            if isinstance(source, dict) and source.get("action") in allowed_actions and source.get("assignment_target") == "device":
                device_destinations[str(source.get("target_device_id") or "")].add(
                    str(source.get("suggested_area_id") or "")
                )

        for row in source_rows:
            if not isinstance(row, dict):
                continue
            action = str(row.get("action") or "")
            if action not in allowed_actions:
                continue
            entity_id = str(row.get("entity_id") or "")
            suggested_area_id = row.get("suggested_area_id")
            # Registry reads and update are synchronous on HA's event loop.
            # Do not yield between validating these inputs and applying a row.
            current = _ha_area_assignment_snapshot(entity_registry, device_registry, entity_id)
            current_area_id, current_area, current_source = _ha_entity_area_detail(
                entity_id, entity_registry, device_registry, area_registry
            )
            result = {
                "entity_id": entity_id,
                "action": action,
                "source_area_id": row.get("ha_area_id"),
                "source_area": row.get("ha_area"),
                "section": "ha_area_suggestions",
                "assignment_target": row.get("assignment_target"),
                "target_device_id": row.get("target_device_id"),
                "affected_entities": row.get("affected_entities") or [],
                "preserved_entity_area_overrides": row.get("preserved_entity_area_overrides") or [],
                "current_area_id": current_area_id,
                "current_area": current_area,
                "current_area_source": current_source,
                "current_area_preconditions": current,
                "suggested_area_id": suggested_area_id,
                "suggested_area": row.get("suggested_area"),
                "alexa_groups": row.get("alexa_groups") or [],
                "status": "DRY_RUN",
                "ok": False,
                "errors": [],
            }
            if row.get("assignment_target") == "device" and row.get("target_device_id") in processed_devices:
                results.append({**result, "status": "SKIPPED", "reason": "device_area_already_processed"})
                skipped += 1
                continue
            if planned >= max_actions:
                results.append({**result, "status": "SKIPPED", "reason": "max_actions_reached"})
                skipped += 1
                continue
            planned += 1
            if not entity_id or not suggested_area_id:
                results.append({**result, "status": "SKIPPED", "reason": "missing_entity_or_suggested_area"})
                skipped += 1
                continue
            if execute and not confirm:
                results.append({**result, "status": "SKIPPED", "reason": "execute_requires_confirm_true"})
                skipped += 1
                continue
            expected = row.get("area_preconditions")
            rejection = None
            if not isinstance(expected, dict) or set(expected) != set(current) or expected.get("version") != 2:
                rejection = "area_suggestion_preconditions_missing"
            elif current != expected:
                rejection = "stale_area_suggestion"
            elif not current["entity_exists"]:
                rejection = "ha_entity_not_in_registry"
            elif action not in {"suggest_set_area", "mismatch"}:
                rejection = "unsupported_area_suggestion_action"
            elif row.get("assignment_target") != _ha_area_assignment_target(current):
                rejection = "ha_area_assignment_target_changed"
            elif _registry_item(area_registry, "async_get_area", "areas", str(suggested_area_id)) is None:
                rejection = "suggested_ha_area_not_found"
            else:
                candidates = _matching_ha_area_candidates(
                    hass, _rooms_ctx, area_registry, row.get("alexa_groups") or []
                )
                result["matching_ha_area_ids"] = [_area_id(area) for area in candidates]
                if len(candidates) > 1:
                    rejection = "ambiguous_ha_area_mapping"
                elif len(candidates) != 1 or _area_id(candidates[0]) != suggested_area_id:
                    rejection = "ha_area_mapping_changed"
                elif current_area_id != row.get("ha_area_id") or current_source != row.get("ha_area_source"):
                    rejection = "stale_area_suggestion"
            current_device = None
            if rejection is None and row["assignment_target"] == "device":
                device_id = str(row.get("target_device_id") or "")
                current_device = _ha_device_area_snapshot(entity_registry, device_registry, device_id)
                endpoint_rooms = row.get("device_endpoint_rooms")
                sibling_ids = {sibling["entity_id"] for sibling in current_device["entities"]}
                if not device_id or device_id != current["device_id"]:
                    rejection = "ha_area_assignment_target_changed"
                elif row.get("device_area_preconditions") != current_device:
                    rejection = "stale_device_area_suggestion"
                elif not current_device["device_exists"] or not current_device["main_device"]:
                    rejection = "device_area_assignment_unsupported"
                elif current_device["child_device_ids"]:
                    rejection = "device_area_has_child_devices"
                elif current["entity_area_id"] is not None:
                    rejection = "device_area_entity_override_present"
                elif not sibling_ids or None in sibling_ids or entity_id not in sibling_ids:
                    rejection = "device_area_siblings_incomplete"
                elif row.get("affected_entities") != [
                    sibling["entity_id"] for sibling in current_device["entities"] if sibling["area_id"] is None
                ] or row.get("preserved_entity_area_overrides") != [
                    sibling["entity_id"] for sibling in current_device["entities"] if sibling["area_id"] is not None
                ]:
                    rejection = "device_area_suggestions_incomplete"
                elif len(device_destinations[device_id]) != 1:
                    rejection = "device_area_destinations_conflict"
                elif not isinstance(endpoint_rooms, list) or not endpoint_rooms or any(
                    not isinstance(endpoint, dict) or endpoint.get("entity_id") not in sibling_ids
                    or not isinstance(endpoint.get("alexa_groups"), list)
                    for endpoint in endpoint_rooms
                ):
                    rejection = "device_area_suggestions_incomplete"
                else:
                    rejection = _device_area_destination_conflict(
                        hass, _rooms_ctx, area_registry, endpoint_rooms, str(suggested_area_id)
                    )
            if rejection:
                results.append({**result, "status": "SKIPPED", "reason": rejection})
                skipped += 1
                blocked += 1
                continue
            if current_device is not None:
                processed_devices.add(current_device["device_id"])
                result["rollback_action"] = {
                    "service": "config/device_registry/update",
                    "data": {"device_id": current_device["device_id"], "area_id": current_device["area_id"]},
                    "expected_device_state": {**current_device, "area_id": str(suggested_area_id)},
                }
            else:
                result["rollback_action"] = {
                    "service": "config/entity_registry/update",
                    # Restore the explicit override. A null value preserves device inheritance.
                    "data": {"entity_id": entity_id, "area_id": current["entity_area_id"]},
                }
            if not execute:
                results.append(result)
                continue
            try:
                if current_device is not None:
                    device_id = current_device["device_id"]
                    device_registry.async_update_device(device_id, area_id=str(suggested_area_id))
                    after_device = _ha_device_area_snapshot(entity_registry, device_registry, device_id)
                    if after_device != result["rollback_action"]["expected_device_state"]:
                        raise HomeAssistantError("HA device area update could not be verified")
                else:
                    entity_registry.async_update_entity(str(entity_id), area_id=str(suggested_area_id))
                    after = _ha_area_assignment_snapshot(entity_registry, device_registry, entity_id)
                    if after["entity_area_id"] != suggested_area_id:
                        raise HomeAssistantError("HA area update could not be verified")
                results.append({**result, "status": "EXECUTED", "ok": True})
                applied += 1
            except Exception as err:  # noqa: BLE001
                results.append({**result, "status": "ERROR", "errors": [f"ha_area_update_failed:{type(err).__name__}"]})
                failed += 1

        report = {
            "execute": execute,
            "confirm": confirm,
            "status": "error" if failed or blocked else "ok",
            "suggestions_path": str(path),
            "actions": sorted(allowed_actions),
            "counts": {
                "planned": planned,
                "applied": applied,
                "skipped": skipped,
                "failed": failed,
                "blocked": blocked,
                "results": len(results),
            },
            "results": results,
        }
        output_path = await client.async_write_report(SERVICE_APPLY_HA_AREA_SUGGESTIONS, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_apply_ha_area_suggestions"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {"service": SERVICE_APPLY_HA_AREA_SUGGESTIONS, "path": output_path, "counts": report["counts"]},
        )

    async def apply_policy(call: ServiceCall) -> None:
        client = _client(hass)
        config_path = client.config_path.resolve()
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))

        def read_render_and_apply() -> dict[str, Any]:
            if call.data.get("plan_path") or call.data.get("report_path"):
                render_path = _report_path_from_call(client, call, SERVICE_RENDER_POLICY)
            else:
                output_dir = _output_dir(hass, call)
                candidates = [
                    *_latest_report_paths(config_path, output_dir, SERVICE_BUILD_APPROVED_POLICY_PLAN, 1),
                    *_latest_report_paths(config_path, output_dir, SERVICE_RENDER_POLICY, 1),
                ]
                if not candidates:
                    raise HomeAssistantError(
                        f"No {SERVICE_RENDER_POLICY} or {SERVICE_BUILD_APPROVED_POLICY_PLAN} report found"
                    )
                render_path = max(candidates, key=lambda path: path.stat().st_mtime)
            render_report, source_report = _read_apply_source(render_path, call)
            render_report["path"] = str(render_path)
            applied = _apply_ignore_policy_report(
                render_report,
                config_path,
                resolve_policy_path(hass, call.data.get(CONF_IGNORE_PATH), "ignore.yaml"),
                execute=execute,
                confirm=confirm,
            )
            applied["source_report"] = source_report
            applied["recommended_expected_source_hash"] = source_report["sha256"]
            return applied

        report = await hass.async_add_executor_job(read_render_and_apply)
        path = await client.async_write_report(SERVICE_APPLY_POLICY, report, _output_dir(hass, call))
        hass.data[DOMAIN]["last_apply_policy"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {
                "service": SERVICE_APPLY_POLICY,
                "path": path,
                "counts": report["counts"],
                "source_sha256": report.get("source_report", {}).get("sha256"),
            },
        )
        _observe_apply_result(SERVICE_APPLY_POLICY, execute, report["counts"], path)

    async def export_report(call: ServiceCall) -> None:
        client = _client(hass)
        output_dir = _output_dir(hass, call)
        report_prefix = str(call.data.get("report_prefix") or SERVICE_AUDIT_ALEXA_TO_HA)
        export_format = str(call.data.get("format") or "csv").lower()
        if export_format == "md":
            export_format = "markdown"
        if export_format not in {"csv", "markdown"}:
            raise HomeAssistantError("format must be csv or markdown")
        sections = {str(section) for section in call.data.get("sections", []) if str(section)}
        source_path = _report_path_from_call(client, call, report_prefix)
        config_path = client.config_path.resolve()
        export_dir = (config_path / output_dir).resolve()
        if config_path not in export_dir.parents and export_dir != config_path:
            raise HomeAssistantError(f"Output directory must be under {config_path}")

        def write_export() -> dict[str, Any]:
            payload = _read_json_path(source_path)
            rows = _exportable_report_rows(payload, sections)
            suffix = "csv" if export_format == "csv" else "md"
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = export_dir / f"{source_path.stem}_{timestamp}.{suffix}"
            export_dir.mkdir(parents=True, exist_ok=True)
            if export_format == "csv":
                content = _report_rows_to_csv(rows)
            else:
                content = _report_rows_to_markdown(rows)
            target.write_text(content, encoding="utf-8")
            return {
                "source_path": str(source_path),
                "export_path": str(target),
                "format": export_format,
                "sections": sorted(sections),
                "counts": {
                    "rows": len(rows),
                    "sections": len({row["section"] for row in rows}),
                },
            }

        report = await hass.async_add_executor_job(write_export)
        path = await client.async_write_report(SERVICE_EXPORT_REPORT, report, output_dir)
        hass.data[DOMAIN]["last_export_report"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {"service": SERVICE_EXPORT_REPORT, "path": path, "counts": report["counts"]},
        )

    async def prune_reports(call: ServiceCall) -> None:
        client = _client(hass)
        config_path = client.config_path.resolve()
        output_dir = _output_dir(hass, call)
        report_dir = _config_child_path(config_path, output_dir, default_name=DEFAULT_OUTPUT_DIR, label="Output directory")
        keep_latest = int(call.data.get("keep_latest", 5))
        keep_days = int(call.data.get("keep_days", 14))
        if keep_latest < 1:
            raise HomeAssistantError("keep_latest must be at least 1")
        if keep_days < 0:
            raise HomeAssistantError("keep_days must be zero or greater")
        prefixes = {str(prefix) for prefix in call.data.get("prefixes", []) if str(prefix)}
        execute = bool(call.data.get("execute", False))
        confirm = bool(call.data.get("confirm", False))

        def build_and_maybe_prune() -> dict[str, Any]:
            now = time.time()
            cutoff = now - (keep_days * 86400)
            files = sorted(report_dir.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True) if report_dir.exists() else []
            grouped: dict[str, list[Path]] = defaultdict(list)
            for path in files:
                prefix = _report_prefix_from_path(path)
                if prefixes and prefix not in prefixes:
                    continue
                grouped[prefix].append(path)

            rows: list[dict[str, Any]] = []
            counts = {
                "files_total": len(files),
                "prefixes": len(grouped),
                "candidates": 0,
                "kept": 0,
                "deleted": 0,
                "blocked": 0,
                "errors": 0,
            }
            for prefix, paths in sorted(grouped.items()):
                for index, path in enumerate(paths):
                    stat = path.stat()
                    age_days = max(0, int((now - stat.st_mtime) // 86400))
                    old_enough = stat.st_mtime < cutoff
                    beyond_keep = index >= keep_latest
                    candidate = old_enough and beyond_keep
                    result = {
                        "file": path.name,
                        "path": str(path),
                        "prefix": prefix,
                        "age_days": age_days,
                        "rank": index + 1,
                        "keep_latest": keep_latest,
                        "keep_days": keep_days,
                        "status": "KEEP",
                        "reason": "within_retention",
                    }
                    if candidate:
                        counts["candidates"] += 1
                        result["status"] = "DRY_RUN"
                        result["reason"] = "older_than_keep_days_and_beyond_keep_latest"
                        if execute and not confirm:
                            result["status"] = "BLOCKED"
                            result["reason"] = "execute_requires_confirm_true"
                            counts["blocked"] += 1
                        elif execute and confirm:
                            try:
                                path.unlink()
                            except OSError as err:
                                result["status"] = "ERROR"
                                result["error"] = str(err)
                                counts["errors"] += 1
                            else:
                                result["status"] = "DELETED"
                                result["reason"] = "deleted"
                                counts["deleted"] += 1
                    else:
                        counts["kept"] += 1
                    rows.append(result)

            status = "error" if counts["errors"] else "blocked" if counts["blocked"] else "executed" if counts["deleted"] else "dry_run"
            return {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "execute": execute,
                "confirm": confirm,
                "output_dir": str(report_dir),
                "prefixes_filter": sorted(prefixes),
                "status": status,
                "counts": counts,
                "results": rows,
            }

        report = await hass.async_add_executor_job(build_and_maybe_prune)
        path = await client.async_write_report(SERVICE_PRUNE_REPORTS, report, output_dir)
        hass.data[DOMAIN]["last_prune_reports"] = report
        hass.bus.async_fire(
            EVENT_REPORT,
            {"service": SERVICE_PRUNE_REPORTS, "path": path, "counts": report["counts"]},
        )

    def register_admin_service(
        service: str, handler: Callable[[ServiceCall], Awaitable[None]], *, schema: vol.Schema
    ) -> None:
        """Protect direct service calls independently of the admin-only panel."""
        @wraps(handler)
        async def guarded(call: ServiceCall) -> None:
            client = runtime.get(DATA_CLIENT)
            # HA assigns user_id=None to internal calls (including scheduled
            # workflows). Never derive authority from service data or parent_id.
            context = getattr(call, "context", None)
            if context is None or not hasattr(context, "user_id"):
                raise Unauthorized()
            user_id = context.user_id
            if user_id is not None:
                if not isinstance(user_id, str) or not user_id.strip():
                    raise Unauthorized()
                user = await hass.auth.async_get_user(user_id)
                if user is None or not user.is_active or not user.is_admin:
                    raise Unauthorized()
            if hass.data.get(DOMAIN) is not runtime or runtime.get(DATA_CLIENT) is not client:
                raise HomeAssistantError("AlexaSurfaceManager configuration changed")
            await handler(call)

        hass.services.async_register(DOMAIN, service, guarded, schema=schema)
        registered.append(service)

    register_admin_service(
        SERVICE_REFRESH_INVENTORY,
        partial(_handler_refresh_inventory, hass, _client, _output_dir),
        schema=REFRESH_INVENTORY_SCHEMA,
    )
    register_admin_service(
        SERVICE_CHECK_ALEXA_SESSION,
        partial(_handler_check_alexa_session, hass, _client, _output_dir),
        schema=CHECK_ALEXA_SESSION_SCHEMA,
    )
    register_admin_service(
        SERVICE_START_DISCOVERY,
        start_discovery,
        schema=START_DISCOVERY_SCHEMA,
    )
    register_admin_service(
        SERVICE_DIFF_INVENTORY,
        partial(_reports_diff_inventory, hass, _reports_ctx),
        schema=DIFF_INVENTORY_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_POST_DISCOVERY_DRIFT,
        partial(_reports_build_post_discovery_drift, hass, _reports_ctx),
        schema=BUILD_POST_DISCOVERY_DRIFT_SCHEMA,
    )
    register_admin_service(
        SERVICE_EXPORT_REPORT,
        export_report,
        schema=EXPORT_REPORT_SCHEMA,
    )
    register_admin_service(
        SERVICE_PRUNE_REPORTS,
        prune_reports,
        schema=PRUNE_REPORTS_SCHEMA,
    )
    register_admin_service(
        SERVICE_VALIDATE_POLICY,
        partial(_policy_validate_policy, hass, _policy_ctx),
        schema=VALIDATE_POLICY_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_POLICY_EDITOR,
        partial(_policy_build_policy_editor, hass, _policy_ctx),
        schema=BUILD_POLICY_EDITOR_SCHEMA,
    )
    register_admin_service(
        SERVICE_RENDER_POLICY,
        partial(_policy_render_policy, hass, _policy_ctx),
        schema=RENDER_POLICY_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_APPROVED_POLICY_PLAN,
        partial(_policy_build_approved_policy_plan, hass, _policy_ctx),
        schema=BUILD_APPROVED_POLICY_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_APPLY_POLICY,
        apply_policy,
        schema=APPLY_POLICY_SCHEMA,
    )
    register_admin_service(
        SERVICE_AUDIT_ALEXA_YAML,
        partial(_yaml_audit_alexa_yaml, hass, _yaml_ctx),
        schema=AUDIT_ALEXA_YAML_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_ALEXA_YAML_PLAN,
        partial(_yaml_build_alexa_yaml_plan, hass, _yaml_ctx),
        schema=BUILD_ALEXA_YAML_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_YAML_EDITOR,
        partial(_yaml_build_yaml_editor, hass, _yaml_ctx),
        schema=BUILD_YAML_EDITOR_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_YAML_CLEANUP_PLAN,
        partial(_yaml_build_yaml_cleanup_plan, hass, _yaml_ctx),
        schema=BUILD_YAML_CLEANUP_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_SEMANTIC_YAML_PLAN,
        partial(_yaml_build_semantic_yaml_plan, hass, _yaml_ctx),
        schema=BUILD_SEMANTIC_YAML_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_APPROVED_YAML_PLAN,
        partial(_yaml_build_approved_yaml_plan, hass, _yaml_ctx),
        schema=BUILD_APPROVED_YAML_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_RENDER_ALEXA_YAML,
        partial(_yaml_render_alexa_yaml, hass, _yaml_ctx),
        schema=RENDER_ALEXA_YAML_SCHEMA,
    )
    register_admin_service(
        SERVICE_RENDER_SEMANTIC_POLICY,
        partial(_semantic_render_semantic_policy, hass, _semantic_ctx),
        schema=RENDER_SEMANTIC_POLICY_SCHEMA,
    )
    register_admin_service(
        SERVICE_APPLY_SEMANTIC_POLICY,
        apply_semantic_policy,
        schema=APPLY_SEMANTIC_POLICY_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_VOICE_READY_REPORT,
        partial(_voice_build_voice_ready_report, hass, _voice_ctx),
        schema=BUILD_VOICE_READY_REPORT_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_ATTENTION_REPORT,
        partial(_voice_build_attention_report, hass, _voice_ctx),
        schema=BUILD_ATTENTION_REPORT_SCHEMA,
    )
    register_admin_service(
        SERVICE_RUN_VOICE_READY_CHECK,
        partial(_voice_run_voice_ready_check, hass, _voice_ctx),
        schema=RUN_VOICE_READY_CHECK_SCHEMA,
    )
    register_admin_service(
        SERVICE_APPLY_ALEXA_YAML_PLAN,
        apply_alexa_yaml_plan,
        schema=APPLY_ALEXA_YAML_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_LIST_ROOMS,
        partial(_reports_list_rooms, hass, _reports_ctx),
        schema=LIST_ROOMS_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
        partial(_reports_build_room_membership_editor, hass, _reports_ctx),
        schema=BUILD_ROOM_MEMBERSHIP_EDITOR_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR,
        partial(_rooms_build_room_assignment_editor, hass, _rooms_ctx),
        schema=BUILD_ROOM_ASSIGNMENT_EDITOR_SCHEMA,
    )
    register_admin_service(
        SERVICE_AUDIT_COMPLEX_DEVICES,
        partial(_reports_audit_complex_devices, hass, _reports_ctx),
        schema=AUDIT_COMPLEX_DEVICES_SCHEMA,
    )
    register_admin_service(
        SERVICE_VALIDATE_SEMANTIC_POLICY,
        partial(_semantic_validate_semantic_policy, hass, _semantic_ctx),
        schema=VALIDATE_SEMANTIC_POLICY_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
        partial(_semantic_build_semantic_device_model, hass, _semantic_ctx),
        schema=BUILD_SEMANTIC_DEVICE_MODEL_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_MASTER_FEATURE_WIZARD,
        partial(_semantic_build_master_feature_wizard, hass, _semantic_ctx),
        schema=BUILD_MASTER_FEATURE_WIZARD_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_MASTER_FEATURE_CREATE_PLAN,
        partial(_semantic_build_master_feature_create_plan, hass, _semantic_ctx),
        schema=BUILD_MASTER_FEATURE_CREATE_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_CONTROL_MASTER_LIGHT,
        partial(handle_control_master_light, hass),
        schema=CONTROL_MASTER_LIGHT_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,
        partial(_native_build_native_discovery_preview, hass, _native_ctx),
        schema=BUILD_NATIVE_DISCOVERY_PREVIEW_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_NATIVE_READINESS_REPORT,
        partial(_native_build_native_readiness_report, hass, _native_ctx),
        schema=BUILD_NATIVE_READINESS_REPORT_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
        partial(_native_build_native_directive_plan, hass, _native_ctx),
        schema=BUILD_NATIVE_DIRECTIVE_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
        partial(_native_build_native_handler_fixtures, hass, _native_ctx),
        schema=BUILD_NATIVE_HANDLER_FIXTURES_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
        partial(_native_build_native_dispatch_dry_run, hass, _native_ctx),
        schema=BUILD_NATIVE_DISPATCH_DRY_RUN_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
        partial(_native_build_native_state_report_preview, hass, _native_ctx),
        schema=BUILD_NATIVE_STATE_REPORT_PREVIEW_SCHEMA,
    )
    register_admin_service(
        SERVICE_AUDIT_ALEXA_TO_HA,
        partial(_rooms_audit_alexa_to_ha, hass, _rooms_ctx),
        schema=AUDIT_ALEXA_TO_HA_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_ROOM_SYNC_PLAN,
        partial(_rooms_build_room_sync_plan, hass, _rooms_ctx),
        schema=BUILD_ROOM_SYNC_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_REPAIR_PLAN,
        partial(_repair_build_repair_plan, hass, _repair_ctx),
        schema=BUILD_REPAIR_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_APPLY_REPAIR_PLAN,
        apply_repair_plan,
        schema=APPLY_REPAIR_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_AUTOFIX_PLAN,
        partial(_planning_build_autofix_plan, hass, _planning_ctx),
        schema=BUILD_AUTOFIX_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_APPLY_AUTOFIX_PLAN,
        apply_autofix_plan,
        schema=APPLY_AUTOFIX_PLAN_SCHEMA,
    )
    register_admin_service(
        SERVICE_ROLLBACK_APPLY_REPORT,
        rollback_apply_report,
        schema=ROLLBACK_APPLY_REPORT_SCHEMA,
    )
    register_admin_service(
        SERVICE_RENAME_ENDPOINT,
        rename_endpoint,
        schema=RENAME_ENDPOINT_SCHEMA,
    )
    register_admin_service(
        SERVICE_RENAME_GROUP,
        rename_group,
        schema=RENAME_GROUP_SCHEMA,
    )
    register_admin_service(
        SERVICE_DELETE_GROUP,
        delete_group,
        schema=DELETE_GROUP_SCHEMA,
    )
    register_admin_service(
        SERVICE_ADD_ENDPOINT_TO_GROUP,
        add_endpoint_to_group,
        schema=ADD_ENDPOINT_TO_GROUP_SCHEMA,
    )
    register_admin_service(
        SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
        remove_endpoint_from_group,
        schema=REMOVE_ENDPOINT_FROM_GROUP_SCHEMA,
    )
    register_admin_service(
        SERVICE_DELETE_ENDPOINT,
        delete_endpoint,
        schema=DELETE_ENDPOINT_SCHEMA,
    )
    register_admin_service(
        SERVICE_SYNC_ROOMS_FROM_HA_AREAS,
        sync_rooms_from_ha_areas,
        schema=SYNC_ROOMS_FROM_HA_AREAS_SCHEMA,
    )
    register_admin_service(
        SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA,
        partial(_rooms_suggest_ha_areas_from_alexa, hass, _rooms_ctx),
        schema=SUGGEST_HA_AREAS_FROM_ALEXA_SCHEMA,
    )
    register_admin_service(
        SERVICE_APPLY_HA_AREA_SUGGESTIONS,
        apply_ha_area_suggestions,
        schema=APPLY_HA_AREA_SUGGESTIONS_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_VOICE_SURFACE_REPORT,
        partial(_voice_build_voice_surface_report, hass, _voice_ctx),
        schema=BUILD_VOICE_SURFACE_REPORT_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_VOICE_COMMAND_REPORT,
        partial(_voice_build_voice_command_report, hass, _voice_ctx),
        schema=BUILD_VOICE_COMMAND_REPORT_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_HOMELESS_TRIAGE,
        partial(_reports_build_homeless_triage, hass, _reports_ctx),
        schema=BUILD_HOMELESS_TRIAGE_SCHEMA,
    )
    register_admin_service(
        SERVICE_BUILD_RENAME_ADVISOR,
        partial(_reports_build_rename_advisor, hass, _reports_ctx),
        schema=BUILD_RENAME_ADVISOR_SCHEMA,
    )
    hass.data[DOMAIN][DATA_SERVICES_REGISTERED] = True
