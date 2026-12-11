"""Diagnostic report coordinator for AlexaSurfaceManager."""

from __future__ import annotations

from datetime import timedelta
import json
import logging
from pathlib import Path
import re
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import const
from .const import (
    CONF_OUTPUT_DIR,
    DATA_DIAGNOSTICS_COORDINATOR,
    DEFAULT_OUTPUT_DIR,
    DOMAIN,
    EVENT_REPORT,
)

_LOGGER = logging.getLogger(__name__)
_TIMESTAMP_RE = re.compile(r"_\d{8}_\d{6}(?:_\d+)?$")
LISTENER_REMOVE_ATTR = "_alexa_surface_manager_event_report_remove"
SHUTDOWN_DONE_ATTR = "_alexa_surface_manager_listener_shutdown_done"

# Entity states are visible outside the admin panel. Never publish arbitrary
# filenames, report fields or nested payloads from the shared summary.
_REPORT_SERVICES = frozenset(
    value for name, value in vars(const).items() if name.startswith("SERVICE_")
) | {"inventory"}
_TEXT_STATES = {
    "last_report_service": _REPORT_SERVICES,
    "alexa_session_status": {"ok", "error"},
    "voice_ready_status": {"ok", "warning", "critical"},
    "post_discovery_status": {"ok", "warning", "critical", "not_applicable"},
    "attention_status": {"ok", "warning", "critical"},
}


def diagnostic_value(data: dict[str, Any] | None, path: tuple[str, ...]) -> int | str | None:
    """Return one public status or nonnegative count, preserving explicit zero."""
    value: Any = data
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    if path[0] in _TEXT_STATES:
        return value if isinstance(value, str) and value in _TEXT_STATES[path[0]] else None
    return value if type(value) is int and value >= 0 else None


async def async_get_diagnostics_coordinator(hass: HomeAssistant) -> DataUpdateCoordinator[dict[str, Any]]:
    """Return the shared diagnostics coordinator."""
    coordinator = hass.data[DOMAIN].get(DATA_DIAGNOSTICS_COORDINATOR)
    if isinstance(coordinator, DataUpdateCoordinator):
        return coordinator

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="alexa_surface_manager_diagnostics",
        update_method=lambda: _async_load_diagnostic_summary(hass),
        update_interval=None,
    )
    hass.data[DOMAIN][DATA_DIAGNOSTICS_COORDINATOR] = coordinator

    @callback
    def _handle_report_event(_: Any) -> None:
        hass.async_create_task(coordinator.async_request_refresh())

    setattr(coordinator, LISTENER_REMOVE_ATTR, hass.bus.async_listen(EVENT_REPORT, _handle_report_event))
    setattr(coordinator, SHUTDOWN_DONE_ATTR, False)
    await coordinator.async_refresh()
    return coordinator


async def async_shutdown_diagnostics_coordinator(hass: HomeAssistant) -> None:
    """Detach the shared diagnostics coordinator listener once.

    The coordinator is popped from ``hass.data`` so a later
    ``async_get_diagnostics_coordinator`` (e.g. after a config-entry reload)
    builds a fresh coordinator with a fresh EVENT_REPORT listener instead of
    reusing this shut-down one.
    """
    coordinator = hass.data.get(DOMAIN, {}).pop(DATA_DIAGNOSTICS_COORDINATOR, None)
    if not isinstance(coordinator, DataUpdateCoordinator):
        return
    if getattr(coordinator, SHUTDOWN_DONE_ATTR, False):
        return

    setattr(coordinator, SHUTDOWN_DONE_ATTR, True)
    remove_listener = getattr(coordinator, LISTENER_REMOVE_ATTR, None)
    if callable(remove_listener):
        remove_listener()


