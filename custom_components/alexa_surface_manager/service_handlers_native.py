"""Native read-only preview service handlers (S5-B extraction).

Module-level handlers extracted from ``_async_register_services`` in
``__init__.py``. Init-local dependencies are injected via
``NativeHandlerContext`` (built in ``__init__`` and bound at registration with
``functools.partial``), so this module never imports ``__init__`` and keeps no
hass/client global state.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from .native_bridge import native_dispatch_dry_run_report
from .report_helpers import _config_child_path, _latest_report_paths, _read_json_path
from .const import (
    DOMAIN,
    EVENT_REPORT,
    SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW,
    SERVICE_BUILD_NATIVE_READINESS_REPORT,
    SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN,
    SERVICE_BUILD_NATIVE_HANDLER_FIXTURES,
    SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN,
    SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW,
)


@dataclass(frozen=True)
class NativeHandlerContext:
    """Dependencies required by the native read-only handler cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    report_path_from_call: Callable[[Any, ServiceCall, str], Path]
    report_path_from_raw: Callable[[Any, Any], Path]
    load_yaml_mapping: Callable[..., dict[str, Any]]
    native_discovery_preview_report: Callable[..., dict[str, Any]]
    native_readiness_report: Callable[[dict[str, Any]], dict[str, Any]]
    native_directive_plan_report: Callable[[dict[str, Any]], dict[str, Any]]
    native_handler_fixture_report: Callable[[dict[str, Any]], dict[str, Any]]
    native_state_report_preview: Callable[..., dict[str, Any]]


async def build_native_discovery_preview(hass: HomeAssistant, ctx: NativeHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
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
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.native_discovery_preview_report(hass, yaml_payload, yaml_path=yaml_path),
    }
    path = await client.async_write_report(SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_native_discovery_preview"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW, "path": path, "counts": report["counts"]},
    )


async def build_native_readiness_report(hass: HomeAssistant, ctx: NativeHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    preview_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW)

    def read_preview_and_build() -> dict[str, Any]:
        preview_report = _read_json_path(preview_path)
        preview_report["path"] = str(preview_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.native_readiness_report(preview_report),
        }

    report = await hass.async_add_executor_job(read_preview_and_build)
    path = await client.async_write_report(SERVICE_BUILD_NATIVE_READINESS_REPORT, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_native_readiness_report"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_NATIVE_READINESS_REPORT, "path": path, "counts": report["counts"]},
    )


async def build_native_directive_plan(hass: HomeAssistant, ctx: NativeHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    preview_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW)

    def read_preview_and_build() -> dict[str, Any]:
        preview_report = _read_json_path(preview_path)
        preview_report["path"] = str(preview_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.native_directive_plan_report(preview_report),
        }

    report = await hass.async_add_executor_job(read_preview_and_build)
    path = await client.async_write_report(SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_native_directive_plan"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN, "path": path, "counts": report["counts"]},
    )


async def build_native_handler_fixtures(hass: HomeAssistant, ctx: NativeHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    plan_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_NATIVE_DIRECTIVE_PLAN)

    def read_plan_and_build() -> dict[str, Any]:
        directive_plan = _read_json_path(plan_path)
        directive_plan["path"] = str(plan_path)
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **ctx.native_handler_fixture_report(directive_plan),
        }

    report = await hass.async_add_executor_job(read_plan_and_build)
    path = await client.async_write_report(SERVICE_BUILD_NATIVE_HANDLER_FIXTURES, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_native_handler_fixtures"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_NATIVE_HANDLER_FIXTURES, "path": path, "counts": report["counts"]},
    )


def _read_dispatch_input(path: Path, expected: str) -> dict[str, Any]:
    """Check the producer's report shape, including for files selected by recency."""
    invalid = f"Expected a {expected} JSON report under the configuration directory"
    if path.suffix.lower() != ".json" or not path.is_file():
        raise HomeAssistantError(invalid)
    try:
        report = _read_json_path(path)
    except (OSError, ValueError):
        raise HomeAssistantError(invalid) from None
    if not isinstance(report, dict):
        raise HomeAssistantError(invalid)
    if expected == SERVICE_BUILD_NATIVE_HANDLER_FIXTURES:
        if not isinstance(report.get("fixture_rows"), list):
            raise HomeAssistantError(invalid)
    else:
        # A directive plan also contains state_rows. Only a state preview has
        # property counts and an observed value for every ready state.
        rows = report.get("state_rows")
        counts = report.get("counts")
        if (
            not isinstance(rows, list) or not isinstance(counts, dict)
            or counts.get("rows") != len(rows)
            or not isinstance(counts.get("properties"), int)
            or "directive_rows" in report
            or any(
                not isinstance(row, dict)
                or (row.get("status") == "ready" and "value" not in row)
                for row in rows
            )
        ):
            raise HomeAssistantError(invalid)
    report["path"] = str(path)
    return report


async def build_native_dispatch_dry_run(hass: HomeAssistant, ctx: NativeHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    output_dir = ctx.output_dir(hass, call)

    def read_fixtures_and_build() -> dict[str, Any]:
        # Resolve even auto-selected paths to exclude links outside /config.
        fixture_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_NATIVE_HANDLER_FIXTURES)
        fixture_report = _read_dispatch_input(
            ctx.report_path_from_raw(client, fixture_path), SERVICE_BUILD_NATIVE_HANDLER_FIXTURES
        )
        raw_state_path = call.data.get("state_report_path")
        if raw_state_path is None:
            matches = _latest_report_paths(client.config_path.resolve(), output_dir, SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW, 1)
            raw_state_path = matches[0] if matches else None
        state_report: dict[str, Any] | None = None
        if raw_state_path is not None:
            state_report = _read_dispatch_input(
                ctx.report_path_from_raw(client, raw_state_path), SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW
            )
        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            **native_dispatch_dry_run_report(fixture_report, state_report),
        }

    report = await hass.async_add_executor_job(read_fixtures_and_build)
    path = await client.async_write_report(SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN, report, output_dir)
    hass.data[DOMAIN]["last_native_dispatch_dry_run"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_NATIVE_DISPATCH_DRY_RUN, "path": path, "counts": report["counts"]},
    )


async def build_native_state_report_preview(hass: HomeAssistant, ctx: NativeHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    preview_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_NATIVE_DISCOVERY_PREVIEW)

    def read_preview() -> dict[str, Any]:
        preview_report = _read_json_path(preview_path)
        preview_report["path"] = str(preview_path)
        return preview_report

    preview_report = await hass.async_add_executor_job(read_preview)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **ctx.native_state_report_preview(hass, preview_report),
    }
    path = await client.async_write_report(SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_native_state_report_preview"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_NATIVE_STATE_REPORT_PREVIEW, "path": path, "counts": report["counts"]},
    )
