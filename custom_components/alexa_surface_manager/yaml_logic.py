"""AlexaSurfaceManager pure YAML text-plan helpers (M4B extraction).

Closed, stateless graph moved mechanically from __init__.py; behavior unchanged.
No hass, client, Alexa, file writes, source_hash or confirm/execute logic.
"""

from __future__ import annotations

import json
import re
from typing import Any

import yaml

from homeassistant.exceptions import HomeAssistantError


def _yaml_string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if str(item)]
    return []


def _yaml_scalar_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def _yaml_indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _smart_home_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if isinstance(payload.get("smart_home"), dict):
        return payload["smart_home"]
    if any(key in payload for key in ("filter", "entity_config", "locale", "endpoint")):
        return payload
    return {}


def _entity_config_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    smart_home = _smart_home_from_payload(payload)
    entity_config = smart_home.get("entity_config") if isinstance(smart_home, dict) else None
    return entity_config if isinstance(entity_config, dict) else {}


def _filter_from_payload(payload: dict[str, Any]) -> dict[str, Any]:
    smart_home = _smart_home_from_payload(payload)
    filter_config = smart_home.get("filter") if isinstance(smart_home, dict) else None
    return filter_config if isinstance(filter_config, dict) else {}


def _filter_entities_from_payload(payload: dict[str, Any], key: str) -> set[str]:
    return {str(entity_id) for entity_id in _yaml_string_list(_filter_from_payload(payload).get(key))}


def _insert_entity_config_block(text: str, entity_id: str, entity_config: dict[str, Any]) -> tuple[str, list[str]]:
    if not entity_id or not isinstance(entity_config, dict) or not entity_config:
        raise HomeAssistantError("Cannot add empty entity_config block")

    lines = text.splitlines(keepends=True)
    newline = "\r\n" if "\r\n" in text else "\n"
    entity_config_index = None
    entity_config_indent = 0
    pattern = re.compile(r"^(\s*)entity_config\s*:\s*(?:#.*)?$")
    for index, line in enumerate(lines):
        match = pattern.match(line.rstrip("\r\n"))
        if match:
            entity_config_index = index
            entity_config_indent = len(match.group(1))
            break
    if entity_config_index is None:
        raise HomeAssistantError("entity_config block not found in Alexa YAML")

    child_indent = entity_config_indent + 2
    insert_index = len(lines)
    for index in range(entity_config_index + 1, len(lines)):
        stripped = lines[index].strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            continue
        if _yaml_indent(lines[index]) <= entity_config_indent:
            insert_index = index
            break

    indent = " " * child_indent
    value_indent = " " * (child_indent + 2)
    block: list[str] = []
    if insert_index > 0 and lines[insert_index - 1].strip():
        block.append(newline)
    block.append(f"{indent}{entity_id}:{newline}")
    preferred_keys = ["name", "description", "display_categories"]
    keys = [key for key in preferred_keys if key in entity_config]
    keys.extend(sorted(key for key in entity_config if key not in set(preferred_keys)))
    for key in keys:
        value = entity_config.get(key)
        if value in (None, ""):
            continue
        block.append(f"{value_indent}{key}: {_yaml_scalar_text(value)}{newline}")

    new_lines = [*lines[:insert_index], *block, *lines[insert_index:]]
    return "".join(new_lines), block


def _remove_entity_config_block(text: str, entity_id: str) -> tuple[str, list[str] | None]:
    if not entity_id:
        return text, None

    lines = text.splitlines(keepends=True)
    entity_config_index = None
    entity_config_indent = 0
    pattern = re.compile(r"^(\s*)entity_config\s*:\s*(?:#.*)?$")
    for index, line in enumerate(lines):
        match = pattern.match(line.rstrip("\r\n"))
        if match:
            entity_config_index = index
            entity_config_indent = len(match.group(1))
            break
    if entity_config_index is None:
        return text, None

    child_indent = entity_config_indent + 2
    entity_pattern = re.compile(rf"^\s{{{child_indent}}}{re.escape(entity_id)}\s*:\s*(?:#.*)?$")
    for index in range(entity_config_index + 1, len(lines)):
        stripped = lines[index].strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = _yaml_indent(lines[index])
        if indent <= entity_config_indent:
            break
        if indent == child_indent and entity_pattern.match(lines[index].rstrip("\r\n")):
            end_index = index + 1
            while end_index < len(lines):
                end_stripped = lines[end_index].strip()
                if end_stripped and _yaml_indent(lines[end_index]) <= child_indent:
                    break
                end_index += 1
            removed_block = lines[index:end_index]
            return "".join([*lines[:index], *lines[end_index:]]), removed_block

    return text, None


