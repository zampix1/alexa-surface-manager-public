"""Pure semantic device model builder for AlexaSurfaceManager."""

from __future__ import annotations

from collections import defaultdict
import re
from typing import Any, Callable

SERVICE_REMOVE_ENDPOINT_FROM_GROUP = "remove_endpoint_from_group"


StateLookup = Callable[[str], Any]


def public_endpoint(endpoint: dict[str, Any]) -> dict[str, Any]:
    """Remove raw sensitive IDs from an endpoint row."""
    return {
        key: value
        for key, value in endpoint.items()
        if key not in {"endpoint_id", "appliance_id"}
    }


def public_member(member: dict[str, Any]) -> dict[str, Any]:
    """Remove raw sensitive IDs from a member row."""
    return {
        key: value
        for key, value in member.items()
        if key not in {"group_id", "member_id"}
    }


def _yaml_string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if str(item)]
    return []


def _smart_home_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if isinstance(payload.get("smart_home"), dict):
        return payload["smart_home"]
    if any(key in payload for key in ("filter", "entity_config", "locale", "endpoint")):
        return payload
    return {}


def _normalize_device_name(name: Any) -> str:
    text = str(name or "").casefold()
    for token in ("luce ", "luci ", "lampadina ", "lampada ", "faretti ", "faretto "):
        text = text.replace(token, "")
    return " ".join(text.replace("_", " ").split())


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _walk_values(value: Any) -> list[Any]:
    values = [value]
    if isinstance(value, dict):
        for item in value.values():
            values.extend(_walk_values(item))
    elif isinstance(value, list):
        for item in value:
            values.extend(_walk_values(item))
    return values


ENTITY_REF_RE = re.compile(
    r"\b(?:binary_sensor|button|climate|cover|fan|input_boolean|light|lock|number|select|sensor|script|switch)\."
    r"[A-Za-z0-9_]+\b"
)
ENTITY_REF_SERVICE_OBJECTS = {
    "close_cover",
    "open_cover",
    "reload",
    "select_option",
    "set_value",
    "stop_cover",
    "toggle",
    "turn_off",
    "turn_on",
}


def _entity_refs_from_value(value: Any) -> set[str]:
    refs: set[str] = set()
    for item in _walk_values(value):
        if isinstance(item, str):
            for match in ENTITY_REF_RE.finditer(item):
                ref = match.group(0)
                object_id = ref.split(".", 1)[1]
                if object_id in ENTITY_REF_SERVICE_OBJECTS:
                    continue
                refs.add(ref)
    return refs


def _entity_refs_for_keys(value: Any, keys: set[str]) -> set[str]:
    refs: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) in keys:
                refs.update(_entity_refs_from_value(item))
            refs.update(_entity_refs_for_keys(item, keys))
    elif isinstance(value, list):
        for item in value:
            refs.update(_entity_refs_for_keys(item, keys))
    return refs


def _script_services_from_value(value: Any) -> set[str]:
    services: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) == "service" and isinstance(item, str) and item.startswith("script."):
                services.add(item)
            services.update(_script_services_from_value(item))
    elif isinstance(value, list):
        for item in value:
            services.update(_script_services_from_value(item))
    return services


def _slug_from_name(value: Any) -> str:
    text = str(value or "").casefold()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def _template_light_master_entity(light_config: dict[str, Any]) -> str:
    default_entity_id = str(light_config.get("default_entity_id") or "")
    if default_entity_id:
        return default_entity_id
    slug = _slug_from_name(light_config.get("name"))
    return f"light.{slug}" if slug else ""


def _script_payload_by_service(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        f"script.{key}": value
        for key, value in payload.items()
        if isinstance(value, dict) and isinstance(key, str)
    }


def _title_from_slug(value: str) -> str:
    text = value.replace("_", " ").replace("-", " ").replace(".", " ")
    return " ".join(part.capitalize() for part in text.split() if part)


