"""HA/Matter boundary for explicitly declared composed-light control.

Only a reviewed one-power/one-feature semantic binding can execute. Matter is
optional: its implementation is imported only while resolving a Matter light.
The version-sensitive client notification adapter is isolated here.
"""
from __future__ import annotations

import asyncio
import inspect
from pathlib import Path
from typing import Any

import yaml

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .master_control import MasterController, MasterControlError
from .policy_paths import resolve_policy_path
from .report_helpers import ServiceValidationError
from .semantic_model import semantic_models_from_policy_payload

EVENT_MASTER_CONTROL = f"{DOMAIN}_master_control"

# Only fixed guidance for checks made before any command is sent. Never
# interpolate a private path, entity identifier, YAML fragment or SDK text.
_SETUP_ERRORS = {
    "semantic_policy_missing": (
        "Manca semantic_devices.yaml. Configura l'abbinamento della luce master "
        "nella cartella dati di Alexa Surface Manager prima di riprovare."
    ),
    "semantic_policy_unreadable": "Verifica i permessi di lettura di semantic_devices.yaml.",
    "invalid_semantic_policy": "Controlla il formato di semantic_devices.yaml e convalida gli abbinamenti.",
    "missing_or_ambiguous_master_binding": "Definisci un solo abbinamento per la luce master in semantic_devices.yaml.",
    "master_binding_mismatch": "Verifica che relè e luce corrispondano all'abbinamento in semantic_devices.yaml.",
    "bound_entity_not_found": "Verifica che luce master, relè e lampadina siano presenti in Home Assistant.",
    "feature_must_be_registered_matter_light": (
        "Seleziona una luce registrata con l'integrazione Matter di Home Assistant. "
        "Questo requisito vale anche per l'anteprima."
    ),
    "matter_client_unavailable": "Verifica che l'integrazione Matter e il suo server siano disponibili.",
    "unsupported_light_feature": (
        "La lampadina non dichiara la funzione richiesta. Controlla le modalità colore in Home Assistant."
    ),
    "temperature_out_of_range": "Scegli una temperatura entro i limiti in kelvin dichiarati dalla lampadina.",
}


class MasterBoundaryError(ValueError):
    """Fixed, public-safe boundary code; SDK exceptions never use this type."""


def declared_light_features(attrs: dict[str, Any]) -> set[str] | None:
    """Only rule out commands when HA provides an unambiguous set of modes."""
    raw = attrs.get("supported_color_modes")
    if not isinstance(raw, (list, tuple, set, frozenset)) or not raw:
        return None
    modes = {str(mode).strip().casefold() for mode in raw}
    color = {"hs", "xy", "rgb", "rgbw", "rgbww"}
    if modes - color - {"onoff", "brightness", "white", "color_temp"}:
        return None
    features = set()
    if modes - {"onoff"}:
        features.add("brightness")
    if "color_temp" in modes:
        features.add("color_temperature")
    if modes & color:
        features.add("color")
    return features


def _check_light_capabilities(attrs: dict[str, Any], required: set[str], kelvin: int | None) -> None:
    available = declared_light_features(attrs)
    if available is not None and required - available:
        raise MasterBoundaryError("unsupported_light_feature")
    if kelvin is None:
        return
    # Allow the same rounding margin as the mired-to-kelvin readback.
    low, high = attrs.get("min_color_temp_kelvin"), attrs.get("max_color_temp_kelvin")
    tolerance = max(50, kelvin // 100)
    if ((type(low) is int and low > 0 and kelvin < low - tolerance)
            or (type(high) is int and high > 0 and kelvin > high + tolerance)):
        raise MasterBoundaryError("temperature_out_of_range")


def color_read_paths(modes: set[str]) -> tuple[str, ...]:
    paths = ["768/8"]
    if "color_temp" in modes:
        paths.append("768/7")
    if "hs" in modes:
        paths.extend(("768/0", "768/1"))
    if "xy" in modes:
        paths.extend(("768/3", "768/4"))
    if len(paths) == 1:
        raise MasterBoundaryError("unsupported_matter_color_modes")
    return tuple(paths)


def declared_binding(payload: Any, master: str, power: str, feature: str) -> dict[str, Any]:
    """Reject missing/duplicate master declarations and broadened bindings."""
    if not isinstance(payload, dict):
        raise MasterBoundaryError("invalid_semantic_policy")
    models, errors = semantic_models_from_policy_payload(payload, source_path="semantic policy")
    if errors:
        raise MasterBoundaryError("invalid_semantic_policy")
    matches = [m for m in models if m["master_entity"] == master]
    if len(matches) != 1:
        raise MasterBoundaryError("missing_or_ambiguous_master_binding")
    model = matches[0]
    if model["power_entities"] != [power] or model["feature_entities"] != [feature]:
        raise MasterBoundaryError("master_binding_mismatch")
    if len({master, power, feature}) != 3:
        raise MasterBoundaryError("recursive_master_binding")
    return model


def validate_read_snapshot(values: Any, paths: list[str]) -> dict[str, Any]:
    """A complete, correctly typed actual-device read is required before publishing."""
    if not isinstance(values, dict) or any(p not in values for p in paths):
        raise MasterBoundaryError("incomplete_matter_read")
    result = {p: values[p] for p in paths}
    for path, value in result.items():
        suffix = "/".join(path.split("/")[1:])
        if suffix == "6/0":
            if not isinstance(value, bool):
                raise MasterBoundaryError("invalid_matter_power")
        elif suffix in {"8/0", "768/0", "768/1"}:
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 254:
                raise MasterBoundaryError("invalid_matter_level_or_color")
        elif suffix in {"768/3", "768/4"}:
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 65535:
                raise MasterBoundaryError("invalid_matter_xy")
        elif suffix == "768/8":
            if isinstance(value, bool) or not isinstance(value, int) or value not in {0, 1, 2}:
                raise MasterBoundaryError("invalid_matter_color_mode")
            endpoint = path.split("/", 1)[0]
            active = {0: (0, 1), 1: (3, 4), 2: (7,)}[value]
            if any(result.get(f"{endpoint}/768/{attribute}") is None for attribute in active):
                raise MasterBoundaryError("incomplete_matter_read")
        elif suffix == "768/7":
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 65279):
                raise MasterBoundaryError("invalid_matter_temperature")
    return result


