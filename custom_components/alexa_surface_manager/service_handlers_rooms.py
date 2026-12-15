"""Rooms/areas read-only service handlers (S6-B extraction).

Module-level handlers extracted from ``_async_register_services`` in
``__init__.py``. Init-local module-level helpers are injected via
``RoomsHandlerContext`` (built in ``__init__`` and bound at registration with
``functools.partial``), so this module never imports ``__init__`` and keeps no
hass/client global state. Behavior — report keys, filenames, events,
registry access, exceptions — is identical to the original nested handlers.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from .client import normalize_group_name, public_endpoint
from .const import (
    CONF_IGNORE_PATH,
    DEFAULT_ROOM_SYNC_DOMAINS,
    DOMAIN,
    EVENT_REPORT,
    SERVICE_AUDIT_ALEXA_TO_HA,
    SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR,
    SERVICE_BUILD_ROOM_SYNC_PLAN,
    SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA,
)


@dataclass(frozen=True)
class RoomsHandlerContext:
    """Dependencies required by the rooms/areas read-only handler cluster."""

    get_client: Callable[[HomeAssistant], Any]
    output_dir: Callable[[HomeAssistant, ServiceCall], str]
    load_ignore_policy: Callable[..., dict[str, Any]]
    alexa_to_ha_audit_report: Callable[..., dict[str, Any]]
    build_room_sync_plan_from_audit: Callable[..., dict[str, Any]]
    room_assignment_editor_report: Callable[[dict[str, Any]], dict[str, Any]]
    alexa_room_name_for_area: Callable[[HomeAssistant, Any], Any]
    registry_value: Callable[[Any, str], Any]
    registry_values: Callable[..., list[Any]]
    ha_entity_area_detail: Callable[..., tuple[Any, Any, Any]]
    area_id: Callable[[Any], Any]


def _area_registry_entry(registry: Any, collection: str, key: Any) -> Any:
    if not key:
        return None
    getter = getattr(registry, "async_get", None)
    if callable(getter):
        return getter(key)
    return (getattr(registry, collection, None) or {}).get(key)


def _area_value(item: Any, key: str) -> Any:
    return item.get(key) if isinstance(item, dict) else getattr(item, key, None)


def _area_registry_entries(registry: Any, collection: str) -> list[Any]:
    items = getattr(registry, collection, None)
    # HA entity containers are mappings; device/child collections can already
    # be ValuesView instances. Both must be inspected before a device write.
    if isinstance(items, Mapping):
        return list(items.values())
    if isinstance(items, Collection) and not isinstance(items, (str, bytes)):
        return list(items)
    values = getattr(items, "values", None)
    if callable(values):
        return list(values())
    return []


def ha_area_assignment_snapshot(
    entity_registry: Any, device_registry: Any, entity_id: str
) -> dict[str, Any]:
    """Capture explicit and inherited area inputs for a later guarded write."""
    entity = _area_registry_entry(entity_registry, "entities", entity_id)
    device_id = _area_value(entity, "device_id")
    device = _area_registry_entry(device_registry, "devices", device_id)
    return {
        "version": 2,
        "entity_exists": entity is not None,
        "entity_area_id": _area_value(entity, "area_id"),
        "entity_name": _area_value(entity, "name"),
        "entity_original_name": _area_value(entity, "original_name"),
        "entity_original_name_unprefixed": _area_value(entity, "original_name_unprefixed"),
        "device_id": device_id,
        "device_exists": device is not None,
        "device_area_id": _area_value(device, "area_id"),
    }


def ha_area_assignment_target(snapshot: dict[str, Any]) -> str:
    """Respect HA's own-name constraint for a prospective explicit entity area.

    With an explicit area, HA 2026.10's async_get_unprefixed_name prefers name,
    then original_name_unprefixed, then original_name. An empty string is
    meaningful and must not fall through to a device-prefixed original name.
    """
    own_name = snapshot.get("entity_name")
    if own_name is None:
        own_name = snapshot.get("entity_original_name_unprefixed")
    if own_name is None:
        own_name = snapshot.get("entity_original_name")
    return "device" if snapshot.get("device_id") and not own_name else "entity"


def ha_device_area_snapshot(entity_registry: Any, device_registry: Any, device_id: str) -> dict[str, Any]:
    """Snapshot one real main device and the direct entities inheriting from it."""
    device = _area_registry_entry(device_registry, "devices", device_id)
    main_device = None
    getter = getattr(device_registry, "async_get", None)
    if callable(getter):
        try:
            # Composite IDs fan out to several devices; child IDs use another API.
            main_device = getter(device_id, include_child_devices=False, include_composite_devices=False)
        except TypeError:
            # Older HA has no composite/child devices. Require an enumerated ID.
            main_device = next((entry for entry in _area_registry_entries(device_registry, "devices")
                                if _area_value(entry, "id") == device_id), None)
    else:
        main_device = (getattr(device_registry, "devices", None) or {}).get(device_id)
    siblings = [
        {"entity_id": _area_value(entity, "entity_id"), "area_id": _area_value(entity, "area_id")}
        for entity in _area_registry_entries(entity_registry, "entities")
        if _area_value(entity, "device_id") == device_id
    ]
    return {
        "device_id": device_id,
        "device_exists": device is not None,
        "main_device": main_device is not None,
        "area_id": _area_value(device, "area_id"),
        "entities": sorted(siblings, key=lambda entry: str(entry["entity_id"])),
        "child_device_ids": sorted(
            str(_area_value(child, "id"))
            for child in _area_registry_entries(device_registry, "child_devices")
            if _area_value(child, "parent_device_id") == device_id
        ),
    }


def device_area_destination_conflict(
    hass: HomeAssistant, ctx: RoomsHandlerContext, area_registry: Any,
    endpoint_rooms: list[dict[str, Any]], suggested_area_id: str,
) -> str | None:
    """Refuse a device-wide assignment when its exposed entities disagree."""
    for endpoint in endpoint_rooms:
        group_names = endpoint.get("alexa_groups") or []
        if not group_names:
            continue
        candidates = matching_ha_area_candidates(hass, ctx, area_registry, group_names)
        if len(candidates) > 1:
            return "device_area_destinations_ambiguous"
        if not candidates:
            return "device_area_destination_unresolved"
        if ctx.area_id(candidates[0]) != suggested_area_id:
            return "device_area_destinations_conflict"
    return None


def groups_by_room_name(groups: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Keep every matching group. The chosen selector must use its observed spelling."""
    result = defaultdict(list)
    for group in groups:
        if isinstance(group, dict):
            name = normalize_group_name(str(group.get("name") or ""))
            if name:
                result[name].append(group)
    return result


