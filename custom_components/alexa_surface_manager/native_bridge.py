"""Pure native Alexa Smart Home planning helpers."""

from __future__ import annotations

from collections import defaultdict
import copy
from typing import Any

NATIVE_DIRECTIVES_BY_INTERFACE = {
    "Alexa.PowerController": ("TurnOn", "TurnOff"),
    "Alexa.BrightnessController": ("SetBrightness", "AdjustBrightness"),
    "Alexa.ColorController": ("SetColor",),
    "Alexa.ColorTemperatureController": (
        "SetColorTemperature",
        "IncreaseColorTemperature",
        "DecreaseColorTemperature",
    ),
    "Alexa.RangeController": ("SetRangeValue", "AdjustRangeValue"),
    "Alexa.ThermostatController": ("SetTargetTemperature", "SetThermostatMode"),
    "Alexa.LockController": ("Lock", "Unlock"),
    "Alexa.SceneController": ("Activate",),
}

NATIVE_STATE_PROPERTIES_BY_INTERFACE = {
    "Alexa.PowerController": ("powerState",),
    "Alexa.BrightnessController": ("brightness",),
    "Alexa.ColorController": ("color",),
    "Alexa.ColorTemperatureController": ("colorTemperatureInKelvin",),
    "Alexa.RangeController": ("rangeValue",),
    "Alexa.ThermostatController": ("targetSetpoint", "thermostatMode"),
    "Alexa.LockController": ("lockState",),
    "Alexa.ContactSensor": ("detectionState",),
    "Alexa.MotionSensor": ("detectionState",),
    "Alexa.TemperatureSensor": ("temperature",),
    "Alexa.EndpointHealth": ("connectivity",),
}

NATIVE_UNAVAILABLE_STATES = {"unknown", "unavailable"}

NATIVE_DIRECTIVE_PAYLOAD_FIELDS = {
    "brightness",
    "brightnessDelta",
    "color",
    "colorTemperatureInKelvin",
    "rangeValue",
    "rangeValueDelta",
    "targetSetpoint",
    "thermostatMode",
}

NATIVE_NESTED_PAYLOAD_FIELDS = {
    "color": ("hue", "saturation"),
    "targetSetpoint": ("value",),
    "thermostatMode": ("value",),
}

NATIVE_CURRENT_STATE_ALIASES = {
    "brightness": ("Alexa.BrightnessController", "brightness", ""),
    "color_temp_kelvin": ("Alexa.ColorTemperatureController", "colorTemperatureInKelvin", ""),
    "power_state": ("Alexa.PowerController", "powerState", ""),
}

NATIVE_CURRENT_VALUE_LIMITS = {
    "brightness": (0, 100),
    "color_temp_kelvin": (1000, 10000),
}

NATIVE_DEFAULT_ALEXA_CATEGORY_BY_DOMAIN = {
    "binary_sensor": "CONTACT_SENSOR",
    "climate": "THERMOSTAT",
    "cover": "INTERIOR_BLIND",
    "fan": "FAN",
    "input_boolean": "SWITCH",
    "light": "LIGHT",
    "lock": "SMARTLOCK",
    "person": "CONTACT_SENSOR",
    "scene": "SCENE_TRIGGER",
    "script": "SCENE_TRIGGER",
    "sensor": "OTHER",
    "switch": "SWITCH",
}


def entity_domain(entity_id: Any) -> str:
    text = str(entity_id or "")
    return text.split(".", 1)[0] if "." in text else ""


def native_supported_color_modes(attrs: dict[str, Any]) -> set[str]:
    raw_modes = attrs.get("supported_color_modes") or []
    if isinstance(raw_modes, str):
        raw_modes = [raw_modes]
    return {str(mode).strip().casefold() for mode in raw_modes if str(mode).strip()}


def native_yaml_string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if str(item)]
    return []


def native_title_from_slug(value: str) -> str:
    text = value.replace("_", " ").replace("-", " ").replace(".", " ")
    return " ".join(part.capitalize() for part in text.split() if part)


def native_smart_home_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    smart_home = payload.get("smart_home") if isinstance(payload, dict) else None
    if isinstance(smart_home, dict):
        return smart_home
    alexa = payload.get("alexa") if isinstance(payload, dict) else None
    if isinstance(alexa, dict):
        smart_home = alexa.get("smart_home")
        if isinstance(smart_home, dict):
            return smart_home
    return {}


def native_entity_config_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    smart_home = native_smart_home_from_payload(payload)
    entity_config = smart_home.get("entity_config") if isinstance(smart_home, dict) else None
    return entity_config if isinstance(entity_config, dict) else {}


def native_filter_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    smart_home = native_smart_home_from_payload(payload)
    filter_config = smart_home.get("filter") if isinstance(smart_home, dict) else None
    return filter_config if isinstance(filter_config, dict) else {}


def native_filter_entities_from_payload(payload: dict[str, Any], key: str) -> set[str]:
    return {str(entity_id) for entity_id in native_yaml_string_list(native_filter_from_payload(payload).get(key))}


def native_state_payload_index(states: Any) -> dict[str, dict[str, Any]]:
    if isinstance(states, dict):
        items = states.items()
    elif isinstance(states, (list, tuple, set)):
        items = []
        indexed: dict[str, dict[str, Any]] = {}
        for item in states:
            if isinstance(item, dict):
                entity_id = str(item.get("entity_id") or "")
                if entity_id:
                    indexed[entity_id] = {
                        "state": item.get("state"),
                        "attributes": item.get("attributes") if isinstance(item.get("attributes"), dict) else {},
                    }
        return indexed
    else:
        return {}

    indexed = {}
    for entity_id, payload in items:
        if isinstance(payload, dict):
            indexed[str(entity_id)] = {
                "state": payload.get("state"),
                "attributes": payload.get("attributes") if isinstance(payload.get("attributes"), dict) else {},
            }
    return indexed


def native_discovery_capability(interface: str, *, supported: list[str] | None = None, instance: str = "") -> dict[str, Any]:
    capability: dict[str, Any] = {
        "type": "AlexaInterface",
        "interface": interface,
        "version": "3",
    }
    if instance:
        capability["instance"] = instance
    if supported:
        capability["properties"] = {
            "supported": [{"name": name} for name in supported],
            "proactivelyReported": False,
            "retrievable": True,
        }
    return capability


def native_light_features(attrs: dict[str, Any]) -> set[str]:
    modes = native_supported_color_modes(attrs)
    features: set[str] = set()
    if attrs.get("brightness") is not None or modes - {"onoff", "unknown"}:
        features.add("brightness")
    if attrs.get("color_temp") is not None or attrs.get("color_temp_kelvin") is not None or "color_temp" in modes:
        features.add("color_temperature")
    if attrs.get("hs_color") is not None or attrs.get("rgb_color") is not None or modes & {"hs", "rgb", "rgbw", "rgbww", "xy"}:
        features.add("color")
    return features


