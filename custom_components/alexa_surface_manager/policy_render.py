"""Pure ignore-policy renderer for AlexaSurfaceManager."""

from __future__ import annotations

from typing import Any

import yaml


POLICY_KEY_META = {
    "homeless_entities": ("homeless_entities", "entity_id"),
    "ignored_entities": ("homeless_entities", "entity_id"),
    "homeless_names": ("homeless_names", "name"),
    "ignored_names": ("homeless_names", "name"),
    "homeless_domains": ("homeless_domains", "domain"),
    "ignored_domains": ("homeless_domains", "domain"),
    "homeless_manufacturers": ("homeless_manufacturers", "manufacturer"),
    "ignored_manufacturers": ("homeless_manufacturers", "manufacturer"),
    "allowed_external_room_names": ("allowed_external_room_names", "name"),
    "external_room_allowed_names": ("allowed_external_room_names", "name"),
    "allowed_external_room_manufacturers": ("allowed_external_room_manufacturers", "manufacturer"),
    "external_room_allowed_manufacturers": ("allowed_external_room_manufacturers", "manufacturer"),
    "allowed_external_room_categories": ("allowed_external_room_categories", "category"),
    "external_room_allowed_categories": ("allowed_external_room_categories", "category"),
    "allowed_external_room_capabilities": ("allowed_external_room_capabilities", "capability"),
    "external_room_allowed_capabilities": ("allowed_external_room_capabilities", "capability"),
    "review_external_room_names": ("review_external_room_names", "name"),
    "external_room_review_names": ("review_external_room_names", "name"),
    "review_external_room_manufacturers": ("review_external_room_manufacturers", "manufacturer"),
    "external_room_review_manufacturers": ("review_external_room_manufacturers", "manufacturer"),
    "review_external_room_categories": ("review_external_room_categories", "category"),
    "external_room_review_categories": ("review_external_room_categories", "category"),
    "review_external_room_capabilities": ("review_external_room_capabilities", "capability"),
    "external_room_review_capabilities": ("review_external_room_capabilities", "capability"),
}

CANONICAL_POLICY_KEYS = (
    "homeless_entities",
    "homeless_names",
    "homeless_domains",
    "homeless_manufacturers",
    "allowed_external_room_names",
    "allowed_external_room_manufacturers",
    "allowed_external_room_categories",
    "allowed_external_room_capabilities",
    "review_external_room_names",
    "review_external_room_manufacturers",
    "review_external_room_categories",
    "review_external_room_capabilities",
)


def _policy_values(raw: Any) -> tuple[list[str], list[dict[str, Any]], list[dict[str, Any]]]:
    warnings: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    if raw is None:
        return [], warnings, invalid
    if isinstance(raw, str):
        warnings.append({"status": "scalar_string_accepted", "message": "Prefer a YAML list for policy values"})
        values = [raw]
    elif isinstance(raw, list):
        values = raw
    else:
        invalid.append(
            {
                "status": "invalid_type",
                "expected": "string_or_list_of_strings",
                "actual": type(raw).__name__,
            }
        )
        return [], warnings, invalid

    normalized: list[str] = []
    for index, item in enumerate(values):
        if not isinstance(item, str):
            invalid.append(
                {
                    "status": "invalid_item_type",
                    "index": index,
                    "expected": "string",
                    "actual": type(item).__name__,
                }
            )
            continue
        value = item.strip()
        if not value:
            invalid.append({"status": "blank_value", "index": index})
            continue
        normalized.append(value)
    return normalized, warnings, invalid


def _sorted_values(values: set[str]) -> list[str]:
    return sorted(values, key=str.casefold)


