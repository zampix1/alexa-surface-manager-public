"""Planning read-only service handlers (S6-B extraction).

Module-level handler(s) extracted from ``_async_register_services`` in
``__init__.py``. Init-local module-level helpers are injected via
``PlanningHandlerContext`` (built in ``__init__`` and bound at registration
with ``functools.partial``), so this module never imports ``__init__`` and
keeps no hass/client global state. Behavior — report keys, filenames, events,
exceptions — is identical to the original nested handler.

``build_repair_plan`` is intentionally left in ``__init__`` for a later
dedicated pass (largest inline body with the deepest registry-helper graph;
higher transcription risk than the closed subset extracted here).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall

from .client import validate_group_rename, validate_selector_text
from .const import (
    DOMAIN,
    EVENT_REPORT,
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_BUILD_AUTOFIX_PLAN,
    SERVICE_BUILD_REPAIR_PLAN,
    SERVICE_DELETE_ENDPOINT,
    SERVICE_DELETE_GROUP,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
    SERVICE_RENAME_GROUP,
)
from .report_helpers import _read_json_path
from .service_handlers_rooms import conflicting_room_repairs
from .yaml_plans import yaml_action_blocked


@dataclass(frozen=True)
class PlanningHandlerContext:
    """Dependencies required by the planning read-only handler cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    report_path_from_call: Callable[[Any, ServiceCall, str], Any]
    rooms_report_from_inventory: Callable[[dict[str, Any]], dict[str, Any]]
    complex_device_policy_report: Callable[[dict[str, Any]], dict[str, Any]]
    annotate_action: Callable[[dict[str, Any]], dict[str, Any]]
    bucket_annotated_action: Callable[..., None]


def _group_rename_block(data: Any, *sources: dict[str, Any]) -> str | None:
    """Keep source vetoes when flattening findings into panel proposals."""
    if any(yaml_action_blocked(source) for source in sources):
        return "rename_group_source_blocked"
    allowed = {"group_name", "group_id", "expected_current_name", "new_name", "execute"}
    if not isinstance(data, dict) or data.keys() - allowed or data.get("execute", False) is not False:
        return "invalid_group_rename"
    try:
        current = data["expected_current_name"]
        validate_group_rename(current, data["new_name"])
        if "group_id" in data:
            validate_selector_text(data["group_id"])
        elif "group_name" not in data:
            return "invalid_group_rename"
        if "group_name" in data and data["group_name"] != current:
            return "invalid_group_rename"
    except (KeyError, ValueError):
        return "invalid_group_rename"
    return None


