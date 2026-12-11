"""AlexaSurfaceManager rollback-generation helpers (M4E extraction).

Pure, closed cluster moved verbatim from __init__.py. Generation only: builds
rollback action descriptors. No hass/client/Alexa, no writes, no confirm/execute
gate, no source_hash. Rollback execution stays in __init__.py.
"""

from __future__ import annotations

from typing import Any

from .const import (
    SERVICE_ADD_ENDPOINT_TO_GROUP,
    SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
    SERVICE_RENAME_ENDPOINT,
    SERVICE_RENAME_GROUP,
)


def _clean_action_data(data: dict[str, Any], *, keep_none: set[str] | None = None) -> dict[str, Any]:
    keep_none = keep_none or set()
    return {
        key: value
        for key, value in data.items()
        if value != "" and (value is not None or key in keep_none)
    }


def _endpoint_selector_for_rollback(data: dict[str, Any], endpoint: dict[str, Any]) -> dict[str, Any]:
    selector = {
        "endpoint_id": data.get("endpoint_id"),
        "entity_id": data.get("entity_id") or endpoint.get("entity_id"),
        "manufacturer": data.get("manufacturer") or endpoint.get("manufacturer"),
    }
    return _clean_action_data(selector)


def _group_selector_for_rollback(data: dict[str, Any], fallback_name: Any = None) -> dict[str, Any]:
    selector = {
        "group_id": data.get("group_id"),
        "group_name": data.get("group_name") or fallback_name,
    }
    return _clean_action_data(selector)


def _rollback_action_for_plan_action(
    section: str,
    row: dict[str, Any],
    service: str,
    data: dict[str, Any],
) -> dict[str, Any] | None:
    endpoint = row.get("endpoint") if isinstance(row.get("endpoint"), dict) else {}

    if service == SERVICE_RENAME_ENDPOINT:
        current_name = data.get("expected_current_name") or endpoint.get("name")
        new_name = data.get("new_name")
        if not current_name or not new_name:
            return None
        rollback_data = _endpoint_selector_for_rollback(data, endpoint)
        rollback_data["expected_current_name"] = new_name
        rollback_data["new_name"] = current_name
        return {"service": SERVICE_RENAME_ENDPOINT, "data": rollback_data}

    if service == SERVICE_RENAME_GROUP:
        current_name = data.get("expected_current_name") or data.get("group_name") or row.get("name")
        new_name = data.get("new_name")
        if not current_name or not new_name:
            return None
        rollback_data = _clean_action_data({"group_id": data.get("group_id"), "group_name": new_name})
        rollback_data["expected_current_name"] = new_name
        rollback_data["new_name"] = current_name
        return {"service": SERVICE_RENAME_GROUP, "data": rollback_data}

    if service in {SERVICE_ADD_ENDPOINT_TO_GROUP, SERVICE_REMOVE_ENDPOINT_FROM_GROUP}:
        rollback_service = (
            SERVICE_REMOVE_ENDPOINT_FROM_GROUP
            if service == SERVICE_ADD_ENDPOINT_TO_GROUP
            else SERVICE_ADD_ENDPOINT_TO_GROUP
        )
        rollback_data = {
            **_group_selector_for_rollback(data),
            **_endpoint_selector_for_rollback(data, endpoint),
        }
        return {"service": rollback_service, "data": rollback_data} if rollback_data else None

    if service == "config/entity_registry/update":
        entity_id = data.get("entity_id") or row.get("entity_id")
        if not entity_id:
            return None
        current_area = row.get("current_ha_area")
        previous_area_id = current_area.get("area_id") if isinstance(current_area, dict) else None
        return {
            "service": "config/entity_registry/update",
            "data": {"entity_id": entity_id, "area_id": previous_area_id},
        }

    return None
