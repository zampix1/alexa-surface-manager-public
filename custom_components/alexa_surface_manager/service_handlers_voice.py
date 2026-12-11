"""Voice/readiness/attention read-only service handlers (S5-C extraction).

Init-local dependencies are injected via ``VoiceHandlerContext`` and bound at
registration with ``functools.partial``; this module never imports ``__init__``.
The refresh workflow orders canonical reports by their source dependencies.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall

from .report_helpers import _latest_report_paths, _missing_optional_file, _read_json_path
from .const import (
    CONF_OUTPUT_DIR,
    DEFAULT_VOICE_COMMANDS,
    DEFAULT_VOICE_SURFACE_DOMAINS,
    DOMAIN,
    EVENT_REPORT,
    SERVICE_AUDIT_ALEXA_TO_HA,
    SERVICE_AUDIT_ALEXA_YAML,
    SERVICE_AUDIT_COMPLEX_DEVICES,
    SERVICE_BUILD_ALEXA_YAML_PLAN,
    SERVICE_BUILD_ATTENTION_REPORT,
    SERVICE_BUILD_AUTOFIX_PLAN,
    SERVICE_BUILD_HOMELESS_TRIAGE,
    SERVICE_BUILD_MASTER_FEATURE_WIZARD,
    SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
    SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,
    SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
    SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
    SERVICE_BUILD_NATIVE_READINESS_REPORT,
    SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
    SERVICE_BUILD_POLICY_EDITOR,
    SERVICE_BUILD_POST_DISCOVERY_DRIFT,
    SERVICE_BUILD_RENAME_ADVISOR,
    SERVICE_BUILD_REPAIR_PLAN,
    SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR,
    SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
    SERVICE_BUILD_ROOM_SYNC_PLAN,
    SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
    SERVICE_BUILD_SEMANTIC_YAML_PLAN,
    SERVICE_BUILD_VOICE_COMMAND_REPORT,
    SERVICE_BUILD_VOICE_READY_REPORT,
    SERVICE_BUILD_VOICE_SURFACE_REPORT,
    SERVICE_BUILD_YAML_CLEANUP_PLAN,
    SERVICE_BUILD_YAML_EDITOR,
    SERVICE_CHECK_ALEXA_SESSION,
    SERVICE_DIFF_INVENTORY,
    SERVICE_LIST_ROOMS,
    SERVICE_REFRESH_INVENTORY,
    SERVICE_RUN_VOICE_READY_CHECK,
    SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA,
    SERVICE_VALIDATE_POLICY,
    SERVICE_VALIDATE_SEMANTIC_POLICY,
)

_current_workflow: ContextVar[tuple[Any, str, dict[str, Any]] | None] = ContextVar(
    "alexa_surface_manager_current_voice_workflow", default=None
)

# These services read alexa.yaml or consume a report derived from it. Keep
# independent policy validation, inventory, rooms and summaries available.
_YAML_STEPS = frozenset({
    SERVICE_AUDIT_ALEXA_YAML, SERVICE_BUILD_ALEXA_YAML_PLAN, SERVICE_BUILD_YAML_EDITOR,
    SERVICE_BUILD_YAML_CLEANUP_PLAN, SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
    SERVICE_BUILD_SEMANTIC_YAML_PLAN, SERVICE_BUILD_MASTER_FEATURE_WIZARD,
    SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW, SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
    SERVICE_BUILD_NATIVE_READINESS_REPORT, SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
    SERVICE_BUILD_NATIVE_HANDLER_FIXTURES, SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
})

# Most read-only handlers publish to last_<service without build_>. Only
# consider a handler's freshly replaced value, never a previous run's result.
_REPORT_KEYS = {
    SERVICE_REFRESH_INVENTORY: "last_inventory",
    SERVICE_DIFF_INVENTORY: "last_inventory_diff",
    SERVICE_LIST_ROOMS: "last_rooms",
    SERVICE_AUDIT_ALEXA_TO_HA: "last_alexa_to_ha_audit",
    SERVICE_AUDIT_ALEXA_YAML: "last_alexa_yaml_audit",
    SERVICE_AUDIT_COMPLEX_DEVICES: "last_complex_device_audit",
    SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA: "last_ha_area_suggestions",
    SERVICE_VALIDATE_POLICY: "last_policy_validation",
    SERVICE_VALIDATE_SEMANTIC_POLICY: "last_semantic_policy_validation",
    SERVICE_BUILD_VOICE_SURFACE_REPORT: "last_voice_surface",
}


def _workflow_report(results: list[dict[str, Any]], *, running: bool = False) -> dict[str, Any]:
    counts = {
        "steps": len(results),
        "completed": sum(bool(row["completed"]) for row in results),
        "ok": sum(row["status"] == "OK" for row in results),
        "errors": sum(row["status"] == "ERROR" for row in results),
        "skipped": sum(row["status"] == "SKIPPED" for row in results),
        "optional_unavailable": sum(row["status"] == "OPTIONAL_UNAVAILABLE" for row in results),
        "blocked": sum(row["status"] == "BLOCKED" for row in results),
    }
    status = "error" if counts["errors"] else "partial" if counts["ok"] < counts["steps"] else "ok"
    # Older dashboards folded dependency skips into errors and treated a
    # returned native preview as successful even when its result was blocked.
    legacy_skipped = sum(bool(row.get("blocked_by")) for row in results)
    legacy_errors = legacy_skipped + sum(
        row["status"] == "ERROR" and (not row["completed"] or row["service"] == SERVICE_CHECK_ALEXA_SESSION)
        for row in results
    )
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "status": "running" if running else status,
        "counts": counts,
        "legacy_counts": {
            "steps": len(results), "ok": len(results) - legacy_errors - counts["optional_unavailable"],
            "errors": legacy_errors, "skipped": legacy_skipped,
        },
        "results": list(results),
    }


@dataclass(frozen=True)
class VoiceHandlerContext:
    """Dependencies required by the voice/readiness/attention cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    voice_ready_sources: tuple
    build_voice_ready_report: Callable[..., dict[str, Any]]
    build_attention_report: Callable[..., dict[str, Any]]
    voice_surface_report: Callable[..., dict[str, Any]]
    voice_command_report: Callable[..., dict[str, Any]]