def semantic_models_from_package_payload(
    payload: dict[str, Any],
    *,
    source_path: str,
    scripts_by_service: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extract master-wrapper semantic models from template light packages."""
    models: list[dict[str, Any]] = []
    for template_block in _as_list(payload.get("template")):
        if not isinstance(template_block, dict):
            continue
        for light_config in _as_list(template_block.get("light")):
            if not isinstance(light_config, dict):
                continue
            unique_id = str(light_config.get("unique_id") or "")
            name = str(light_config.get("name") or "")
            master_entity = _template_light_master_entity(light_config)
            if not master_entity:
                continue

            script_services = _script_services_from_value(light_config)
            script_payloads = [scripts_by_service[service] for service in sorted(script_services) if service in scripts_by_service]
            direct_refs = _entity_refs_from_value(light_config)
            script_refs = {ref for payload_item in script_payloads for ref in _entity_refs_from_value(payload_item)}
            all_refs = (direct_refs | script_refs) - {master_entity}
            explicit_power = _entity_refs_for_keys(light_config, {"power_entity"})
            explicit_feature = _entity_refs_for_keys(light_config, {"bulb_entity", "feature_entity", "color_entity", "cct_entity"})
            explicit_power.update(
                ref
                for payload_item in script_payloads
                for ref in _entity_refs_for_keys(payload_item, {"power_entity"})
            )
            explicit_feature.update(
                ref
                for payload_item in script_payloads
                for ref in _entity_refs_for_keys(payload_item, {"bulb_entity", "feature_entity", "color_entity", "cct_entity"})
            )

            switch_refs = {ref for ref in all_refs if ref.startswith("switch.")}
            shelly_light_refs = {
                ref for ref in all_refs if ref.startswith("light.") and "shelly" in ref.casefold()
            }
            power_entities = sorted(explicit_power | switch_refs | shelly_light_refs, key=str.casefold)
            feature_entities = sorted(
                (
                    explicit_feature
                    | {
                        ref
                        for ref in all_refs
                        if ref.startswith("light.")
                        and ref != master_entity
                        and ref not in shelly_light_refs
                    }
                )
                - set(power_entities),
                key=str.casefold,
            )

            supported_features = []
            if "level" in light_config or "set_level" in light_config:
                supported_features.append("brightness")
            if "temperature" in light_config or "set_temperature" in light_config:
                supported_features.append("color_temperature")
            if any(key in light_config for key in ("hs", "rgb", "xy", "set_hs", "set_rgb", "set_xy")):
                supported_features.append("color")

            if not (power_entities or feature_entities or unique_id.endswith("_master") or "master" in unique_id):
                continue

            models.append(
                {
                    "source": "template_light_package",
                    "source_path": source_path,
                    "name": name,
                    "unique_id": unique_id or None,
                    "master_entity": master_entity,
                    "power_entities": power_entities,
                    "feature_entities": feature_entities,
                    "script_services": sorted(script_services, key=str.casefold),
                    "supported_features": sorted(set(supported_features), key=str.casefold),
                }
            )
    return models


def _semantic_policy_entries(payload: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    raw_devices = payload.get("semantic_devices", payload.get("devices", []))
    if isinstance(raw_devices, dict):
        return [
            (str(key), value)
            for key, value in raw_devices.items()
            if isinstance(value, dict)
        ]
    return [
        (str(index), value)
        for index, value in enumerate(_as_list(raw_devices))
        if isinstance(value, dict)
    ]


def semantic_models_from_policy_payload(payload: dict[str, Any], *, source_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract explicit semantic models from semantic_devices.yaml payload."""
    models: list[dict[str, Any]] = []
    errors: list[str] = []
    for entry_key, entry in _semantic_policy_entries(payload):
        master_entity = str(entry.get("master_entity") or entry.get("entity_id") or "")
        if not master_entity:
            errors.append(f"Semantic policy {source_path} entry {entry_key} missing master_entity")
            continue
        if not master_entity.startswith("light."):
            errors.append(f"Semantic policy {source_path} entry {entry_key} master_entity must be a light: {master_entity}")
            continue

        power_entities = sorted(
            set(_yaml_string_list(entry.get("power_entities") or entry.get("power_entity"))),
            key=str.casefold,
        )
        feature_entities = sorted(
            set(_yaml_string_list(entry.get("feature_entities") or entry.get("feature_entity") or entry.get("bulb_entity"))),
            key=str.casefold,
        )
        supported_features = sorted(
            {
                str(feature).strip().casefold()
                for feature in _yaml_string_list(entry.get("supported_features") or entry.get("features"))
                if str(feature).strip()
            },
            key=str.casefold,
        )
        models.append(
            {
                "source": "semantic_policy",
                "source_path": source_path,
                "name": str(entry.get("name") or _title_from_slug(master_entity.split(".", 1)[-1])),
                "area": str(entry.get("area") or ""),
                "unique_id": str(entry.get("unique_id") or entry_key) or None,
                "master_entity": master_entity,
                "power_entities": power_entities,
                "feature_entities": feature_entities,
                "script_services": [],
                "supported_features": supported_features,
                "policy_note": str(entry.get("note") or ""),
            }
        )
    return models, errors


def dedupe_semantic_models(models: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """Keep the last model for a master entity, matching explicit policy precedence."""
    by_master: dict[str, dict[str, Any]] = {}
    duplicate_notes: list[str] = []
    for model in models:
        master_entity = str(model.get("master_entity") or "")
        if not master_entity:
            continue
        if master_entity in by_master:
            duplicate_notes.append(
                "Semantic model duplicate master_entity "
                f"{master_entity}: {by_master[master_entity].get('source')} overridden by {model.get('source')}"
            )
        by_master[master_entity] = model
    return list(by_master.values()), duplicate_notes


def _memberships_for_endpoint(endpoint: dict[str, Any], members_by_endpoint_id: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    endpoint_id = str(endpoint.get("endpoint_id") or "")
    return sorted(
        [public_member(member) for member in members_by_endpoint_id.get(endpoint_id, [])],
        key=lambda row: (
            str(row.get("group_name") or "").casefold(),
            str(row.get("member_name") or "").casefold(),
        ),
    )


def _endpoint_for_entity(entity_id: str, endpoints_by_entity_id: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    endpoints = endpoints_by_entity_id.get(entity_id) or []
    return endpoints[0] if endpoints else None


def _endpoint_capability_set(endpoint: dict[str, Any] | None) -> set[str]:
    if not endpoint:
        return set()
    return {str(capability) for capability in endpoint.get("capabilities", [])}


def build_semantic_device_model_report(
    inventory: dict[str, Any],
    yaml_payload: dict[str, Any],
    package_payloads: list[tuple[str, dict[str, Any]]],
    policy_payload: dict[str, Any],
    policy_path: str | None,
    scripts_payload: dict[str, Any],
    read_errors: list[str],
    *,
    state_lookup: StateLookup,
) -> dict[str, Any]:
    """Build the semantic model for Shelly-powered smart lights and Alexa exposure rules."""
    scripts_by_service = _script_payload_by_service(scripts_payload)
    models: list[dict[str, Any]] = []
    for source_path, package_payload in package_payloads:
        models.extend(
            semantic_models_from_package_payload(
                package_payload,
                source_path=source_path,
                scripts_by_service=scripts_by_service,
            )
        )
    if policy_payload:
        policy_models, policy_errors = semantic_models_from_policy_payload(
            policy_payload,
            source_path=policy_path or "semantic_policy",
        )
        models.extend(policy_models)
        read_errors.extend(policy_errors)
    models, duplicate_notes = dedupe_semantic_models(models)
    read_errors.extend(duplicate_notes)

    smart_home = _smart_home_from_payload(yaml_payload)
    filter_config = smart_home.get("filter") if isinstance(smart_home.get("filter"), dict) else {}
    entity_config = smart_home.get("entity_config") if isinstance(smart_home.get("entity_config"), dict) else {}
    include_entities = set(_yaml_string_list(filter_config.get("include_entities")))
    exclude_entities = set(_yaml_string_list(filter_config.get("exclude_entities")))

    endpoints_by_entity_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    members_by_endpoint_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    external_by_normalized_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for endpoint in inventory.get("endpoints", []):
        if not isinstance(endpoint, dict):
            continue
        entity_id = str(endpoint.get("entity_id") or "")
        if entity_id:
            endpoints_by_entity_id[entity_id].append(endpoint)
        if endpoint.get("manufacturer") != "Home Assistant":
            external_by_normalized_name[_normalize_device_name(endpoint.get("name"))].append(endpoint)
    for member in inventory.get("members", []):
        if isinstance(member, dict) and member.get("member_id"):
            members_by_endpoint_id[str(member["member_id"])].append(member)

    rows: list[dict[str, Any]] = []
    suggested_actions: list[dict[str, Any]] = []
    status_counts: dict[str, int] = defaultdict(int)
    rule_counts: dict[str, int] = defaultdict(int)

    for model in sorted(models, key=lambda row: str(row.get("master_entity") or "").casefold()):
        master_entity = str(model.get("master_entity") or "")
        raw_entities = sorted(
            {*(model.get("power_entities") or []), *(model.get("feature_entities") or [])},
            key=str.casefold,
        )
        master_endpoint = _endpoint_for_entity(master_entity, endpoints_by_entity_id)
        raw_endpoints = [
            endpoint
            for entity_id in raw_entities
            for endpoint in endpoints_by_entity_id.get(entity_id, [])
        ]
        master_memberships = _memberships_for_endpoint(master_endpoint, members_by_endpoint_id) if master_endpoint else []
        raw_memberships = [
            {
                "entity_id": str(endpoint.get("entity_id") or ""),
                "endpoint": public_endpoint(endpoint),
                "memberships": _memberships_for_endpoint(endpoint, members_by_endpoint_id),
            }
            for endpoint in raw_endpoints
        ]

        external_candidates = []
        normalized_master_name = _normalize_device_name(model.get("name") or master_entity)
        for key in {normalized_master_name, _normalize_device_name(master_entity.split(".", 1)[-1])}:
            external_candidates.extend(external_by_normalized_name.get(key, []))
        external_room_memberships = [
            {
                "endpoint": public_endpoint(endpoint),
                "memberships": _memberships_for_endpoint(endpoint, members_by_endpoint_id),
            }
            for endpoint in external_candidates
        ]

        rules: list[dict[str, Any]] = []

        def add_rule(rule: str, status: str, message: str) -> None:
            rules.append({"rule": rule, "status": status, "message": message})
            rule_counts[f"{rule}:{status}"] += 1

        master_state = state_lookup(master_entity)
        add_rule(
            "master_entity_exists",
            "pass" if master_state is not None else "fail",
            "master entity exists in HA" if master_state is not None else "master entity is missing in HA",
        )
        add_rule(
            "master_exposed_in_alexa_yaml",
            "pass" if master_entity in include_entities and master_entity not in exclude_entities else "fail",
            "master is explicitly exposed to Alexa"
            if master_entity in include_entities and master_entity not in exclude_entities
            else "master should be in alexa.yaml include_entities and not excluded",
        )
        add_rule(
            "master_entity_config_present",
            "pass" if master_entity in entity_config else "warn",
            "master has entity_config" if master_entity in entity_config else "master lacks entity_config metadata",
        )
        add_rule(
            "master_cloud_endpoint_present",
            "pass" if master_endpoint else "warn",
            "master is present in Alexa cloud" if master_endpoint else "run discovery or review AASKA exposure",
        )
        add_rule(
            "raw_power_not_exposed",
            "pass" if not any(entity in include_entities for entity in model.get("power_entities") or []) else "fail",
            "power relay entities are not exposed as voice endpoints"
            if not any(entity in include_entities for entity in model.get("power_entities") or [])
            else "power relay entity is still exposed to Alexa",
        )
        add_rule(
            "raw_feature_not_exposed",
            "pass" if not any(entity in include_entities for entity in model.get("feature_entities") or []) else "fail",
            "feature/color entities are not exposed as separate HA voice endpoints"
            if not any(entity in include_entities for entity in model.get("feature_entities") or [])
            else "feature/color entity is still exposed to Alexa",
        )
        add_rule(
            "raw_entities_excluded_or_absent",
            "pass" if all(entity in exclude_entities or entity not in include_entities for entity in raw_entities) else "fail",
            "raw entities are excluded or not included"
            if all(entity in exclude_entities or entity not in include_entities for entity in raw_entities)
            else "raw entities need exclude_entities or removal from include_entities",
        )
        add_rule(
            "raw_endpoints_not_in_rooms",
            "pass" if not any(item["memberships"] for item in raw_memberships) else "fail",
            "raw HA endpoints are not room members"
            if not any(item["memberships"] for item in raw_memberships)
            else "raw HA endpoints still participate in Alexa room voice commands",
        )
        add_rule(
            "master_in_room",
            "pass" if master_memberships else "warn",
            "master endpoint is assigned to Alexa room"
            if master_memberships
            else "master endpoint is not assigned to any Alexa room",
        )
        add_rule(
            "external_duplicates_out_of_rooms",
            "pass" if not any(item["memberships"] for item in external_room_memberships) else "warn",
            "matching external/vendor endpoints are absent or roomless"
            if not any(item["memberships"] for item in external_room_memberships)
            else "external/vendor duplicate endpoint is still in a real Alexa room",
        )

        capabilities = _endpoint_capability_set(master_endpoint)
        expected_features = set(model.get("supported_features") or [])
        if "color" in expected_features:
            capability_ok = "Alexa.ColorController" in capabilities
            add_rule(
                "master_color_capability",
                "pass" if capability_ok else "warn",
                "master exposes Alexa ColorController"
                if capability_ok
                else "master template supports color but Alexa endpoint lacks ColorController or discovery is stale",
            )
        if "color_temperature" in expected_features:
            capability_ok = "Alexa.ColorTemperatureController" in capabilities
            add_rule(
                "master_color_temperature_capability",
                "pass" if capability_ok else "warn",
                "master exposes Alexa ColorTemperatureController"
                if capability_ok
                else "master template supports CCT but Alexa endpoint lacks ColorTemperatureController or discovery is stale",
            )

        for entity_id in raw_entities:
            if entity_id in include_entities:
                suggested_actions.append(
                    {
                        "service": "yaml_remove_include_entity",
                        "section": "semantic_device_model",
                        "reason": "raw_entity_should_not_be_primary_alexa_voice_endpoint",
                        "data": {"entity_id": entity_id, "covered_by_master": master_entity},
                    }
                )
            if entity_id not in exclude_entities:
                suggested_actions.append(
                    {
                        "service": "yaml_add_exclude_entity",
                        "section": "semantic_device_model",
                        "reason": "prevent_raw_entity_from_being_exposed_by_domain_or_future_yaml_edits",
                        "data": {"entity_id": entity_id, "covered_by_master": master_entity},
                    }
                )
        if master_entity not in include_entities:
            suggested_actions.append(
                {
                    "service": "yaml_add_include_entity",
                    "section": "semantic_device_model",
                    "reason": "master_wrapper_should_be_primary_alexa_voice_endpoint",
                    "data": {"entity_id": master_entity},
                }
            )
        if master_entity not in entity_config:
            suggested_actions.append(
                {
                    "service": "yaml_add_entity_config",
                    "section": "semantic_device_model",
                    "reason": "master_wrapper_needs_alexa_metadata",
                    "data": {
                        "entity_id": master_entity,
                        "entity_config": {
                            "name": model.get("name") or _title_from_slug(master_entity.split(".", 1)[-1]),
                            "display_categories": "LIGHT",
                        },
                    },
                }
            )
        for raw_membership in raw_memberships:
            for membership in raw_membership.get("memberships") or []:
                suggested_actions.append(
                    {
                        "service": SERVICE_REMOVE_ENDPOINT_FROM_GROUP,
                        "section": "semantic_device_model",
                        "reason": "raw_endpoint_should_not_participate_in_room_voice_commands",
                        "data": {
                            "group_name": membership.get("group_name"),
                            "entity_id": raw_membership.get("entity_id"),
                            "manufacturer": "Home Assistant",
                        },
                    }
                )

        fail_count = sum(1 for rule in rules if rule["status"] == "fail")
        warn_count = sum(1 for rule in rules if rule["status"] == "warn")
        status = "needs_fix" if fail_count else "review" if warn_count else "ok"
        status_counts[status] += 1

        rows.append(
            {
                **model,
                "status": status,
                "rule_failures": fail_count,
                "rule_warnings": warn_count,
                "master_state": master_state.state if master_state is not None else None,
                "master_exposed_in_yaml": master_entity in include_entities and master_entity not in exclude_entities,
                "master_entity_config_present": master_entity in entity_config,
                "raw_entities": raw_entities,
                "raw_entities_in_include": sorted(set(raw_entities) & include_entities, key=str.casefold),
                "raw_entities_in_exclude": sorted(set(raw_entities) & exclude_entities, key=str.casefold),
                "master_endpoint": public_endpoint(master_endpoint) if master_endpoint else None,
                "master_memberships": master_memberships,
                "raw_endpoint_memberships": raw_memberships,
                "external_duplicate_candidates": external_room_memberships,
                "rules": rules,
            }
        )

    action_counts: dict[str, int] = defaultdict(int)
    for action in suggested_actions:
        action_counts[str(action.get("service") or "unknown")] += 1

    return {
        "counts": {
            "semantic_devices": len(rows),
            "ok": status_counts["ok"],
            "review": status_counts["review"],
            "needs_fix": status_counts["needs_fix"],
            "suggested_actions": len(suggested_actions),
            "actions_by_service": dict(sorted(action_counts.items())),
            "rules_by_status": dict(sorted(rule_counts.items())),
            "read_errors": len(read_errors),
        },
        "rows": rows,
        "suggested_actions": suggested_actions,
        "read_errors": read_errors,
        "policies": [
            "Expose the HA master light as the only primary Alexa endpoint for Shelly-powered smart lamps.",
            "Keep raw Shelly power relays and raw Matter/Tuya/AigoSmart feature lights out of Alexa rooms.",
            "Exclude raw entities in alexa.yaml so future domain-level exposure cannot reintroduce them.",
            "Run Alexa discovery after changing master wrappers, then verify color/CCT capabilities on the master endpoint.",
        ],
    }
