"""Ignore-policy read-only service handlers (S6-A extraction).

Module-level handlers extracted from ``_async_register_services``. Init-local
dependencies are injected via ``PolicyHandlerContext`` and bound at
registration with ``functools.partial``; this module never imports
``__init__``. Behavior is identical to the original nested handlers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from .policy_render import render_ignore_policy_report as render_ignore_policy_payload
from .report_helpers import _latest_report_paths, _read_json_path
from .const import (
    CONF_IGNORE_PATH,
    DOMAIN,
    EVENT_REPORT,
    SERVICE_BUILD_APPROVED_POLICY_PLAN,
    SERVICE_BUILD_HOMELESS_TRIAGE,
    SERVICE_BUILD_POLICY_EDITOR,
    SERVICE_RENDER_POLICY,
    SERVICE_VALIDATE_POLICY,
)


@dataclass(frozen=True)
class PolicyHandlerContext:
    """Dependencies required by the ignore-policy read-only cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    report_path_from_raw: Callable[[Any, Any], Any]
    report_path_from_call: Callable[[Any, ServiceCall, str], Any]
    read_ignore_policy_for_validation: Callable[..., tuple[Any, Any]]
    validate_ignore_policy_report: Callable[..., dict[str, Any]]
    policy_editor_report: Callable[..., dict[str, Any]]
    build_approved_policy_plan_report: Callable[..., dict[str, Any]]


