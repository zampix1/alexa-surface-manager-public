"""Explicit physical corrections through the existing repair-plan services."""
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from .client import normalize_group_name
from .physical_ha import build_ha_action, apply_ha_action
from .physical_mapping import build_mapping_action, apply_mapping_action
from .physical_adoption import adopt_entity

VERSION = 1
ORDER = {"remove_room_mapping": 0, "ensure_floor": 1, "set_device_area": 2, "create_alexa_group": 3, "adopt_ha_entity": 4}


async def build_physical_plan(hass: Any, client: Any, requests: Any) -> dict:
    if not isinstance(requests, list) or not 1 <= len(requests) <= 10:
        raise HomeAssistantError("physical_changes requires one to ten explicit requests")
    if any(not isinstance(r, dict) or r.get("type") not in ORDER for r in requests):
        raise HomeAssistantError("Unsupported physical correction")
    actions, targets = [], set()
    for request in sorted(requests, key=lambda r: ORDER[r["type"]]):
        kind = request["type"]
        if kind == "remove_room_mapping":
            payload = await build_mapping_action(hass, client, request)
            key = (kind, request.get("area_name"))
            if payload.get("ok") is not True:
                raise HomeAssistantError("Room mapping correction could not be verified")
        elif kind in {"ensure_floor", "set_device_area"}:
            payload = build_ha_action(hass, request)
            key = (kind, request.get("name") if kind == "ensure_floor" else request.get("entity_id"))
        elif kind == "adopt_ha_entity":
            await adopt_entity(hass, client, request, execute=False)
            payload = dict(request)
            key = (kind, request.get("entity_id"))
        else:
            if set(request) != {"type", "group_name", "scope"} or request["scope"] not in {"area", "floor"}:
                raise HomeAssistantError("Explicit group correction requires area/floor scope")
            name = request["group_name"]
            if not isinstance(name, str) or not name.strip():
                raise HomeAssistantError("Explicit group correction requires a name")
            # Uses the actual read-only client path, including complete inventory.
            preview = await client.async_create_group(name, execute=False)
            if preview.get("status") not in {"DRY_RUN", "SKIPPED"} or preview.get("errors"):
                raise HomeAssistantError("Group creation preview failed")
            payload = dict(request)
            key = (kind, normalize_group_name(name))
        if key in targets:
            raise HomeAssistantError("Duplicate physical correction target")
        targets.add(key)
        actions.append({"type": kind, "payload": payload})
    now = datetime.now(timezone.utc)
    return {"generated_at": now.isoformat(), "expires_at": (now + timedelta(minutes=15)).isoformat(),
            "physical_contract_version": VERSION, "physical_actions": actions,
            "findings": {}, "counts": {"physical_changes": len(actions), "findings_total": 0},
            "requires_explicit_sections": ["physical_changes"]}


async def apply_physical_plan(hass: Any, client: Any, plan: dict, *, execute: bool, max_actions: int) -> dict:
    actions = plan.get("physical_actions")
    if plan.get("physical_contract_version") != VERSION or not isinstance(actions, list) or not 1 <= len(actions) <= 10:
        raise HomeAssistantError("A newly generated physical correction plan is required")
    try:
        expires = datetime.fromisoformat(plan["expires_at"])
        if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise HomeAssistantError("Physical correction plan expired; regenerate it") from None
    if max_actions < len(actions):
        raise HomeAssistantError("max_actions must cover the complete physical correction plan")
    expected_order = [ORDER.get(a.get("type"), -1) for a in actions if isinstance(a, dict)]
    if len(expected_order) != len(actions) or -1 in expected_order or expected_order != sorted(expected_order):
        raise HomeAssistantError("Invalid physical correction plan order")
    groups = [normalize_group_name(a.get("payload", {}).get("group_name", ""))
              for a in actions if a["type"] == "create_alexa_group"]
    if len(groups) != len(set(groups)):
        raise HomeAssistantError("Duplicate group correction in reviewed plan")

    async def run(action: dict, write: bool) -> dict:
        kind, payload = action["type"], action.get("payload")
        if not isinstance(payload, dict):
            raise HomeAssistantError("Invalid physical correction action")
        if kind == "remove_room_mapping":
            return await apply_mapping_action(hass, client, payload, execute=write)
        if kind in {"set_device_area", "ensure_floor"}:
            return apply_ha_action(hass, payload, execute=write)
        if kind == "adopt_ha_entity":
            return await adopt_entity(hass, client, payload, execute=write)
        if (set(payload) != {"type", "group_name", "scope"} or payload.get("type") != kind
                or payload.get("scope") not in {"area", "floor"}):
            raise HomeAssistantError("Invalid explicit group correction")
        return await client.async_create_group(payload["group_name"], execute=write)

    # Validate all local preconditions before any local or remote write.
    previews = []
    for action in actions:
        result = await run(action, False)
        if result.get("status") not in {"DRY_RUN", "SKIPPED"} or result.get("errors") or result.get("status") == "SKIPPED" and result.get("ok") is not True:
            raise HomeAssistantError("Physical correction preflight failed; regenerate the plan")
        previews.append(result)
    results = []
    if execute:
        for action in actions:
            try:
                result = await run(action, True)
            except Exception as err:
                result = {"status": "ERROR", "ok": False, "error_type": type(err).__name__}
            results.append({"type": action["type"], **result})
            if result.get("ok") is not True:
                break  # Never continue or retry after an uncertain/partial result.
    else:
        results = [{"type": a["type"], **r} for a, r in zip(actions, previews)]
    failed = sum(r.get("ok") is not True and r.get("status") != "DRY_RUN" for r in results)
    return {"execute": execute, "status": "PARTIAL" if failed else "EXECUTED" if execute else "DRY_RUN",
            "counts": {"planned": len(actions), "applied": sum(r.get("status") == "EXECUTED" and r.get("ok") is True for r in results),
                       "failed": failed, "skipped": len(actions) - len(results), "results": len(results)},
            "results": results, "automatic_retry": False}
