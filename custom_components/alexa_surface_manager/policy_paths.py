"""Resolve policy defaults from the integration's configured data directory."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_OUTPUT_DIR, DEFAULT_OUTPUT_DIR, DOMAIN


def resolve_policy_path(hass: HomeAssistant, raw_path: Any, filename: str) -> str:
    """Preserve explicit paths and keep report-directory overrides independent.

    The readers and writers validate containment under the HA config directory
    after resolving this path. Read the current configuration on each call so
    reloading an entry does not leave registered handlers using old options.
    """
    if raw_path:
        return str(raw_path)
    data_dir = hass.data.get(DOMAIN, {}).get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR
    return str(Path(str(data_dir)) / filename)
