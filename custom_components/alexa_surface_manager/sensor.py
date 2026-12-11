"""Diagnostic sensors for AlexaSurfaceManager."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .const import DOMAIN
from .diagnostics_coordinator import async_get_diagnostics_coordinator, diagnostic_value


@dataclass(frozen=True, kw_only=True)
class AlexaSurfaceManagerSensorDescription(SensorEntityDescription):
    """Describe a AlexaSurfaceManager diagnostic sensor."""

    value_path: tuple[str, ...]


SENSORS = (
    AlexaSurfaceManagerSensorDescription(
        key="findings_total",
        name="Alexa Surface Manager Findings Total",
        value_path=("findings_total",),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="homeless_endpoints",
        name="Alexa Surface Manager Homeless Endpoints",
        value_path=("sections", "homeless_endpoints"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="duplicate_endpoint_names",
        name="Alexa Surface Manager Duplicate Endpoint Names",
        value_path=("sections", "duplicate_endpoint_names"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="last_report",
        name="Alexa Surface Manager Last Report",
        value_path=("last_report_service",),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="inventory_added",
        name="Alexa Surface Manager Inventory Added",
        value_path=("inventory_diff_counts", "endpoints_added"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="inventory_removed",
        name="Alexa Surface Manager Inventory Removed",
        value_path=("inventory_diff_counts", "endpoints_removed"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="inventory_changed",
        name="Alexa Surface Manager Inventory Changed",
        value_path=("inventory_diff_counts", "endpoint_room_changes"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="alexa_session_status",
        name="Alexa Surface Manager Session Status",
        value_path=("alexa_session_status",),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="alexa_session_endpoints",
        name="Alexa Surface Manager Session Endpoints",
        value_path=("alexa_session_counts", "endpoints"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="voice_critical",
        name="Alexa Surface Manager Voice Critical",
        value_path=("voice_ready_counts", "critical"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="voice_warnings",
        name="Alexa Surface Manager Voice Warnings",
        value_path=("voice_ready_counts", "warnings"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="voice_ready_actions",
        name="Alexa Surface Manager Voice Ready Actions",
        value_path=("voice_ready_counts", "ready_actions"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="voice_status",
        name="Alexa Surface Manager Voice Status",
        value_path=("voice_ready_status",),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="post_discovery_drift",
        name="Alexa Surface Manager Post Discovery Drift",
        value_path=("post_discovery_counts", "drift_total"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="post_discovery_needs_diff",
        name="Alexa Surface Manager Post Discovery Needs Diff",
        value_path=("post_discovery_counts", "needs_diff_after_discovery"),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="post_discovery_status",
        name="Alexa Surface Manager Post Discovery Status",
        value_path=("post_discovery_status",),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="attention_status",
        name="Alexa Surface Manager Attention Status",
        value_path=("attention_status",),
    ),
    AlexaSurfaceManagerSensorDescription(
        key="attention_quick_actions",
        name="Alexa Surface Manager Attention Quick Actions",
        value_path=("attention_counts", "quick_actions"),
    ),
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: dict[str, Any],
    async_add_entities: AddEntitiesCallback,
    discovery_info: dict[str, Any] | None = None,
) -> None:
    """Set up AlexaSurfaceManager diagnostic sensors from YAML discovery."""
    coordinator = await async_get_diagnostics_coordinator(hass)
    async_add_entities([AlexaSurfaceManagerDiagnosticSensor(coordinator, description) for description in SENSORS])


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up AlexaSurfaceManager diagnostic sensors from a config entry."""
    coordinator = await async_get_diagnostics_coordinator(hass)
    async_add_entities([AlexaSurfaceManagerDiagnosticSensor(coordinator, description) for description in SENSORS])


class AlexaSurfaceManagerDiagnosticSensor(CoordinatorEntity[DataUpdateCoordinator[dict[str, Any]]], SensorEntity):
    """A AlexaSurfaceManager diagnostic sensor."""

    _attr_icon = "mdi:cloud-search"

    def __init__(
        self,
        coordinator: DataUpdateCoordinator[dict[str, Any]],
        description: AlexaSurfaceManagerSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_name = description.name
        self._attr_unique_id = f"{DOMAIN}_{description.key}"

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> int | str | None:
        return diagnostic_value(self.coordinator.data, self.entity_description.value_path)

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, "diagnostics")},
            "name": "AlexaSurfaceManager",
            "manufacturer": "Codex",
        }
