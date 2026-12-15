"""Read-only Alexa room scopes, including nested groups and uncertain graphs."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .client import normalize_group_name


def build_voice_room_scopes(inventory: dict[str, Any]) -> list[dict[str, Any]]:
    """Expand child groups by identity; never turn unresolved data into an empty OK."""
    endpoints: dict[str, dict[str, Any]] = {}
    duplicate_endpoints: set[str] = set()
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict):
            continue
        endpoint_id = str(endpoint.get("endpoint_id") or "")
        if not endpoint_id:
            continue
        if endpoint_id in endpoints:
            duplicate_endpoints.add(endpoint_id)
        endpoints[endpoint_id] = endpoint

    groups: dict[str, dict[str, Any]] = {}
    names: dict[str, list[str]] = defaultdict(list)
    issues: dict[str, set[str]] = defaultdict(set)
    for index, group in enumerate(inventory.get("groups", [])):
        if not isinstance(group, dict):
            continue
        group_id = str(group.get("group_id") or f"__missing_group_{index}")
        if not group.get("group_id"):
            issues[group_id].add("missing_group_id")
        if group_id in groups:
            issues[group_id].add("duplicate_group_id")
            continue
        groups[group_id] = group
        name = normalize_group_name(str(group.get("name") or ""))
        if not name:
            issues[group_id].add("missing_group_name")
        names[name].append(group_id)
    for group_ids in names.values():
        if len(group_ids) > 1:
            for group_id in group_ids:
                issues[group_id].add("duplicate_group_name")

    members: dict[str, dict[str, None]] = defaultdict(dict)
    for index, member in enumerate(inventory.get("members", [])):
        if not isinstance(member, dict):
            continue
        group_id = str(member.get("group_id") or "")
        group_name = str(member.get("group_name") or "")
        if group_id not in groups:
            candidates = names.get(normalize_group_name(group_name), [])
            if not group_id and len(candidates) == 1:
                group_id = candidates[0]
                issues[group_id].add("missing_membership_group_id")
            else:
                # Preserve the unresolved membership as explicit uncertainty.
                group_id = f"__unresolved_membership_{index}"
                groups[group_id] = {"name": group_name or "(gruppo non trovato)"}
                issues[group_id].add("membership_group_not_found")
                for candidate in candidates:
                    issues[candidate].add("membership_group_not_found")
        endpoint_id = str(member.get("member_id") or "")
        if endpoint_id in members[group_id]:
            issues[group_id].add("duplicate_membership")
        members[group_id][endpoint_id] = None
        if endpoint_id not in endpoints:
            issues[group_id].add("member_endpoint_not_found")
        if endpoint_id in duplicate_endpoints:
            issues[group_id].add("duplicate_endpoint_id")

    children: dict[str, list[str]] = {}
    for group_id, group in groups.items():
        raw_children = group.get("child_group_ids", [])
        if not isinstance(raw_children, (list, tuple)):
            raw_children = []
            issues[group_id].add("invalid_child_group_ids")
        children[group_id] = list(dict.fromkeys(str(value) for value in raw_children if value))
        if len(children[group_id]) != len(raw_children):
            issues[group_id].add("invalid_child_group_ids")
        for count_key, observed in [
            ("member_count", len(members[group_id])),
            ("child_group_count", len(children[group_id])),
        ]:
            if count_key in group:
                try:
                    if int(group[count_key]) != observed:
                        issues[group_id].add(f"{count_key}_mismatch")
                except (TypeError, ValueError):
                    issues[group_id].add(f"{count_key}_invalid")

    scopes = []
    for root_id, root in groups.items():
        visited: set[str] = set()
        expanded: dict[str, dict[str, Any]] = {}
        scope_issues: set[str] = set()
        stack = [(root_id, frozenset())]
        while stack:
            group_id, ancestors = stack.pop()
            if group_id in ancestors:
                scope_issues.add("child_group_cycle")
                continue
            if group_id not in groups:
                scope_issues.add("child_group_not_found")
                continue
            if group_id in visited:
                continue
            visited.add(group_id)
            scope_issues.update(issues[group_id])
            for endpoint_id in members[group_id]:
                if endpoint_id in endpoints:
                    expanded[endpoint_id] = endpoints[endpoint_id]
            stack.extend((child, ancestors | {group_id}) for child in children[group_id])

        warnings = []
        if "child_group_cycle" in scope_issues:
            warnings.append("alexa_room_hierarchy_cycle")
        identity_issues = {"duplicate_group_id", "duplicate_group_name", "duplicate_endpoint_id"}
        if scope_issues & identity_issues:
            warnings.append("alexa_room_identity_ambiguous")
        if scope_issues - identity_issues - {"child_group_cycle"}:
            warnings.append("alexa_room_hierarchy_incomplete")
        scopes.append({
            "group": root,
            "room": str(root.get("name") or "(gruppo senza nome)"),
            "included_rooms": sorted({
                str(groups[group_id].get("name")) for group_id in visited if groups[group_id].get("name")
            }, key=str.casefold),
            "endpoints": list(expanded.values()),
            "is_aggregate": bool(children[root_id] or root.get("child_group_count")),
            "warnings": warnings,
            "hierarchy_issues": sorted(scope_issues),
            "scope_complete": not scope_issues,
        })
    return sorted(scopes, key=lambda scope: scope["room"].casefold())
