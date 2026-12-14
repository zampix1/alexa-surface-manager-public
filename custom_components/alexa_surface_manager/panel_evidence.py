"""Request-local evidence for panel calls, independent of Home Assistant imports."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Iterator


class PanelRejected(ValueError):
    """Stop a panel operation before writing to a different target."""


def revision(value: Any) -> str:
    """Fingerprint a JSON value without depending on key order."""
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass
class PanelEvidence:
    prefix: str
    account: str = ""
    expected: str = ""
    target: str = ""
    file: str = ""
    report: dict[str, Any] | None = None
    ambiguous: bool = False
    rename_request: dict[str, str] | None = None
    expected_group_mask: str = ""
    device_change: dict[str, Any] | None = None

    def valid_preview(self) -> bool:
        report = self.report or {}
        rows = report.get("rows")
        return bool(
            self.target and self.file and not self.ambiguous
            and report.get("execute") is False
            and report.get("matched") == 1
            and not report.get("errors") and not report.get("error")
            and isinstance(rows, list) and len(rows) == 1
            and isinstance(rows[0], dict) and rows[0].get("status") == "DRY_RUN"
            and not rows[0].get("errors") and not rows[0].get("error")
        )


_current: ContextVar[PanelEvidence | None] = ContextVar("asm_panel_evidence", default=None)


@contextmanager
def capture_panel_report(prefix: str, account: str = "", expected: str = "") -> Iterator[PanelEvidence]:
    """Correlate only the report produced in this service call."""
    evidence = PanelEvidence(prefix, account, expected)
    token = _current.set(evidence)
    try:
        yield evidence
    finally:
        _current.reset(token)


def record_panel_report(prefix: str, path: str, payload: dict[str, Any]) -> None:
    evidence = _current.get()
    if evidence is None or evidence.prefix != prefix:
        return
    if evidence.file or evidence.ambiguous:
        evidence.file, evidence.report, evidence.ambiguous = "", None, True
        return
    evidence.file = Path(path).name
    evidence.report = payload


def guard_panel_account(identity: str) -> None:
    evidence = _current.get()
    if evidence and evidence.account and evidence.account != identity:
        raise PanelRejected("panel_account_changed")


def requested_group_rename() -> dict[str, str] | None:
    """Only the current advisor request can supply an operator-selected name."""
    evidence = _current.get()
    return evidence.rename_request if evidence and evidence.prefix == "build_rename_advisor" else None


def expected_group_mask() -> str:
    evidence = _current.get()
    return evidence.expected_group_mask if evidence and evidence.prefix == "rename_group" else ""


def requested_device_change(service: str) -> dict[str, Any] | None:
    """Keep operator selections local to the proposal or reviewed plan action."""
    evidence = _current.get()
    return evidence.device_change if evidence and evidence.prefix == service else None


def guard_panel_target(
    service: str, *, endpoint: dict | None = None, group: dict | None = None,
) -> None:
    """Bind the preview to the actual cloud IDs resolved from a fresh inventory."""
    evidence = _current.get()
    if not evidence or not evidence.account:
        return
    if evidence.prefix != service or evidence.target:
        raise PanelRejected("panel_target_ambiguous")
    if service != "rename_group" and not (endpoint or {}).get("endpoint_id"):
        raise PanelRejected("panel_endpoint_missing")
    if service != "rename_endpoint" and not (group or {}).get("group_id"):
        raise PanelRejected("panel_group_missing")
    evidence.target = revision([
        service,
        [(endpoint or {}).get(key) for key in ("endpoint_id", "entity_id", "name")],
        [(group or {}).get(key) for key in ("group_id", "name")],
    ])
    if evidence.expected and evidence.expected != evidence.target:
        raise PanelRejected("panel_target_changed")
