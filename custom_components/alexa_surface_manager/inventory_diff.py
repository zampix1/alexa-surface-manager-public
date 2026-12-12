"""Pure Alexa inventory diff helpers."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


_GROUP_STATE_FIELDS = ("power_state", "devices_on", "devices_off", "devices_unknown")


def _group_structure_changes(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    fields = [k for k in ("member_count", "child_group_count") if before.get(k) != after.get(k)]
    # Older snapshots only recorded the count. Compare identities when both
    # lists exist, as Alexa can return the same children in a different order.
    children = "child_group_ids_masked"
    old, new = before.get(children), after.get(children)
    if isinstance(old, list) and isinstance(new, list) and sorted(old, key=str) != sorted(new, key=str):
        fields.append(children)
    return fields


def structural_diff_counts(report: dict[str, Any]) -> dict[str, Any]:
    """Exclude proven state-only changes from pre-14B reports without rewriting them."""
    counts = dict(report["counts"]) if isinstance(report.get("counts"), dict) else {}
    rows = report.get("groups_changed")
    if not isinstance(rows, list) or not rows or len(rows) != counts.get("groups_changed"):
        return counts
    for row in rows:
        fields = row.get("changed_fields") if isinstance(row, dict) else None
        if not isinstance(fields, list) or not fields or any(f not in _GROUP_STATE_FIELDS for f in fields):
            continue
        # A legacy diff could miss a child substitution at constant count.
        before, after = row.get("before"), row.get("after")
        if isinstance(before, dict) and isinstance(after, dict) and _group_structure_changes(before, after):
            continue
        counts["groups_changed"] -= 1
    return counts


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
    group_state_changes = []
    for key in sorted(group_keys_before & group_keys_after):
        before_row = before_groups[key]
        after_row = after_groups[key]
        if before_row.get("name") != after_row.get("name"):
            group_renamed.append({"key": key, "before": before_row, "after": after_row})
        changed_fields = _group_structure_changes(before_row, after_row)
        if changed_fields:
            group_changed.append({"key": key, "changed_fields": changed_fields, "before": before_row, "after": after_row})
        state_fields = [f for f in _GROUP_STATE_FIELDS if before_row.get(f) != after_row.get(f)]
        if state_fields:
            group_state_changes.append({
                "key": key,
                "changed_fields": state_fields,
                "before": {f: before_row.get(f) for f in state_fields},
                "after": {f: after_row.get(f) for f in state_fields},
            })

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
        # Keep telemetry out of counts used for discovery and voice diagnostics.
        "group_state_changes": group_state_changes,
        "memberships_added": [after_members[key] for key in sorted(member_keys_after - member_keys_before)],
        "memberships_removed": [before_members[key] for key in sorted(member_keys_before - member_keys_after)],
        "endpoint_room_changes": endpoint_room_changes,
    }
