"""Config flow for AlexaSurfaceManager."""

from __future__ import annotations

import json
from typing import Any

import voluptuous as vol

from homeassistant import config_entries

from .const import CONF_ACCOUNT, CONF_OUTPUT_DIR, CONF_ROOM_NAME_MAP, DEFAULT_OUTPUT_DIR, DOMAIN


def _parse_room_map(value: str | None) -> dict[str, str]:
    if not value:
        return {}
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("room_name_map must be a JSON object")
    return {str(key): str(item) for key, item in parsed.items()}


def _room_map_text(options: dict[str, Any]) -> str:
    mapping = options.get(CONF_ROOM_NAME_MAP) or {}
    return json.dumps(mapping, ensure_ascii=False, indent=2) if mapping else ""


class AlexaSurfaceManagerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a AlexaSurfaceManager config flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> config_entries.FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                room_map = _parse_room_map(user_input.get(CONF_ROOM_NAME_MAP))
            except (json.JSONDecodeError, ValueError):
                errors[CONF_ROOM_NAME_MAP] = "invalid_room_name_map"
            else:
                await self.async_set_unique_id(DOMAIN)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="Alexa Surface Manager",
                    data={CONF_ACCOUNT: user_input.get(CONF_ACCOUNT) or ""},
                    options={
                        CONF_OUTPUT_DIR: user_input.get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR,
                        CONF_ROOM_NAME_MAP: room_map,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_ACCOUNT, default=""): str,
                    vol.Optional(CONF_OUTPUT_DIR, default=DEFAULT_OUTPUT_DIR): str,
                    vol.Optional(CONF_ROOM_NAME_MAP, default=""): str,
                }
            ),
            errors=errors,
        )

    async def async_step_import(self, import_config: dict[str, Any] | None = None) -> config_entries.FlowResult:
        """Create a config entry from legacy YAML configuration.

        Single-instance: aborts if a AlexaSurfaceManager entry already exists. Maps
        account -> entry.data and output_dir/room_name_map -> entry.options,
        preserving defaults for missing optional fields.
        """
        conf = import_config or {}
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        room_map = conf.get(CONF_ROOM_NAME_MAP)
        if not isinstance(room_map, dict):
            room_map = {}
        return self.async_create_entry(
            title="Alexa Surface Manager",
            data={CONF_ACCOUNT: conf.get(CONF_ACCOUNT) or ""},
            options={
                CONF_OUTPUT_DIR: conf.get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR,
                CONF_ROOM_NAME_MAP: {str(k): str(v) for k, v in room_map.items()},
            },
        )

    @staticmethod
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        """Return the options flow."""
        return AlexaSurfaceManagerOptionsFlow(config_entry)


class AlexaSurfaceManagerOptionsFlow(config_entries.OptionsFlow):
    """Handle AlexaSurfaceManager options."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> config_entries.FlowResult:
        """Manage options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                room_map = _parse_room_map(user_input.get(CONF_ROOM_NAME_MAP))
            except (json.JSONDecodeError, ValueError):
                errors[CONF_ROOM_NAME_MAP] = "invalid_room_name_map"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_OUTPUT_DIR: user_input.get(CONF_OUTPUT_DIR) or DEFAULT_OUTPUT_DIR,
                        CONF_ROOM_NAME_MAP: room_map,
                    },
                )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_OUTPUT_DIR,
                        default=self._config_entry.options.get(CONF_OUTPUT_DIR, DEFAULT_OUTPUT_DIR),
                    ): str,
                    vol.Optional(CONF_ROOM_NAME_MAP, default=_room_map_text(self._config_entry.options)): str,
                }
            ),
            errors=errors,
        )