def _insert_filter_list_item(text: str, list_key: str, entity_id: str) -> tuple[str, list[str]]:
    if not entity_id:
        raise HomeAssistantError("Cannot add empty filter entity")

    lines = text.splitlines(keepends=True)
    newline = "\r\n" if "\r\n" in text else "\n"
    key_pattern = re.compile(rf"^(\s*){re.escape(list_key)}\s*:\s*(?:#.*)?$")
    inline_empty_pattern = re.compile(rf"^(\s*){re.escape(list_key)}\s*:\s*\[\]\s*(?:#.*)?$")

    for index, line in enumerate(lines):
        stripped_line = line.rstrip("\r\n")
        inline_match = inline_empty_pattern.match(stripped_line)
        if inline_match:
            list_indent = len(inline_match.group(1))
            item_indent = " " * (list_indent + 2)
            block = [
                f"{' ' * list_indent}{list_key}:{newline}",
                f"{item_indent}- {entity_id}{newline}",
            ]
            return "".join([*lines[:index], *block, *lines[index + 1 :]]), block

        match = key_pattern.match(stripped_line)
        if not match:
            continue

        list_indent = len(match.group(1))
        insert_index = len(lines)
        for child_index in range(index + 1, len(lines)):
            child = lines[child_index].strip()
            if not child or child.startswith("#"):
                continue
            if _yaml_indent(lines[child_index]) <= list_indent:
                insert_index = child_index
                break

        block = [f"{' ' * (list_indent + 2)}- {entity_id}{newline}"]
        new_lines = [*lines[:insert_index], *block, *lines[insert_index:]]
        return "".join(new_lines), block

    filter_pattern = re.compile(r"^(\s*)filter\s*:\s*(?:#.*)?$")
    for index, line in enumerate(lines):
        match = filter_pattern.match(line.rstrip("\r\n"))
        if not match:
            continue

        filter_indent = len(match.group(1))
        insert_index = len(lines)
        for child_index in range(index + 1, len(lines)):
            child = lines[child_index].strip()
            if not child or child.startswith("#"):
                continue
            if _yaml_indent(lines[child_index]) <= filter_indent:
                insert_index = child_index
                break

        key_indent = filter_indent + 2
        block = [
            f"{' ' * key_indent}{list_key}:{newline}",
            f"{' ' * (key_indent + 2)}- {entity_id}{newline}",
        ]
        new_lines = [*lines[:insert_index], *block, *lines[insert_index:]]
        return "".join(new_lines), block

    raise HomeAssistantError("filter block not found in Alexa YAML")


def _remove_filter_list_item(text: str, list_key: str, entity_id: str) -> tuple[str, str | None]:
    if not entity_id:
        return text, None

    lines = text.splitlines(keepends=True)
    key_pattern = re.compile(rf"^(\s*){re.escape(list_key)}\s*:\s*(?:#.*)?$")
    item_pattern = re.compile(rf"^\s*-\s*{re.escape(entity_id)}\s*(?:#.*)?$")

    for index, line in enumerate(lines):
        match = key_pattern.match(line.rstrip("\r\n"))
        if not match:
            continue

        list_indent = len(match.group(1))
        for child_index in range(index + 1, len(lines)):
            child = lines[child_index].strip()
            if not child:
                continue
            if child.startswith("#"):
                continue
            if _yaml_indent(lines[child_index]) <= list_indent:
                break
            if item_pattern.match(lines[child_index].rstrip("\r\n")):
                removed_line = lines[child_index]
                new_lines = [*lines[:child_index], *lines[child_index + 1 :]]
                return "".join(new_lines), removed_line

    return text, None


def _selected_yaml_actions(actions: Any) -> list[dict[str, Any]]:
    if not isinstance(actions, list):
        return []
    selected: list[dict[str, Any]] = []
    for action in actions:
        if not isinstance(action, dict):
            continue
        service = str(action.get("service") or "")
        if not service.startswith("yaml_"):
            continue
        selected.append({**action, "promoted_from_selected_actions": True})
    return selected