async def build_autofix_plan(hass: HomeAssistant, ctx: PlanningHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    output_dir = ctx.output_dir(hass, call)
    allow_delete_groups = bool(call.data.get("include_delete_groups", False))

    repair_path = ctx.report_path_from_call(client, call, SERVICE_BUILD_REPAIR_PLAN)

    def read_repair_plan() -> dict[str, Any]:
        return _read_json_path(repair_path)

    repair_plan = await hass.async_add_executor_job(read_repair_plan)
    inventory = await client.async_fetch_inventory()
    rooms = ctx.rooms_report_from_inventory(inventory)
    complex_audit = ctx.complex_device_policy_report(inventory)

    safe_actions: list[dict[str, Any]] = []
    manual_review_actions: list[dict[str, Any]] = []
    blocked_actions: list[dict[str, Any]] = []
    findings = repair_plan.get("findings") if isinstance(repair_plan.get("findings"), dict) else {}
    conflicts = conflicting_room_repairs(findings, set(findings))
    for section, rows in findings.items():
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            for action in row.get("suggested_actions") or []:
                if not isinstance(action, dict):
                    continue
                service = str(action.get("service") or "")
                entry = {
                    "section": section,
                    "reason": row.get("reason"),
                    "service": service,
                    "data": action.get("data") or {},
                    "source_endpoint": row.get("endpoint"),
                }
                if section in {"room_membership", "ha_area_suggestions"} and row.get("entity_id") in conflicts:
                    # Autofix cannot select one direction, even with manual actions enabled.
                    reason = "conflicting_repair_directions"
                    blocked_actions.append({
                        **ctx.annotate_action(entry), "blocked_reason": reason,
                        "risk_level": "blocked", "risk_reasons": [reason],
                    })
                elif service in {
                    SERVICE_RENAME_ENDPOINT,
                    SERVICE_ADD_ENDPOINT_TO_GROUP,
                    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                    "config/entity_registry/update",
                }:
                    ctx.bucket_annotated_action(ctx.annotate_action(entry), safe_actions, manual_review_actions, blocked_actions)
                elif service == SERVICE_RENAME_GROUP:
                    # Even a low-risk selector requires individual queue review.
                    annotated = ctx.annotate_action(entry)
                    blocked = _group_rename_block(entry["data"], repair_plan, row, action)
                    if blocked:
                        blocked_actions.append({
                            **annotated, "blocked_reason": blocked,
                            "risk_level": "blocked", "risk_reasons": [blocked],
                        })
                    else:
                        manual_review_actions.append(
                            {**annotated, "review_reason": "rename_group_requires_manual_review"}
                        )
                elif service in {SERVICE_DELETE_ENDPOINT, SERVICE_DELETE_GROUP}:
                    blocked_actions.append({**ctx.annotate_action(entry), "blocked_reason": "delete_requires_explicit_service"})
                else:
                    manual_review_actions.append({**ctx.annotate_action(entry), "review_reason": "unsupported_or_not_implemented"})

    for group in rooms.get("empty_groups", []):
        action = {
            "section": "empty_groups",
            "reason": "empty_alexa_group",
            "service": SERVICE_DELETE_GROUP,
            "data": {"group_name": group.get("name"), "expected_current_name": group.get("name"), "confirm": True},
            "source_group": group,
        }
        if allow_delete_groups:
            manual_review_actions.append({**ctx.annotate_action(action), "review_reason": "delete_group_requires_execute_confirmation"})
        else:
            blocked_actions.append({**ctx.annotate_action(action), "blocked_reason": "include_delete_groups_false"})

    for row in complex_audit.get("duplicate_logical_devices", []):
        for action in row.get("suggested_actions") or []:
            manual_review_actions.append(
                ctx.annotate_action(
                {
                    "section": "complex_device_policy",
                    "reason": row.get("reason"),
                    "service": action.get("service"),
                    "data": action.get("data") or {},
                    "review_reason": "external_duplicate_policy_needs_human_room_selection",
                }
                )
            )

    risk_counts: dict[str, int] = defaultdict(int)
    direction_counts: dict[str, int] = defaultdict(int)
    for action in [*safe_actions, *manual_review_actions, *blocked_actions]:
        risk_counts[str(action.get("risk_level") or "unknown")] += 1
        direction_counts[str(action.get("direction") or "unknown")] += 1

    report = {
        "generated_at": repair_plan.get("generated_at") or inventory.get("generated_at"),
        "repair_plan_path": str(repair_path),
        "include_delete_groups": allow_delete_groups,
        "counts": {
            "safe_actions": len(safe_actions),
            "manual_review_actions": len(manual_review_actions),
            "blocked_actions": len(blocked_actions),
            "risk_levels": dict(sorted(risk_counts.items())),
            "actions_by_direction": dict(sorted(direction_counts.items())),
        },
        "safe_actions": safe_actions,
        "manual_review_actions": manual_review_actions,
        "blocked_actions": blocked_actions,
    }
    path = await client.async_write_report(SERVICE_BUILD_AUTOFIX_PLAN, report, output_dir)
    hass.data[DOMAIN]["last_autofix_plan"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_AUTOFIX_PLAN, "path": path, "counts": report["counts"]})