def areas_by_room_name(areas: list[Any], room_for_area: Callable) -> dict[str, dict[str, Any]]:
    """A normalized room name may map to several distinct HA area identities."""
    result = defaultdict(dict)
    for area in areas:
        area_name = _area_value(area, "name")
        area_id = _area_value(area, "area_id") or _area_value(area, "id")
        if area_name and area_id:
            name = normalize_group_name(str(room_for_area(str(area_name)) or ""))
            if name:
                result[name][str(area_id)] = area
    return result


def matching_ha_area_candidates(
    hass: HomeAssistant, ctx: RoomsHandlerContext, area_registry: Any, group_names: list[Any]
) -> list[Any]:
    """Keep every area identity matching the normalized Alexa room names."""
    areas = areas_by_room_name(
        ctx.registry_values(area_registry, "areas", "async_list_areas"),
        lambda name: ctx.alexa_room_name_for_area(hass, name),
    )
    candidates = {}
    for name in group_names:
        candidates.update(areas.get(normalize_group_name(str(name or "")), {}))
    return [candidates[key] for key in sorted(candidates)]


def conflicting_room_repairs(findings: dict[str, Any], sections: set[str]) -> set[str]:
    """Find selected entities with opposing HA and Alexa repair proposals."""
    def proposed_entities(section: str) -> set[str]:
        rows = findings.get(section)
        if section not in sections or not isinstance(rows, list):
            return set()
        return {
            row["entity_id"] for row in rows
            if isinstance(row, dict) and isinstance(row.get("entity_id"), str) and row.get("suggested_actions")
        }

    return proposed_entities("room_membership") & proposed_entities("ha_area_suggestions")