def render_ignore_policy_report(
    policy: dict[str, Any],
    *,
    suggested_ignore_entries: list[dict[str, Any]] | None = None,
    source_triage_path: str = "",
    source_warnings: list[dict[str, Any]] | None = None,
    read_errors: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Render a normalized ignore.yaml preview from policy plus triage suggestions."""
    suggested_ignore_entries = suggested_ignore_entries or []
    source_warnings = source_warnings or []
    read_errors = read_errors or []

    rendered: dict[str, set[str]] = {key: set() for key in CANONICAL_POLICY_KEYS}
    rows: list[dict[str, Any]] = []
    invalid_values: list[dict[str, Any]] = []
    unknown_keys: list[dict[str, Any]] = []
    legacy_keys: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = list(source_warnings)

    for key in sorted(str(item) for item in policy if item not in {"path", "exists"}):
        if key not in POLICY_KEY_META:
            unknown_keys.append({"key": key, "status": "unknown_key"})
            continue
        canonical_key, match_kind = POLICY_KEY_META[key]
        if key != canonical_key:
            legacy_keys.append({"key": key, "canonical_key": canonical_key, "status": "legacy_key"})
        values, value_warnings, value_errors = _policy_values(policy.get(key))
        for row in value_warnings:
            warnings.append({"key": key, **row})
        for row in value_errors:
            invalid_values.append({"key": key, **row})
        for value in values:
            rendered[canonical_key].add(value)
            rows.append(
                {
                    "status": "existing",
                    "source": "ignore_policy",
                    "key": key,
                    "canonical_key": canonical_key,
                    "match_kind": match_kind,
                    "value": value,
                }
            )

    existing_pairs = {
        (row["canonical_key"], row["value"].casefold())
        for row in rows
        if row.get("canonical_key") and row.get("value")
    }
    for index, suggestion in enumerate(suggested_ignore_entries):
        if not isinstance(suggestion, dict):
            warnings.append({"status": "invalid_suggestion", "index": index, "message": "suggestion is not a mapping"})
            continue
        key = str(suggestion.get("key") or "")
        value = str(suggestion.get("value") or "").strip()
        if key not in POLICY_KEY_META:
            warnings.append({"status": "unsupported_suggestion_key", "index": index, "key": key})
            continue
        if not value:
            warnings.append({"status": "blank_suggestion_value", "index": index, "key": key})
            continue
        canonical_key, match_kind = POLICY_KEY_META[key]
        pair = (canonical_key, value.casefold())
        status = "suggested_duplicate" if pair in existing_pairs else "suggested"
        if status == "suggested":
            rendered[canonical_key].add(value)
            existing_pairs.add(pair)
        rows.append(
            {
                "status": status,
                "source": "homeless_triage",
                "key": key,
                "canonical_key": canonical_key,
                "match_kind": match_kind,
                "value": value,
                "reason": suggestion.get("reason"),
            }
        )

    rendered_policy = {
        key: _sorted_values(values)
        for key, values in rendered.items()
        if values
    }
    rendered_yaml = yaml.safe_dump(
        rendered_policy,
        allow_unicode=False,
        sort_keys=False,
        default_flow_style=False,
    )
    if not rendered_policy:
        rendered_yaml = "{}\n"

    counts = {
        "rendered_keys": len(rendered_policy),
        "rendered_values": sum(len(values) for values in rendered_policy.values()),
        "rows": len(rows),
        "suggestions": sum(1 for row in rows if row.get("status") == "suggested"),
        "suggested_duplicates": sum(1 for row in rows if row.get("status") == "suggested_duplicate"),
        "warnings": len(warnings),
        "errors": len(read_errors),
        "invalid_values": len(invalid_values),
        "unknown_keys": len(unknown_keys),
        "legacy_keys": len(legacy_keys),
    }
    return {
        "policy": {
            "path": policy.get("path"),
            "exists": policy.get("exists", False),
        },
        "source_triage_path": source_triage_path,
        "ok": not read_errors and not invalid_values and not unknown_keys,
        "counts": counts,
        "rendered_policy": rendered_policy,
        "rendered_yaml": rendered_yaml,
        "rows": sorted(rows, key=lambda row: (str(row.get("canonical_key") or ""), str(row.get("value") or "").casefold())),
        "errors": read_errors,
        "warnings": warnings,
        "invalid_values": invalid_values,
        "unknown_keys": unknown_keys,
        "legacy_keys": legacy_keys,
    }
