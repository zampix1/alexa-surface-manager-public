"""Pure attention-report builder for AlexaSurfaceManager."""

from __future__ import annotations

from typing import Any


SERVICE_BUILD_ALEXA_YAML_PLAN = "build_alexa_yaml_plan"
SERVICE_BUILD_APPROVED_YAML_PLAN = "build_approved_yaml_plan"
SERVICE_BUILD_HOMELESS_TRIAGE = "build_homeless_triage"
SERVICE_BUILD_POST_DISCOVERY_DRIFT = "build_post_discovery_drift"
SERVICE_BUILD_ROOM_SYNC_PLAN = "build_room_sync_plan"
SERVICE_BUILD_SEMANTIC_DEVICE_MODEL = "build_semantic_device_model"
SERVICE_BUILD_VOICE_COMMAND_REPORT = "build_voice_command_report"
SERVICE_BUILD_VOICE_READY_REPORT = "build_voice_ready_report"
SERVICE_BUILD_YAML_CLEANUP_PLAN = "build_yaml_cleanup_plan"
SERVICE_CHECK_ALEXA_SESSION = "check_alexa_session"
SERVICE_DIFF_INVENTORY = "diff_inventory"
SERVICE_LIST_ROOMS = "list_rooms"
SERVICE_RUN_VOICE_READY_CHECK = "run_voice_ready_check"
SERVICE_VALIDATE_POLICY = "validate_policy"
SERVICE_VALIDATE_SEMANTIC_POLICY = "validate_semantic_policy"
SERVICE_AUDIT_ALEXA_TO_HA = "audit_alexa_to_ha"
SERVICE_APPLY_ALEXA_YAML_PLAN = "apply_alexa_yaml_plan"