async def _summary_inputs(hass: HomeAssistant, config_path: Path, output_dir: str, specs: tuple) -> tuple[dict, tuple]:
    """Exclude optional sources before opening any files, even for standalone summaries."""
    scope = _current_workflow.get()
    current = scope[2] if scope and scope[0] is hass and scope[1] == output_dir else None

    def read_sources() -> tuple[dict, tuple]:
        if current is None:
            unavailable = _YAML_STEPS if _missing_optional_file(config_path / "alexa.yaml") else frozenset()
        else:
            unavailable = frozenset(
                row["service"] for row in current.get("results", ()) if row["status"] == "OPTIONAL_UNAVAILABLE"
            )
        sources: dict[str, tuple[str, dict[str, Any]] | None] = {}
        for prefix, _label in specs:
            if prefix in unavailable:
                continue
            if prefix == SERVICE_RUN_VOICE_READY_CHECK and current is not None:
                sources[prefix] = ("current workflow", current)
                continue
            matches = _latest_report_paths(config_path, output_dir, prefix, 1)
            if not matches:
                sources[prefix] = None
                continue
            path = matches[0]
            payload = _read_json_path(path)
            payload["path"] = str(path)
            sources[prefix] = (path.name, payload)
        return sources, tuple(sorted(unavailable))

    return await hass.async_add_executor_job(read_sources)


async def build_voice_ready_report(hass: HomeAssistant, ctx: VoiceHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    config_path = client.config_path.resolve()
    output_dir = ctx.output_dir(hass, call)

    source_reports, unavailable = await _summary_inputs(hass, config_path, output_dir, ctx.voice_ready_sources)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.build_voice_ready_report(source_reports, optional_unavailable_sources=unavailable),
    }
    path = await client.async_write_report(SERVICE_BUILD_VOICE_READY_REPORT, report, output_dir)
    hass.data[DOMAIN]["last_voice_ready_report"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_VOICE_READY_REPORT, "path": path, "counts": report["counts"]})


async def build_attention_report(hass: HomeAssistant, ctx: VoiceHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    config_path = client.config_path.resolve()
    output_dir = ctx.output_dir(hass, call)
    source_specs = (
        (SERVICE_BUILD_VOICE_READY_REPORT, "Voice ready"),
        (SERVICE_RUN_VOICE_READY_CHECK, "Voice check"),
        *ctx.voice_ready_sources,
    )

    source_reports, unavailable = await _summary_inputs(hass, config_path, output_dir, source_specs)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.build_attention_report(source_reports, optional_unavailable_sources=unavailable),
    }
    path = await client.async_write_report(SERVICE_BUILD_ATTENTION_REPORT, report, output_dir)
    hass.data[DOMAIN]["last_attention_report"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_ATTENTION_REPORT, "path": path, "counts": report["counts"]})


async def run_voice_ready_check(hass: HomeAssistant, ctx: VoiceHandlerContext, call: ServiceCall) -> None:
    """Share one complete inventory only within this read-only workflow."""
    client = ctx.get_client(hass)
    with client.inventory_snapshot_scope():
        await _run_voice_ready_check(hass, ctx, call)


