"""Inventory/audit read-only report service handlers (S5-C extraction).

Module-level handlers extracted from ``_async_register_services``. Init-local
dependencies are injected via ``ReportsHandlerContext`` and bound at
registration with ``functools.partial``; this module never imports
``__init__``. Behavior is identical to the original nested handlers.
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

from .panel_evidence import requested_device_change, requested_group_rename
from .report_helpers import _latest_report_paths, _read_json_path
from .const import (
    CONF_IGNORE_PATH,
    DOMAIN,
    EVENT_REPORT,
    SERVICE_AUDIT_COMPLEX_DEVICES,
    SERVICE_BUILD_HOMELESS_TRIAGE,
    SERVICE_BUILD_POST_DISCOVERY_DRIFT,
    SERVICE_BUILD_RENAME_ADVISOR,
    SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR,
    SERVICE_DIFF_INVENTORY,
    SERVICE_LIST_ROOMS,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_START_DISCOVERY,
)


@dataclass(frozen=True)
class ReportsHandlerContext:
    """Dependencies required by the inventory/audit read-only report cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    report_path_from_raw: Callable[[Any, Any], Path]
    inventory_diff_count_keys: Any
    diff_inventory_reports: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]
    build_post_discovery_drift_report: Callable[..., dict[str, Any]]
    rooms_report_from_inventory: Callable[[dict[str, Any]], dict[str, Any]]
    room_membership_editor_report: Callable[[dict[str, Any]], dict[str, Any]]
    complex_device_policy_report: Callable[[dict[str, Any]], dict[str, Any]]
    rename_advisor_report: Callable[..., dict[str, Any]]
    homeless_triage_report: Callable[..., dict[str, Any]]
    load_ignore_policy: Callable[..., Any]


async def diff_inventory(hass: HomeAssistant, ctx: ReportsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    output_dir = ctx.output_dir(hass, call)
    config_path = client.config_path.resolve()
    before_raw = call.data.get("before_path")
    after_raw = call.data.get("after_path")
    if before_raw and after_raw:
        before_path = ctx.report_path_from_raw(client, before_raw)
        after_path = ctx.report_path_from_raw(client, after_raw)
    else:
        latest = _latest_report_paths(config_path, output_dir, "inventory", 2)
        if len(latest) < 2:
            report = {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "status": "skipped",
                "reason": "not_enough_inventory_reports",
                "counts": {key: 0 for key in ctx.inventory_diff_count_keys},
            }
            path = await client.async_write_report(SERVICE_DIFF_INVENTORY, report, output_dir)
            hass.data[DOMAIN]["last_inventory_diff"] = report
            hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_DIFF_INVENTORY, "path": path, "counts": report["counts"]})
            return
        after_path, before_path = latest[0], latest[1]

    def read_reports() -> tuple[dict[str, Any], dict[str, Any]]:
        return _read_json_path(before_path), _read_json_path(after_path)

    before, after = await hass.async_add_executor_job(read_reports)
    diff = ctx.diff_inventory_reports(before, after)
    report = {
        "status": "ok",
        "before_path": str(before_path),
        "after_path": str(after_path),
        "before_generated_at": before.get("generated_at"),
        "after_generated_at": after.get("generated_at"),
        **diff,
    }
    path = await client.async_write_report(SERVICE_DIFF_INVENTORY, report, output_dir)
    hass.data[DOMAIN]["last_inventory_diff"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_DIFF_INVENTORY, "path": path, "counts": report["counts"]})


async def build_post_discovery_drift(hass: HomeAssistant, ctx: ReportsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    output_dir = ctx.output_dir(hass, call)
    config_path = client.config_path.resolve()

    def read_reports() -> tuple[Path | None, dict[str, Any], Path | None, dict[str, Any]]:
        discovery_paths = _latest_report_paths(config_path, output_dir, SERVICE_START_DISCOVERY, 1)
        diff_paths = _latest_report_paths(config_path, output_dir, SERVICE_DIFF_INVENTORY, 1)
        discovery_path = discovery_paths[0] if discovery_paths else None
        diff_path = diff_paths[0] if diff_paths else None
        discovery_report = _read_json_path(discovery_path) if discovery_path is not None else {}
        diff_report = _read_json_path(diff_path) if diff_path is not None else {}
        return discovery_path, discovery_report, diff_path, diff_report

    discovery_path, discovery_report, diff_path, diff_report = await hass.async_add_executor_job(read_reports)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source_discovery_path": str(discovery_path) if discovery_path else "",
        "source_diff_path": str(diff_path) if diff_path else "",
        **ctx.build_post_discovery_drift_report(discovery_path, discovery_report, diff_path, diff_report),
    }
    path = await client.async_write_report(SERVICE_BUILD_POST_DISCOVERY_DRIFT, report, output_dir)
    hass.data[DOMAIN]["last_post_discovery_drift"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_POST_DISCOVERY_DRIFT, "path": path, "counts": report["counts"]})


