"""Alexa-YAML read-only service handlers (S6-A extraction).

Module-level handlers extracted from ``_async_register_services``. Init-local
dependencies are injected via ``YamlHandlerContext`` and bound at registration
with ``functools.partial``; this module never imports ``__init__``. Behavior is
identical to the original nested handlers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .report_helpers import ServiceValidationError, _config_child_path, _latest_report_paths, _read_json_path
from .yaml_plans import is_alexa_yaml_plan
from .const import (
    DOMAIN,
    EVENT_REPORT,
    SERVICE_AUDIT_ALEXA_YAML,
    SERVICE_BUILD_ALEXA_YAML_PLAN,
    SERVICE_BUILD_APPROVED_YAML_PLAN,
    SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
    SERVICE_BUILD_SEMANTIC_YAML_PLAN,
    SERVICE_BUILD_YAML_CLEANUP_PLAN,
    SERVICE_BUILD_YAML_EDITOR,
    SERVICE_RENDER_ALEXA_YAML,
)


@dataclass(frozen=True)
class YamlHandlerContext:
    """Dependencies required by the alexa.yaml read-only cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    report_path_from_call: Callable[[Any, ServiceCall, str], Any]
    report_path_from_raw: Callable[[Any, Any], Any]
    load_yaml_mapping: Callable[..., dict[str, Any]]
    audit_alexa_yaml_report: Callable[..., dict[str, Any]]
    build_alexa_yaml_plan_report: Callable[[dict[str, Any]], dict[str, Any]]
    yaml_editor_report: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
    build_yaml_cleanup_plan_report: Callable[[dict[str, Any]], dict[str, Any]]
    build_semantic_yaml_plan_report: Callable[[dict[str, Any]], dict[str, Any]]
    build_approved_yaml_plan_report: Callable[..., dict[str, Any]]
    render_alexa_yaml_report: Callable[[dict[str, Any]], dict[str, Any]]