async def _run_voice_ready_check(hass: HomeAssistant, ctx: VoiceHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    output_dir = ctx.output_dir(hass, call)
    service_data = {CONF_OUTPUT_DIR: output_dir}
    steps = [
        SERVICE_CHECK_ALEXA_SESSION,
        SERVICE_REFRESH_INVENTORY,
        SERVICE_DIFF_INVENTORY,
        SERVICE_BUILD_POST_DISCOVERY_DRIFT,
        SERVICE_LIST_ROOMS,
        SERVICE_AUDIT_ALEXA_TO_HA,
        SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR,
        SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
        SERVICE_BUILD_ROOM_SYNC_PLAN,
        SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA,
        SERVICE_AUDIT_COMPLEX_DEVICES,
        SERVICE_BUILD_REPAIR_PLAN,
        SERVICE_BUILD_AUTOFIX_PLAN,
        SERVICE_AUDIT_ALEXA_YAML,
        SERVICE_BUILD_ALEXA_YAML_PLAN,
        SERVICE_BUILD_YAML_EDITOR,
        SERVICE_BUILD_YAML_CLEANUP_PLAN,
        SERVICE_VALIDATE_POLICY,
        SERVICE_BUILD_HOMELESS_TRIAGE,
        SERVICE_BUILD_POLICY_EDITOR,
        SERVICE_VALIDATE_SEMANTIC_POLICY,
        SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
        SERVICE_BUILD_SEMANTIC_YAML_PLAN,
        SERVICE_BUILD_MASTER_FEATURE_WIZARD,
        SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,
        SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
        SERVICE_BUILD_NATIVE_READINESS_REPORT,
        SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
        SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
        SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
        SERVICE_BUILD_RENAME_ADVISOR,
        SERVICE_BUILD_VOICE_SURFACE_REPORT,
        SERVICE_BUILD_VOICE_COMMAND_REPORT,
        SERVICE_BUILD_VOICE_READY_REPORT,
        SERVICE_BUILD_ATTENTION_REPORT,
    ]
    # Builders with saved-report inputs must never fall back to a previous
    # workflow when their current source failed. Inventory-based branches also
    # require this run's canonical refresh; the session check is independent.
    dependencies = {
        SERVICE_DIFF_INVENTORY: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_BUILD_POST_DISCOVERY_DRIFT: (SERVICE_DIFF_INVENTORY,),
        SERVICE_LIST_ROOMS: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_AUDIT_ALEXA_TO_HA: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR: (SERVICE_AUDIT_ALEXA_TO_HA,),
        SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR: (SERVICE_LIST_ROOMS,),
        SERVICE_BUILD_ROOM_SYNC_PLAN: (SERVICE_AUDIT_ALEXA_TO_HA,),
        SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA: (SERVICE_AUDIT_ALEXA_TO_HA,),
        SERVICE_AUDIT_COMPLEX_DEVICES: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_BUILD_REPAIR_PLAN: (SERVICE_AUDIT_ALEXA_TO_HA, SERVICE_AUDIT_COMPLEX_DEVICES),
        SERVICE_BUILD_AUTOFIX_PLAN: (SERVICE_BUILD_REPAIR_PLAN,),
        SERVICE_AUDIT_ALEXA_YAML: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_BUILD_ALEXA_YAML_PLAN: (SERVICE_AUDIT_ALEXA_YAML,),
        SERVICE_BUILD_YAML_EDITOR: (SERVICE_AUDIT_ALEXA_YAML, SERVICE_BUILD_ALEXA_YAML_PLAN),
        SERVICE_BUILD_YAML_CLEANUP_PLAN: (SERVICE_BUILD_ALEXA_YAML_PLAN,),
        SERVICE_VALIDATE_POLICY: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_BUILD_HOMELESS_TRIAGE: (SERVICE_REFRESH_INVENTORY, SERVICE_VALIDATE_POLICY),
        SERVICE_BUILD_POLICY_EDITOR: (SERVICE_VALIDATE_POLICY, SERVICE_BUILD_HOMELESS_TRIAGE),
        SERVICE_BUILD_SEMANTIC_DEVICE_MODEL: (SERVICE_REFRESH_INVENTORY, SERVICE_VALIDATE_SEMANTIC_POLICY),
        SERVICE_BUILD_SEMANTIC_YAML_PLAN: (SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,),
        SERVICE_BUILD_MASTER_FEATURE_WIZARD: (SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,),
        SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW: (SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,),
        SERVICE_BUILD_NATIVE_READINESS_REPORT: (SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,),
        SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN: (SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,),
        SERVICE_BUILD_NATIVE_HANDLER_FIXTURES: (SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,),
        SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN: (
            SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
            SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
        ),
        SERVICE_BUILD_RENAME_ADVISOR: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_BUILD_VOICE_SURFACE_REPORT: (SERVICE_REFRESH_INVENTORY,),
        SERVICE_BUILD_VOICE_COMMAND_REPORT: (SERVICE_REFRESH_INVENTORY,),
    }
    for summary in (SERVICE_BUILD_VOICE_READY_REPORT, SERVICE_BUILD_ATTENTION_REPORT):
        dependencies[summary] = tuple(steps[:steps.index(summary)])
    results = []
    failed_steps: set[str] = set()
    yaml_missing = await hass.async_add_executor_job(_missing_optional_file, client.config_path / "alexa.yaml")
    for service in steps:
        started = datetime.now().isoformat(timespec="seconds")
        result: dict[str, Any] = {
            "service": service, "started_at": started, "finished_at": started, "completed": False,
        }
        results.append(result)
        if yaml_missing and service in _YAML_STEPS:
            result.update(status="OPTIONAL_UNAVAILABLE", reason="alexa_yaml_missing")
            continue
        blocked_by = [source for source in dependencies.get(service, ()) if source in failed_steps]
        if blocked_by:
            failed_steps.add(service)
            result.update(status="SKIPPED", blocked_by=blocked_by, reason="dependency_failed")
            continue
        report_key = _REPORT_KEYS.get(service, "last_" + service.removeprefix("build_"))
        previous = hass.data[DOMAIN].get(report_key)
        token = None
        if service in (SERVICE_BUILD_VOICE_READY_REPORT, SERVICE_BUILD_ATTENTION_REPORT):
            token = _current_workflow.set((hass, output_dir, _workflow_report(results[:-1], running=True)))
        try:
            await hass.services.async_call(DOMAIN, service, service_data, blocking=True)
        except Exception as err:  # noqa: BLE001
            failed_steps.add(service)
            result.update(status="ERROR", failure_kind="exception", error=str(err))
            continue
        finally:
            result["finished_at"] = datetime.now().isoformat(timespec="seconds")
            if token is not None:
                _current_workflow.reset(token)
        result.update(status="OK", completed=True)
        fresh = hass.data[DOMAIN].get(report_key)
        if not isinstance(fresh, dict) or fresh is previous:
            continue
        # A returned diagnostic report remains useful to the downstream
        # checks even when it records a blocked preview or a session error.
        status = str(fresh.get("status") or "").lower()
        if status:
            result["report_status"] = status
        if status in {"blocked", "skipped"}:
            result["status"] = status.upper()
            if fresh.get("reason"):
                result["reason"] = fresh["reason"]
        elif status in {"error", "failed"} or fresh.get("ok") is False:
            result.update(status="ERROR", failure_kind="report_error", error=f"{service} reported an error")

    report = _workflow_report(results)
    path = await client.async_write_report(SERVICE_RUN_VOICE_READY_CHECK, report, output_dir)
    hass.data[DOMAIN]["last_run_voice_ready_check"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_RUN_VOICE_READY_CHECK, "path": path, "counts": report["counts"]})