def _apply_alexa_yaml_plan_to_text(
    text: str,
    plan_report: dict[str, Any],
    *,
    max_actions: int,
    selected_actions: list[dict[str, Any]] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    payload = yaml.safe_load(text) or {}
    if not isinstance(payload, dict):
        raise HomeAssistantError("Alexa YAML must contain a mapping")
    existing_entity_config = _entity_config_from_payload(payload)
    existing_include_entities = _filter_entities_from_payload(payload, "include_entities")
    existing_exclude_entities = _filter_entities_from_payload(payload, "exclude_entities")

    working_text = text
    results: list[dict[str, Any]] = []
    processed = 0
    source_actions = selected_actions if selected_actions is not None else plan_report.get("safe_actions", [])
    for action in source_actions:
        if not isinstance(action, dict):
            continue
        if processed >= max_actions:
            results.append({"status": "SKIPPED", "reason": "max_actions_reached", "service": action.get("service")})
            continue
        service = str(action.get("service") or "")
        data = action.get("data") if isinstance(action.get("data"), dict) else {}
        entity_id = str(data.get("entity_id") or "")
        entity_config = data.get("entity_config") if isinstance(data.get("entity_config"), dict) else {}
        base = {
            "service": service,
            "data": data,
            "source_endpoint": action.get("source_endpoint") if isinstance(action.get("source_endpoint"), dict) else {},
            "reason": action.get("reason"),
        }
        if service == "yaml_add_entity_config":
            if not entity_id or not entity_config:
                results.append({**base, "status": "SKIPPED", "reason": "missing_entity_config_data"})
                continue
            if entity_id in existing_entity_config:
                results.append({**base, "status": "SKIPPED", "reason": "entity_config_already_exists"})
                continue
            working_text, inserted_block = _insert_entity_config_block(working_text, entity_id, entity_config)
            existing_entity_config[entity_id] = entity_config
            processed += 1
            results.append(
                {
                    **base,
                    "status": "PLANNED",
                    "inserted_block": "".join(inserted_block),
                }
            )
            continue

        if service == "yaml_remove_entity_config":
            if not entity_id:
                results.append({**base, "status": "SKIPPED", "reason": "missing_entity_id"})
                continue
            if entity_id not in existing_entity_config:
                results.append({**base, "status": "SKIPPED", "reason": "entity_config_not_found"})
                continue
            working_text, removed_block = _remove_entity_config_block(working_text, entity_id)
            if removed_block is None:
                results.append({**base, "status": "SKIPPED", "reason": "entity_config_block_not_found"})
                continue
            existing_entity_config.pop(entity_id, None)
            processed += 1
            results.append(
                {
                    **base,
                    "status": "PLANNED",
                    "removed_block": "".join(removed_block),
                }
            )
            continue

        if service == "yaml_add_exclude_entity":
            if not entity_id:
                results.append({**base, "status": "SKIPPED", "reason": "missing_entity_id"})
                continue
            if entity_id in existing_exclude_entities:
                results.append({**base, "status": "SKIPPED", "reason": "entity_already_in_exclude_entities"})
                continue
            if entity_id in existing_include_entities:
                results.append({**base, "status": "SKIPPED", "reason": "entity_still_in_include_entities"})
                continue
            working_text, inserted_block = _insert_filter_list_item(working_text, "exclude_entities", entity_id)
            existing_exclude_entities.add(entity_id)
            processed += 1
            results.append(
                {
                    **base,
                    "status": "PLANNED",
                    "inserted_block": "".join(inserted_block),
                }
            )
            continue

        if service == "yaml_add_include_entity":
            if not entity_id:
                results.append({**base, "status": "SKIPPED", "reason": "missing_entity_id"})
                continue
            if entity_id in existing_include_entities:
                results.append({**base, "status": "SKIPPED", "reason": "entity_already_in_include_entities"})
                continue
            if entity_id in existing_exclude_entities:
                results.append({**base, "status": "SKIPPED", "reason": "entity_in_exclude_entities"})
                continue
            working_text, inserted_block = _insert_filter_list_item(working_text, "include_entities", entity_id)
            existing_include_entities.add(entity_id)
            processed += 1
            results.append(
                {
                    **base,
                    "status": "PLANNED",
                    "inserted_block": "".join(inserted_block),
                }
            )
            continue

        if service == "yaml_remove_include_entity":
            if not entity_id:
                results.append({**base, "status": "SKIPPED", "reason": "missing_entity_id"})
                continue
            if entity_id not in existing_include_entities:
                results.append({**base, "status": "SKIPPED", "reason": "entity_not_in_include_entities"})
                continue
            working_text, removed_line = _remove_filter_list_item(working_text, "include_entities", entity_id)
            if removed_line is None:
                results.append({**base, "status": "SKIPPED", "reason": "include_entity_line_not_found"})
                continue
            existing_include_entities.discard(entity_id)
            processed += 1
            results.append(
                {
                    **base,
                    "status": "PLANNED",
                    "removed_line": removed_line,
                }
            )
            continue

        if service:
            results.append({**base, "status": "SKIPPED", "reason": "unsupported_yaml_plan_action"})
            continue
        results.append({**base, "status": "SKIPPED", "reason": "missing_yaml_plan_action_service"})

    parsed = yaml.safe_load(working_text) or {}
    if not isinstance(parsed, dict) or not isinstance(_entity_config_from_payload(parsed), dict):
        raise HomeAssistantError("Generated Alexa YAML did not validate")
    return working_text, results