async def audit_alexa_yaml(hass: HomeAssistant, ctx: YamlHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    config_path = client.config_path.resolve()

    def read_yaml() -> tuple[str, dict[str, Any]]:
        yaml_path = _config_child_path(
            config_path,
            call.data.get("yaml_path"),
            default_name="alexa.yaml",
            label="Alexa YAML",
        )
        return str(yaml_path), ctx.load_yaml_mapping(yaml_path, label="Alexa YAML")

    yaml_path, yaml_payload = await hass.async_add_executor_job(read_yaml)
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)
    report = {
        "generated_at": inventory["generated_at"],
        "yaml_path": yaml_path,
        **ctx.audit_alexa_yaml_report(
            hass,
            yaml_payload,
            inventory,
            entity_registry,
            device_registry,
            area_registry,
        ),
    }
    path = await client.async_write_report(SERVICE_AUDIT_ALEXA_YAML, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_alexa_yaml_audit"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_AUDIT_ALEXA_YAML, "path": path, "counts": report["counts"]})


async def build_alexa_yaml_plan(hass: HomeAssistant, ctx: YamlHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    audit_path = ctx.report_path_from_call(client, call, SERVICE_AUDIT_ALEXA_YAML)

    def read_audit() -> dict[str, Any]:
        payload = _read_json_path(audit_path)
        payload["path"] = str(audit_path)
        return payload

    audit_report = await hass.async_add_executor_job(read_audit)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.build_alexa_yaml_plan_report(audit_report),
    }
    path = await client.async_write_report(SERVICE_BUILD_ALEXA_YAML_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_alexa_yaml_plan"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_ALEXA_YAML_PLAN, "path": path, "counts": report["counts"]})


async def build_yaml_editor(hass: HomeAssistant, ctx: YamlHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    audit_path = ctx.report_path_from_call(client, call, SERVICE_AUDIT_ALEXA_YAML)
    output_dir = ctx.output_dir(hass, call)

    def read_editor_sources() -> dict[str, Any]:
        audit_report = _read_json_path(audit_path)
        audit_report["path"] = str(audit_path)
        plan_report: dict[str, Any] = {}
        raw_plan_path = call.data.get("plan_report_path")
        if raw_plan_path:
            plan_path = ctx.report_path_from_raw(client, raw_plan_path)
        else:
            matches = _latest_report_paths(client.config_path.resolve(), output_dir, SERVICE_BUILD_ALEXA_YAML_PLAN, 1)
            plan_path = matches[0] if matches else None
        if plan_path is not None:
            plan_report = _read_json_path(plan_path)
            plan_report["path"] = str(plan_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.yaml_editor_report(audit_report, plan_report),
        }

    report = await hass.async_add_executor_job(read_editor_sources)
    path = await client.async_write_report(SERVICE_BUILD_YAML_EDITOR, report, output_dir)
    hass.data[DOMAIN]["last_yaml_editor"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_YAML_EDITOR, "path": path, "counts": report["counts"]})


def read_yaml_plan_source(path: Path, *, cleanup: bool = False) -> dict[str, Any]:
    """Validate the producer's content even when the path was selected by recency."""
    expected = SERVICE_BUILD_ALEXA_YAML_PLAN if cleanup else "YAML proposal"
    invalid = f"Expected a {expected} JSON report under the configuration directory"
    try:
        report = _read_json_path(path)
    except (OSError, ValueError):
        raise ServiceValidationError(invalid) from None
    if not isinstance(report, dict) or (cleanup and not is_alexa_yaml_plan(report)):
        raise ServiceValidationError(invalid)
    report["path"] = str(path)
    return report


async def build_yaml_cleanup_plan(hass: HomeAssistant, ctx: YamlHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    source_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_ALEXA_YAML_PLAN)

    def read_source_and_build() -> dict[str, Any]:
        source_report = read_yaml_plan_source(source_path, cleanup=True)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.build_yaml_cleanup_plan_report(source_report),
        }

    report = await hass.async_add_executor_job(read_source_and_build)
    path = await client.async_write_report(SERVICE_BUILD_YAML_CLEANUP_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_yaml_cleanup_plan"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_YAML_CLEANUP_PLAN, "path": path, "counts": report["counts"]})


async def build_semantic_yaml_plan(hass: HomeAssistant, ctx: YamlHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    semantic_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_SEMANTIC_DEVICE_MODEL)

    def read_semantic() -> dict[str, Any]:
        payload = _read_json_path(semantic_path)
        payload["path"] = str(semantic_path)
        return payload

    semantic_report = await hass.async_add_executor_job(read_semantic)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.build_semantic_yaml_plan_report(semantic_report),
    }
    path = await client.async_write_report(SERVICE_BUILD_SEMANTIC_YAML_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_semantic_yaml_plan"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_SEMANTIC_YAML_PLAN, "path": path, "counts": report["counts"]})


async def build_approved_yaml_plan(hass: HomeAssistant, ctx: YamlHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    source_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_SEMANTIC_YAML_PLAN)

    def read_source_and_build() -> dict[str, Any]:
        source_report = read_yaml_plan_source(source_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.build_approved_yaml_plan_report(
                source_report,
                call.data.get("actions") or [],
                approval_note=str(call.data.get("approval_note") or "panel_selected_yaml_actions"),
            ),
        }

    report = await hass.async_add_executor_job(read_source_and_build)
    path = await client.async_write_report(SERVICE_BUILD_APPROVED_YAML_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_approved_yaml_plan"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_APPROVED_YAML_PLAN, "path": path, "counts": report["counts"]})


async def render_alexa_yaml(hass: HomeAssistant, ctx: YamlHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    audit_path = ctx.report_path_from_call(client, call, SERVICE_AUDIT_ALEXA_YAML)

    def read_audit_and_render() -> dict[str, Any]:
        audit_report = _read_json_path(audit_path)
        audit_report["path"] = str(audit_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "audit_path": str(audit_path),
            **ctx.render_alexa_yaml_report(audit_report),
        }

    report = await hass.async_add_executor_job(read_audit_and_render)
    path = await client.async_write_report(SERVICE_RENDER_ALEXA_YAML, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_render_alexa_yaml"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_RENDER_ALEXA_YAML, "path": path, "counts": report["counts"]})