ATTENTION_STATUS_ACTIONS = {
    "ha_target_unavailable": {
        "service": SERVICE_BUILD_VOICE_COMMAND_REPORT,
        "label": "Rivedi il dispositivo in HA",
        "detail": "Verifica alimentazione e integrazione del dispositivo, quindi aggiorna l'analisi.",
    },
    "ha_target_unknown": {
        "service": SERVICE_BUILD_VOICE_COMMAND_REPORT,
        "label": "Verifica lo stato del dispositivo",
        "detail": "Lo stato è indeterminato: controlla Home Assistant e aggiorna l'analisi.",
    },
    "alexa_endpoint_missing": {
        "service": SERVICE_BUILD_ALEXA_YAML_PLAN,
        "label": "Rivedi l'esposizione ad Alexa",
        "detail": "Verifica se il tipo di dispositivo è supportato prima di ripetere la ricerca.",
    },
    "ha_room_missing": {
        "service": SERVICE_BUILD_HOMELESS_TRIAGE,
        "label": "Rivedi la stanza del dispositivo",
        "detail": "Prepara un'assegnazione mirata e controlla l'anteprima.",
    },
    "discovery_failed": {
        "service": SERVICE_BUILD_POST_DISCOVERY_DRIFT,
        "label": "Apri l'esito della ricerca",
        "detail": "Consulta data e motivo dell'operazione storica.",
    },
    "missing_report": {
        "service": SERVICE_RUN_VOICE_READY_CHECK,
        "label": "Rigenera check completo",
        "detail": "Uno o piu' report di base mancano: rigenera inventory, audit, policy e voice-ready.",
    },
    "alexa_session_error": {
        "service": SERVICE_CHECK_ALEXA_SESSION,
        "label": "Verifica sessione Alexa",
        "detail": "La sessione Alexa non risponde correttamente: rinnova login/cookie prima degli audit.",
    },
    "inventory_drift": {
        "service": SERVICE_AUDIT_ALEXA_TO_HA,
        "label": "Ricalcola audit Alexa->HA",
        "detail": "L'inventario Alexa e' cambiato: confronta stanze, homeless e mapping HA.",
    },
    "post_discovery_failed": {
        "service": SERVICE_BUILD_POST_DISCOVERY_DRIFT,
        "label": "Rivedi discovery",
        "detail": "L'ultima discovery eseguita non e' conclusa pulita: controlla il report prima di rilanciarla.",
    },
    "post_discovery_needs_diff": {
        "service": SERVICE_DIFF_INVENTORY,
        "label": "Esegui diff post-discovery",
        "detail": "Dopo una discovery reale serve un nuovo snapshot inventory e un diff.",
    },
    "post_discovery_drift": {
        "service": SERVICE_AUDIT_ALEXA_TO_HA,
        "label": "Audita drift post-discovery",
        "detail": "La discovery ha cambiato Alexa: verifica homeless, stanze e doppioni.",
    },
    "ha_entity_missing": {
        "service": SERVICE_BUILD_YAML_CLEANUP_PLAN,
        "label": "Prepara cleanup YAML",
        "detail": "Entita' HA mancanti vanno tolte o corrette con piano review/dry-run.",
    },
    "area_mismatch": {
        "service": SERVICE_BUILD_ROOM_SYNC_PLAN,
        "label": "Prepara sync stanze",
        "detail": "HA area e stanza Alexa divergono: genera un piano senza applicarlo.",
    },
    "homeless_endpoints": {
        "service": SERVICE_BUILD_HOMELESS_TRIAGE,
        "label": "Triagia homeless",
        "detail": "Endpoint vocali senza stanza: decidi se assegnarli, ignorarli o eliminarli.",
    },
    "empty_groups": {
        "service": SERVICE_LIST_ROOMS,
        "label": "Rivedi stanze vuote",
        "detail": "Gruppi Alexa vuoti: verifica se sono stanze reali o residui da eliminare.",
    },
    "yaml_warnings": {
        "service": SERVICE_BUILD_ALEXA_YAML_PLAN,
        "label": "Rigenera piano YAML",
        "detail": "Il file alexa.yaml ha warning: crea un piano review/apply protetto.",
    },
    "yaml_review_actions": {
        "service": SERVICE_BUILD_APPROVED_YAML_PLAN,
        "label": "Approva azioni YAML",
        "detail": "Ci sono azioni YAML da revisionare prima dell'apply.",
    },
    "yaml_blocked_actions": {
        "service": SERVICE_BUILD_ALEXA_YAML_PLAN,
        "label": "Rivedi azioni bloccate",
        "detail": "Il writer non puo' applicarle in sicurezza: serve scelta manuale o nuova regola.",
    },
    "yaml_cleanup_ready": {
        "service": SERVICE_APPLY_ALEXA_YAML_PLAN,
        "label": "Dry-run cleanup YAML",
        "detail": "Azioni safe pronte: esegui prima un dry-run mirato dal pannello.",
    },
    "yaml_cleanup_review": {
        "service": SERVICE_BUILD_APPROVED_YAML_PLAN,
        "label": "Promuovi cleanup review",
        "detail": "Le entita' ad alto valore restano in review finche' non vengono approvate.",
    },
    "yaml_cleanup_blocked": {
        "service": SERVICE_BUILD_YAML_CLEANUP_PLAN,
        "label": "Ispeziona cleanup bloccato",
        "detail": "Alcuni cleanup non sono promuovibili senza intervento esplicito.",
    },
    "policy_errors": {
        "service": SERVICE_VALIDATE_POLICY,
        "label": "Correggi ignore policy",
        "detail": "La policy contiene chiavi o valori invalidi.",
    },
    "policy_stale_entries": {
        "service": SERVICE_VALIDATE_POLICY,
        "label": "Ripulisci policy stale",
        "detail": "Voci policy non corrispondono piu' all'inventario corrente.",
    },
    "semantic_policy_errors": {
        "service": SERVICE_VALIDATE_SEMANTIC_POLICY,
        "label": "Correggi semantic policy",
        "detail": "semantic_devices.yaml contiene errori strutturali.",
    },
    "semantic_policy_warnings": {
        "service": SERVICE_VALIDATE_SEMANTIC_POLICY,
        "label": "Completa semantic policy",
        "detail": "Alcune dichiarazioni master/feature sono incomplete.",
    },
    "semantic_needs_fix": {
        "service": SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
        "label": "Rivedi modello semantico",
        "detail": "Regole master Shelly + feature non passano.",
    },
    "semantic_review": {
        "service": SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
        "label": "Rivedi warning semantici",
        "detail": "Il modello semantico segnala casi da controllare.",
    },
    "semantic_read_errors": {
        "service": SERVICE_BUILD_SEMANTIC_DEVICE_MODEL,
        "label": "Controlla sorgenti semantiche",
        "detail": "Uno o piu' file sorgente non sono leggibili.",
    },
    "voice_command_warnings": {
        "service": SERVICE_BUILD_VOICE_COMMAND_REPORT,
        "label": "Ricalcola comandi vocali",
        "detail": "Le simulazioni vocali hanno target ambigui o incompleti.",
    },
    "homeless_actions": {
        "service": SERVICE_BUILD_HOMELESS_TRIAGE,
        "label": "Applica triage homeless",
        "detail": "Sono disponibili suggerimenti di cleanup/ignore per homeless.",
    },
}

ATTENTION_PRIORITY = {
    "critical": 0,
    "warning": 1,
    "ready": 2,
}