async def validate_policy(hass: HomeAssistant, ctx: PolicyHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    policy, read_errors = await hass.async_add_executor_job(
        ctx.read_ignore_policy_for_validation,
        client.config_path.resolve(),
        call.data.get(CONF_IGNORE_PATH),
    )
    report = {
        "generated_at": inventory["generated_at"],
        **ctx.validate_ignore_policy_report(inventory, policy, read_errors),
    }
    path = await client.async_write_report(SERVICE_VALIDATE_POLICY, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_policy_validation"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_VALIDATE_POLICY, "path": path, "counts": report["counts"]},
    )


async def build_policy_editor(hass: HomeAssistant, ctx: PolicyHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    include_suggestions = bool(call.data.get("include_suggestions", True))
    source_warnings: list[dict[str, Any]] = []
    source_triage_path = ""

    def read_policy_and_triage() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
        nonlocal source_triage_path
        policy, read_errors = ctx.read_ignore_policy_for_validation(
            client.config_path.resolve(),
            call.data.get(CONF_IGNORE_PATH),
        )
        triage_report: dict[str, Any] = {}
        if not include_suggestions:
            return policy, read_errors, triage_report
        try:
            raw_triage_path = call.data.get("triage_report_path")
            if raw_triage_path:
                triage_path = ctx.report_path_from_raw(client, raw_triage_path)
            else:
                matches = _latest_report_paths(
                    client.config_path.resolve(),
                    ctx.output_dir(hass, call),
                    SERVICE_BUILD_HOMELESS_TRIAGE,
                    1,
                )
                triage_path = matches[0] if matches else None
            if triage_path is None:
                source_warnings.append(
                    {
                        "status": "missing_homeless_triage_report",
                        "message": "Run build_homeless_triage to include suggested ignore entries.",
                    }
                )
                return policy, read_errors, triage_report
            source_triage_path = str(triage_path)
            triage_report = _read_json_path(triage_path)
        except HomeAssistantError as err:
            source_warnings.append({"status": "triage_report_unavailable", "message": str(err)})
        except (OSError, json.JSONDecodeError) as err:
            source_warnings.append({"status": "triage_report_read_error", "message": str(err)})
        return policy, read_errors, triage_report

    policy, read_errors, triage_report = await hass.async_add_executor_job(read_policy_and_triage)
    report = {
        "generated_at": inventory["generated_at"],
        "source_triage_path": source_triage_path,
        **ctx.policy_editor_report(inventory, policy, read_errors, triage_report),
    }
    if source_warnings:
        report["warnings"] = source_warnings
        report["counts"]["source_warnings"] = len(source_warnings)
    path = await client.async_write_report(SERVICE_BUILD_POLICY_EDITOR, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_policy_editor"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_POLICY_EDITOR, "path": path, "counts": report["counts"]},
    )


async def render_policy(hass: HomeAssistant, ctx: PolicyHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    policy, read_errors = await hass.async_add_executor_job(
        ctx.read_ignore_policy_for_validation,
        client.config_path.resolve(),
        call.data.get(CONF_IGNORE_PATH),
    )
    include_suggestions = bool(call.data.get("include_suggestions", True))
    source_warnings: list[dict[str, Any]] = []
    suggested_ignore_entries: list[dict[str, Any]] = []
    source_triage_path = ""

    if include_suggestions:
        try:
            raw_triage_path = call.data.get("triage_report_path")
            if raw_triage_path:
                triage_path = ctx.report_path_from_raw(client, raw_triage_path)
            else:
                matches = _latest_report_paths(
                    client.config_path.resolve(),
                    ctx.output_dir(hass, call),
                    SERVICE_BUILD_HOMELESS_TRIAGE,
                    1,
                )
                triage_path = matches[0] if matches else None
            if triage_path is None:
                source_warnings.append(
                    {
                        "status": "missing_homeless_triage_report",
                        "message": "Run build_homeless_triage to include suggested ignore entries.",
                    }
                )
            else:
                source_triage_path = str(triage_path)
                triage_report = await hass.async_add_executor_job(_read_json_path, triage_path)
                raw_suggestions = triage_report.get("suggested_ignore_entries")
                if isinstance(raw_suggestions, list):
                    suggested_ignore_entries = raw_suggestions
                else:
                    source_warnings.append(
                        {
                            "status": "missing_suggested_ignore_entries",
                            "message": "Homeless triage report does not contain suggested_ignore_entries.",
                        }
                    )
        except HomeAssistantError as err:
            source_warnings.append({"status": "triage_report_unavailable", "message": str(err)})
        except (OSError, json.JSONDecodeError) as err:
            source_warnings.append({"status": "triage_report_read_error", "message": str(err)})

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **render_ignore_policy_payload(
            policy,
            suggested_ignore_entries=suggested_ignore_entries,
            source_triage_path=source_triage_path,
            source_warnings=source_warnings,
            read_errors=read_errors,
        ),
    }
    path = await client.async_write_report(SERVICE_RENDER_POLICY, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_render_policy"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_RENDER_POLICY, "path": path, "counts": report["counts"]},
    )


async def build_approved_policy_plan(hass: HomeAssistant, ctx: PolicyHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    config_path = client.config_path.resolve()

    def read_policy_and_selected_entries() -> dict[str, Any]:
        policy, read_errors = ctx.read_ignore_policy_for_validation(
            config_path,
            call.data.get(CONF_IGNORE_PATH),
        )
        entries: Any = call.data.get("entries") or []
        source_policy_editor_path = ""
        should_read_editor = bool(call.data.get("report_path") or call.data.get("plan_path") or not entries)
        if should_read_editor:
            editor_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_POLICY_EDITOR)
            source_policy_editor_path = str(editor_path)
            editor_report = _read_json_path(editor_path)
            if not entries:
                entries = [
                    row
                    for row in editor_report.get("suggested_entries") or []
                    if isinstance(row, dict) and row.get("status") == "suggested"
                ]
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.build_approved_policy_plan_report(
                policy,
                read_errors,
                entries,
                source_policy_editor_path=source_policy_editor_path,
                approval_note=str(call.data.get("approval_note") or "panel_selected_policy_entries"),
            ),
        }

    report = await hass.async_add_executor_job(read_policy_and_selected_entries)
    path = await client.async_write_report(SERVICE_BUILD_APPROVED_POLICY_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_approved_policy_plan"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_APPROVED_POLICY_PLAN, "path": path, "counts": report["counts"]},
    )