def repair_room_selectors(
    inventory: dict[str, Any], section: str, row: dict[str, Any], data: dict[str, Any], *, remove: bool
) -> tuple[str, str | None]:
    """Reconstruct exact private selectors from a reviewed, masked proposal."""
    expected = row.get("endpoint") or {}
    entity_id = data.get("entity_id")
    endpoints = [
        item for item in inventory["endpoints"]
        if item.get("entity_id") == entity_id and item.get("manufacturer") == expected.get("manufacturer")
    ]
    if (not entity_id or expected.get("entity_id") != entity_id or not expected.get("endpoint_id_masked")
            or len(endpoints) != 1 or endpoints[0].get("endpoint_id_masked") != expected["endpoint_id_masked"]
            or not endpoints[0].get("endpoint_id")):
        raise ValueError("repair_endpoint_changed")
    endpoint_id = endpoints[0]["endpoint_id"]
    if section == "orphan_home_assistant_endpoints":
        return endpoint_id, None

    memberships = {member.get("group_id") for member in inventory["members"] if member.get("member_id") == endpoint_id}
    if section == "ha_area_suggestions":
        current = [group for group in inventory["groups"] if group.get("group_id") in memberships]
        masks = sorted(str(group.get("group_id_masked") or "") for group in current)
        names = sorted((str(group.get("name") or "") for group in current), key=str.casefold)
        if (not masks or not all(masks) or len(masks) != len(memberships)
                or masks != row.get("group_ids_masked") or names != row.get("alexa_groups")):
            raise ValueError("repair_room_membership_changed")
        return endpoint_id, None

    groups = groups_by_room_name(inventory["groups"])

    def unique_group_id(reviewed: dict[str, Any]) -> str:
        name = reviewed.get("name")
        matches = groups.get(normalize_group_name(str(name or "")), [])
        if (len(matches) != 1 or matches[0].get("name") != name or not reviewed.get("group_id_masked")
                or matches[0].get("group_id_masked") != reviewed["group_id_masked"] or not matches[0].get("group_id")):
            raise ValueError("repair_group_changed")
        return matches[0]["group_id"]

    destination = row.get("desired_group") or {}
    destination_id = unique_group_id(destination)
    if not remove:
        if data.get("group_name") != destination["name"] or destination_id in memberships:
            raise ValueError("repair_room_membership_changed")
        if any(unique_group_id(source) not in memberships for source in row.get("wrong_groups") or []):
            raise ValueError("repair_room_membership_changed")
        return endpoint_id, destination_id
    sources = [group for group in row.get("wrong_groups") or [] if group.get("name") == data.get("group_name")]
    if destination_id not in memberships:
        raise ValueError("target_group_membership_not_verified")
    if len(sources) != 1:
        raise ValueError("repair_group_changed")
    source_id = unique_group_id(sources[0])
    if source_id == destination_id or source_id not in memberships:
        raise ValueError("repair_room_membership_changed")
    return endpoint_id, source_id