def attention_action_for_status(status: str) -> dict[str, Any]:
    """Return the suggested follow-up action for an attention status."""
    action = ATTENTION_STATUS_ACTIONS.get(status) or {}
    return {
        "service": action.get("service", SERVICE_RUN_VOICE_READY_CHECK),
        "label": action.get("label", "Rivedi report"),
        "detail": action.get("detail", "Apri il report sorgente e decidi l'azione manuale."),
        "dry_run_first": True,
    }


def build_attention_report(
    source_reports: dict[str, tuple[str, dict[str, Any]] | None],
    voice_ready_sources: tuple[tuple[str, str], ...],
    *, optional_unavailable_sources: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Build prioritized next actions from the latest voice-ready aggregate."""
    voice_source = source_reports.get(SERVICE_BUILD_VOICE_READY_REPORT)
    if voice_source and voice_source[1].get("canonical") is True and voice_source[1].get("schema_version") == 2:
        # The runtime package imports this normally. Legacy standalone tests
        # never enter this branch and retain their original import contract.
        from .diagnostic_findings import build_diagnostic_findings, merge_current_workflow

        # Rebuild from the immutable inputs read by this handler: a newer raw
        # error/editor must not disappear behind an older successful summary.
        canonical = build_diagnostic_findings(
            {key: value for key, value in source_reports.items() if key != SERVICE_RUN_VOICE_READY_CHECK},
            voice_ready_sources,
            optional_unavailable_sources=optional_unavailable_sources,
        )
        report = merge_current_workflow(canonical, source_reports.get(SERVICE_RUN_VOICE_READY_CHECK))
        for row in report["findings"]:
            row["priority"] = f"P{ATTENTION_PRIORITY.get(row['severity'], 3)}" if row["scope"] == "current" else "P3"
            row["action"] = attention_action_for_status(row["cause"])
        quick_actions = []
        seen_services = set()
        for row in report["rows"]:
            action = row["action"]
            if action["service"] not in seen_services:
                seen_services.add(action["service"])
                quick_actions.append({**action, "first_status": row["status"], "severity": row["severity"]})
        report["quick_actions"] = quick_actions
        report["counts"]["quick_actions"] = len(quick_actions)
        return report
    rows: list[dict[str, Any]] = []
    if voice_source is None:
        rows.append(
            {
                "priority": "P0",
                "severity": "critical",
                "status": "missing_voice_ready_report",
                "source": "Voice ready",
                "source_file": "",
                "count": 1,
                "detail": "No voice-ready aggregate report found.",
                "action": attention_action_for_status("missing_report"),
            }
        )
    else:
        source_file, report = voice_source
        for row in report.get("rows") or []:
            if not isinstance(row, dict):
                continue
            severity = str(row.get("severity") or "warning")
            status = str(row.get("status") or "review")
            priority_num = ATTENTION_PRIORITY.get(severity, 3)
            rows.append(
                {
                    "priority": f"P{priority_num}",
                    "severity": severity,
                    "status": status,
                    "source": row.get("source") or "Voice ready",
                    "source_file": row.get("source_file") or source_file,
                    "count": int(row.get("count") or 0),
                    "detail": row.get("detail") or "",
                    "action": attention_action_for_status(status),
                }
            )

    rows.sort(
        key=lambda row: (
            ATTENTION_PRIORITY.get(str(row.get("severity") or ""), 3),
            str(row.get("source") or ""),
            str(row.get("status") or ""),
        )
    )
    critical = sum(int(row.get("count") or 0) for row in rows if row.get("severity") == "critical")
    warnings = sum(int(row.get("count") or 0) for row in rows if row.get("severity") == "warning")
    ready = sum(int(row.get("count") or 0) for row in rows if row.get("severity") == "ready")
    quick_actions: list[dict[str, Any]] = []
    seen_actions: set[str] = set()
    for row in rows:
        action = row.get("action") if isinstance(row.get("action"), dict) else {}
        service = str(action.get("service") or "")
        if not service or service in seen_actions:
            continue
        seen_actions.add(service)
        quick_actions.append(
            {
                "service": service,
                "label": action.get("label") or service,
                "first_status": row.get("status"),
                "severity": row.get("severity"),
                "dry_run_first": bool(action.get("dry_run_first", True)),
            }
        )

    return {
        "status": "critical" if critical else "warning" if warnings else "ok",
        "counts": {
            "critical": critical,
            "warnings": warnings,
            "ready_actions": ready,
            "rows": len(rows),
            "quick_actions": len(quick_actions),
        },
        "rows": rows,
        "quick_actions": quick_actions,
        "sources": [
            {"prefix": prefix, "label": label, "available": source_reports.get(prefix) is not None}
            for prefix, label in (
                (SERVICE_BUILD_VOICE_READY_REPORT, "Voice ready"),
                (SERVICE_RUN_VOICE_READY_CHECK, "Voice check"),
                *voice_ready_sources,
            )
        ],
    }
