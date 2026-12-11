"""Guarded removal of one literal YAML room mapping, preserving other bytes."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
from typing import Any
from uuid import uuid4

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode
from yaml.tokens import AliasToken, AnchorToken

from .const import CONF_ROOM_NAME_MAP, DOMAIN

_STR = "tag:yaml.org,2002:str"
_MAPPING = "tag:yaml.org,2002:map"
_TYPE = "remove_room_mapping"


class _Blocked(Exception):
    """A safe machine-readable precondition failure."""


def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _map_hash(mapping: dict[str, str]) -> str:
    return _hash(json.dumps(mapping, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def _request_fields(request: dict[str, Any]) -> tuple[str, str]:
    if not isinstance(request, dict) or request.get("type") != _TYPE:
        raise _Blocked("invalid_mapping_request")
    values = (request.get("area_name"), request.get("expected_group_name"))
    if any(not isinstance(v, str) or not v.strip() or v != v.strip()
           or any(char in v for char in "\r\n\x00") for v in values):
        raise _Blocked("invalid_mapping_target")
    return values


def _runtime(hass: Any) -> dict[str, str]:
    entries = getattr(hass, "config_entries", None)
    if entries is None or not callable(getattr(entries, "async_entries", None)):
        raise _Blocked("configuration_mode_unavailable")
    if entries.async_entries(DOMAIN):
        raise _Blocked("config_entry_mapping_not_supported")
    mapping = hass.data.get(DOMAIN, {}).get(CONF_ROOM_NAME_MAP)
    if not isinstance(mapping, dict) or any(
        not isinstance(k, str) or not isinstance(v, str) for k, v in mapping.items()
    ):
        raise _Blocked("runtime_mapping_unavailable")
    return deepcopy(mapping)


def _path(client: Any) -> Path:
    root = Path(client.config_path).resolve()
    requested = root / "configuration.yaml"
    path = requested.resolve()
    if path.parent != root or requested.is_symlink() or not path.is_file():
        raise _Blocked("configuration_path_not_supported")
    return path


def _pairs(node: Any) -> dict[str, tuple[ScalarNode, Any]]:
    if not isinstance(node, MappingNode) or node.tag != _MAPPING or node.flow_style:
        raise _Blocked("literal_block_mapping_required")
    pairs = {}
    for key, value in node.value:
        if not isinstance(key, ScalarNode) or key.tag != _STR or key.value == "<<":
            raise _Blocked("literal_mapping_keys_required")
        if key.value in pairs:
            raise _Blocked("duplicate_mapping_key")
        pairs[key.value] = (key, value)
    return pairs


def _fingerprint(node: Any) -> Any:
    if isinstance(node, ScalarNode):
        return ("scalar", node.tag, node.value)
    if isinstance(node, MappingNode):
        return ("map", node.tag, tuple((_fingerprint(k), _fingerprint(v)) for k, v in node.value))
    if isinstance(node, SequenceNode):
        return ("sequence", node.tag, tuple(_fingerprint(value) for value in node.value))
    raise _Blocked("unsupported_yaml_node")


def _parse(raw: bytes) -> tuple[Any, MappingNode, dict[str, str], dict]:
    text = raw.decode("utf-8")
    # compose never resolves !secret or !include. Reject references conservatively:
    # deleting an anchor definition must not change another subtree indirectly.
    if any(isinstance(token, (AliasToken, AnchorToken)) for token in yaml.scan(text)):
        raise _Blocked("yaml_anchors_or_aliases_not_supported")
    root = yaml.compose(text)
    root_pairs = _pairs(root)
    domain_pair = root_pairs.get(DOMAIN)
    if domain_pair is None:
        raise _Blocked("asm_yaml_block_missing")
    domain_pairs = _pairs(domain_pair[1])
    mapping_pair = domain_pairs.get(CONF_ROOM_NAME_MAP)
    if mapping_pair is None:
        raise _Blocked("yaml_room_mapping_missing")
    mapping_node = mapping_pair[1]
    pairs = _pairs(mapping_node)
    mapping = {}
    for name, (key, value) in pairs.items():
        if not isinstance(value, ScalarNode) or value.tag != _STR:
            raise _Blocked("literal_mapping_values_required")
        mapping[name] = value.value
    return root, mapping_node, mapping, pairs


def _candidate(raw: bytes, area: str, group: str) -> tuple[bytes, dict[str, str]]:
    root, mapping_node, mapping, pairs = _parse(raw)
    if mapping.get(area) != group:
        raise _Blocked("selected_mapping_mismatch")
    # A one-line deletion of the last entry would turn the mapping into YAML null.
    if len(mapping) < 2:
        raise _Blocked("last_mapping_entry_requires_explicit_empty_map")
    key, value = pairs[area]
    if key.style in ("|", ">") or value.style in ("|", ">") or not (
        key.start_mark.line == key.end_mark.line == value.start_mark.line == value.end_mark.line
    ):
        raise _Blocked("single_line_mapping_entry_required")
    lines = raw.decode("utf-8").splitlines(keepends=True)
    line = lines[key.start_mark.line]
    if line[:key.start_mark.column].strip():
        raise _Blocked("standalone_mapping_line_required")
    updated = "".join(lines[:key.start_mark.line] + lines[key.start_mark.line + 1:]).encode("utf-8")
    after_root, _, after_mapping, _ = _parse(updated)
    mapping_node.value = [(k, v) for k, v in mapping_node.value if k is not key]
    if _fingerprint(root) != _fingerprint(after_root) or after_mapping != {
        name: target for name, target in mapping.items() if name != area
    }:
        raise _Blocked("unrelated_yaml_change")
    return updated, mapping


def _inspect(client: Any, area: str, group: str) -> dict[str, Any]:
    path = _path(client)
    raw = path.read_bytes()
    candidate, mapping = _candidate(raw, area, group)
    return {
        "configuration_path": str(path), "source_hash": _hash(raw),
        "candidate_hash": _hash(candidate), "mapping": mapping,
        "runtime_map_hash": _map_hash(mapping),
    }


def _failure(err: Exception, *, changed: bool = False) -> dict[str, Any]:
    return {
        "type": _TYPE, "status": "BLOCKED" if isinstance(err, _Blocked) else "ERROR",
        "ok": False, "reason": str(err) if isinstance(err, _Blocked) else "mapping_operation_failed",
        "errors": [] if isinstance(err, _Blocked) else [type(err).__name__],
        "changed": changed, "runtime_updated": False,
    }


async def build_mapping_action(hass: Any, client: Any, request: dict[str, Any]) -> dict[str, Any]:
    """Prepare a non-secret action from a literal, current YAML/runtime mapping."""
    try:
        area, group = _request_fields(request)
        runtime = _runtime(hass)
        inspected = await hass.async_add_executor_job(_inspect, client, area, group)
        if runtime != inspected.pop("mapping") or _runtime(hass) != runtime:
            raise _Blocked("yaml_runtime_mapping_mismatch")
        return {
            "type": _TYPE, "contract_version": 1, "status": "READY", "ok": True,
            "area_name": area, "expected_group_name": group, **inspected,
            # Never include the source line or its arbitrary comment in a report.
            "diff": "- " + json.dumps(area, ensure_ascii=False) + ": " + json.dumps(group, ensure_ascii=False),
        }
    except Exception as err:  # noqa: BLE001
        return _failure(err)


def _atomic_write_bytes(path: Path, raw: bytes) -> None:
    """Preserve newline bytes and source permissions during atomic replacement."""
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, filename = tempfile.mkstemp(dir=path.parent, prefix=".asm_mapping_", suffix=".tmp")
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _write_backup(path: Path, raw: bytes) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.bak_asm_mapping_{stamp}_{uuid4().hex}")
    with backup.open("xb") as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(backup, stat.S_IMODE(path.stat().st_mode))
    if backup.read_bytes() != raw:
        raise _Blocked("mapping_backup_verification_failed")
    return backup


def _file_transaction(client: Any, action: dict[str, Any], execute: bool) -> dict[str, Any]:
    result = {
        "type": _TYPE, "status": "DRY_RUN", "ok": True, "errors": [],
        "changed": False, "runtime_updated": False, "backup_path": None,
    }
    attempted = False
    try:
        area, group = _request_fields(action)
        path = _path(client)
        raw = path.read_bytes()
        candidate, mapping = _candidate(raw, area, group)
        if (str(path) != action.get("configuration_path") or _hash(raw) != action.get("source_hash")
                or _hash(candidate) != action.get("candidate_hash")
                or _map_hash(mapping) != action.get("runtime_map_hash")):
            raise _Blocked("stale_mapping_plan")
        result.update(configuration_path=str(path), source_hash=_hash(raw), candidate_hash=_hash(candidate))
        if not execute:
            return result
        backup = _write_backup(path, raw)
        result.update(backup_path=str(backup), backup_hash=_hash(raw))
        if path.read_bytes() != raw:
            raise _Blocked("configuration_changed_after_backup")
        attempted = True
        _atomic_write_bytes(path, candidate)
        result["changed"] = True
        actual = path.read_bytes()
        if actual != candidate:
            raise _Blocked("mapping_written_hash_mismatch")
        _, _, written_mapping, _ = _parse(actual)
        if written_mapping != {name: value for name, value in mapping.items() if name != area}:
            raise _Blocked("mapping_written_ast_mismatch")
        result.update(status="EXECUTED", postconditions_verified=True)
        return result
    except Exception as err:  # noqa: BLE001
        failure = _failure(err, changed=result["changed"])
        result.update(failure)
        if attempted:
            result.update(status="ERROR", outcome="unverified_do_not_retry")
        return result


async def apply_mapping_action(hass: Any, client: Any, action: dict[str, Any], execute: bool) -> dict[str, Any]:
    """Apply only the reviewed change; update the runtime map after disk verification."""
    result: dict[str, Any] = {}
    try:
        area, group = _request_fields(action)
        if not isinstance(execute, bool):
            raise _Blocked("execute_boolean_required")
        if action.get("contract_version") != 1 or action.get("status") != "READY" or action.get("ok") is not True:
            raise _Blocked("mapping_action_contract_required")
        runtime = _runtime(hass)
        if runtime.get(area) != group or _map_hash(runtime) != action.get("runtime_map_hash"):
            raise _Blocked("stale_runtime_mapping")
        result = await hass.async_add_executor_job(_file_transaction, client, action, execute)
        if not result.get("ok"):
            return result
        # An external settings update during disk I/O must never be overwritten.
        if _runtime(hass) != runtime:
            result.update(status="ERROR" if execute else "BLOCKED", ok=False,
                          reason="runtime_mapping_changed_during_operation",
                          outcome="unverified_do_not_retry" if execute else "not_applied")
            return result
        if execute:
            updated = {name: target for name, target in runtime.items() if name != area}
            hass.data[DOMAIN][CONF_ROOM_NAME_MAP] = updated
            result["runtime_updated"] = True
        return result
    except Exception as err:  # noqa: BLE001
        changed = result.get("changed", False)
        result.update(_failure(err, changed=changed))
        if changed:
            result.update(status="ERROR", outcome="unverified_do_not_retry")
        return result
