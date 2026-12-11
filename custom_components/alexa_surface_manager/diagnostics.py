"""Redacted Home Assistant diagnostics for AlexaSurfaceManager.

Exposes a compact, safe view of the integration state for the built-in
``Download diagnostics`` button. It reads only already-computed local state
(the diagnostics coordinator's last summary and the config entry metadata):
it never calls Alexa, never creates a report and never mutates any file.

Redaction rules: absolute/local paths are reduced to their basename, option
and entry values are replaced by key-presence booleans, and any string value
is scrubbed of email-like substrings. Cookies, tokens, CSRF, raw Amazon
bodies, account/customer ids, endpoint ids and ``.storage`` contents are never
read here and therefore never exposed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .const import (
    CONF_ACCOUNT,
    CONF_IGNORE_PATH,
    CONF_OUTPUT_DIR,
    CONF_ROOM_NAME_MAP,
    DATA_DIAGNOSTICS_COORDINATOR,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant


def _manifest() -> dict[str, Any]:
    try:
        return json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - diagnostics must never raise on metadata
        return {}


_MANIFEST = _manifest()
_NAME = str(_MANIFEST.get("name") or "AlexaSurfaceManager")
_VERSION = _MANIFEST.get("version")

# Summary keys whose values are filesystem paths and must be reduced to a
# basename so no absolute/local path leaks.
_PATH_KEYS = frozenset(
    {
        "output_dir",
        "repair_plan_path",
        "last_report_path",
        "alexa_session_path",
        "inventory_diff_path",
        "voice_ready_path",
        "post_discovery_path",
        "attention_path",
    }
)

_EMAIL_RE = re.compile(r"[^\s@/\\]+@[^\s@/\\]+\.[^\s@/\\]+")


def _basename(value: Any) -> Any:
    if value is None or value == "":
        return None
    try:
        return Path(str(value)).name or "<redacted_path>"
    except Exception:  # noqa: BLE001
        return "<redacted_path>"


def _scrub_str(value: str) -> str:
    return _EMAIL_RE.sub("<redacted_email>", value)


def _redact(value: Any, *, key: str | None = None) -> Any:
    if key in _PATH_KEYS:
        return _basename(value)
    if isinstance(value, dict):
        return {str(k): _redact(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, str):
        return _scrub_str(value)
    return value


def _redact_summary(summary: Any) -> dict[str, Any] | None:
    if not isinstance(summary, dict):
        return None
    return {str(k): _redact(v, key=str(k)) for k, v in summary.items()}


def _mapping(obj: Any, attr: str) -> dict[str, Any]:
    value = getattr(obj, attr, None)
    return value if isinstance(value, dict) else {}


async def async_get_config_entry_diagnostics(hass: "HomeAssistant", entry: "ConfigEntry") -> dict[str, Any]:
    """Return redacted diagnostics for a AlexaSurfaceManager config entry."""
    domain_data = hass.data.get(DOMAIN, {}) if isinstance(getattr(hass, "data", None), dict) else {}
    coordinator = domain_data.get(DATA_DIAGNOSTICS_COORDINATOR)
    coordinator_present = coordinator is not None
    summary = _redact_summary(getattr(coordinator, "data", None)) if coordinator_present else None

    options = _mapping(entry, "options")
    entry_data = _mapping(entry, "data")

    def _configured(name: str) -> bool:
        return bool(options.get(name) or entry_data.get(name))

    return {
        "integration": {"domain": DOMAIN, "name": _NAME, "version": _VERSION},
        "entry": {
            "title": _scrub_str(str(getattr(entry, "title", "") or "")),
            "option_keys": sorted(str(k) for k in options),
            "data_keys": sorted(str(k) for k in entry_data),
            "account_configured": _configured(CONF_ACCOUNT),
            "output_dir_configured": _configured(CONF_OUTPUT_DIR),
            "room_name_map_configured": _configured(CONF_ROOM_NAME_MAP),
            "ignore_path_configured": _configured(CONF_IGNORE_PATH),
        },
        "coordinator": {"present": coordinator_present, "summary": summary},
    }
