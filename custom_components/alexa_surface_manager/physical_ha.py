"""Reviewed physical-location actions using Home Assistant registry APIs only.

These helpers run on HA's event loop: registry ``async_*`` methods used here
are synchronous callbacks. Building and previewing a plan never writes. The
caller owns the explicit execute/confirm gate and persistence of every result.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from enum import Enum
import hashlib
import json
import unicodedata
from typing import Any

from homeassistant.exceptions import HomeAssistantError


class _PhysicalActionError(HomeAssistantError):
    """A controlled business error, safe to include in an ASM report."""


CONTRACT_VERSION = 1
_TYPES = {"set_device_area", "ensure_floor"}


def _normal_name(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _text(value: Any, label: str) -> str:
    if (not isinstance(value, str) or not value or value != value.strip()
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise _PhysicalActionError(f"Invalid {label}")
    return value


def _field(entry: Any, key: str, default: Any = None) -> Any:
    return entry.get(key, default) if isinstance(entry, Mapping) else getattr(entry, key, default)


def _plain(value: Any) -> Any:
    """Stable JSON-safe registry snapshots, without logging opaque objects."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Enum):
        return _plain(value.value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if is_dataclass(value):
        return {field.name: _plain(getattr(value, field.name)) for field in fields(value)
                if not field.name.startswith("_")}
    # HA entity/device entries use slotted attrs classes; area entries use
    # dataclasses. Their private caches contain opaque serialized fragments.
    attrs_fields = getattr(type(value), "__attrs_attrs__", None)
    if attrs_fields is not None:
        return {field.name: _plain(getattr(value, field.name)) for field in attrs_fields
                if not field.name.startswith("_")}
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (set, frozenset)):
        return sorted((_plain(item) for item in value), key=lambda item: json.dumps(item, sort_keys=True))
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if hasattr(value, "__dict__"):
        return {key: _plain(item) for key, item in vars(value).items() if not key.startswith("_")}
    raise _PhysicalActionError("Unsupported registry entry data")


def _registries(hass: Any) -> dict[str, Any]:
    from homeassistant.helpers import area_registry, device_registry, entity_registry, floor_registry

    return {
        "entities": entity_registry.async_get(hass),
        "devices": device_registry.async_get(hass),
        "areas": area_registry.async_get(hass),
        "floors": floor_registry.async_get(hass),
    }


def _entries(registry: Any, name: str) -> dict[str, Any]:
    entries = getattr(registry, name, None)
    if isinstance(entries, Mapping):
        return dict(entries)
    method = {"areas": "async_list_areas", "floors": "async_list_floors"}.get(name)
    if name == "devices" and isinstance(entries, Collection) and not isinstance(entries, (str, bytes)):
        # Recent Core exposes a view of entries. Dictionary lookups on it are deprecated.
        rows = entries
    elif method and callable(getattr(registry, method, None)):
        rows = getattr(registry, method)()
    else:
        raise _PhysicalActionError("Registry is unavailable")
    result = {}
    for entry in rows:
        identity = _field(entry, "floor_id" if name == "floors" else "id")
        if not isinstance(identity, str) or not identity or identity in result:
            raise _PhysicalActionError("Invalid registry identities")
        result[identity] = entry
    return result


