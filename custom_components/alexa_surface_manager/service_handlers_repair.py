"""Repair-plan read-only service handler (S6-C extraction).

Deterministic extraction of ``build_repair_plan`` from
``_async_register_services`` in ``__init__.py``. The 324-line handler body is
preserved byte-for-byte; init-local module-level helpers are rebound to
``RepairHandlerContext`` fields in a top-of-function alias block, so the body
needs no edits and never imports ``__init__``. Two helpers used exclusively by
this handler (``_name_warning_reasons``, ``_suggest_repair_endpoint_name``) are
moved here unchanged. Read-only: single report write via
``client.async_write_report``; no cloud mutation, no protected-file write, no
execute/confirm gate, no source_hash logic.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from .client import public_endpoint, public_group, public_member
from .const import (
    DEFAULT_ROOM_SYNC_DOMAINS,
    DOMAIN,
    EVENT_REPORT,
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_BUILD_REPAIR_PLAN,
    SERVICE_DELETE_ENDPOINT,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
)


def _name_warning_reasons(endpoint: dict[str, Any]) -> list[str]:
    name = str(endpoint.get("name") or "")
    name_haystack = name.casefold()
    reasons: list[str] = []
    if "_" in name:
        reasons.append("underscore_in_name")
    for token in ("shellyplus", "shelly1pm", "shellyswitch", "switch:", " output ", " channel_"):
        if token in name_haystack:
            reasons.append(f"raw_token:{token.strip()}")
    if name.casefold().startswith(("tuya smart socket", "smart socket", "smart rgbtw bulb")):
        reasons.append("generic_vendor_name")
    return sorted(set(reasons))

def _suggest_repair_endpoint_name(endpoint: dict[str, Any], area_name: str | None) -> str:
    entity_id = str(endpoint.get("entity_id") or "")
    current_name = str(endpoint.get("name") or "")
    if current_name.casefold().startswith(("tuya smart socket", "smart socket")) and area_name:
        if entity_id.startswith("switch.") and "presa" in entity_id.casefold():
            return f"Presa {area_name}"
    return ""



@dataclass(frozen=True)
class RepairHandlerContext:
    """Dependencies required by build_repair_plan (init-local helpers)."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    alexa_room_name_for_area: Callable[[HomeAssistant, Any], Any]
    area_id: Callable[[Any], Any]
    entity_domain: Callable[[Any], str]
    ha_entity_area_detail: Callable[..., tuple[Any, Any, Any]]
    registry_item: Callable[..., Any]
    registry_value: Callable[[Any, str], Any]
    registry_values: Callable[..., list[Any]]
    public_area: Callable[[Any], dict[str, Any]]


async def _publish_repair_report(hass: HomeAssistant, client: Any, report: dict, output: str) -> None:
    path = await client.async_write_report(SERVICE_BUILD_REPAIR_PLAN, report, output)
    hass.data[DOMAIN]["last_repair_plan"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_REPAIR_PLAN, "path": path, "counts": report["counts"]})