def publish_read_snapshot(client: Any, node: Any, values: dict[str, Any], event_type: Any) -> None:
    """Update the entire real snapshot before any HA endpoint callback can run."""
    if not callable(getattr(node, "update_attribute", None)) or not callable(getattr(client, "_signal_event", None)):
        raise MasterBoundaryError("unsupported_matter_client_notifications")
    for path, value in values.items():
        node.update_attribute(path, value)
    for path, value in values.items():
        client._signal_event(event_type, data=value, node_id=node.node_id, attribute_path=path)


class HAMasterPort:
    """Resolve identities once for one service invocation, with no inferred selectors."""

    def __init__(self, hass: Any, context: Any, feature_entity: str) -> None:
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(hass)
        entity = registry.async_get(feature_entity)
        if entity is None or entity.platform != "matter" or not entity.config_entry_id or not entity.device_id:
            raise MasterBoundaryError("feature_must_be_registered_matter_light")
        try:
            from homeassistant.components.matter.helpers import get_device_id, node_from_ha_device_id
            from matter_server.common.models import EventType
        except ImportError:
            raise MasterBoundaryError("matter_client_unavailable") from None
        entry = hass.config_entries.async_get_entry(entity.config_entry_id)
        runtime = getattr(entry, "runtime_data", None)
        adapter = getattr(runtime, "adapter", None)
        client = getattr(adapter, "matter_client", None)
        if getattr(client, "server_info", None) is None or not callable(getattr(client, "read_attribute", None)):
            raise MasterBoundaryError("matter_client_unavailable")
        node = node_from_ha_device_id(hass, entity.device_id)
        if node is None or client.get_node(node.node_id) is not node:
            raise MasterBoundaryError("matter_node_identity_mismatch")
        candidates = [endpoint for endpoint in node.endpoints.values()
                      if entity.unique_id == f"{get_device_id(client.server_info, endpoint)}-{endpoint.endpoint_id}-MatterLight-6-0"]
        if len(candidates) != 1:
            raise MasterBoundaryError("matter_endpoint_identity_mismatch")
        signal = getattr(client, "_signal_event", None)
        if not callable(signal) or not callable(getattr(node, "update_attribute", None)):
            raise MasterBoundaryError("unsupported_matter_client_notifications")
        signature = inspect.signature(signal)
        if not {"event", "data", "node_id", "attribute_path"} <= set(signature.parameters):
            raise MasterBoundaryError("unsupported_matter_client_notifications")
        self.hass = hass
        self.context = context
        self.feature = feature_entity
        self.client = client
        self.node = node
        self.endpoint = candidates[0].endpoint_id
        self.event_type = EventType.ATTRIBUTE_UPDATED

    def state(self, entity_id: str) -> dict[str, Any]:
        state = self.hass.states.get(entity_id)
        return {"state": state.state, "attributes": dict(state.attributes)} if state else {"state": "unknown", "attributes": {}}

    async def call(self, domain: str, service: str, data: dict[str, Any]) -> None:
        await self.hass.services.async_call(domain, service, data, blocking=True, context=self.context)

    async def read(self, feature_entity: str, kind: str) -> dict[str, Any]:
        if feature_entity != self.feature:
            raise MasterBoundaryError("matter_feature_identity_mismatch")
        modes = set(self.state(feature_entity)["attributes"].get("supported_color_modes") or [])
        suffixes = color_read_paths(modes) if kind == "color" else {"ready": ("6/0",), "level": ("6/0", "8/0")}.get(kind)
        if suffixes is None:
            raise MasterBoundaryError("unknown_matter_read_kind")
        paths = [f"{self.endpoint}/{suffix}" for suffix in suffixes]
        values = await self.client.read_attribute(self.node.node_id, paths)
        if self.client.get_node(self.node.node_id) is not self.node:
            raise MasterBoundaryError("matter_node_changed_during_read")
        checked = validate_read_snapshot(values, paths)
        publish_read_snapshot(self.client, self.node, checked, self.event_type)
        # Signal callbacks run through the client's normal scheduling path.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        if not self.node.available:
            raise MasterBoundaryError("matter_node_not_available_after_read")
        return checked


