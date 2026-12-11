"""Optional, single-entity adoption through HA's configured Smart Home skill."""
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from .client import _require_complete_creation_inventory


async def _config(hass: Any) -> Any:
    # Reuse core parsing, validation and authentication; never export credentials.
    from homeassistant.config import async_hass_config_yaml
    from homeassistant.components.alexa import CONFIG_SCHEMA
    from homeassistant.components.alexa.smart_home import AlexaConfig
    raw = await async_hass_config_yaml(hass)
    settings = CONFIG_SCHEMA(raw).get("alexa", {}).get("smart_home")
    if not settings:
        raise HomeAssistantError("HA Alexa Smart Home configuration is required")
    config = AlexaConfig(hass, settings)
    await config.async_initialize()
    if not config.supports_auth or not config.endpoint:
        raise HomeAssistantError("HA Alexa event authentication is not configured")
    return config


async def adopt_entity(hass: Any, client: Any, request: dict, *, execute: bool) -> dict:
    from homeassistant.components.alexa.entities import ENTITY_ADAPTERS
    if (set(request) != {"type", "entity_id", "expected_name"} or request.get("type") != "adopt_ha_entity"
            or not isinstance(request.get("entity_id"), str) or not isinstance(request.get("expected_name"), str)):
        raise HomeAssistantError("Invalid targeted HA adoption request")
    entity_id, name = request["entity_id"], request["expected_name"]
    state = hass.states.get(entity_id)
    if entity_id.split(".")[0] not in ENTITY_ADAPTERS or state is None or state.state in {"unknown", "unavailable"}:
        raise HomeAssistantError("Targeted adoption requires an available, supported HA entity")
    config = await _config(hass)
    if not config.should_expose(entity_id) or config.entity_config.get(entity_id, {}).get("name") != name:
        raise HomeAssistantError("Targeted adoption does not match the configured exposure and name")
    before = await client.async_fetch_inventory()
    _require_complete_creation_inventory(before)
    matches = [e for e in before["endpoints"] if e.get("entity_id") == entity_id]
    base = {"entity_id": entity_id, "expected_name": name, "errors": [], "ok": True}
    if matches:
        if len(matches) != 1 or matches[0].get("name") != name or matches[0].get("manufacturer") != "Home Assistant":
            raise HomeAssistantError("Existing adoption is ambiguous or has a different identity")
        return {**base, "status": "SKIPPED", "reason": "already_adopted"}
    if not execute:
        return {**base, "status": "DRY_RUN"}
    from homeassistant.components.alexa.state_report import async_send_add_or_update_message
    try:
        response = await async_send_add_or_update_message(hass, config, [entity_id])
        status = response.status
        response.release()
        if status != 202:
            return {**base, "status": "ERROR", "ok": False, "http_status": status, "reason": "event_not_accepted"}
        import asyncio
        for attempt in range(4):
            if attempt:
                await asyncio.sleep(3)
            after = await client.async_fetch_inventory()
            _require_complete_creation_inventory(after)
            targets = [e for e in after["endpoints"] if e.get("entity_id") == entity_id]
            if len(targets) == 1 and targets[0].get("name") == name and targets[0].get("manufacturer") == "Home Assistant":
                new_id = targets[0]["endpoint_id"]
                old = {e["endpoint_id"]: e for e in before["endpoints"]}
                remaining = {e["endpoint_id"]: e for e in after["endpoints"] if e["endpoint_id"] != new_id}
                # Capability/availability telemetry can change; identities cannot.
                identity = lambda rows: sorted((k, e.get("name"), e.get("entity_id"), e.get("manufacturer")) for k, e in rows.items())
                if (identity(old) != identity(remaining) or before["groups"] != after["groups"]
                        or before["members"] != after["members"]):
                    break
                return {**base, "status": "EXECUTED", "postconditions_verified": True}
        return {**base, "status": "ERROR", "ok": False, "reason": "adoption_unverified_do_not_retry"}
    except Exception as err:
        return {**base, "status": "ERROR", "ok": False, "reason": "adoption_unverified_do_not_retry", "error_type": type(err).__name__}