def native_discovery_capabilities(entity_id: str, attrs: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    domain = entity_domain(entity_id)
    capabilities = [native_discovery_capability("Alexa")]
    warnings: list[str] = []

    if domain in {"light", "switch", "input_boolean", "fan"}:
        capabilities.append(native_discovery_capability("Alexa.PowerController", supported=["powerState"]))
        if domain == "light":
            features = native_light_features(attrs)
            if "brightness" in features:
                capabilities.append(native_discovery_capability("Alexa.BrightnessController", supported=["brightness"]))
            if "color_temperature" in features:
                capabilities.append(native_discovery_capability("Alexa.ColorTemperatureController", supported=["colorTemperatureInKelvin"]))
            if "color" in features:
                capabilities.append(native_discovery_capability("Alexa.ColorController", supported=["color"]))
        if domain == "fan":
            capabilities.append(native_discovery_capability("Alexa.RangeController", supported=["rangeValue"], instance="Fan.Speed"))
    elif domain == "cover":
        capabilities.append(native_discovery_capability("Alexa.RangeController", supported=["rangeValue"], instance="Blind.Lift"))
    elif domain == "climate":
        capabilities.append(
            native_discovery_capability(
                "Alexa.ThermostatController",
                supported=["targetSetpoint", "thermostatMode"],
            )
        )
    elif domain == "lock":
        capabilities.append(native_discovery_capability("Alexa.LockController", supported=["lockState"]))
    elif domain == "binary_sensor":
        device_class = str(attrs.get("device_class") or "").casefold()
        if device_class in {"door", "garage_door", "opening", "window"}:
            capabilities.append(native_discovery_capability("Alexa.ContactSensor", supported=["detectionState"]))
        elif device_class in {"motion", "occupancy", "presence"}:
            capabilities.append(native_discovery_capability("Alexa.MotionSensor", supported=["detectionState"]))
        else:
            warnings.append("unsupported_binary_sensor_device_class")
    elif domain == "sensor":
        device_class = str(attrs.get("device_class") or "").casefold()
        if device_class == "temperature":
            capabilities.append(native_discovery_capability("Alexa.TemperatureSensor", supported=["temperature"]))
        else:
            warnings.append("unsupported_sensor_device_class")
    elif domain in {"scene", "script"}:
        capabilities.append(native_discovery_capability("Alexa.SceneController"))
    else:
        warnings.append("unsupported_domain_for_native_preview")

    capabilities.append(native_discovery_capability("Alexa.EndpointHealth", supported=["connectivity"]))
    return capabilities, warnings


def native_discovery_preview_report(
    yaml_payload: dict[str, Any],
    states: Any,
    *,
    yaml_path: str,
) -> dict[str, Any]:
    include_entities = native_filter_entities_from_payload(yaml_payload, "include_entities")
    exclude_entities = native_filter_entities_from_payload(yaml_payload, "exclude_entities")
    filter_config = native_filter_from_payload(yaml_payload)
    include_domains = {str(item) for item in native_yaml_string_list(filter_config.get("include_domains"))}
    exclude_domains = {str(item) for item in native_yaml_string_list(filter_config.get("exclude_domains"))}
    entity_config = native_entity_config_from_payload(yaml_payload)
    state_index = native_state_payload_index(states)
    candidate_entities: set[str] = set(include_entities)
    source_by_entity = {entity_id: "include_entities" for entity_id in candidate_entities}

    if include_domains:
        for entity_id in state_index:
            domain = entity_domain(entity_id)
            if domain in include_domains and domain not in exclude_domains and entity_id not in exclude_entities:
                candidate_entities.add(entity_id)
                source_by_entity.setdefault(entity_id, "include_domains")

    rows: list[dict[str, Any]] = []
    endpoints: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    if not candidate_entities and not include_domains:
        rows.append(
            {
                "status": "blocked",
                "reason": "no_include_entities_or_include_domains",
                "entity_id": "",
                "source": "",
                "warnings": ["native_preview_has_no_candidate_entities"],
            }
        )
        counts["blocked"] += 1

    for entity_id in sorted(candidate_entities, key=str.casefold):
        domain = entity_domain(entity_id)
        source = source_by_entity.get(entity_id)
        if entity_id in exclude_entities or (source != "include_entities" and domain in exclude_domains):
            rows.append(
                {
                    "status": "skipped",
                    "reason": "excluded_by_alexa_yaml_filter",
                    "entity_id": entity_id,
                    "source": source,
                    "warnings": [],
                }
            )
            counts["skipped"] += 1
            continue

        state_payload = state_index.get(entity_id)
        attrs = state_payload.get("attributes", {}) if isinstance(state_payload, dict) else {}
        config = entity_config.get(entity_id) if isinstance(entity_config.get(entity_id), dict) else {}
        friendly_name = str(
            config.get("name")
            or attrs.get("friendly_name")
            or native_title_from_slug(entity_id.split(".", 1)[-1])
        )
        display_categories = native_yaml_string_list(config.get("display_categories"))
        display_category = str((display_categories or [NATIVE_DEFAULT_ALEXA_CATEGORY_BY_DOMAIN.get(domain, "OTHER")])[0]).upper()
        if state_payload is None:
            rows.append(
                {
                    "status": "blocked",
                    "reason": "entity_not_in_state_machine",
                    "entity_id": entity_id,
                    "name": friendly_name,
                    "domain": domain,
                    "source": source,
                    "display_category": display_category,
                    "warnings": ["missing_ha_state"],
                }
            )
            counts["blocked"] += 1
            continue

        capabilities, warnings = native_discovery_capabilities(entity_id, attrs)
        status = "ready" if not warnings else "review"
        endpoint = {
            "endpointId": f"ha:{entity_id}",
            "manufacturerName": "Home Assistant",
            "friendlyName": friendly_name,
            "description": str(config.get("description") or f"{entity_id} via Home Assistant native preview"),
            "displayCategories": [display_category],
            "cookie": {"entity_id": entity_id, "domain": domain},
            "capabilities": capabilities,
        }
        endpoints.append(endpoint)
        rows.append(
            {
                "status": status,
                "reason": "native_discovery_endpoint_preview",
                "entity_id": entity_id,
                "name": friendly_name,
                "domain": domain,
                "source": source,
                "display_category": display_category,
                "capabilities": [capability.get("interface") for capability in capabilities],
                "warnings": warnings,
                "endpoint": endpoint,
            }
        )
        counts[status] += 1
        counts["capabilities"] += len(capabilities)

    counts["rows"] = len(rows)
    counts["endpoints"] = len(endpoints)
    counts["warnings"] = sum(len(row.get("warnings") or []) for row in rows)
    return {
        "source_yaml_path": yaml_path,
        "counts": dict(counts),
        "rows": rows,
        "event": {
            "event": {
                "header": {
                    "namespace": "Alexa.Discovery",
                    "name": "Discover.Response",
                    "payloadVersion": "3",
                    "messageId": "alexa-surface-manager-preview",
                },
                "payload": {"endpoints": endpoints},
            }
        },
    }


def native_state_value_from_ha_payload(
    state_value: Any,
    attrs: dict[str, Any],
    interface: str,
    property_name: str,
    instance: str = "",
) -> tuple[str, Any, str]:
    if interface == "Alexa.EndpointHealth":
        unavailable = state_value is None or str(state_value).casefold() in NATIVE_UNAVAILABLE_STATES
        return "ready", {"value": "UNREACHABLE" if unavailable else "OK"}, ""
    if state_value is None:
        return "blocked", None, "state_not_found"
    state_text = str(state_value)
    if state_text.casefold() in NATIVE_UNAVAILABLE_STATES:
        return "blocked", None, "state_unavailable"

    if interface == "Alexa.PowerController" and property_name == "powerState":
        return "ready", "ON" if state_text == "on" else "OFF", ""
    if interface == "Alexa.BrightnessController" and property_name == "brightness":
        brightness = attrs.get("brightness")
        if brightness is None:
            if state_text == "off":
                return "ready", 0, ""
            return "error", None, "brightness_missing"
        return "ready", max(0, min(100, round((float(brightness) / 255) * 100))), ""
    if interface == "Alexa.ColorController" and property_name == "color":
        hs_color = attrs.get("hs_color")
        if not isinstance(hs_color, (list, tuple)) or len(hs_color) < 2:
            if state_text == "off":
                return "warning", None, "color_missing_while_off"
            if native_supported_color_modes(attrs) & {"hs", "rgb", "rgbw", "rgbww", "xy"}:
                return "warning", None, "color_inactive_in_current_mode"
            return "error", None, "color_missing"
        brightness = attrs.get("brightness", 255)
        return "ready", {
            "hue": float(hs_color[0]),
            "saturation": max(0, min(1, float(hs_color[1]) / 100)),
            "brightness": max(0, min(1, float(brightness) / 255)),
        }, ""
    if interface == "Alexa.ColorTemperatureController" and property_name == "colorTemperatureInKelvin":
        kelvin = attrs.get("color_temp_kelvin")
        if kelvin is None and attrs.get("color_temp"):
            kelvin = round(1000000 / float(attrs["color_temp"]))
        if kelvin is None:
            if state_text == "off":
                return "warning", None, "color_temperature_missing_while_off"
            if "color_temp" in native_supported_color_modes(attrs) and attrs.get("color_mode") != "color_temp":
                return "warning", None, "color_temperature_inactive_in_current_mode"
            return "error", None, "color_temperature_missing"
        return "ready", int(kelvin), ""
    if interface == "Alexa.RangeController" and property_name == "rangeValue":
        if instance == "Fan.Speed":
            value = attrs.get("percentage")
            if value is None:
                return "error", None, "fan_percentage_missing"
            return "ready", int(value), ""
        if instance == "Blind.Lift":
            value = attrs.get("current_position")
            if value is None:
                return "error", None, "cover_position_missing"
            return "ready", int(value), ""
        return "error", None, "unsupported_range_instance"
    if interface == "Alexa.ThermostatController" and property_name == "targetSetpoint":
        value = attrs.get("temperature")
        if value is None:
            return "error", None, "target_temperature_missing"
        return "ready", {"value": float(value), "scale": "CELSIUS"}, ""
    if interface == "Alexa.ThermostatController" and property_name == "thermostatMode":
        modes = {"heat": "HEAT", "cool": "COOL", "auto": "AUTO", "off": "OFF", "heat_cool": "AUTO"}
        return "ready", modes.get(state_text.casefold(), state_text.upper()), ""
    if interface == "Alexa.LockController" and property_name == "lockState":
        if state_text == "locked":
            return "ready", "LOCKED", ""
        if state_text == "unlocked":
            return "ready", "UNLOCKED", ""
        return "ready", "JAMMED", ""
    if interface in {"Alexa.ContactSensor", "Alexa.MotionSensor"} and property_name == "detectionState":
        return "ready", "DETECTED" if state_text == "on" else "NOT_DETECTED", ""
    if interface == "Alexa.TemperatureSensor" and property_name == "temperature":
        try:
            return "ready", {"value": float(state_text), "scale": "CELSIUS"}, ""
        except ValueError:
            return "error", None, "temperature_state_not_numeric"
    return "error", None, "unsupported_state_property"


def native_state_report_preview(preview_report: dict[str, Any], states: Any) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    state_index = native_state_payload_index(states)

    for preview_row in preview_report.get("rows") or []:
        if not isinstance(preview_row, dict):
            continue
        endpoint = preview_row.get("endpoint") if isinstance(preview_row.get("endpoint"), dict) else {}
        cookie = endpoint.get("cookie") if isinstance(endpoint.get("cookie"), dict) else {}
        entity_id = str(preview_row.get("entity_id") or cookie.get("entity_id") or "")
        domain = str(preview_row.get("domain") or cookie.get("domain") or entity_domain(entity_id))
        state_payload = state_index.get(entity_id) if entity_id else None
        attrs = state_payload.get("attributes", {}) if isinstance(state_payload, dict) else {}
        state_value = state_payload.get("state") if isinstance(state_payload, dict) else None
        if preview_row.get("status") == "blocked":
            rows.append(
                {
                    "status": "blocked",
                    "reason": preview_row.get("reason") or "native_preview_blocked",
                    "entity_id": entity_id,
                    "domain": domain,
                    "name": preview_row.get("name") or endpoint.get("friendlyName") or entity_id,
                }
            )
            counts["blocked"] += 1
            continue
        for capability in endpoint.get("capabilities") or []:
            if not isinstance(capability, dict):
                continue
            interface = str(capability.get("interface") or "")
            instance = str(capability.get("instance") or "")
            properties = capability.get("properties") if isinstance(capability.get("properties"), dict) else {}
            supported = [
                str(item.get("name") or "")
                for item in properties.get("supported") or []
                if isinstance(item, dict) and item.get("name")
            ] or list(NATIVE_STATE_PROPERTIES_BY_INTERFACE.get(interface, ()))
            for property_name in supported:
                status, value, reason = native_state_value_from_ha_payload(
                    state_value,
                    attrs,
                    interface,
                    property_name,
                    instance,
                )
                row = {
                    "status": status,
                    "reason": reason,
                    "entity_id": entity_id,
                    "domain": domain,
                    "name": preview_row.get("name") or endpoint.get("friendlyName") or entity_id,
                    "endpoint_id": endpoint.get("endpointId"),
                    "interface": interface,
                    "instance": instance or None,
                    "property": property_name,
                    "value": value,
                    "ha_state": state_value,
                }
                rows.append(row)
                counts[status] += 1

    counts["rows"] = len(rows)
    counts["properties"] = sum(1 for row in rows if row.get("interface"))
    for status_key in ("ready", "warning", "blocked", "error"):
        counts.setdefault(status_key, 0)
    report_status = (
        "error"
        if counts.get("error")
        else "blocked"
        if counts.get("blocked")
        else "warning"
        if counts.get("warning")
        else "ready"
        if rows
        else "empty"
    )
    return {
        "status": report_status,
        "source_preview_path": preview_report.get("path"),
        "source_yaml_path": preview_report.get("source_yaml_path"),
        "counts": dict(counts),
        "state_rows": sorted(
            rows,
            key=lambda row: (
                str(row.get("status") or ""),
                str(row.get("entity_id") or ""),
                str(row.get("interface") or ""),
            ),
        ),
        "rows": rows,
    }


def native_handler_name(interface: str, directive: str) -> str:
    namespace = interface.removeprefix("Alexa.").replace("Controller", "").replace("Sensor", "")
    token = "".join(part[:1].upper() + part[1:] for part in directive.replace("_", " ").split())
    return f"handle_{namespace[:1].lower()}{namespace[1:]}_{token[:1].lower()}{token[1:]}"


def native_directive_service_template(domain: str, interface: str, directive: str, instance: str) -> tuple[str, dict[str, Any], list[str]]:
    if interface == "Alexa.PowerController":
        if domain in {"light", "switch", "fan", "input_boolean"}:
            return f"{domain}.turn_on" if directive == "TurnOn" else f"{domain}.turn_off", {}, []
        return "", {}, ["domain_power_mapping"]
    if interface == "Alexa.BrightnessController" and domain == "light":
        if directive == "SetBrightness":
            return "light.turn_on", {"brightness_pct": "{{ payload.brightness }}"}, ["brightness"]
        return "light.turn_on", {"brightness_step_pct": "{{ payload.brightnessDelta }}"}, ["brightnessDelta"]
    if interface == "Alexa.ColorController" and domain == "light":
        return "light.turn_on", {"hs_color": ["{{ payload.color.hue }}", "{{ payload.color.saturation }}"]}, ["color"]
    if interface == "Alexa.ColorTemperatureController" and domain == "light":
        if directive == "SetColorTemperature":
            return "light.turn_on", {"color_temp_kelvin": "{{ payload.colorTemperatureInKelvin }}"}, ["colorTemperatureInKelvin"]
        step_sign = "+" if directive == "IncreaseColorTemperature" else "-"
        return "light.turn_on", {"color_temp_kelvin": f"{{{{ current.color_temp_kelvin {step_sign} 500 }}}}"}, ["current_color_temp_kelvin"]
    if interface == "Alexa.RangeController":
        if domain == "fan" and instance == "Fan.Speed":
            field = "percentage" if directive == "SetRangeValue" else "percentage_step"
            payload = "rangeValue" if directive == "SetRangeValue" else "rangeValueDelta"
            return "fan.set_percentage", {field: f"{{{{ payload.{payload} }}}}"}, [payload]
        if domain == "cover" and instance == "Blind.Lift":
            field = "position" if directive == "SetRangeValue" else "position_step"
            payload = "rangeValue" if directive == "SetRangeValue" else "rangeValueDelta"
            return "cover.set_cover_position", {field: f"{{{{ payload.{payload} }}}}"}, [payload]
        return "", {}, ["range_instance_mapping"]
    if interface == "Alexa.ThermostatController" and domain == "climate":
        if directive == "SetTargetTemperature":
            return "climate.set_temperature", {"temperature": "{{ payload.targetSetpoint.value }}"}, ["targetSetpoint"]
        return "climate.set_hvac_mode", {"hvac_mode": "{{ payload.thermostatMode.value }}"}, ["thermostatMode"]
    if interface == "Alexa.LockController" and domain == "lock":
        return "lock.lock" if directive == "Lock" else "lock.unlock", {}, []
    if interface == "Alexa.SceneController" and domain in {"scene", "script"}:
        return f"{domain}.turn_on", {}, []
    return "", {}, ["unsupported_directive_mapping"]


def native_directive_plan_report(preview_report: dict[str, Any]) -> dict[str, Any]:
    """Build a report-only implementation plan for native Smart Home directives."""
    directive_rows: list[dict[str, Any]] = []
    state_rows: list[dict[str, Any]] = []
    suggested_actions: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []
    handler_names: set[str] = set()
    counts: dict[str, int] = defaultdict(int)

    for row in preview_report.get("rows") or []:
        if not isinstance(row, dict):
            continue
        endpoint = row.get("endpoint") if isinstance(row.get("endpoint"), dict) else {}
        cookie = endpoint.get("cookie") if isinstance(endpoint.get("cookie"), dict) else {}
        entity_id = str(row.get("entity_id") or cookie.get("entity_id") or "")
        domain = str(row.get("domain") or cookie.get("domain") or entity_domain(entity_id))
        name = str(row.get("name") or endpoint.get("friendlyName") or entity_id)
        endpoint_id = str(endpoint.get("endpointId") or "")
        if row.get("status") == "blocked":
            skipped_rows.append(
                {
                    "status": "blocked",
                    "reason": row.get("reason") or "native_preview_blocked",
                    "entity_id": entity_id,
                    "name": name,
                }
            )
            continue
        for capability in endpoint.get("capabilities") or []:
            if not isinstance(capability, dict):
                continue
            interface = str(capability.get("interface") or "")
            instance = str(capability.get("instance") or "")
            properties = capability.get("properties") if isinstance(capability.get("properties"), dict) else {}
            supported = [
                str(item.get("name") or "")
                for item in properties.get("supported") or []
                if isinstance(item, dict) and item.get("name")
            ]
            for property_name in NATIVE_STATE_PROPERTIES_BY_INTERFACE.get(interface, ()):
                state_rows.append(
                    {
                        "status": "state_provider_needed",
                        "interface": interface,
                        "instance": instance or None,
                        "property": property_name,
                        "entity_id": entity_id,
                        "domain": domain,
                        "name": name,
                        "endpoint_id": endpoint_id,
                        "supported": supported,
                    }
                )
            for directive in NATIVE_DIRECTIVES_BY_INTERFACE.get(interface, ()):
                handler = native_handler_name(interface, directive)
                service, data_template, payload_fields = native_directive_service_template(
                    domain,
                    interface,
                    directive,
                    instance,
                )
                status = "ready_to_implement" if service else "needs_manual_mapping"
                handler_names.add(handler)
                directive_row = {
                    "status": status,
                    "interface": interface,
                    "directive": directive,
                    "handler": handler,
                    "entity_id": entity_id,
                    "domain": domain,
                    "name": name,
                    "endpoint_id": endpoint_id,
                    "instance": instance or None,
                    "ha_service": service or None,
                    "ha_data_template": data_template,
                    "payload_fields": payload_fields,
                    "response": "Alexa.Response",
                }
                directive_rows.append(directive_row)
                suggested_actions.append(
                    {
                        "service": "manual_implement_native_directive_handler",
                        "section": "native_directive_plan",
                        "reason": status,
                        "review_reason": "native_backend_not_active",
                        "data": {
                            "interface": interface,
                            "directive": directive,
                            "handler": handler,
                            "ha_service": service,
                            "payload_fields": payload_fields,
                        },
                    }
                )

    manual_mapping = sum(1 for row in directive_rows if row["status"] == "needs_manual_mapping")
    counts.update(
        {
            "endpoints": int((preview_report.get("counts") or {}).get("endpoints") or 0),
            "directive_rows": len(directive_rows),
            "state_rows": len(state_rows),
            "handlers": len(handler_names),
            "ready_to_implement": sum(1 for row in directive_rows if row["status"] == "ready_to_implement"),
            "needs_manual_mapping": manual_mapping,
            "skipped_rows": len(skipped_rows),
            "suggested_actions": len(suggested_actions),
        }
    )
    status = "blocked" if skipped_rows else "review" if manual_mapping else "ready" if directive_rows else "empty"
    return {
        "status": status,
        "source_preview_path": preview_report.get("path"),
        "source_yaml_path": preview_report.get("source_yaml_path"),
        "counts": dict(counts),
        "directive_rows": sorted(directive_rows, key=lambda item: (str(item.get("interface") or ""), str(item.get("directive") or ""), str(item.get("entity_id") or ""))),
        "state_rows": sorted(state_rows, key=lambda item: (str(item.get("interface") or ""), str(item.get("property") or ""), str(item.get("entity_id") or ""))),
        "skipped_rows": skipped_rows,
        "suggested_actions": suggested_actions,
        "rows": [
            *directive_rows,
            *state_rows,
            *skipped_rows,
        ],
    }


def native_fixture_payload(payload_fields: list[str]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if "brightness" in payload_fields:
        payload["brightness"] = 50
    if "brightnessDelta" in payload_fields:
        payload["brightnessDelta"] = 10
    if "color" in payload_fields:
        payload["color"] = {"hue": 210, "saturation": 0.75, "brightness": 0.8}
    if "colorTemperatureInKelvin" in payload_fields:
        payload["colorTemperatureInKelvin"] = 4000
    if "current_color_temp_kelvin" in payload_fields:
        payload["colorTemperatureInKelvin"] = 3500
    if "rangeValue" in payload_fields:
        payload["rangeValue"] = 50
    if "rangeValueDelta" in payload_fields:
        payload["rangeValueDelta"] = 10
    if "targetSetpoint" in payload_fields:
        payload["targetSetpoint"] = {"value": 20.0, "scale": "CELSIUS"}
    if "thermostatMode" in payload_fields:
        payload["thermostatMode"] = {"value": "HEAT"}
    return payload


def native_response_context_properties(row: dict[str, Any]) -> list[dict[str, Any]]:
    interface = str(row.get("interface") or "")
    properties = []
    for property_name in NATIVE_STATE_PROPERTIES_BY_INTERFACE.get(interface, ()):
        properties.append(
            {
                "namespace": interface,
                "name": property_name,
                "value": "{{ current_state }}",
                "timeOfSample": "{{ utcnow }}",
                "uncertaintyInMilliseconds": 500,
            }
        )
    properties.append(
        {
            "namespace": "Alexa.EndpointHealth",
            "name": "connectivity",
            "value": {"value": "OK"},
            "timeOfSample": "{{ utcnow }}",
            "uncertaintyInMilliseconds": 0,
        }
    )
    return properties


def native_handler_fixture_report(directive_plan: dict[str, Any]) -> dict[str, Any]:
    """Build report-only Alexa directive fixtures for the native handler plan."""
    fixture_rows: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []
    handlers: set[str] = set()

    for index, row in enumerate(directive_plan.get("directive_rows") or [], start=1):
        if not isinstance(row, dict):
            continue
        handler = str(row.get("handler") or "")
        handlers.add(handler)
        if row.get("status") != "ready_to_implement" or not row.get("ha_service"):
            skipped_rows.append(
                {
                    "status": "skipped",
                    "reason": row.get("status") or "not_ready",
                    "handler": handler,
                    "interface": row.get("interface"),
                    "directive": row.get("directive"),
                    "entity_id": row.get("entity_id"),
                }
            )
            continue
        payload_fields = [str(item) for item in row.get("payload_fields") or [] if str(item)]
        endpoint_id = str(row.get("endpoint_id") or f"ha:{row.get('entity_id') or 'unknown'}")
        directive = {
            "directive": {
                "header": {
                    "namespace": row.get("interface"),
                    "name": row.get("directive"),
                    "messageId": f"fixture-{index:04d}",
                    "correlationToken": f"fixture-token-{index:04d}",
                    "payloadVersion": "3",
                },
                "endpoint": {
                    "endpointId": endpoint_id,
                    "cookie": {"entity_id": row.get("entity_id"), "domain": row.get("domain")},
                },
                "payload": native_fixture_payload(payload_fields),
            }
        }
        response = {
            "context": {"properties": native_response_context_properties(row)},
            "event": {
                "header": {
                    "namespace": "Alexa",
                    "name": "Response",
                    "messageId": f"fixture-response-{index:04d}",
                    "correlationToken": f"fixture-token-{index:04d}",
                    "payloadVersion": "3",
                },
                "endpoint": {"endpointId": endpoint_id},
                "payload": {},
            },
        }
        fixture_rows.append(
            {
                "status": "ready",
                "handler": handler,
                "interface": row.get("interface"),
                "directive": row.get("directive"),
                "entity_id": row.get("entity_id"),
                "domain": row.get("domain"),
                "name": row.get("name"),
                "payload_fields": payload_fields,
                "ha_call": {
                    "service": row.get("ha_service"),
                    "target": {"entity_id": row.get("entity_id")},
                    "data": row.get("ha_data_template") or {},
                },
                "request": directive,
                "response": response,
            }
        )

    counts = {
        "fixtures": len(fixture_rows),
        "skipped": len(skipped_rows),
        "handlers": len(handlers),
        "source_directive_rows": len(directive_plan.get("directive_rows") or []),
    }
    return {
        "status": "review" if skipped_rows else "ready" if fixture_rows else "empty",
        "source_directive_plan_path": directive_plan.get("path"),
        "source_preview_path": directive_plan.get("source_preview_path"),
        "source_yaml_path": directive_plan.get("source_yaml_path"),
        "counts": counts,
        "fixture_rows": fixture_rows,
        "skipped_rows": skipped_rows,
        "rows": [*fixture_rows, *skipped_rows],
    }


def native_error_type_for_reason(reason: str) -> str:
    if reason in {"missing_directive_header", "missing_endpoint_id", "missing_cookie_entity_id", "invalid_fixture", "missing_payload"}:
        return "INVALID_DIRECTIVE"
    if reason in {"no_matching_fixture", "unsupported_directive"}:
        return "NO_SUCH_ENDPOINT" if reason == "no_matching_fixture" else "INVALID_DIRECTIVE"
    if reason.startswith("missing_payload_field:") or reason.startswith("invalid_payload_field:"):
        return "INVALID_DIRECTIVE"
    return "INTERNAL_ERROR"


def native_payload_validation_errors(payload: dict[str, Any], payload_fields: list[str]) -> list[str]:
    errors: list[str] = []
    required_fields = [field for field in payload_fields if field in NATIVE_DIRECTIVE_PAYLOAD_FIELDS]
    if required_fields and not isinstance(payload, dict):
        return ["missing_payload"]
    for field in required_fields:
        if field not in payload:
            errors.append(f"missing_payload_field:{field}")
            continue
        nested_fields = NATIVE_NESTED_PAYLOAD_FIELDS.get(field)
        if not nested_fields:
            continue
        value = payload.get(field)
        if not isinstance(value, dict):
            errors.append(f"invalid_payload_field:{field}")
            continue
        for nested_field in nested_fields:
            if nested_field not in value:
                errors.append(f"missing_payload_field:{field}.{nested_field}")
        if field == "color" and isinstance(value, dict):
            if not native_number_in_range(value.get("hue"), 0, 360):
                errors.append("invalid_payload_field:color.hue")
            if not native_number_in_range(value.get("saturation"), 0, 1):
                errors.append("invalid_payload_field:color.saturation")
            if "brightness" in value and not native_number_in_range(value.get("brightness"), 0, 1):
                errors.append("invalid_payload_field:color.brightness")
        if field == "targetSetpoint" and isinstance(value, dict) and native_number(value.get("value")) is None:
            errors.append("invalid_payload_field:targetSetpoint.value")
        if field == "thermostatMode" and isinstance(value, dict) and not str(value.get("value") or "").strip():
            errors.append("invalid_payload_field:thermostatMode.value")
    for field, minimum, maximum in (
        ("brightness", 0, 100),
        ("brightnessDelta", -100, 100),
        ("colorTemperatureInKelvin", 1000, 10000),
        ("rangeValue", 0, 100),
        ("rangeValueDelta", -100, 100),
    ):
        if field in payload and not native_number_in_range(payload.get(field), minimum, maximum):
            errors.append(f"invalid_payload_field:{field}")
    return errors


def native_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def native_number_in_range(value: Any, minimum: float, maximum: float) -> bool:
    number = native_number(value)
    return number is not None and minimum <= number <= maximum


def native_payload_lookup(payload: dict[str, Any], path: str) -> tuple[bool, Any]:
    value: Any = payload
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return False, None
        value = value[part]
    return True, value


def native_clamp_value(alias: str, value: Any) -> Any:
    limits = NATIVE_CURRENT_VALUE_LIMITS.get(alias)
    number = native_number(value)
    if limits is None or number is None:
        return value
    minimum, maximum = limits
    return int(max(minimum, min(maximum, number)))


def native_current_state_values(
    entity_id: Any,
    state_index: dict[tuple[str, str, str, str], dict[str, Any]],
) -> dict[str, Any]:
    values: dict[str, Any] = {}
    entity_text = str(entity_id or "")
    for alias, (interface, property_name, instance) in NATIVE_CURRENT_STATE_ALIASES.items():
        row = state_index.get((entity_text, interface, property_name, instance))
        if row is not None:
            values[alias] = row.get("value")
    return values


def native_resolve_current_expression(expression: str, current_values: dict[str, Any]) -> tuple[bool, Any]:
    parts = expression.split()
    if not parts:
        return False, None
    alias = parts[0]
    if alias not in current_values:
        return False, None
    base_value = current_values[alias]
    if len(parts) == 1:
        return True, base_value
    if len(parts) == 3 and parts[1] in {"+", "-"}:
        base_number = native_number(base_value)
        delta = native_number(parts[2])
        if base_number is None or delta is None:
            return False, None
        value = base_number + delta if parts[1] == "+" else base_number - delta
        return True, native_clamp_value(alias, value)
    return False, None


def native_resolve_payload_templates(
    value: Any,
    payload: dict[str, Any],
    current_values: dict[str, Any] | None = None,
) -> tuple[Any, int, int]:
    current_values = current_values or {}
    if isinstance(value, str):
        stripped = value.strip()
        payload_prefix = "{{ payload."
        current_prefix = "{{ current."
        suffix = " }}"
        if stripped.startswith(payload_prefix) and stripped.endswith(suffix):
            path = stripped[len(payload_prefix) : -len(suffix)].strip()
            found, resolved = native_payload_lookup(payload, path)
            return (resolved, 1, 0) if found else (value, 0, 1)
        if stripped.startswith(current_prefix) and stripped.endswith(suffix):
            expression = stripped[len(current_prefix) : -len(suffix)].strip()
            found, resolved = native_resolve_current_expression(expression, current_values)
            return (resolved, 1, 0) if found else (value, 0, 1)
        return value, 0, 0
    if isinstance(value, list):
        resolved_items = []
        resolved_count = 0
        unresolved_count = 0
        for item in value:
            resolved_item, item_resolved, item_unresolved = native_resolve_payload_templates(item, payload, current_values)
            resolved_items.append(resolved_item)
            resolved_count += item_resolved
            unresolved_count += item_unresolved
        return resolved_items, resolved_count, unresolved_count
    if isinstance(value, dict):
        resolved_map = {}
        resolved_count = 0
        unresolved_count = 0
        for key, item in value.items():
            resolved_item, item_resolved, item_unresolved = native_resolve_payload_templates(item, payload, current_values)
            resolved_map[key] = resolved_item
            resolved_count += item_resolved
            unresolved_count += item_unresolved
        return resolved_map, resolved_count, unresolved_count
    return value, 0, 0


def native_error_response(endpoint_id: Any, header: dict[str, Any], reasons: list[str]) -> dict[str, Any]:
    primary_reason = reasons[0] if reasons else "internal_error"
    event: dict[str, Any] = {
        "header": {
            "namespace": "Alexa",
            "name": "ErrorResponse",
            "messageId": f"{header.get('messageId') or 'fixture'}-error",
            "payloadVersion": "3",
        },
        "payload": {
            "type": native_error_type_for_reason(primary_reason),
            "message": ", ".join(reasons) if reasons else primary_reason,
        },
    }
    if header.get("correlationToken"):
        event["header"]["correlationToken"] = header["correlationToken"]
    if endpoint_id:
        event["endpoint"] = {"endpointId": endpoint_id}
    return {"event": event}


def native_state_context_index(state_report: dict[str, Any] | None) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    index: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    if not isinstance(state_report, dict):
        return index
    for row in state_report.get("state_rows") or state_report.get("rows") or []:
        if not isinstance(row, dict) or row.get("status") != "ready":
            continue
        entity_id = str(row.get("entity_id") or "")
        interface = str(row.get("interface") or "")
        property_name = str(row.get("property") or "")
        instance = str(row.get("instance") or "")
        if entity_id and interface and property_name:
            index[(entity_id, interface, property_name, instance)] = row
    return index


def native_resolved_context_properties(
    entity_id: Any,
    properties: list[Any],
    state_index: dict[tuple[str, str, str, str], dict[str, Any]],
) -> tuple[list[dict[str, Any]], int, int]:
    resolved: list[dict[str, Any]] = []
    resolved_count = 0
    placeholder_count = 0
    for item in properties:
        if not isinstance(item, dict):
            continue
        prop = dict(item)
        key = (
            str(entity_id or ""),
            str(prop.get("namespace") or ""),
            str(prop.get("name") or ""),
            str(prop.get("instance") or ""),
        )
        state_row = state_index.get(key)
        if state_row is not None:
            prop["value"] = state_row.get("value")
            prop["source"] = "state_report"
            prop["ha_state"] = state_row.get("ha_state")
            resolved_count += 1
        else:
            prop["source"] = "fixture_placeholder"
            placeholder_count += 1
        resolved.append(prop)
    return resolved, resolved_count, placeholder_count


def native_directive_parts(request: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    directive = request.get("directive") if isinstance(request.get("directive"), dict) else {}
    header = directive.get("header") if isinstance(directive.get("header"), dict) else {}
    endpoint = directive.get("endpoint") if isinstance(directive.get("endpoint"), dict) else {}
    payload = directive.get("payload") if isinstance(directive.get("payload"), dict) else {}
    return header, endpoint, payload


def native_request_match_key(request: dict[str, Any]) -> tuple[str, str, str]:
    header, endpoint, _payload = native_directive_parts(request)
    return (
        str(endpoint.get("endpointId") or ""),
        str(header.get("namespace") or ""),
        str(header.get("name") or ""),
    )


def native_fixture_match_key(fixture: dict[str, Any]) -> tuple[str, str, str]:
    request = fixture.get("request") if isinstance(fixture.get("request"), dict) else {}
    return native_request_match_key(request)


def native_response_for_request(template_response: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    response = copy.deepcopy(template_response) if isinstance(template_response, dict) else {}
    header, endpoint, _payload = native_directive_parts(request)
    event = response.get("event") if isinstance(response.get("event"), dict) else {}
    event_header = event.get("header") if isinstance(event.get("header"), dict) else {}
    if event_header:
        if header.get("correlationToken"):
            event_header["correlationToken"] = header["correlationToken"]
        if header.get("messageId"):
            event_header["messageId"] = f"{header['messageId']}-response"
    if endpoint.get("endpointId"):
        event["endpoint"] = {"endpointId": endpoint["endpointId"]}
    if event:
        response["event"] = event
    return response


def native_dispatch_request_preview(
    request: dict[str, Any],
    fixture_report: dict[str, Any],
    state_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate one real Alexa directive against planned native fixtures."""
    if not isinstance(request, dict):
        error = native_error_response(None, {}, ["invalid_fixture"])
        return {
            "status": "error",
            "matched": False,
            "counts": {"dispatch_rows": 1, "ready": 0, "warnings": 0, "errors": 1},
            "dispatch_rows": [
                {
                    "status": "error",
                    "response_event": "ErrorResponse",
                    "error_response": error,
                    "runtime_envelope": {"request": {}, "validation": {"status": "error", "errors": ["invalid_fixture"]}, "response": error},
                    "errors": ["invalid_fixture"],
                }
            ],
            "errors": [{"status": "invalid_fixture", "reason": "request_not_mapping"}],
            "rows": [],
        }

    key = native_request_match_key(request)
    header, endpoint, _payload = native_directive_parts(request)
    fixture_by_key = {
        native_fixture_match_key(fixture): fixture
        for fixture in fixture_report.get("fixture_rows") or []
        if isinstance(fixture, dict)
    }
    fixture = fixture_by_key.get(key)
    if fixture is None:
        reasons = ["no_matching_fixture"] if key[0] else ["missing_endpoint_id"]
        if not key[1] or not key[2]:
            reasons = ["missing_directive_header"]
        error = native_error_response(endpoint.get("endpointId"), header, reasons)
        row = {
            "status": "error",
            "handler": native_handler_name(key[1], key[2]) if key[1] and key[2] else "",
            "interface": key[1] or None,
            "directive": key[2] or None,
            "endpoint_id": key[0] or None,
            "entity_id": None,
            "ha_service": None,
            "ha_target": {},
            "ha_data": {},
            "payload": _payload,
            "response_event": "ErrorResponse",
            "error_response": error,
            "runtime_envelope": {
                "request": {
                    "interface": key[1] or None,
                    "directive": key[2] or None,
                    "endpoint_id": key[0] or None,
                    "payload": _payload,
                },
                "validation": {"status": "error", "errors": reasons},
                "ha_call": {},
                "response": error,
            },
            "errors": reasons,
        }
        return {
            "status": "error",
            "matched": False,
            "counts": {"dispatch_rows": 1, "ready": 0, "warnings": 0, "errors": 1},
            "dispatch_rows": [row],
            "errors": [{"status": reason, "reason": reason} for reason in reasons],
            "rows": [row],
        }

    runtime_fixture = copy.deepcopy(fixture)
    runtime_fixture["request"] = copy.deepcopy(request)
    runtime_fixture["response"] = native_response_for_request(runtime_fixture.get("response") or {}, request)
    report = native_dispatch_dry_run_report({"fixture_rows": [runtime_fixture], "path": fixture_report.get("path")}, state_report)
    report["matched"] = True
    report["source_fixture_path"] = fixture_report.get("path")
    return report


def native_dispatch_dry_run_report(fixture_report: dict[str, Any], state_report: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate native fixtures through the planned dispatch shape without executing HA calls."""
    dispatch_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    handlers: set[str] = set()
    state_index = native_state_context_index(state_report)

    for index, fixture in enumerate(fixture_report.get("fixture_rows") or [], start=1):
        if not isinstance(fixture, dict):
            row_errors = ["invalid_fixture"]
            dispatch_rows.append(
                {
                    "status": "error",
                    "handler": "",
                    "interface": None,
                    "directive": None,
                    "endpoint_id": None,
                    "entity_id": None,
                    "ha_service": None,
                    "ha_target": {},
                    "ha_data": {},
                    "payload": {},
                    "response_event": "ErrorResponse",
                    "context_property_count": 0,
                    "error_response": native_error_response(None, {}, row_errors),
                    "runtime_envelope": {
                        "request": {},
                        "validation": {"status": "error", "errors": row_errors},
                        "ha_call": {},
                        "response": native_error_response(None, {}, row_errors),
                    },
                    "errors": row_errors,
                }
            )
            errors.append({"status": "invalid_fixture", "index": index, "reason": "fixture_not_mapping"})
            continue
        request = fixture.get("request") if isinstance(fixture.get("request"), dict) else {}
        directive = request.get("directive") if isinstance(request.get("directive"), dict) else {}
        header = directive.get("header") if isinstance(directive.get("header"), dict) else {}
        endpoint = directive.get("endpoint") if isinstance(directive.get("endpoint"), dict) else {}
        cookie = endpoint.get("cookie") if isinstance(endpoint.get("cookie"), dict) else {}
        payload = directive.get("payload") if isinstance(directive.get("payload"), dict) else {}
        ha_call = fixture.get("ha_call") if isinstance(fixture.get("ha_call"), dict) else {}
        response = fixture.get("response") if isinstance(fixture.get("response"), dict) else {}
        context = response.get("context") if isinstance(response.get("context"), dict) else {}
        context_properties = context.get("properties") if isinstance(context.get("properties"), list) else []
        response_event = response.get("event") if isinstance(response.get("event"), dict) else {}
        response_event_name = (response_event.get("header") or {}).get("name") if isinstance(response_event.get("header"), dict) else None
        handler = str(fixture.get("handler") or native_handler_name(str(header.get("namespace") or ""), str(header.get("name") or "")))
        payload_fields = [str(item) for item in fixture.get("payload_fields") or [] if str(item)]
        handlers.add(handler)

        row_errors = []
        if not header.get("namespace") or not header.get("name"):
            row_errors.append("missing_directive_header")
        if not endpoint.get("endpointId"):
            row_errors.append("missing_endpoint_id")
        if not cookie.get("entity_id"):
            row_errors.append("missing_cookie_entity_id")
        if not ha_call.get("service"):
            row_errors.append("missing_ha_service")
        if not response.get("event"):
            row_errors.append("missing_response_event")
        if not row_errors and not context_properties:
            row_errors.append("missing_response_context_properties")
        if not row_errors:
            row_errors.extend(native_payload_validation_errors(payload, payload_fields))
        resolved_context, resolved_context_count, placeholder_context_count = native_resolved_context_properties(
            cookie.get("entity_id") or fixture.get("entity_id"),
            context_properties,
            state_index,
        )
        current_values = native_current_state_values(cookie.get("entity_id") or fixture.get("entity_id"), state_index)
        resolved_ha_data, resolved_ha_data_count, unresolved_ha_data_count = native_resolve_payload_templates(
            ha_call.get("data") or {},
            payload,
            current_values,
        )

        row_warnings: list[str] = []
        if unresolved_ha_data_count:
            row_warnings.append("unresolved_ha_data_template")
        status = "error" if row_errors else "warning" if row_warnings else "ready"
        dispatch_row = {
            "status": status,
            "handler": handler,
            "interface": header.get("namespace"),
            "directive": header.get("name"),
            "endpoint_id": endpoint.get("endpointId"),
            "entity_id": cookie.get("entity_id") or fixture.get("entity_id"),
            "ha_service": ha_call.get("service"),
            "ha_target": ha_call.get("target") or {},
            "ha_data": ha_call.get("data") or {},
            "ha_data_resolved": resolved_ha_data,
            "ha_current_values": current_values,
            "ha_data_resolved_field_count": resolved_ha_data_count,
            "ha_data_unresolved_field_count": unresolved_ha_data_count,
            "payload_fields": payload_fields,
            "payload": payload,
            "response_event": response_event_name if not row_errors else "ErrorResponse",
            "context_property_count": len(context_properties),
            "resolved_context_property_count": resolved_context_count,
            "placeholder_context_property_count": placeholder_context_count,
            "context_properties": resolved_context,
            "warnings": row_warnings,
            "errors": row_errors,
        }
        if row_errors:
            dispatch_row["error_response"] = native_error_response(endpoint.get("endpointId"), header, row_errors)
        response_preview = (
            dispatch_row["error_response"]
            if row_errors
            else {
                "context": {"properties": resolved_context},
                "event": response_event,
            }
        )
        dispatch_row["runtime_envelope"] = {
            "request": {
                "interface": header.get("namespace"),
                "directive": header.get("name"),
                "endpoint_id": endpoint.get("endpointId"),
                "entity_id": cookie.get("entity_id") or fixture.get("entity_id"),
                "payload_fields": payload_fields,
                "payload": payload,
            },
            "validation": {"status": status, "errors": row_errors},
            "ha_call": {
                "service": ha_call.get("service"),
                "target": ha_call.get("target") or {},
                "data": ha_call.get("data") or {},
                "data_resolved": resolved_ha_data,
            },
            "response": response_preview,
        }
        dispatch_rows.append(dispatch_row)
        for row_error in row_errors:
            errors.append(
                {
                    "status": row_error,
                    "index": index,
                    "handler": handler,
                    "entity_id": dispatch_row["entity_id"],
                }
            )

    counts = {
        "dispatch_rows": len(dispatch_rows),
        "ready": sum(1 for row in dispatch_rows if row["status"] == "ready"),
        "warnings": sum(1 for row in dispatch_rows if row["status"] == "warning"),
        "errors": len(errors),
        "handlers": len(handlers),
        "source_fixtures": len(fixture_report.get("fixture_rows") or []),
        "state_context_properties": sum(int(row.get("resolved_context_property_count") or 0) for row in dispatch_rows),
        "placeholder_context_properties": sum(int(row.get("placeholder_context_property_count") or 0) for row in dispatch_rows),
        "payload_errors": sum(1 for error in errors if str(error.get("status") or "").startswith(("missing_payload", "invalid_payload"))),
        "resolved_ha_data_fields": sum(int(row.get("ha_data_resolved_field_count") or 0) for row in dispatch_rows),
        "unresolved_ha_data_fields": sum(int(row.get("ha_data_unresolved_field_count") or 0) for row in dispatch_rows),
    }
    return {
        "status": "error" if errors else "warning" if counts["warnings"] else "ok",
        "source_fixture_path": fixture_report.get("path"),
        "source_directive_plan_path": fixture_report.get("source_directive_plan_path"),
        "source_state_report_path": state_report.get("path") if isinstance(state_report, dict) else None,
        "counts": counts,
        "dispatch_rows": dispatch_rows,
        "errors": errors,
        "rows": [*dispatch_rows, *errors],
    }