async def _binding_from_policy(hass: Any, data: dict[str, Any]) -> dict[str, Any]:
    root = Path(hass.config.config_dir).resolve()
    path = (root / resolve_policy_path(hass, None, "semantic_devices.yaml")).resolve()
    if not path.is_relative_to(root):
        raise MasterBoundaryError("semantic_policy_outside_config")

    def read() -> Any:
        try:
            return yaml.safe_load(path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            raise MasterBoundaryError("semantic_policy_missing") from None
        except OSError:
            raise MasterBoundaryError("semantic_policy_unreadable") from None
        except (UnicodeError, yaml.YAMLError):
            raise MasterBoundaryError("invalid_semantic_policy") from None

    payload = await hass.async_add_executor_job(read)
    return declared_binding(payload, data["master_entity"], data["power_entity"], data["feature_entity"])


async def handle_control_master_light(hass: Any, call: Any) -> None:
    """Closed runtime service; dry-run by default and never a panel action."""
    data = dict(call.data)
    master = data["master_entity"]
    summary = {"master_entity": master, "operation": data["operation"], "execute": bool(data.get("execute"))}
    try:
        if data.get("execute") and not data.get("confirm"):
            raise MasterBoundaryError("execute_confirmation_required")
        if not master.startswith("light.") or not data["feature_entity"].startswith("light.") or data["power_entity"].split(".", 1)[0] not in {"switch", "light"}:
            raise MasterBoundaryError("invalid_master_entity_domains")
        registry_model = await _binding_from_policy(hass, data)
        for entity_id in (master, data["power_entity"], data["feature_entity"]):
            if hass.states.get(entity_id) is None:
                raise MasterBoundaryError("bound_entity_not_found")
        payload = {key: data[key] for key in ("brightness", "color_temp_kelvin", "hs_color", "rgb_color") if data.get(key) is not None}
        if sum(key in payload for key in ("color_temp_kelvin", "hs_color", "rgb_color")) > 1:
            raise MasterBoundaryError("conflicting_color_parameters")
        required_features = set()
        if "brightness" in payload:
            required_features.add("brightness")
        if "color_temp_kelvin" in payload:
            required_features.add("color_temperature")
        if "hs_color" in payload or "rgb_color" in payload:
            required_features.add("color")
        if not required_features <= set(registry_model["supported_features"]):
            raise MasterBoundaryError("feature_not_declared_in_binding")
        if data["operation"] == "turn_off" and payload:
            raise MasterBoundaryError("turn_off_does_not_accept_light_parameters")
        port = HAMasterPort(hass, call.context, data["feature_entity"])
        if required_features:
            attrs = dict(hass.states.get(data["feature_entity"]).attributes)
            _check_light_capabilities(attrs, required_features, payload.get("color_temp_kelvin"))
        if not data.get("execute"):
            hass.bus.async_fire(EVENT_MASTER_CONTROL, {**summary, "status": "preview", "binding_verified": True})
            return
        state = hass.data.setdefault(DOMAIN, {})
        controller = state.setdefault("master_controller", MasterController())
        outcome = await controller.control(master, data["power_entity"], data["feature_entity"], data["operation"], payload, port)
        state.setdefault("last_master_outcomes", {})[master] = outcome
        hass.bus.async_fire(EVENT_MASTER_CONTROL, {**summary, **outcome})
    except Exception as exc:
        code = exc.code if isinstance(exc, MasterControlError) else str(exc) if isinstance(exc, MasterBoundaryError) else type(exc).__name__
        # ValueError messages in this boundary are fixed internal codes, but
        # SDK errors can include private identifiers: expose only their class.
        if not isinstance(code, str) or not code.replace("_", "").isalnum():
            code = type(exc).__name__
        if isinstance(exc, MasterBoundaryError) and code in _SETUP_ERRORS:
            message = _SETUP_ERRORS[code]
            hass.bus.async_fire(EVENT_MASTER_CONTROL, {**summary, "status": "failed", "error": code, "message": message})
            raise ServiceValidationError(message) from None
        hass.bus.async_fire(EVENT_MASTER_CONTROL, {**summary, "status": "failed", "error": code})
        raise HomeAssistantError(f"Master light control failed: {code}") from exc
