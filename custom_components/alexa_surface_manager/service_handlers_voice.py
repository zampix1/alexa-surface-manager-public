"""Voice/readiness/attention read-only service handlers (S5-C extraction).

Init-local dependencies are injected via ``VoiceHandlerContext`` and bound at
registration with ``functools.partial``; this module never imports ``__init__``.
The refresh workflow orders canonical reports by their source dependencies.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall

from .report_helpers import _latest_report_paths, _read_json_path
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


def _workflow_report(results: list[dict[str, Any]], *, running: bool = False) -> dict[str, Any]:
    counts = {
        "steps": len(results),
        "ok": sum(1 for result in results if result["status"] == "OK"),
        "errors": sum(1 for result in results if result["status"] == "ERROR"),
        # Preserve ERROR for existing consumers while distinguishing skipped work.
        "skipped": sum(1 for result in results if result.get("blocked_by")),
    }
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "status": "running" if running else ("ok" if counts["errors"] == 0 else "error"),
        "counts": counts,
        "results": list(results),
    }


@dataclass(frozen=True)
class VoiceHandlerContext:
    """Dependencies required by the voice/readiness/attention cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    voice_ready_sources: tuple
    build_voice_ready_report: Callable[[dict[str, Any]], dict[str, Any]]
    build_attention_report: Callable[[dict[str, Any]], dict[str, Any]]
    voice_surface_report: Callable[..., dict[str, Any]]
    voice_command_report: Callable[..., dict[str, Any]]


async def build_voice_ready_report(hass: HomeAssistant, ctx: VoiceHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    config_path = client.config_path.resolve()
    output_dir = ctx.output_dir(hass, call)

    def read_voice_ready_sources() -> dict[str, tuple[str, dict[str, Any]] | None]:
        sources: dict[str, tuple[str, dict[str, Any]] | None] = {}
        for prefix, _label in ctx.voice_ready_sources:
            matches = _latest_report_paths(config_path, output_dir, prefix, 1)
            if not matches:
                sources[prefix] = None
                continue
            path = matches[0]
            payload = _read_json_path(path)
            payload["path"] = str(path)
            sources[prefix] = (path.name, payload)
        return sources

    source_reports = await hass.async_add_executor_job(read_voice_ready_sources)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.build_voice_ready_report(source_reports),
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

    def read_attention_sources() -> dict[str, tuple[str, dict[str, Any]] | None]:
        sources: dict[str, tuple[str, dict[str, Any]] | None] = {}
        for prefix, _label in source_specs:
            matches = _latest_report_paths(config_path, output_dir, prefix, 1)
            if not matches:
                sources[prefix] = None
                continue
            path = matches[0]
            payload = _read_json_path(path)
            payload["path"] = str(path)
            sources[prefix] = (path.name, payload)
        return sources

    source_reports = await hass.async_add_executor_job(read_attention_sources)
    current = _current_workflow.get()
    if current is not None and current[0] is hass and current[1] == output_dir:
        # The final workflow report is written after this summary. Do not read
        # yesterday's runner as the source for today's attention report.
        source_reports[SERVICE_RUN_VOICE_READY_CHECK] = ("current workflow", current[2])
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.build_attention_report(source_reports),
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
    for service in steps:
        started = datetime.now().isoformat(timespec="seconds")
        blocked_by = [source for source in dependencies.get(service, ()) if source in failed_steps]
        if blocked_by:
            failed_steps.add(service)
            results.append(
                {
                    "service": service,
                    "status": "ERROR",
                    "started_at": started,
                    "finished_at": datetime.now().isoformat(timespec="seconds"),
                    "error": "Skipped: required reports failed in this workflow",
                    "blocked_by": blocked_by,
                }
            )
            continue
        previous_session = hass.data[DOMAIN].get("last_check_alexa_session")
        token = None
        if service == SERVICE_BUILD_ATTENTION_REPORT:
            token = _current_workflow.set((hass, output_dir, _workflow_report(results, running=True)))
        try:
            await hass.services.async_call(DOMAIN, service, service_data, blocking=True)
        except Exception as err:  # noqa: BLE001
            failed_steps.add(service)
            results.append(
                {
                    "service": service,
                    "status": "ERROR",
                    "started_at": started,
                    "finished_at": datetime.now().isoformat(timespec="seconds"),
                    "error": str(err),
                }
            )
            continue
        finally:
            if token is not None:
                _current_workflow.reset(token)
        result = {
            "service": service,
            "status": "OK",
            "started_at": started,
            "finished_at": datetime.now().isoformat(timespec="seconds"),
        }
        session = hass.data[DOMAIN].get("last_check_alexa_session")
        if (
            service == SERVICE_CHECK_ALEXA_SESSION
            and isinstance(session, dict)
            and session is not previous_session
            and (session.get("ok") is False or session.get("status") == "error")
        ):
            # The service deliberately catches session errors and produces a
            # valid diagnostic report. Surface that failure, but allow fresh
            # inventory and summaries to explain it rather than blocking them.
            result.update(
                status="ERROR",
                failure_kind="report_error",
                error="Alexa session check reported an error",
            )
        results.append(result)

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