async def audit_alexa_to_ha(hass: HomeAssistant, ctx: RoomsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)

    domains = {str(domain).lower() for domain in call.data.get("domains", []) if str(domain)}
    manufacturer = str(call.data.get("manufacturer") or "")
    include_external = bool(call.data.get("include_external", True))
    ignore_policy = await hass.async_add_executor_job(
        ctx.load_ignore_policy,
        client.config_path.resolve(),
        call.data.get(CONF_IGNORE_PATH),
    )
    report = {
        "generated_at": inventory["generated_at"],
        "manufacturer": manufacturer or None,
        "domains": sorted(domains),
        "include_external": include_external,
        "ignore_policy": {
            "path": ignore_policy.get("path"),
            "exists": ignore_policy.get("exists", False),
        },
        **ctx.alexa_to_ha_audit_report(
            hass,
            inventory,
            entity_registry,
            device_registry,
            area_registry,
            domains=domains,
            manufacturer=manufacturer,
            include_external=include_external,
            ignore_policy=ignore_policy,
        ),
    }
    path = await client.async_write_report(SERVICE_AUDIT_ALEXA_TO_HA, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_alexa_to_ha_audit"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_AUDIT_ALEXA_TO_HA, "path": path, "counts": report["counts"]})


async def build_room_sync_plan(hass: HomeAssistant, ctx: RoomsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)

    domains = {str(domain).lower() for domain in call.data.get("domains", DEFAULT_ROOM_SYNC_DOMAINS) if str(domain)}
    include_external = bool(call.data.get("include_external", False))
    manufacturer = str(call.data.get("manufacturer") or ("Home Assistant" if not include_external else ""))
    include_empty_groups = bool(call.data.get("include_empty_groups", False))
    ignore_policy = await hass.async_add_executor_job(
        ctx.load_ignore_policy,
        client.config_path.resolve(),
        call.data.get(CONF_IGNORE_PATH),
    )
    audit = {
        "generated_at": inventory["generated_at"],
        "manufacturer": manufacturer or None,
        "domains": sorted(domains),
        "include_external": include_external,
        "ignore_policy": {
            "path": ignore_policy.get("path"),
            "exists": ignore_policy.get("exists", False),
        },
        **ctx.alexa_to_ha_audit_report(
            hass,
            inventory,
            entity_registry,
            device_registry,
            area_registry,
            domains=domains,
            manufacturer=manufacturer,
            include_external=include_external,
            ignore_policy=ignore_policy,
        ),
    }
    plan = ctx.build_room_sync_plan_from_audit(
        audit,
        include_external=include_external,
        include_empty_groups=include_empty_groups,
    )
    report = {
        "generated_at": inventory["generated_at"],
        "manufacturer": manufacturer or None,
        "domains": sorted(domains),
        "include_external": include_external,
        "include_empty_groups": include_empty_groups,
        "audit_counts": audit.get("counts") or {},
        **plan,
    }
    path = await client.async_write_report(SERVICE_BUILD_ROOM_SYNC_PLAN, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_room_sync_plan"] = report
    hass.bus.async_fire(EVENT_REPORT, {"service": SERVICE_BUILD_ROOM_SYNC_PLAN, "path": path, "counts": report["counts"]})


async def build_room_assignment_editor(hass: HomeAssistant, ctx: RoomsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)

    domains = {str(domain).lower() for domain in call.data.get("domains", DEFAULT_ROOM_SYNC_DOMAINS) if str(domain)}
    include_external = bool(call.data.get("include_external", False))
    manufacturer = str(call.data.get("manufacturer") or ("Home Assistant" if not include_external else ""))
    ignore_policy = await hass.async_add_executor_job(
        ctx.load_ignore_policy,
        client.config_path.resolve(),
        call.data.get(CONF_IGNORE_PATH),
    )
    audit = {
        "generated_at": inventory["generated_at"],
        "manufacturer": manufacturer or None,
        "domains": sorted(domains),
        "include_external": include_external,
        "ignore_policy": {
            "path": ignore_policy.get("path"),
            "exists": ignore_policy.get("exists", False),
        },
        **ctx.alexa_to_ha_audit_report(
            hass,
            inventory,
            entity_registry,
            device_registry,
            area_registry,
            domains=domains,
            manufacturer=manufacturer,
            include_external=include_external,
            ignore_policy=ignore_policy,
        ),
    }
    report = {
        "generated_at": inventory["generated_at"],
        "manufacturer": manufacturer or None,
        "domains": sorted(domains),
        "include_external": include_external,
        "audit_counts": audit.get("counts") or {},
        **ctx.room_assignment_editor_report(audit),
    }
    path = await client.async_write_report(SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_room_assignment_editor"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_BUILD_ROOM_ASSIGNMENT_EDITOR, "path": path, "counts": report["counts"]},
    )


async def suggest_ha_areas_from_alexa(hass: HomeAssistant, ctx: RoomsHandlerContext, call: ServiceCall) -> None:
    client = ctx.get_client(hass)
    inventory = await client.async_fetch_inventory()
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)

    domains = {str(domain).lower() for domain in call.data.get("domains", DEFAULT_ROOM_SYNC_DOMAINS)}
    manufacturer = str(call.data.get("manufacturer") or "")

    group_by_id = {
        str(group["group_id"]): group
        for group in inventory["groups"]
        if group.get("group_id")
    }
    group_ids_by_endpoint: dict[str, set[str]] = defaultdict(set)
    for member in inventory["members"]:
        member_id = member.get("member_id")
        group_id = member.get("group_id")
        if member_id and group_id:
            group_ids_by_endpoint[str(member_id)].add(str(group_id))

    endpoint_rooms_by_device: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for endpoint in inventory["endpoints"]:
        entity_id = str(endpoint.get("entity_id") or "")
        entity = _area_registry_entry(entity_registry, "entities", entity_id)
        device_id = _area_value(entity, "device_id")
        if device_id:
            endpoint_rooms_by_device[str(device_id)].append({
                "entity_id": entity_id,
                "alexa_groups": sorted({
                    str(group_by_id[group_id].get("name") or "")
                    for group_id in group_ids_by_endpoint.get(str(endpoint.get("endpoint_id")), set())
                    if group_id in group_by_id
                }),
            })

    rows: list[dict[str, Any]] = []
    action_counts: dict[str, int] = defaultdict(int)
    for endpoint in inventory["endpoints"]:
        entity_id = endpoint.get("entity_id")
        domain = str(entity_id).split(".", 1)[0] if entity_id and "." in str(entity_id) else ""
        endpoint_id = endpoint.get("endpoint_id")
        if manufacturer and endpoint.get("manufacturer") != manufacturer:
            continue
        if domain not in domains:
            continue

        area_id, area_name, area_source = ctx.ha_entity_area_detail(
            str(entity_id) if entity_id else None,
            entity_registry,
            device_registry,
            area_registry,
        )
        alexa_groups = [
            group_by_id[group_id]
            for group_id in sorted(group_ids_by_endpoint.get(str(endpoint_id), set()))
            if group_id in group_by_id
        ]
        matching_areas = matching_ha_area_candidates(
            hass, ctx, area_registry, [group.get("name") for group in alexa_groups]
        )
        matching_area_names = sorted(
            {str(ctx.registry_value(area, "name")) for area in matching_areas if ctx.registry_value(area, "name")},
            key=str.casefold,
        )

        row = {
            "endpoint": public_endpoint(endpoint),
            "entity_id": entity_id,
            "domain": domain,
            "ha_area_id": area_id,
            "ha_area": area_name,
            "ha_area_source": area_source,
            "alexa_groups": sorted([str(group.get("name") or "") for group in alexa_groups], key=str.casefold),
            "matching_ha_areas": matching_area_names,
            "matching_ha_area_ids": [ctx.area_id(area) for area in matching_areas],
            "area_preconditions": ha_area_assignment_snapshot(
                entity_registry, device_registry, str(entity_id or "")
            ),
            "suggested_area_id": None,
            "suggested_area": None,
            "action": "skipped",
            "reason": "",
        }
        snapshot = row["area_preconditions"]
        row["assignment_target"] = ha_area_assignment_target(snapshot)
        row["target_device_id"] = snapshot["device_id"] if row["assignment_target"] == "device" else None
        row["affected_entities"] = [entity_id] if entity_id else []
        row["preserved_entity_area_overrides"] = []
        if row["assignment_target"] == "device":
            device_snapshot = ha_device_area_snapshot(entity_registry, device_registry, snapshot["device_id"])
            row["device_area_preconditions"] = device_snapshot
            row["device_endpoint_rooms"] = endpoint_rooms_by_device.get(snapshot["device_id"], [])
            row["affected_entities"] = [
                sibling["entity_id"] for sibling in device_snapshot["entities"] if sibling["area_id"] is None
            ]
            row["preserved_entity_area_overrides"] = [
                sibling["entity_id"] for sibling in device_snapshot["entities"] if sibling["area_id"] is not None
            ]
            row["assignment_note"] = "device_area_inherited_by_entities"

        if not endpoint_id:
            row["reason"] = "missing_alexa_endpoint_id"
        elif not entity_id:
            row["reason"] = "missing_ha_entity_id"
        elif not row["area_preconditions"]["entity_exists"]:
            row["reason"] = "ha_entity_not_in_registry"
        elif not alexa_groups:
            row["reason"] = "not_in_alexa_group"
        elif not matching_areas:
            row["reason"] = "no_alexa_group_matches_ha_area"
        elif len(matching_areas) > 1:
            row["reason"] = "multiple_alexa_groups_match_ha_areas"
        else:
            suggested_area = matching_areas[0]
            suggested_area_id = ctx.area_id(suggested_area)
            suggested_area_name = ctx.registry_value(suggested_area, "name")
            row["suggested_area_id"] = suggested_area_id
            row["suggested_area"] = suggested_area_name
            if area_id == suggested_area_id:
                row["action"] = "ok"
                row["reason"] = "ha_area_matches_alexa_group"
            elif area_id is None:
                row["action"] = "suggest_set_area"
                row["reason"] = "ha_entity_has_no_area"
            else:
                row["action"] = "mismatch"
                row["reason"] = "ha_area_differs_from_alexa_group"

        if row["assignment_target"] == "device" and row["action"] in {"suggest_set_area", "mismatch"}:
            device_snapshot = row["device_area_preconditions"]
            rejection = None
            if not device_snapshot["device_exists"] or not device_snapshot["main_device"]:
                rejection = "device_area_assignment_unsupported"
            elif device_snapshot["child_device_ids"]:
                rejection = "device_area_has_child_devices"
            elif snapshot["entity_area_id"] is not None:
                rejection = "device_area_entity_override_present"
            elif any(not sibling["entity_id"] for sibling in device_snapshot["entities"]):
                rejection = "device_area_siblings_incomplete"
            else:
                rejection = device_area_destination_conflict(
                    hass, ctx, area_registry, row["device_endpoint_rooms"], row["suggested_area_id"]
                )
            if rejection:
                row["action"] = "skipped"
                row["reason"] = rejection

        rows.append(row)

    device_proposals = {}
    for row in sorted(rows, key=lambda item: str(item.get("entity_id"))):
        if row["assignment_target"] == "device" and row["action"] in {"suggest_set_area", "mismatch"}:
            device_proposals.setdefault(row["target_device_id"], row)
    for row in rows:
        snapshot = row["area_preconditions"]
        proposal = device_proposals.get(snapshot["device_id"])
        if (
            proposal is not None and row is not proposal and snapshot["entity_area_id"] is None
            and row["action"] in {"suggest_set_area", "mismatch"}
            and row["suggested_area_id"] == proposal["suggested_area_id"]
        ):
            row["action"] = "skipped"
            row["reason"] = "covered_by_device_area_assignment"
            row["covered_by_entity_id"] = proposal["entity_id"]
        action_counts[row["action"]] += 1

    report = {
        "generated_at": inventory.get("generated_at"),
        "manufacturer": manufacturer or None,
        "domains": sorted(domains),
        "counts": {
            "evaluated": len(rows),
            "actions": dict(sorted(action_counts.items())),
        },
        "rows": sorted(
            rows,
            key=lambda row: (
                str(row.get("action") or "").casefold(),
                str(row.get("ha_area") or "").casefold(),
                str((row.get("endpoint") or {}).get("name") or "").casefold(),
            ),
        ),
    }
    path = await client.async_write_report(SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA, report, ctx.output_dir(hass, call))
    hass.data[DOMAIN]["last_ha_area_suggestions"] = report
    hass.bus.async_fire(
        EVENT_REPORT,
        {"service": SERVICE_SUGGEST_HA_AREAS_FROM_ALEXA, "path": path, "counts": report["counts"]},
    )