async def build_voice_surface_report(hass: HomeAssistant, ctx: VoiceHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    domains = {str(domain).lower() for domain in call.data.get("domains", DEFAULT_VOICE_SURFACE_DOMAINS) if str(domain)}
    include_external = bool(call.data.get("include_external", True))
    report = {
        "generated_at": inventory["generated_at"],
        **ctx.voice_surface_report(inventory, domains=domains, include_external=include_external),
    }
    path = await client.async_write_report(SERVICE_BUILD_VOICE_SURFACE_REPORT, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_voice_surface"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_VOICE_SURFACE_REPORT, "path": path, "counts": report["counts"]},
    )


async def build_voice_command_report(hass: HomeAssistant, ctx: VoiceHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    commands = {
        str(command).lower()
        for command in call.data.get("commands", DEFAULT_VOICE_COMMANDS)
        if str(command)
    }
    rooms = {str(room) for room in call.data.get("rooms", []) if str(room)}
    include_external = bool(call.data.get("include_external", True))
    report = {
        "generated_at": inventory["generated_at"],
        **ctx.voice_command_report(
            hass,
            inventory,
            commands=commands,
            rooms=rooms,
            include_external=include_external,
        ),
    }
    path = await client.async_write_report(SERVICE_BUILD_VOICE_COMMAND_REPORT, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_voice_command_report"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_VOICE_COMMAND_REPORT, "path": path, "counts": report["counts"]},
    )
