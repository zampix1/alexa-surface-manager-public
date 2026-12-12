"""Pure YAML plan builders for AlexaSurfaceManager reports."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

SERVICE_REMOVE_ENDPOINT_FROM_GROUP = "remove_endpoint_from_group"
YAML_PLAN_BUCKETS = ("safe_actions", "manual_review_actions", "blocked_actions")


def is_alexa_yaml_plan(report: dict[str, Any]) -> bool:
    """Distinguish a real, possibly empty audit-derived plan from its input or other plans."""
    counts = report.get("counts")
    if not isinstance(counts, dict):
        return False
    for key in ("source_audit_path", "source_yaml_path"):
        if not isinstance(report.get(key), str) or not report[key].strip():
            return False
    for key in YAML_PLAN_BUCKETS:
        rows = report.get(key)
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            return False
        if type(counts.get(key)) is not int or counts[key] != len(rows):
            return False
    return type(counts.get("actions")) is int and counts["actions"] == sum(counts[key] for key in YAML_PLAN_BUCKETS)


def yaml_action_blocked(row: dict[str, Any]) -> bool:
    """Apply the same vetoes as proposalBlocked in the panel, including to parent rows."""
    return bool(
        row.get("blocked") or row.get("blocked_reason") or row.get("risk_level") == "blocked"
        or row.get("execute_allowed") is False
        or str(row.get("status") or "").casefold() in {"blocked", "disabled", "revoked"}
    )


def yaml_action_sources(report: dict[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    """Read the exact sections used by buildPlanRows. Keep blocked duplicates visible."""
    if yaml_action_blocked(report):
        return
    if any(key in report for key in YAML_PLAN_BUCKETS):
        if not all(isinstance(report.get(key, []), list) for key in YAML_PLAN_BUCKETS):
            return
        for key in YAML_PLAN_BUCKETS:
            for action in report.get(key, []):
                if isinstance(action, dict):
                    yield key, action
        return

    # These panels expose suggestions for review, never immediately executable edits.
    if report.get("yaml_path") and isinstance(report.get("suggested_actions"), list):
        for action in report["suggested_actions"]:
            if isinstance(action, dict):
                yield "manual_review_actions", action
        return
    if report.get("source_semantic_path"):
        section = "next_actions"
    elif report.get("source_package_path") and report.get("status") == "preview":
        section = "suggested_actions"
    else:
        return
    if not isinstance(report.get("rows"), list):
        return
    for row in report["rows"]:
        if not isinstance(row, dict) or not isinstance(row.get(section), list):
            continue
        bucket = "blocked_actions" if yaml_action_blocked(row) else "manual_review_actions"
        for action in row[section]:
            if isinstance(action, dict):
                yield bucket, action


def _entity_domain(entity_id: Any) -> str:
    text = str(entity_id or "")
    return text.split(".", 1)[0] if "." in text else ""


def build_alexa_yaml_plan_report(audit_report: dict[str, Any]) -> dict[str, Any]:
    """Build conservative YAML edit suggestions from an audit_alexa_yaml report."""
    safe_actions: list[dict[str, Any]] = []
    manual_review_actions: list[dict[str, Any]] = []
    blocked_actions: list[dict[str, Any]] = []

    def base_action(row: dict[str, Any], service: str, reason: str) -> dict[str, Any]:
        return {
            "service": service,
            "reason": reason,
            "section": "alexa_yaml",
            "source_endpoint": {
                "entity_id": row.get("entity_id"),
                "name": row.get("yaml_name") or (row.get("alexa_names") or [""])[0],
                "manufacturer": "Home Assistant",
            },
            "data": {
                "entity_id": row.get("entity_id"),
                "name": row.get("yaml_name") or (row.get("alexa_names") or [""])[0],
            },
        }

    for row in audit_report.get("rows", []):
        if not isinstance(row, dict):
            continue
        issues = set(str(issue) for issue in row.get("issues") or [])
        entity_id = str(row.get("entity_id") or "")
        if not issues or not entity_id:
            continue

        if "entity_included_and_excluded" in issues:
            blocked_actions.append(
                {
                    **base_action(row, "yaml_resolve_include_exclude_conflict", "entity_is_both_included_and_excluded"),
                    "blocked_reason": "include_exclude_conflict_requires_manual_yaml_edit",
                }
            )
            continue

        if "duplicate_include_entity" in issues:
            manual_review_actions.append(
                {
                    **base_action(row, "yaml_dedupe_include_entity", "duplicate_entity_in_filter_include_entities"),
                    "review_reason": "dedupe_include_entities_preserving_comments",
                }
            )

        if "ha_entity_missing" in issues:
            if "entity_config_missing" not in issues:
                manual_review_actions.append(
                    {
                        **base_action(row, "yaml_remove_entity_config", "entity_config_references_missing_ha_entity"),
                        "review_reason": "remove_entity_config_for_missing_ha_entity",
                    }
                )
            manual_review_actions.append(
                {
                    **base_action(row, "yaml_remove_include_entity", "included_entity_references_missing_ha_entity"),
                    "review_reason": "remove_include_for_missing_ha_entity",
                }
            )
            continue

        if "entity_config_missing" in issues:
            alexa_name = (row.get("alexa_names") or [""])[0]
            categories = row.get("alexa_display_categories") or row.get("yaml_display_categories") or []
            entity_config = {
                "name": alexa_name or entity_id,
            }
            if categories:
                entity_config["display_categories"] = categories[0]
            action = {
                **base_action(row, "yaml_add_entity_config", "included_entity_missing_entity_config"),
                "data": {
                    "entity_id": entity_id,
                    "entity_config": entity_config,
                },
            }
            if alexa_name:
                safe_actions.append(action)
            else:
                manual_review_actions.append({**action, "review_reason": "missing_alexa_name_for_generated_config"})

        if "entity_config_not_in_include_entities" in issues:
            manual_review_actions.append(
                {
                    **base_action(row, "yaml_review_orphan_entity_config", "entity_config_entry_not_explicitly_included"),
                    "review_reason": "decide_remove_config_or_add_include_entity",
                }
            )

        if "alexa_endpoint_missing" in issues:
            manual_review_actions.append(
                {
                    **base_action(row, "yaml_review_missing_alexa_endpoint", "entity_in_yaml_not_found_in_alexa_inventory"),
                    "review_reason": "run_discovery_or_review_unsupported_domain",
                }
            )

        if "alexa_name_mismatch" in issues:
            manual_review_actions.append(
                {
                    **base_action(row, "yaml_sync_name_or_rename_alexa", "yaml_name_differs_from_alexa_endpoint_name"),
                    "review_reason": "choose_yaml_source_or_alexa_rename",
                }
            )

        if "display_category_mismatch" in issues:
            manual_review_actions.append(
                {
                    **base_action(row, "yaml_sync_display_category", "yaml_display_category_differs_from_alexa_endpoint"),
                    "review_reason": "review_voice_surface_before_category_change",
                }
            )

    return {
        "source_audit_path": audit_report.get("path"),
        "source_yaml_path": audit_report.get("yaml_path"),
        "counts": {
            "safe_actions": len(safe_actions),
            "manual_review_actions": len(manual_review_actions),
            "blocked_actions": len(blocked_actions),
            "actions": len(safe_actions) + len(manual_review_actions) + len(blocked_actions),
        },
        "safe_actions": safe_actions,
        "manual_review_actions": manual_review_actions,
        "blocked_actions": blocked_actions,
    }


def build_semantic_yaml_plan_report(semantic_report: dict[str, Any]) -> dict[str, Any]:
    """Convert semantic device-model suggestions into guarded YAML plan buckets."""
    safe_actions: list[dict[str, Any]] = []
    manual_review_actions: list[dict[str, Any]] = []
    blocked_actions: list[dict[str, Any]] = []

    raw_include_by_master: dict[str, set[str]] = {}
    for row in semantic_report.get("rows", []):
        if not isinstance(row, dict):
            continue
        master_entity = str(row.get("master_entity") or "")
        raw_include_by_master[master_entity] = {
            str(entity_id)
            for entity_id in row.get("raw_entities_in_include") or []
            if str(entity_id)
        }

    def base_action(action: dict[str, Any]) -> dict[str, Any]:
        data = action.get("data") if isinstance(action.get("data"), dict) else {}
        return {
            "service": str(action.get("service") or ""),
            "reason": action.get("reason"),
            "section": action.get("section") or "semantic_device_model",
            "source_endpoint": action.get("source_endpoint") if isinstance(action.get("source_endpoint"), dict) else {},
            "data": data,
        }

    for action in semantic_report.get("suggested_actions", []):
        if not isinstance(action, dict):
            continue
        normalized = base_action(action)
        service = str(normalized.get("service") or "")
        data = normalized["data"]
        entity_id = str(data.get("entity_id") or "")
        covered_by_master = str(data.get("covered_by_master") or "")

        if service == "yaml_add_exclude_entity":
            if not entity_id:
                manual_review_actions.append({**normalized, "review_reason": "missing_entity_id"})
            elif covered_by_master and entity_id in raw_include_by_master.get(covered_by_master, set()):
                manual_review_actions.append(
                    {
                        **normalized,
                        "review_reason": "remove_raw_entity_from_include_entities_before_adding_exclude",
                    }
                )
            else:
                safe_actions.append(normalized)
            continue

        if service == "yaml_add_entity_config":
            entity_config = data.get("entity_config") if isinstance(data.get("entity_config"), dict) else {}
            if entity_id and entity_config and entity_config.get("name"):
                safe_actions.append(normalized)
            else:
                manual_review_actions.append({**normalized, "review_reason": "missing_entity_config_metadata"})
            continue

        if service in {"yaml_add_include_entity", "yaml_remove_include_entity"}:
            manual_review_actions.append(
                {
                    **normalized,
                    "review_reason": "semantic_exposure_change_requires_manual_review",
                }
            )
            continue

        if service == SERVICE_REMOVE_ENDPOINT_FROM_GROUP:
            blocked_actions.append(
                {
                    **normalized,
                    "blocked_reason": "non_yaml_action_for_semantic_yaml_plan",
                }
            )
            continue

        blocked_actions.append({**normalized, "blocked_reason": "unsupported_semantic_yaml_action"})

    return {
        "source_semantic_path": semantic_report.get("path"),
        "source_yaml_path": semantic_report.get("yaml_path"),
        "counts": {
            "safe_actions": len(safe_actions),
            "manual_review_actions": len(manual_review_actions),
            "blocked_actions": len(blocked_actions),
            "actions": len(safe_actions) + len(manual_review_actions) + len(blocked_actions),
        },
        "safe_actions": safe_actions,
        "manual_review_actions": manual_review_actions,
        "blocked_actions": blocked_actions,
    }


YAML_CLEANUP_ACTION_SERVICES = {
    "yaml_remove_entity_config",
    "yaml_remove_include_entity",
}

YAML_CLEANUP_REVIEW_DOMAINS = {"climate", "cover", "fan", "light", "lock", "switch"}


def build_yaml_cleanup_plan_report(source_report: dict[str, Any]) -> dict[str, Any]:
    """Promote stale-entity YAML cleanup actions into an applyable plan."""
    safe_actions: list[dict[str, Any]] = []
    manual_review_actions: list[dict[str, Any]] = []
    blocked_actions: list[dict[str, Any]] = []
    generated_at = datetime.now().isoformat(timespec="seconds")
    for index, action in enumerate(source_report.get("manual_review_actions", [])):
        if not isinstance(action, dict):
            blocked_actions.append(
                {
                    "service": "unknown",
                    "section": "yaml_cleanup_plan",
                    "blocked_reason": "source_action_is_not_a_mapping",
                    "data": {"index": index},
                }
            )
            continue
        service = str(action.get("service") or "")
        data = action.get("data") if isinstance(action.get("data"), dict) else {}
        entity_id = str(data.get("entity_id") or "")
        reason = str(action.get("reason") or "")
        if service not in YAML_CLEANUP_ACTION_SERVICES:
            continue
        if "missing_ha_entity" not in reason:
            blocked_actions.append({**action, "blocked_reason": "cleanup_action_reason_not_missing_ha_entity"})
            continue
        if not entity_id:
            blocked_actions.append({**action, "blocked_reason": "missing_entity_id"})
            continue
        normalized = {
            **action,
            "section": action.get("section") or "yaml_cleanup_plan",
            "approved": True,
            "approved_at": generated_at,
            "approval_note": "auto_promoted_missing_ha_entity_cleanup",
            "source_bucket": "manual_review_actions",
        }
        domain = _entity_domain(entity_id).casefold()
        if domain in YAML_CLEANUP_REVIEW_DOMAINS:
            manual_review_actions.append(
                {
                    **normalized,
                    "approved": False,
                    "approval_note": "high_value_voice_domain_requires_manual_review",
                    "review_reason": "high_value_voice_domain_requires_manual_review",
                }
            )
            continue
        safe_actions.append(normalized)

    return {
        "source_plan_path": source_report.get("path"),
        "source_yaml_path": source_report.get("source_yaml_path") or source_report.get("yaml_path"),
        "approval_note": "auto_promoted_missing_ha_entity_cleanup",
        "counts": {
            "safe_actions": len(safe_actions),
            "manual_review_actions": len(manual_review_actions),
            "blocked_actions": len(blocked_actions),
            "actions": len(safe_actions) + len(manual_review_actions) + len(blocked_actions),
            "source_manual_review_actions": len(source_report.get("manual_review_actions", [])),
        },
        "safe_actions": safe_actions,
        "manual_review_actions": manual_review_actions,
        "blocked_actions": blocked_actions,
    }