async def build_repair_plan(hass: HomeAssistant, ctx: RepairHandlerContext, call: ServiceCall) -> None:
    _client = ctx.get_client
    _output_dir = ctx.output_dir
    _alexa_room_name_for_area = ctx.alexa_room_name_for_area
    _area_id = ctx.area_id
    _entity_domain = ctx.entity_domain
    _ha_entity_area_detail = ctx.ha_entity_area_detail
    _registry_item = ctx.registry_item
    _registry_value = ctx.registry_value
    _registry_values = ctx.registry_values
    _public_area = ctx.public_area
    client = _client(hass)
    if call.data.get("physical_changes") is not None:
        from .physical_plan import build_physical_plan
        report = await build_physical_plan(hass, client, call.data["physical_changes"])
        await _publish_repair_report(hass, client, report, _output_dir(hass, call))
        return
    inventory = await client.async_fetch_inventory()
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)

    domains = {str(domain).lower() for domain in call.data.get("domains", DEFAULT_ROOM_SYNC_DOMAINS)}
    manufacturer = str(call.data.get("manufacturer") or "")
    include_snapshot = bool(call.data.get("include_snapshot", True))

    groups_by_casefold: dict[str, list[dict[str, Any]]] = defaultdict(list)
    group_by_id: dict[str, dict[str, Any]] = {}
    group_names: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for group in inventory["groups"]:
        group_name = str(group.get("name") or "")
        groups_by_casefold[group_name.casefold()].append(group)
        group_names[group_name.casefold()].append(group)
        if group.get("group_id"):
            group_by_id[str(group["group_id"])] = group

    areas = _registry_values(area_registry, "areas", "async_list_areas")
    area_by_alexa_name = {
        str(_alexa_room_name_for_area(hass, str(_registry_value(area, "name")))).casefold(): area
        for area in areas
        if _registry_value(area, "name")
    }
    ha_area_names_casefold = set(area_by_alexa_name)

    group_ids_by_endpoint: dict[str, set[str]] = defaultdict(set)
    for member in inventory["members"]:
        member_id = member.get("member_id")
        group_id = member.get("group_id")
        if member_id and group_id:
            group_ids_by_endpoint[str(member_id)].add(str(group_id))

    selected_endpoints: list[dict[str, Any]] = []
    endpoint_names: dict[str, list[dict[str, Any]]] = defaultdict(list)
    findings: dict[str, list[dict[str, Any]]] = {
        "room_membership": [],
        "ha_area_suggestions": [],
        "orphan_home_assistant_endpoints": [],
        "homeless_endpoints": [],
        "duplicate_endpoint_names": [],
        "duplicate_group_names": [],
        "name_warnings": [],
        "missing_alexa_groups": [],
    }

    for endpoint in inventory["endpoints"]:
        entity_id = endpoint.get("entity_id")
        domain = _entity_domain(entity_id)
        endpoint_id = endpoint.get("endpoint_id")
        if manufacturer and endpoint.get("manufacturer") != manufacturer:
            continue
        if domain not in domains:
            continue

        selected_endpoints.append(endpoint)
        name_key = str(endpoint.get("name") or "").casefold()
        if name_key:
            endpoint_names[name_key].append(endpoint)

        public = public_endpoint(endpoint)
        entity = _registry_item(entity_registry, "async_get", "entities", str(entity_id) if entity_id else None)
        if not entity_id or entity is None:
            findings["orphan_home_assistant_endpoints"].append(
                {
                    "endpoint": public,
                    "entity_id": entity_id,
                    "reason": "missing_entity_id" if not entity_id else "entity_not_found_in_ha_registry",
                    "suggested_actions": [
                        {
                            "service": SERVICE_DELETE_ENDPOINT,
                            "data": {
                                "entity_id": entity_id,
                                "name": endpoint.get("name"),
                                "manufacturer": endpoint.get("manufacturer"),
                                "expected_current_name": endpoint.get("name"),
                                "confirm": True,
                                "execute": True,
                            },
                        }
                    ],
                }
            )
            continue

        current_group_ids = group_ids_by_endpoint.get(str(endpoint_id), set()) if endpoint_id else set()
        current_groups = [
            group_by_id[group_id]
            for group_id in sorted(current_group_ids)
            if group_id in group_by_id
        ]
        current_group_names = sorted([str(group.get("name") or "") for group in current_groups], key=str.casefold)
        if endpoint_id and not current_groups:
            findings["homeless_endpoints"].append(
                {
                    "endpoint": public,
                    "entity_id": entity_id,
                    "reason": "endpoint_not_in_any_alexa_group",
                    "suggested_actions": [],
                }
            )

        area_id, area_name, area_source = _ha_entity_area_detail(
            str(entity_id),
            entity_registry,
            device_registry,
            area_registry,
        )
        if area_name:
            desired_room_name = _alexa_room_name_for_area(hass, str(area_name))
            desired_groups = groups_by_casefold.get(str(desired_room_name).casefold(), [])
            if not desired_groups:
                findings["missing_alexa_groups"].append(
                    {
                        "endpoint": public,
                        "entity_id": entity_id,
                        "ha_area_id": area_id,
                        "ha_area": area_name,
                        "desired_alexa_group": desired_room_name,
                        "ha_area_source": area_source,
                        "current_groups": current_group_names,
                        "reason": "ha_area_has_no_matching_alexa_group",
                        "suggested_actions": [
                            {
                                "service": "create_group",
                                "data": {"group_name": desired_room_name},
                                "status": "requires_review",
                                "creation_contract_version": 1,
                            }
                        ],
                    }
                )
            elif len(desired_groups) > 1:
                findings["room_membership"].append(
                    {
                        "endpoint": public,
                        "entity_id": entity_id,
                        "ha_area_id": area_id,
                        "ha_area": area_name,
                        "desired_alexa_group": desired_room_name,
                        "current_groups": current_group_names,
                        "reason": "duplicate_alexa_groups_match_ha_area",
                        "matching_groups": [public_group(group) for group in desired_groups],
                        "suggested_actions": [],
                    }
                )
            elif endpoint_id:
                desired_group = desired_groups[0]
                desired_group_id = str(desired_group.get("group_id") or "")
                has_desired = desired_group_id in current_group_ids
                wrong_groups = [
                    group
                    for group in current_groups
                    if str(group.get("group_id") or "") != desired_group_id
                    and str(group.get("name") or "").casefold() in ha_area_names_casefold
                ]
                if not has_desired or wrong_groups:
                    actions: list[dict[str, Any]] = []
                    if not has_desired:
                        actions.append(
                            {
                                "service": SERVICE_ADD_ENDPOINT_TO_GROUP,
                                "data": {
                                    "group_name": desired_group.get("name"),
                                    "entity_id": entity_id,
                                    "manufacturer": endpoint.get("manufacturer"),
                                    "execute": True,
                                },
                            }
                        )
                    for wrong_group in wrong_groups:
                        actions.append(
                            {
                                "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                                "data": {
                                    "group_name": wrong_group.get("name"),
                                    "entity_id": entity_id,
                                    "manufacturer": endpoint.get("manufacturer"),
                                    "execute": True,
                                },
                            }
                        )
                    findings["room_membership"].append(
                        {
                            "endpoint": public,
                            "entity_id": entity_id,
                            "ha_area_id": area_id,
                            "ha_area": area_name,
                            "ha_area_source": area_source,
                            "current_groups": current_group_names,
                            "desired_group": public_group(desired_group),
                            "reason": "missing_desired_group" if not has_desired else "extra_area_groups",
                            "wrong_groups": [public_group(group) for group in wrong_groups],
                            "suggested_actions": actions,
                        }
                    )

        matching_areas = [
            area_by_alexa_name[str(group.get("name") or "").casefold()]
            for group in current_groups
            if str(group.get("name") or "").casefold() in area_by_alexa_name
        ]
        if not area_name and len(matching_areas) == 1:
            area = matching_areas[0]
            findings["ha_area_suggestions"].append(
                {
                    "endpoint": public,
                    "entity_id": entity_id,
                    "current_ha_area": None,
                    "alexa_groups": current_group_names,
                    "suggested_area": _public_area(area),
                    "reason": "ha_entity_has_no_area",
                    "suggested_actions": [
                        {
                            "service": "config/entity_registry/update",
                            "data": {"entity_id": entity_id, "area_id": _area_id(area)},
                        }
                    ],
                }
            )
        elif area_id and len(matching_areas) == 1 and _area_id(matching_areas[0]) != area_id:
            findings["ha_area_suggestions"].append(
                {
                    "endpoint": public,
                    "entity_id": entity_id,
                    "current_ha_area": {"area_id": area_id, "name": area_name},
                    "alexa_groups": current_group_names,
                    "suggested_area": _public_area(matching_areas[0]),
                    "reason": "ha_area_differs_from_alexa_group",
                    "suggested_actions": [
                        {
                            "service": "config/entity_registry/update",
                            "data": {"entity_id": entity_id, "area_id": _area_id(matching_areas[0])},
                        }
                    ],
                }
            )

        name_reasons = _name_warning_reasons(endpoint)
        if name_reasons:
            suggested_name = _suggest_repair_endpoint_name(endpoint, area_name)
            findings["name_warnings"].append(
                {
                    "endpoint": public,
                    "entity_id": entity_id,
                    "reasons": name_reasons,
                    "suggested_name": suggested_name or None,
                    "suggested_actions": [
                        {
                            "service": SERVICE_RENAME_ENDPOINT,
                            "data": {
                                "entity_id": entity_id,
                                "manufacturer": endpoint.get("manufacturer"),
                                "expected_current_name": endpoint.get("name"),
                                "new_name": suggested_name,
                                "execute": True,
                            },
                        }
                    ],
                }
            )

    for name_key, endpoints in sorted(endpoint_names.items()):
        if len(endpoints) > 1:
            findings["duplicate_endpoint_names"].append(
                {
                    "name": endpoints[0].get("name"),
                    "count": len(endpoints),
                    "endpoints": [public_endpoint(endpoint) for endpoint in endpoints],
                    "suggested_actions": [],
                }
            )

    for groups in sorted(group_names.values(), key=lambda rows: str(rows[0].get("name") or "").casefold()):
        if len(groups) > 1:
            findings["duplicate_group_names"].append(
                {
                    "name": groups[0].get("name"),
                    "count": len(groups),
                    "groups": [public_group(group) for group in groups],
                    "suggested_actions": [],
                }
            )

    section_counts = {section: len(rows) for section, rows in findings.items()}
    report: dict[str, Any] = {
        "generated_at": inventory["generated_at"],
        "manufacturer": manufacturer or None,
        "domains": sorted(domains),
        "counts": {
            "evaluated_endpoints": len(selected_endpoints),
            "findings_total": sum(section_counts.values()),
            "sections": section_counts,
            "inventory": inventory["counts"],
        },
        "recommended_order": [
            "orphan_home_assistant_endpoints",
            "duplicate_group_names",
            "duplicate_endpoint_names",
            "missing_alexa_groups",
            "ha_area_suggestions",
            "room_membership",
            "name_warnings",
            "homeless_endpoints",
        ],
        "findings": findings,
    }
    if include_snapshot:
        report["snapshot"] = {
            "query_status": inventory["query_status"],
            "endpoints": [public_endpoint(endpoint) for endpoint in inventory["endpoints"]],
            "groups": [public_group(group) for group in inventory["groups"]],
            "members": [public_member(member) for member in inventory["members"]],
            "ha_areas": [_public_area(area) for area in areas],
        }

    await _publish_repair_report(hass, client, report, _output_dir(hass, call))
