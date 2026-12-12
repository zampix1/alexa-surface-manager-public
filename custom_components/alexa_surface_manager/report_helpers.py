"""AlexaSurfaceManager read-only report helpers (M3 extraction).

Mechanically extracted from __init__.py; behavior unchanged. Stateless: no hass,
client, Alexa or protected-file writes.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from homeassistant.core import ServiceCall
from homeassistant.exceptions import HomeAssistantError

try:
    from homeassistant.exceptions import ServiceValidationError as _HAValidationError
except ImportError:  # Older cores and lightweight test doubles.
    _HAValidationError = HomeAssistantError


class ServiceValidationError(_HAValidationError):
    """ASM input rejection with a fixed, public-safe message for the panel."""


def _read_json_path(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _missing_optional_file(path: Path) -> bool:
    """Absence is optional; unreadable paths and dangling links are errors."""
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        # Leave diagnostics to the normal path validation and file reader.
        return False
    return False


def _latest_report_paths(config_path: Path, output_dir: str, prefix: str, count: int) -> list[Path]:
    report_dir = (config_path / output_dir).resolve()
    if config_path not in report_dir.parents and report_dir != config_path:
        raise HomeAssistantError(f"Output directory must be under {config_path}")
    matches = sorted(report_dir.glob(f"{prefix}_*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    return matches[:count]


def _config_child_path(config_path: Path, raw_path: Any, *, default_name: str, label: str) -> Path:
    candidate = Path(str(raw_path or default_name))
    if not candidate.is_absolute():
        candidate = config_path / candidate
    candidate = candidate.resolve()
    if config_path not in candidate.parents and candidate != config_path:
        raise HomeAssistantError(f"{label} path must be under {config_path}")
    return candidate


def _source_report_fingerprint(path: Path, call: ServiceCall, *, content: bytes | None = None) -> dict[str, str]:
    """Fingerprint the source report and enforce an optional caller pin.

    Returns ``{"path": ..., "sha256": ...}`` for the apply report's audit trail.
    When the caller passes ``expected_source_hash``, a mismatch raises
    ``ServiceValidationError`` *before* any mutation, so an apply cannot silently run
    against a different (e.g. newer, unapproved) report than the one reviewed.
    Runs in an executor context; the file read stays off the event loop.
    """
    digest = hashlib.sha256(path.read_bytes() if content is None else content).hexdigest()
    expected = call.data.get("expected_source_hash")
    if expected and str(expected).strip().lower() != digest:
        raise ServiceValidationError(
            "The selected report does not match expected_source_hash. "
            "Review a new preview and use the SHA-256 of the approved source report."
        )
    return {"path": str(path), "sha256": digest}


def _read_apply_source(path: Path, call: ServiceCall) -> tuple[dict[str, Any], dict[str, str]]:
    """Parse exactly the bytes checked against the caller's optional pin."""
    content = path.read_bytes()
    source = _source_report_fingerprint(path, call, content=content)
    try:
        report = json.loads(content.decode("utf-8"))
    except ValueError:
        raise ServiceValidationError("Select a valid JSON source report.") from None
    if not isinstance(report, dict):
        raise ServiceValidationError("Select a JSON source report containing an object.")
    return report, source
