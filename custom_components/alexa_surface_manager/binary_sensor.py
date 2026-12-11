"""Diagnostic binary sensor for AlexaSurfaceManager."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .const import DOMAIN
from .diagnostics_coordinator import async_get_diagnostics_coordinator, diagnostic_value

_ATTENTION_SIGNALS = (
    ("findings_total",),
    ("alexa_session_status",),
    ("voice_ready_status",),
    ("voice_ready_counts", "critical"),
    ("voice_ready_counts", "warnings"),
    ("post_discovery_status",),
    ("post_discovery_counts", "drift_total"),
    ("post_discovery_counts", "needs_diff_after_discovery"),
    ("post_discovery_counts", "discovery_failed"),
    ("attention_status",),
    ("attention_counts", "critical"),
    ("attention_counts", "warnings"),
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: dict[str, Any],
    async_add_entities: AddEntitiesCallback,
    discovery_info: dict[str, Any] | None = None,
) -> None:
    """Set up the AlexaSurfaceManager diagnostic binary sensor from YAML discovery."""
    coordinator = await async_get_diagnostics_coordinator(hass)
    async_add_entities([AlexaSurfaceManagerNeedsAttentionBinarySensor(coordinator)])


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the AlexaSurfaceManager diagnostic binary sensor from a config entry."""
    coordinator = await async_get_diagnostics_coordinator(hass)
    async_add_entities([AlexaSurfaceManagerNeedsAttentionBinarySensor(coordinator)])


class AlexaSurfaceManagerNeedsAttentionBinarySensor(
    CoordinatorEntity[DataUpdateCoordinator[dict[str, Any]]],
    BinarySensorEntity,
):
    """Report whether any available diagnostic signal needs attention."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:alert-circle-check-outline"
    _attr_name = "Alexa Surface Manager Needs Attention"
    _attr_unique_id = f"{DOMAIN}_needs_attention"

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None

    @property
    def is_on(self) -> bool | None:
        result = None
        for path in _ATTENTION_SIGNALS:
            value = diagnostic_value(self.coordinator.data, path)
            if value is None:
                continue
            if (isinstance(value, int) and value > 0) or value in {"error", "critical", "warning"}:
                return True
            result = False
        return result

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, "diagnostics")},
            "name": "AlexaSurfaceManager",
            "manufacturer": "Codex",
        }
