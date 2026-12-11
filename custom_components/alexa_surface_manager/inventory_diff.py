"""Pure Alexa inventory diff helpers."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def _entity_key(row: dict[str, Any]) -> str:
    return str(
        row.get("entity_id")
        or row.get("ha_endpoint_id")
        or row.get("endpoint_id_masked")
        or row.get("member_id_masked")
        or f"{row.get('manufacturer') or ''}|{row.get('name') or row.get('member_name') or ''}|{row.get('model') or ''}"
    )


def _group_key(row: dict[str, Any]) -> str:
    return str(row.get("group_id_masked") or row.get("group_name") or row.get("name") or "")


def _member_key(row: dict[str, Any]) -> str:
    return f"{_group_key(row)}|{row.get('member_id_masked') or row.get('member_name') or ''}|{row.get('manufacturer') or ''}"


def diff_inventory_reports(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """Compare two sanitized Alexa inventory reports."""
    before_endpoints = {_entity_key(row): row for row in before.get("endpoints", []) if isinstance(row, dict)}
    after_endpoints = {_entity_key(row): row for row in after.get("endpoints", []) if isinstance(row, dict)}
    before_groups = {_group_key(row): row for row in before.get("groups", []) if isinstance(row, dict)}
    after_groups = {_group_key(row): row for row in after.get("groups", []) if isinstance(row, dict)}
    before_members = {_member_key(row): row for row in before.get("members", []) if isinstance(row, dict)}
    after_members = {_member_key(row): row for row in after.get("members", []) if isinstance(row, dict)}

    endpoint_keys_before = set(before_endpoints)
    endpoint_keys_after = set(after_endpoints)
    group_keys_before = set(before_groups)
    group_keys_after = set(after_groups)
    member_keys_before = set(before_members)
    member_keys_after = set(after_members)

    endpoint_renamed = []
    endpoint_changed = []
    for key in sorted(endpoint_keys_before & endpoint_keys_after):
        before_row = before_endpoints[key]
        after_row = after_endpoints[key]
        if before_row.get("name") != after_row.get("name"):
            endpoint_renamed.append({"key": key, "before": before_row, "after": after_row})
        changed_fields = [
            field
            for field in ("manufacturer", "description", "model", "display_categories", "capabilities")
            if before_row.get(field) != after_row.get(field)
        ]
        if changed_fields:
            endpoint_changed.append({"key": key, "changed_fields": changed_fields, "before": before_row, "after": after_row})

    group_renamed = []
    group_changed = []
    for key in sorted(group_keys_before & group_keys_after):
        before_row = before_groups[key]
        after_row = after_groups[key]
        if before_row.get("name") != after_row.get("name"):
            group_renamed.append({"key": key, "before": before_row, "after": after_row})
        changed_fields = [
            field
            for field in ("member_count", "child_group_count", "power_state", "devices_on", "devices_off", "devices_unknown")
            if before_row.get(field) != after_row.get(field)
        ]
        if changed_fields:
            group_changed.append({"key": key, "changed_fields": changed_fields, "before": before_row, "after": after_row})

    before_groups_by_endpoint: dict[str, set[str]] = defaultdict(set)
    after_groups_by_endpoint: dict[str, set[str]] = defaultdict(set)
    for row in before.get("members", []):
        if isinstance(row, dict):
            before_groups_by_endpoint[_entity_key(row)].add(str(row.get("group_name") or ""))
    for row in after.get("members", []):
        if isinstance(row, dict):
            after_groups_by_endpoint[_entity_key(row)].add(str(row.get("group_name") or ""))

    endpoint_room_changes = []
    for key in sorted(set(before_groups_by_endpoint) | set(after_groups_by_endpoint)):
        before_rooms = sorted(before_groups_by_endpoint.get(key, set()), key=str.casefold)
        after_rooms = sorted(after_groups_by_endpoint.get(key, set()), key=str.casefold)
        if before_rooms != after_rooms:
            endpoint_room_changes.append({"endpoint_key": key, "before_groups": before_rooms, "after_groups": after_rooms})

    return {
        "counts": {
            "endpoints_added": len(endpoint_keys_after - endpoint_keys_before),
            "endpoints_removed": len(endpoint_keys_before - endpoint_keys_after),
            "endpoints_renamed": len(endpoint_renamed),
            "endpoints_changed": len(endpoint_changed),
            "groups_added": len(group_keys_after - group_keys_before),
            "groups_removed": len(group_keys_before - group_keys_after),
            "groups_renamed": len(group_renamed),
            "groups_changed": len(group_changed),
            "memberships_added": len(member_keys_after - member_keys_before),
            "memberships_removed": len(member_keys_before - member_keys_after),
            "endpoint_room_changes": len(endpoint_room_changes),
        },
        "endpoints_added": [after_endpoints[key] for key in sorted(endpoint_keys_after - endpoint_keys_before)],
        "endpoints_removed": [before_endpoints[key] for key in sorted(endpoint_keys_before - endpoint_keys_after)],
        "endpoints_renamed": endpoint_renamed,
        "endpoints_changed": endpoint_changed,
        "groups_added": [after_groups[key] for key in sorted(group_keys_after - group_keys_before)],
        "groups_removed": [before_groups[key] for key in sorted(group_keys_before - group_keys_after)],
        "groups_renamed": group_renamed,
        "groups_changed": group_changed,
        "memberships_added": [after_members[key] for key in sorted(member_keys_after - member_keys_before)],
        "memberships_removed": [before_members[key] for key in sorted(member_keys_before - member_keys_after)],
        "endpoint_room_changes": endpoint_room_changes,
    }