async def _async_load_diagnostic_summary(hass: HomeAssistant) -> dict[str, Any]:
    output_dir = str(hass.data[DOMAIN].get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR)
    config_path = Path(hass.config.path())
    report_dir = config_path / output_dir

    def load() -> dict[str, Any]:
        summary: dict[str, Any] = {
            "available": False,
            "output_dir": str(report_dir),
            "findings_total": None,
            "sections": {},
            "repair_plan_path": None,
            "repair_plan_generated_at": None,
            "last_report_service": None,
            "last_report_path": None,
            "last_report_counts": None,
            "alexa_session_counts": {},
            "alexa_session_path": None,
            "alexa_session_status": None,
            "inventory_diff_counts": {},
            "inventory_diff_path": None,
            "voice_ready_counts": {},
            "voice_ready_path": None,
            "voice_ready_status": None,
            "post_discovery_counts": {},
            "post_discovery_path": None,
            "post_discovery_status": None,
            "attention_counts": {},
            "attention_path": None,
            "attention_status": None,
        }
        if not report_dir.exists():
            return summary

        repair_plan = _latest_report(report_dir, "build_repair_plan")
        if repair_plan is not None:
            payload = _read_json(repair_plan)
            counts = payload.get("counts") if isinstance(payload.get("counts"), dict) else {}
            sections = counts.get("sections") if isinstance(counts.get("sections"), dict) else {}
            summary.update(
                {
                    # Legacy repair-plan flag for the admin summary only.
                    "available": bool(payload),
                    "findings_total": counts.get("findings_total"),
                    "sections": sections,
                    "repair_plan_path": str(repair_plan),
                    "repair_plan_generated_at": payload.get("generated_at"),
                }
            )

        latest = _latest_report(report_dir)
        if latest is not None:
            payload = _read_json(latest)
            counts = payload.get("counts") if isinstance(payload.get("counts"), dict) else None
            summary.update(
                {
                    "last_report_service": _service_from_report_path(latest) if payload else None,
                    "last_report_path": str(latest),
                    "last_report_counts": counts,
                }
            )
        session = _latest_report(report_dir, "check_alexa_session")
        if session is not None:
            payload = _read_json(session)
            counts = payload.get("counts") if isinstance(payload.get("counts"), dict) else {}
            summary.update(
                {
                    "alexa_session_counts": counts,
                    "alexa_session_path": str(session),
                    "alexa_session_status": payload.get("status"),
                }
            )
        inventory_diff = _latest_report(report_dir, "diff_inventory")
        if inventory_diff is not None:
            payload = _read_json(inventory_diff)
            counts = payload.get("counts") if isinstance(payload.get("counts"), dict) else {}
            summary.update({"inventory_diff_counts": counts, "inventory_diff_path": str(inventory_diff)})
        voice_ready = _latest_report(report_dir, "build_voice_ready_report")
        if voice_ready is not None:
            payload = _read_json(voice_ready)
            counts = payload.get("counts") if isinstance(payload.get("counts"), dict) else {}
            summary.update(
                {
                    "voice_ready_counts": counts,
                    "voice_ready_path": str(voice_ready),
                    "voice_ready_status": payload.get("status"),
                }
            )
        post_discovery = _latest_report(report_dir, "build_post_discovery_drift")
        if post_discovery is not None:
            payload = _read_json(post_discovery)
            counts = payload.get("counts") if isinstance(payload.get("counts"), dict) else {}
            summary.update(
                {
                    "post_discovery_counts": counts,
                    "post_discovery_path": str(post_discovery),
                    "post_discovery_status": payload.get("status"),
                }
            )
        attention = _latest_report(report_dir, "build_attention_report")
        if attention is not None:
            payload = _read_json(attention)
            counts = payload.get("counts") if isinstance(payload.get("counts"), dict) else {}
            summary.update(
                {
                    "attention_counts": counts,
                    "attention_path": str(attention),
                    "attention_status": payload.get("status"),
                }
            )
        return summary

    return await hass.async_add_executor_job(load)


def _latest_report(report_dir: Path, prefix: str | None = None) -> Path | None:
    pattern = f"{prefix}_*.json" if prefix else "*.json"
    reports = sorted(report_dir.glob(pattern), key=lambda path: path.stat().st_mtime, reverse=True)
    return reports[0] if reports else None


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _service_from_report_path(path: Path) -> str:
    stem = path.stem
    return _TIMESTAMP_RE.sub("", stem)