def _state(registries: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {name: {key: _plain(value) for key, value in _entries(registry, name).items()}
            for name, registry in registries.items()}


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def _unique_named(entries: dict[str, Any], identity: str) -> None:
    name = _field(entries[identity], "name")
    if not isinstance(name, str) or not _normal_name(name):
        raise _PhysicalActionError("Target registry object has no usable name")
    matches = [key for key, item in entries.items()
               if isinstance(_field(item, "name"), str)
               and _normal_name(_field(item, "name")) == _normal_name(name)]
    if matches != [identity]:
        raise _PhysicalActionError("Ambiguous registry name")


def _build(registries: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict) or request.get("type") not in _TYPES:
        raise _PhysicalActionError("Unsupported physical action")
    action_type = request["type"]
    expected_keys = {"type", "entity_id", "area_id"} if action_type == "set_device_area" else {"type", "name", "level", "area_ids"}
    if set(request) != expected_keys:
        raise _PhysicalActionError("Invalid physical action fields")
    state = _state(registries)
    context: dict[str, Any]
    if action_type == "set_device_area":
        entity_id = _text(request["entity_id"], "entity ID")
        area_id = _text(request["area_id"], "area ID")
        entity = registries["entities"].async_get(entity_id)
        if entity is None or entity_id not in state["entities"]:
            raise _PhysicalActionError("Entity is not registered")
        device_id = _field(entity, "device_id")
        if not isinstance(device_id, str) or not device_id:
            raise _PhysicalActionError("Entity has no registered device")
        device = registries["devices"].async_get(
            device_id, include_child_devices=False, include_composite_devices=False)
        if device is None or device_id not in state["devices"]:
            raise _PhysicalActionError("Device is not a supported physical registry device")
        if area_id not in state["areas"]:
            raise _PhysicalActionError("Area is not registered")
        _unique_named(state["areas"], area_id)
        override = _field(entity, "area_id")
        if override not in (None, area_id):
            raise _PhysicalActionError("Selected entity has a conflicting area override")
        data = {"entity_id": entity_id, "area_id": area_id}
        context = {
            "device_id": device_id,
            "entity": state["entities"][entity_id],
            "device": state["devices"][device_id],
            "area": state["areas"][area_id],
            "siblings": {key: value for key, value in state["entities"].items()
                         if value.get("device_id") == device_id},
        }
        changed = _field(device, "area_id") != area_id
    else:
        name = _text(request["name"], "floor name")
        level = request["level"]
        if not isinstance(level, int) or isinstance(level, bool):
            raise _PhysicalActionError("Floor level must be an integer")
        area_ids = request["area_ids"]
        if not isinstance(area_ids, list) or not 1 <= len(area_ids) <= 20:
            raise _PhysicalActionError("Floor areas must be an explicit nonempty list")
        area_ids = [_text(area_id, "area ID") for area_id in area_ids]
        if len(set(area_ids)) != len(area_ids):
            raise _PhysicalActionError("Floor areas contain duplicate IDs")
        for area_id in area_ids:
            if area_id not in state["areas"]:
                raise _PhysicalActionError("Floor area is not registered")
            _unique_named(state["areas"], area_id)
        matches = [(key, value) for key, value in state["floors"].items()
                   if isinstance(value.get("name"), str)
                   and _normal_name(value["name"]) == _normal_name(name)]
        if len(matches) > 1:
            raise _PhysicalActionError("Ambiguous floor name")
        floor_id = matches[0][0] if matches else None
        if matches and matches[0][1].get("level") != level:
            raise _PhysicalActionError("Existing floor has a different level")
        data = {"name": name, "level": level, "area_ids": sorted(area_ids)}
        context = {"floor_id": floor_id, "floor": matches[0][1] if matches else None,
                   "areas": {area_id: state["areas"][area_id] for area_id in sorted(area_ids)}}
        changed = floor_id is None or any(state["areas"][key].get("floor_id") != floor_id for key in area_ids)
    return {
        "contract_version": CONTRACT_VERSION,
        "type": action_type,
        "data": data,
        # Freeze only affected objects. Unrelated registry edits between two
        # reviewed actions do not invalidate the second action. Application
        # still compares the complete before/after registry state to protect
        # every unrelated field during each individual action.
        "preconditions": {"context": context},
        "status": "PLANNED" if changed else "NO_CHANGE",
    }


def build_ha_action(hass: Any, request: dict[str, Any]) -> dict[str, Any]:
    """Validate an explicit location request and freeze its registry evidence."""
    return _build(_registries(hass), request)


def _allow_modified_at(expected: dict[str, Any], actual: dict[str, Any], name: str, identity: str) -> None:
    # HA updates this bookkeeping field when replacing a registry entry. Every
    # user-controlled field, and every untouched entry, remains protected.
    if "modified_at" in actual[name].get(identity, {}):
        expected[name][identity]["modified_at"] = actual[name][identity]["modified_at"]


def apply_ha_action(hass: Any, action: dict[str, Any], *, execute: bool) -> dict[str, Any]:
    """Apply one unchanged plan and retain evidence if a later step fails.

    There is deliberately no automatic rollback: a registry callback can write
    and then raise. The caller must stop dependent operations on ``ERROR``.
    """
    result: dict[str, Any] = {"status": "ERROR", "ok": False,
                              "applied_steps": [], "attempted_steps": []}
    registries = None
    expected = None
    try:
        if type(execute) is not bool:
            raise _PhysicalActionError("Execute must be a boolean")
        if (not isinstance(action, dict) or action.get("contract_version") != CONTRACT_VERSION
                or action.get("type") not in _TYPES or not isinstance(action.get("data"), dict)):
            raise _PhysicalActionError("Invalid physical action contract")
        registries = _registries(hass)
        rebuilt = _build(registries, {"type": action["type"], **action["data"]})
        if action != rebuilt:
            raise _PhysicalActionError("Physical action is stale or modified")
        result.update(type=action["type"], data=action["data"])
        if action["status"] == "NO_CHANGE":
            return {**result, "status": "SKIPPED", "ok": True, "reason": "already_correct"}
        if not execute:
            return {**result, "status": "DRY_RUN", "ok": True}
        expected = _state(registries)
        data = action["data"]
        context = action["preconditions"]["context"]
        if action["type"] == "set_device_area":
            device_id = context["device_id"]
            step = {"type": "set_device_area", "device_id": device_id, "area_id": data["area_id"]}
            result["attempted_steps"].append(step)
            registries["devices"].async_update_device(device_id, area_id=data["area_id"])
            expected["devices"][device_id]["area_id"] = data["area_id"]
            actual = _state(registries)
            _allow_modified_at(expected, actual, "devices", device_id)
            if actual != expected:
                raise _PhysicalActionError("Device area postconditions failed")
            result["applied_steps"].append(step)
        else:
            floor_id = context["floor_id"]
            if floor_id is None:
                step = {"type": "create_floor", "name": data["name"], "level": data["level"]}
                result["attempted_steps"].append(step)
                floor = registries["floors"].async_create(data["name"], level=data["level"])
                floor_id = _field(floor, "floor_id")
                actual = _state(registries)
                added = set(actual["floors"]) - set(expected["floors"])
                if (not isinstance(floor_id, str) or added != {floor_id}
                        or actual["floors"][floor_id].get("name") != data["name"]
                        or actual["floors"][floor_id].get("level") != data["level"]
                        or actual["floors"][floor_id].get("aliases") not in (None, [])
                        or actual["floors"][floor_id].get("icon") is not None):
                    raise _PhysicalActionError("Floor creation postconditions failed")
                expected["floors"][floor_id] = actual["floors"][floor_id]
                if expected != actual:
                    raise _PhysicalActionError("Floor creation changed unrelated registry data")
                result["applied_steps"].append({**step, "floor_id": floor_id})
            result["floor_id"] = floor_id
            for area_id in data["area_ids"]:
                if expected["areas"][area_id].get("floor_id") == floor_id:
                    continue
                step = {"type": "set_area_floor", "area_id": area_id, "floor_id": floor_id}
                result["attempted_steps"].append(step)
                registries["areas"].async_update(area_id, floor_id=floor_id)
                expected["areas"][area_id]["floor_id"] = floor_id
                actual = _state(registries)
                _allow_modified_at(expected, actual, "areas", area_id)
                if actual != expected:
                    raise _PhysicalActionError("Area floor postconditions failed")
                result["applied_steps"].append(step)
        return {**result, "status": "EXECUTED", "ok": True, "postconditions_verified": True}
    except Exception as error:
        # Registry exceptions may contain integration-specific payloads. Report
        # only controlled business messages or the exception's type.
        result["error_type"] = type(error).__name__
        result["reason"] = str(error) if isinstance(error, _PhysicalActionError) else "HA registry operation failed"
        if registries is not None:
            try:
                current = _state(registries)
                result["observed_registry_hashes"] = {name: _digest(value) for name, value in current.items()}
                if expected is not None:
                    result["observed_targets"] = {
                        "areas": {key: current["areas"].get(key) for key in action["data"].get("area_ids", [])},
                        "device": current["devices"].get(action.get("preconditions", {}).get("context", {}).get("device_id")),
                        "floors": current["floors"],
                    }
            except Exception:
                result["observation_failed"] = True
        return result