async def list_rooms(hass: HomeAssistant, ctx: ReportsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    report = {
        "generated_at": inventory["generated_at"],
        **ctx.rooms_report_from_inventory(inventory),
    }
    path = await client.async_write_report(SERVICE_LIST_ROOMS, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_rooms"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_LIST_ROOMS, "path": path, "counts": report["counts"]})


async def _device_proposal(client: Any, change: dict[str, Any]) -> dict[str, Any]:
    """Keep these reports focused on the selected endpoint and reviewed destinations."""
    inventory = await client.async_device_inventory()
    endpoint, actions = client.resolve_device_change(inventory, change)
    public = {key: endpoint.get(key) for key in ("name", "manufacturer", "entity_id", "endpoint_id_masked")}
    common = {"device_change": change, "endpoint": public,
              "entity_id": public["entity_id"], "manufacturer": public["manufacturer"]}
    report = {"generated_at": inventory["generated_at"]}
    if change["operation"] == "rename":
        return {
            **report,
            "counts": {"endpoint_rows": 1, "group_rows": 0, "suggested_actions": 1, "warnings": {}},
            "endpoint_rows": [{
                **common, "name": public["name"], "suggested_name": change["new_name"], "warnings": [],
                "suggested_actions": actions,
            }],
            "group_rows": [],
        }
    rows = []
    for action in actions:
        removing = action["service"] == SERVICE_REMOVE_ENDPOINT_FROM_GROUP
        group = change["source" if removing else "destination"]
        rows.append({
            **common, "group_name": group["name"], "group": group, "member_name": public["name"],
            "status": "member" if removing else "proposed", "can_remove": removing, "suggested_actions": [action],
        })
    return {
        **report, "counts": {"groups": len(rows), "memberships": int("source" in change),
                             "removable_memberships": int("source" in change),
                             "actions_by_service": {item["service"]: 1 for item in actions}},
        "groups": [row["group"] for row in rows], "rows": rows,
    }


async def build_room_membership_editor(hass: HomeAssistant, ctx: ReportsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    change = requested_device_change(SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR)
    if change:
        report = await _device_proposal(client, change)
    else:
        inventory = await client.async_fetch_inventory()
        report = {
            "generated_at": inventory["generated_at"],
            **ctx.room_membership_editor_report(inventory),
        }
    path = await client.async_write_report(SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_room_membership_editor"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_ROOM_MEMBERSHIP_EDITOR, "path": path, "counts": report["counts"]},
    )


async def audit_complex_devices(hass: HomeAssistant, ctx: ReportsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    report = {
        "generated_at": inventory["generated_at"],
        **ctx.complex_device_policy_report(inventory),
    }
    path = await client.async_write_report(SERVICE_AUDIT_COMPLEX_DEVICES, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_complex_device_audit"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_AUDIT_COMPLEX_DEVICES, "path": path, "counts": report["counts"]})


async def build_rename_advisor(hass: HomeAssistant, ctx: ReportsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    request = requested_group_rename()
    change = requested_device_change(SERVICE_BUILD_RENAME_ADVISOR)
    if change:
        report = await _device_proposal(client, change)
    else:
        inventory = await client.async_fetch_inventory_fresh() if request else await client.async_fetch_inventory()
        report = {
            "generated_at": inventory["generated_at"],
            **ctx.rename_advisor_report(
                inventory,
                group_rename=request,
                manufacturer=str(call.data.get("manufacturer") or ""),
                include_external=bool(call.data.get("include_external", False)),
                entity_registry=er.async_get(hass),
                device_registry=dr.async_get(hass),
                area_registry=ar.async_get(hass),
            ),
        }
    path = await client.async_write_report(SERVICE_BUILD_RENAME_ADVISOR, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_rename_advisor"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_RENAME_ADVISOR, "path": path, "counts": report["counts"]},
    )


async def build_homeless_triage(hass: HomeAssistant, ctx: ReportsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)
    include_external = bool(call.data.get("include_external", True))
    ignore_policy = await hass.async_add_executor_job(
        ctx.load_ignore_policy,
        client.config_path.resolve(),
        call.data.get(CONF_IGNORE_PATH),
    )
    report = {
        "generated_at": inventory["generated_at"],
        **ctx.homeless_triage_report(
            hass,
            inventory,
            entity_registry,
            device_registry,
            area_registry,
            ignore_policy=ignore_policy,
            include_external=include_external,
        ),
    }
    path = await client.async_write_report(SERVICE_BUILD_HOMELESS_TRIAGE, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_homeless_triage"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_HOMELESS_TRIAGE, "path": path, "counts": report["counts"]},
    )
