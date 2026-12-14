"""Canonical observations: one object/cause, with source and phrase evidence.

This module performs no I/O and never asserts that a physical voice command
worked. Counts describe findings, not actions, report rows or physical devices.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
from typing import Any


OPTIONAL_SOURCES = {"start_discovery", "run_voice_ready_check"}
MAX_SOURCE_AGE = timedelta(hours=6)
MAX_COHORT_LAG = timedelta(minutes=15)
ALIASES = {
    "entity_in_yaml_not_found_in_alexa_inventory": "alexa_endpoint_missing",
    "missing_ha_entity": "ha_entity_missing",
    "entity_not_found_in_home_assistant": "ha_entity_missing",
    "config_orphan": "entity_config_orphan",
    "entity_config_orphans": "entity_config_orphan",
    "alexa_name_mismatch": "name_mismatch",
    "ha_voice_target_unavailable": "ha_target_unavailable",
    "ha_voice_target_state_unknown": "ha_target_unknown",
    "missing_alexa_room_for_area": "ha_room_missing",
    "homeless": "ha_room_missing",
    "homeless_endpoints": "ha_room_missing",
    "ha_area_mismatches": "area_mismatch",
}
DETAILS = {
    "ha_target_unavailable": "Home Assistant segnala questa entità come non disponibile; il comando non è verificato.",
    "ha_target_unknown": "Lo stato di questa entità è indeterminato; occorre verificare prima il dispositivo in Home Assistant.",
    "alexa_endpoint_missing": "L'entità è configurata per Alexa, ma non compare nell'inventario Alexa corrente.",
    "ha_entity_missing": "La configurazione fa riferimento a un'entità non trovata in Home Assistant.",
    "ha_room_missing": "Il dispositivo Home Assistant non è assegnato a una stanza Alexa.",
    "external_roomless": "Dispositivo esterno a Home Assistant senza stanza Alexa. L'assegnazione è facoltativa in assenza di una regola esplicita.",
    "external_room_policy_mismatch": "Il dispositivo esterno non rispetta la stanza prevista dalla regola esplicita.",
    "room_origin_unknown": "Non è possibile stabilire l'origine del dispositivo senza stanza; verificarlo nell'inventario.",
    "area_mismatch": "La stanza Alexa e l'area Home Assistant del dispositivo non coincidono.",
    "ha_area_missing": "Il dispositivo non ha un'area Home Assistant.",
    "alexa_session_error": "L'ultima verifica della sessione Alexa non è riuscita.",
    "analysis_step_failed": "Un passaggio dell'ultima analisi non è riuscito: i risultati dipendenti potrebbero non essere aggiornati.",
    "missing_report": "Manca una fonte necessaria: aggiorna l'analisi prima di considerare completo questo riepilogo.",
    "stale_report": "Questa fonte è precedente alle altre analisi o troppo vecchia: rigenera i report.",
    "partial_report": "I dati della fonte sono incompleti o non attribuibili a singoli oggetti: il riepilogo richiede una verifica.",
    "discovery_failed": "Questa ricerca dispositivi eseguita in passato è fallita. L'esito è storico e non dimostra un guasto attuale ai comandi.",
    "group_and_individual_light_targets_overlap": "La stessa luce è raggiungibile dal gruppo Home Assistant e dai suoi componenti. Verificare l'effetto del comando.",
    "aggregate_light_paths_overlap": "Il gruppo per piano è valido. Alcune luci sono raggiungibili sia dal gruppo Home Assistant sia dalle stanze incluse; non è dimostrato un effetto indesiderato.",
}


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _number(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _stamp(value: Any) -> datetime | None:
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        # Legacy builders write datetime.now().isoformat() on this same HA
        # runtime. Interpret those naive values in its local timezone, while
        # retaining offset-aware reports exactly (including DST).
        return result.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _source_time(report: dict) -> str:
    return str(report.get("generated_at") or report.get("after_generated_at") or "")


def _operation_time(path: str, report: dict) -> str:
    if _source_time(report):
        return _source_time(report)
    match = re.search(r"_(\d{8})_(\d{6})\.json$", path)
    if match:
        return datetime.strptime("".join(match.groups()), "%Y%m%d%H%M%S").isoformat()
    return ""


def _object(row: Any, *, room: str = "", fallback: str = "") -> dict:
    row = _dict(row)
    endpoint = _dict(row.get("endpoint")) or _dict(row.get("source_endpoint"))
    data = _dict(row.get("data"))
    group = _dict(row.get("group"))
    return {
        "entity_id": str(row.get("entity_id") or endpoint.get("entity_id") or data.get("entity_id") or row.get("master_entity") or ""),
        "name": str(row.get("ha_name") or row.get("name") or endpoint.get("name") or row.get("yaml_name") or group.get("name") or fallback),
        "endpoint_id_masked": str(row.get("endpoint_id_masked") or endpoint.get("endpoint_id_masked") or ""),
        "group_id_masked": str(row.get("group_id_masked") or group.get("group_id_masked") or ""),
        "room": str(room or row.get("room") or row.get("group_name") or ""),
    }


def _identity(obj: dict) -> str:
    # Names alone are not device identity. Unknown objects must remain attributed
    # to their source/row instead of accidentally merging unrelated endpoints.
    return str(obj.get("entity_id") or obj.get("endpoint_id_masked") or obj.get("group_id_masked") or obj.get("key") or obj.get("room") or "")


def summarize_findings(findings: list[dict], **metadata: Any) -> dict:
    """Recalculate counts after enrichment (including the current workflow)."""
    findings = sorted(findings, key=lambda row: (
        {"current": 0, "information": 1, "history": 2}.get(row["scope"], 3),
        {"critical": 0, "warning": 1}.get(row["severity"], 2), row["id"],
    ))
    current = [row for row in findings if row["scope"] == "current"]
    history = [row for row in findings if row["scope"] == "history"]
    information = [row for row in findings if row["scope"] == "information"]
    critical = sum(row["severity"] == "critical" for row in current)
    warnings = sum(row["severity"] != "critical" for row in current)
    unknown = sum(bool(row.get("uncertain")) for row in current)
    counts = {
        "current_total": len(current), "critical": critical, "warnings": warnings,
        "unknown": unknown, "historical_total": len(history),
        "informational_total": len(information),
        "actionable_ha_roomless": sum(row["cause"] == "ha_room_missing" for row in current),
        "external_roomless": sum(row["cause"] == "external_roomless" for row in information),
        "ready_actions": 0, "rows": len(current),
        "missing_reports": len(metadata.get("missing_sources", [])),
        "current_by_category": {
            category: sum(row["category"] == category for row in current)
            for category in ("voice", "rooms", "exposure", "analysis", "policy")
        },
    }
    return {
        **metadata, "schema_version": 2, "canonical": True,
        "status": "critical" if critical else "warning" if warnings else "ok",
        "counts": counts, "findings": findings, "rows": current,
        "history": history, "information": information,
        "complete": bool(metadata.get("complete", True)) and not unknown,
    }


class _Collector:
    def __init__(self, reports: dict, expected: tuple, now: datetime | None):
        self.reports = reports
        self.expected = expected
        self.findings: dict[str, dict] = {}
        self.quality: dict[str, set[str]] = {"missing_sources": set(), "stale_sources": set(), "partial_sources": set()}
        self.now = now or datetime.now(timezone.utc)
        if self.now.tzinfo is None:
            self.now = self.now.astimezone(timezone.utc)
        times = [_stamp(_source_time(value[1])) for key, value in reports.items() if value and key not in OPTIONAL_SOURCES]
        self.latest = max((value for value in times if value), default=self.now)

    def add(self, key: str, cause: str, obj: dict | None = None, *, scope: str = "current",
            severity: str = "warning", category: str = "analysis", detail: str = "",
            phrase: dict | None = None, actions: list | None = None, **extra: Any) -> None:
        cause = ALIASES.get(cause, cause)
        obj = dict(obj or {"key": key, "name": key})
        if not _identity(obj):
            obj["key"] = key + ":" + json.dumps(obj, sort_keys=True, ensure_ascii=False)
            if scope == "current":
                self.quality["partial_sources"].add(key)
                extra["uncertain"] = True
        identity = f"{scope}|{cause}|{_identity(obj)}"
        finding_id = "finding:" + sha256(identity.encode()).hexdigest()[:20]
        source = self.reports.get(key)
        path, report = source if source else ("", {})
        ref = {"report_key": key, "file": path, "generated_at": _source_time(report), "status": report.get("status", "")}
        row = self.findings.setdefault(finding_id, {
            "id": finding_id, "scope": scope, "category": category, "object": obj,
            "cause": cause, "status": cause, "severity": severity, "count": 1,
            "detail": detail or DETAILS.get(cause, "La fonte segnala una condizione da verificare: " + cause + "."),
            "source_refs": [], "affected_phrases": [], "actions": [],
            "observed_at": _source_time(report),
        })
        if severity == "critical":
            row["severity"] = severity
        if ref not in row["source_refs"]:
            row["source_refs"].append(ref)
        if phrase and phrase not in row["affected_phrases"]:
            row["affected_phrases"].append(phrase)
        for action in actions or []:
            if action not in row["actions"]:
                row["actions"].append(deepcopy(action))
        row.update(extra)

    def incomplete(self, key: str, kind: str, **extra: Any) -> None:
        self.quality[kind + "_sources"].add(key)
        self.add(key, {"missing": "missing_report", "stale": "stale_report", "partial": "partial_report"}[kind],
                 uncertain=True, **extra)

    def check_sources(self) -> None:
        for key, _label in self.expected:
            source = self.reports.get(key)
            if key in OPTIONAL_SOURCES:
                continue
            if not source:
                self.incomplete(key, "missing")
                continue
            report = source[1]
            stamp = _stamp(_source_time(report))
            if stamp is None:
                self.incomplete(key, "partial", quality_reason="missing_timestamp")
            elif self.now - stamp > MAX_SOURCE_AGE or self.latest - stamp > MAX_COHORT_LAG:
                self.incomplete(key, "stale")
            if report.get("partial") or report.get("truncated") or report.get("complete") is False:
                self.incomplete(key, "partial", quality_reason="source_declares_incomplete")
            expected_rows = _number(_dict(report.get("counts")).get("rows"))
            if expected_rows and "rows" in report and len(_list(report["rows"])) < expected_rows:
                self.incomplete(key, "partial", reported_count=expected_rows, available_rows=len(_list(report["rows"])))

    def check_count(self, key: str, count: Any, evidence: int, field: str) -> None:
        if _number(count) > evidence:
            self.incomplete(key, "partial", quality_reason="unattributed_count", count_field=field,
                            reported_count=_number(count), attributable_count=evidence)

    def payload(self) -> dict:
        return summarize_findings(list(self.findings.values()),
            **{key: sorted(value) for key, value in self.quality.items()},
            complete=not any(self.quality.values()),
            freshness={"max_age_seconds": int(MAX_SOURCE_AGE.total_seconds()), "max_cohort_lag_seconds": int(MAX_COHORT_LAG.total_seconds())},
            sources=[{"prefix": key, "label": label, "available": bool(self.reports.get(key)), "optional": key in OPTIONAL_SOURCES}
                     for key, label in self.expected],
        )


def _issues(row: dict) -> list[str]:
    return [str(issue.get("code") or issue.get("reason") or issue) if isinstance(issue, dict) else str(issue)
            for issue in _list(row.get("issues"))]


def _yaml(c: _Collector, key: str, report: dict) -> None:
    counts = _dict(report.get("counts"))
    rows = _list(report.get("rows"))
    issue_rows = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        obj = _object(row, fallback=f"{key} #{index + 1}")
        issues = _issues(row)
        if not issues and row.get("status") in {"missing_ha_entity", "config_orphan"}:
            issues = [row["status"]]
        if issues:
            issue_rows += 1
        if row.get("status") == "needs_edit" and not issues and not row.get("actions"):
            c.incomplete(key, "partial", quality_reason="unexplained_yaml_row")
        for issue in issues:
            c.add(key, issue, obj, category="exposure",
                  severity="critical" if ALIASES.get(issue, issue) == "ha_entity_missing" else "warning")
        state = str(row.get("ha_state") or "")
        # YAML also covers sensors/selectors whose unknown state can simply
        # mean no value was selected yet. Voice-target unknown is handled by
        # the command simulation; unavailable is explicit for every HA entity.
        adopted = _number(row.get("alexa_endpoint_count")) or bool(row.get("alexa_endpoints"))
        if obj.get("entity_id") and (state == "unavailable" or (state == "unknown" and adopted)):
            c.add(key, "ha_target_unavailable" if state == "unavailable" else "ha_target_unknown",
                  obj, category="voice", uncertain=state == "unknown")
    action_rows = []
    for bucket in ("safe_actions", "manual_review_actions", "blocked_actions"):
        bucket_rows = _list(report.get(bucket))
        if key == "build_yaml_editor":
            bucket_rows = [row for row in _list(report.get("action_rows")) if isinstance(row, dict) and row.get("bucket") == bucket]
        action_rows.extend(bucket_rows)
        c.check_count(key, counts.get(bucket), len(bucket_rows), bucket)
    for row in rows:
        if isinstance(row, dict):
            action_rows.extend(_list(row.get("actions")))
    for index, action in enumerate(action_rows):
        if not isinstance(action, dict):
            c.incomplete(key, "partial")
            continue
        cause = str(action.get("reason") or "")
        if not cause:
            c.incomplete(key, "partial", quality_reason="action_without_cause")
            continue
        obj = _object(action, fallback=f"{key} action #{index + 1}")
        c.add(key, cause, obj, category="exposure", actions=[action],
              severity="critical" if ALIASES.get(cause, cause) == "ha_entity_missing" else "warning")
    if key == "audit_alexa_yaml":
        c.check_count(key, counts.get("warnings"), issue_rows, "warnings")
    if key == "build_yaml_editor":
        explained = sum(bool(_issues(r) or r.get("actions")) for r in rows if isinstance(r, dict))
        c.check_count(key, counts.get("needs_edit"), explained, "needs_edit")
    for field in ("ha_entity_missing", "missing_ha_entity", "entity_config_missing", "entity_config_orphans",
                  "config_orphan", "alexa_endpoint_missing", "alexa_name_mismatch", "display_category_mismatch",
                  "duplicate_include_entities", "excluded_included_entities"):
        cause = ALIASES.get(field, field)
        attributed = sum(cause in {ALIASES.get(issue, issue) for issue in _issues(row) + [str(row.get("status") or "")]}
                         for row in rows if isinstance(row, dict))
        c.check_count(key, counts.get(field), attributed, field)


def _voice(c: _Collector, key: str, report: dict) -> None:
    warning_rows = 0
    for index, row in enumerate(_list(report.get("rows"))):
        if not isinstance(row, dict):
            continue
        warnings = [str(value) for value in _list(row.get("warnings"))]
        warning_rows += bool(warnings)
        phrase = {field: str(row.get(field) or "") for field in ("room", "command", "phrase")}
        for field, cause in (("unavailable_ha_targets", "ha_target_unavailable"), ("unknown_ha_targets", "ha_target_unknown")):
            for target in _list(row.get(field)):
                c.add(key, cause, _object(target), category="voice", phrase=phrase, uncertain=cause == "ha_target_unknown")
        for cause in warnings + [note for note in _list(row.get("notes")) if note == "aggregate_light_paths_overlap"]:
            if cause in {"ha_voice_target_unavailable", "ha_voice_target_state_unknown"}:
                field = "unavailable_ha_targets" if cause.endswith("unavailable") else "unknown_ha_targets"
                if not row.get(field):
                    c.incomplete(key, "partial", quality_reason="missing_voice_targets")
                continue
            targets = _list(row.get("missing_expected_ha_endpoints")) if cause in {"expected_ha_room_members_missing", "ha_expected_endpoint_missing_from_alexa_room"} else []
            group = _dict(row.get("group"))
            aggregate_overlap = cause == "aggregate_light_paths_overlap" or (
                cause == "group_and_individual_light_targets_overlap" and
                (_number(group.get("child_group_count")) or len(_list(row.get("included_rooms"))) > 1))
            if aggregate_overlap:
                cause = "aggregate_light_paths_overlap"
            for target in targets or [row]:
                c.add(key, cause, _object(target, room="" if targets else str(row.get("room") or ""), fallback=f"Frase #{index + 1}"),
                      category="voice", phrase=phrase, scope="information" if aggregate_overlap else "current",
                      actions=_list(row.get("suggested_actions")),
                      uncertain=cause in {"alexa_room_hierarchy_incomplete", "alexa_room_identity_ambiguous"})
    c.check_count(key, _dict(report.get("counts")).get("rows_with_warnings"), warning_rows, "rows_with_warnings")
    for field, count_field in (("unavailable_ha_targets", "unavailable_ha_targets"), ("unknown_ha_targets", "unknown_ha_targets")):
        identities = {_identity(_object(target)) for row in _list(report.get("rows")) if isinstance(row, dict)
                      for target in _list(row.get(field))}
        c.check_count(key, _dict(report.get("counts")).get(count_field), len(identities - {""}), count_field)


def _rooms(c: _Collector, key: str, report: dict, ignored: set[str]) -> None:
    rows = list(_list(report.get("rows")))
    if key == "audit_alexa_to_ha":
        for field in ("homeless_endpoints", "empty_groups", "ha_entity_missing", "ha_area_missing", "ha_area_mismatches", "unknown_members", "external_endpoints_in_rooms"):
            for raw in _list(report.get(field)):
                row = dict(raw) if isinstance(raw, dict) else {"name": str(raw)}
                row.setdefault("status", field)
                rows.append(row)
            count_key = {"ha_area_mismatches": "area_mismatch"}.get(field, field)
            c.check_count(key, _dict(report.get("counts")).get(count_key), len(_list(report.get(field))), count_key)
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        obj = _object(row, fallback=f"{key} #{index + 1}")
        status = str(row.get("classification") or row.get("status") or "")
        if status in {"ignored", "ignored_homeless", "allowed_external_endpoint", "external_endpoint_allowed", "ok", "skipped_domain", "meta_group", "matched"}:
            continue
        if _identity(obj) in ignored and status in {"homeless", "homeless_endpoints", "external_roomless", "missing_alexa_room_for_area"}:
            continue
        statuses = _list(row.get("statuses")) or [status]
        for status in statuses:
            scope = "current"
            if status in {"homeless", "homeless_endpoints", "external_roomless", "missing_alexa_room_for_area"}:
                endpoint = _dict(row.get("endpoint")) or row
                manufacturer = str(endpoint.get("manufacturer") or row.get("manufacturer") or "")
                explicit = bool(row.get("desired_alexa_room") or row.get("required_room") or row.get("policy_required_room"))
                if obj.get("entity_id") or manufacturer.casefold() == "home assistant":
                    cause = "ha_room_missing"
                elif explicit:
                    cause = "external_room_policy_mismatch"
                elif manufacturer and status != "missing_alexa_room_for_area":
                    cause, scope = "external_roomless", "information"
                else:
                    cause = "room_origin_unknown"
            elif status in {"ha_area_missing", "ha_entity_missing", "area_mismatch", "ha_area_mismatches", "empty_group", "empty_groups", "unknown_member", "unknown_members", "external_endpoint", "external_endpoints_in_rooms"}:
                cause = "empty_groups" if status == "empty_group" else status
            elif status in {"", "ok", "ignored", "ignored_homeless", "skipped_domain", "allowed_external_endpoint", "external_endpoint_allowed", "meta_group"}:
                continue
            else:
                cause = "room_review:" + str(status)
            c.add(key, cause, obj, category="rooms", scope=scope, actions=_list(row.get("suggested_actions")),
                  severity="critical" if cause == "ha_entity_missing" else "warning", uncertain=cause == "room_origin_unknown")
    if key == "build_room_assignment_editor":
        for field in ("area_mismatch", "homeless", "ha_area_missing", "ha_entity_missing", "external_review"):
            attributed = sum(field in (_list(row.get("statuses")) or [row.get("status")])
                             for row in rows if isinstance(row, dict))
            c.check_count(key, _dict(report.get("counts")).get(field), attributed, field)


def _other(c: _Collector, key: str, report: dict) -> None:
    """Retain policy/semantic errors without counting summary totals as devices."""
    category = "policy" if "policy" in key or "semantic" in key or "master" in key else "voice"
    rows = _list(report.get("rows")) + _list(report.get("endpoint_rows")) + _list(report.get("group_rows"))
    evidence = 0
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "")
        issues = _issues(row) + [str(x) for x in _list(row.get("warnings")) + _list(row.get("rule_failures")) + _list(row.get("rule_warnings"))]
        if not issues and status in {"needs_fix", "review", "error", "invalid", "stale", "blocked"}:
            issues = [status]
        evidence += bool(issues)
        obj = _object(row, fallback=f"{key} #{index + 1}")
        obj.setdefault("key", str(row.get("key") or row.get("rule") or "") or f"{key}:{index}")
        for cause in issues:
            c.add(key, cause, obj, category=category, severity="critical" if status in {"needs_fix", "error", "invalid"} else "warning")
    counts = _dict(report.get("counts"))
    for field in ("errors", "read_errors", "warnings", "unknown_keys", "invalid_values", "stale_entries", "suggested_new_entries"):
        values = _list(report.get(field))
        for index, value in enumerate(values):
            value_obj = _dict(value)
            obj = _object(value_obj, fallback=str(value))
            obj["key"] = str(value_obj.get("key") or value_obj.get("entity_id") or value_obj.get("path") or value)
            cause = str(value_obj.get("code") or value_obj.get("reason") or field)
            c.add(key, cause, obj, category=category, severity="critical" if field in {"errors", "read_errors", "unknown_keys", "invalid_values"} else "warning")
        # Device warnings cannot account for a file/parser error.
        row_evidence = evidence if field in {"warnings", "stale_entries", "suggested_new_entries"} else 0
        c.check_count(key, counts.get(field), len(values) + row_evidence, field)
    for field in ("needs_fix", "review", "endpoint_rows"):
        c.check_count(key, counts.get(field), evidence, field)
    # An operator may propose a rename even if the group has no name warning.
    c.check_count(key, counts.get("group_rows"),
                  sum(isinstance(row, dict) for row in _list(report.get("group_rows"))), "group_rows")
    c.check_count(key, counts.get("next_actions"),
                  sum(len(_list(row.get("next_actions"))) for row in rows if isinstance(row, dict)), "next_actions")
    if report.get("ok") is False and not any(
            row["scope"] == "current" and any(ref["report_key"] == key for ref in row["source_refs"])
            for row in c.findings.values()):
        c.incomplete(key, "partial", quality_reason="unattributed_validation_failure")


def build_diagnostic_findings(
    source_reports: dict, expected_sources: tuple, *, now: datetime | None = None,
    optional_unavailable_sources: tuple[str, ...] = (),
) -> dict:
    """Build a complete, deduplicated view from immutable source reports."""
    unavailable = set(optional_unavailable_sources)
    if unavailable:
        source_reports = {key: value for key, value in source_reports.items() if key not in unavailable}
    c = _Collector(source_reports, tuple(item for item in expected_sources if item[0] not in unavailable), now)
    c.check_sources()
    ignored: set[str] = set()
    for key in ("audit_alexa_to_ha", "build_homeless_triage", "build_room_assignment_editor"):
        source = source_reports.get(key)
        if not source or key in c.quality["stale_sources"] or key in c.quality["partial_sources"]:
            continue
        for row in _list(source[1].get("ignored_homeless_endpoints")) + _list(source[1].get("rows")):
            if isinstance(row, dict) and (row in _list(source[1].get("ignored_homeless_endpoints")) or
                    row.get("classification", row.get("status")) in {"ignored", "ignored_homeless"}):
                ignored.add(_identity(_object(row)))
    for key, source in source_reports.items():
        if not source or key in {"build_voice_ready_report", "build_attention_report"}:
            continue
        path, report = source
        if key not in OPTIONAL_SOURCES | {"check_alexa_session", "build_post_discovery_drift", "validate_policy", "validate_semantic_policy"} and (
                str(report.get("status") or "").lower() in {"error", "failed"} or report.get("ok") is False):
            c.add(key, "analysis_source_error", severity="critical",
                  failure_details=deepcopy(report.get("errors") or report.get("error") or []))
        if key == "check_alexa_session":
            if report.get("ok") is False or report.get("status") != "ok" or _number(_dict(report.get("counts")).get("errors")) or report.get("errors"):
                c.add(key, "alexa_session_error", severity="critical", failure_details=deepcopy(report.get("errors") or report.get("error") or []))
            elif report.get("ok") is not True:
                c.incomplete(key, "partial", quality_reason="session_success_not_explicit")
        elif key in {"audit_alexa_yaml", "build_yaml_editor", "build_alexa_yaml_plan", "build_yaml_cleanup_plan"}:
            _yaml(c, key, report)
        elif key == "build_voice_command_report":
            _voice(c, key, report)
        elif key in {"audit_alexa_to_ha", "build_homeless_triage", "build_room_assignment_editor"}:
            _rooms(c, key, report, ignored)
        elif key == "build_post_discovery_drift":
            counts = _dict(report.get("counts"))
            if counts.get("discovery_failed"):
                operation = source_reports.get("start_discovery")
                operation_path = str(report.get("source_discovery_path") or "")
                operation_report = operation[1] if operation else {}
                # Only attach a matching operation; a newer preview is not the
                # failed executed discovery referred to by this report.
                same_operation = bool(operation and operation_report.get("execute") is True and
                                      re.split(r"[/\\]", operation[0])[-1] == re.split(r"[/\\]", operation_path)[-1])
                obj = {"key": operation_path or path, "name": "Ricerca dispositivi Alexa"}
                c.add(key, "discovery_failed", obj, scope="history",
                      observed_at=_operation_time(operation_path, {}),
                      failure_details=deepcopy(operation_report.get("errors") or []) if same_operation else [],
                      operation_file=operation_path, source_detail=deepcopy(report.get("rows") or []))
                if same_operation:
                    c.add("start_discovery", "discovery_failed", obj, scope="history",
                          observed_at=_operation_time(operation_path, operation_report))
            for field in ("needs_diff_after_discovery", "drift_total"):
                if counts.get(field):
                    c.add(key, "post_discovery_" + field, scope="information", reported_count=counts[field])
        elif key == "diff_inventory":
            for field, count in _dict(report.get("counts")).items():
                if _number(count):
                    c.add(key, "inventory_drift:" + field, scope="information", reported_count=count)
        elif key == "start_discovery":
            continue
        elif key == "run_voice_ready_check":
            add_workflow_findings(c, key, report)
        else:
            _other(c, key, report)
    payload = c.payload()
    payload["optional_unavailable_sources"] = sorted(unavailable)
    if unavailable:
        payload["complete"] = False
        payload["sources"].extend(
            {"prefix": key, "label": label, "available": False, "optional": True, "reason": "alexa_yaml_missing"}
            for key, label in expected_sources if key in unavailable
        )
    payload["coverage"] = {
        "availability": "Explicit unavailable states in Alexa YAML; unknown states for adopted Alexa endpoints or simulated voice targets.",
        "physical_voice_commands_verified": False,
        "identity": "One finding per object and cause, not one physical device.",
    }
    return payload


def add_workflow_findings(c: _Collector, key: str, report: dict) -> None:
    # Legacy runners encoded skipped dependencies as ERROR + blocked_by.
    # Only the root failures should become critical findings.
    failures = [row for row in _list(report.get("results")) if isinstance(row, dict)
                and not row.get("blocked_by") and str(row.get("status")).lower() in {"error", "failed"}]
    for row in failures:
        service = str(row.get("service") or row.get("step") or "unknown")
        business_session = service == "check_alexa_session" and row.get("failure_kind") == "report_error"
        c.add(key, "alexa_session_error" if business_session else "analysis_step_failed",
              {"key": service, "name": service}, severity="critical",
              failure_details=deepcopy(row), uncertain=not business_session)
    if report.get("status") not in {"ok", "running", "partial"} and not failures:
        c.add(key, "analysis_step_failed", severity="critical", uncertain=True, failure_details=deepcopy(report.get("errors") or []))


def merge_current_workflow(canonical: dict, source: tuple | None) -> dict:
    """Attention sees the active workflow, never a previous-run circular input."""
    if not source:
        return deepcopy(canonical)
    c = _Collector({"run_voice_ready_check": source}, (), None)
    add_workflow_findings(c, "run_voice_ready_check", source[1])
    metadata = {key: deepcopy(value) for key, value in canonical.items()
                if key not in {"counts", "findings", "rows", "history", "information", "status"}}
    if source[1].get("status") == "partial" or any(
        isinstance(row, dict) and str(row.get("status")).lower() in {"blocked", "skipped", "optional_unavailable"}
        for row in _list(source[1].get("results"))
    ):
        metadata["complete"] = False
    all_findings = {row["id"]: deepcopy(row) for row in canonical.get("findings", [])}
    for finding_id, finding in c.findings.items():
        if finding_id in all_findings:
            old = all_findings[finding_id]
            for ref in finding["source_refs"]:
                if ref not in old["source_refs"]:
                    old["source_refs"].append(ref)
            old["workflow_failure_details"] = finding["failure_details"]
        else:
            all_findings[finding_id] = finding
    return summarize_findings(list(all_findings.values()), **metadata)
