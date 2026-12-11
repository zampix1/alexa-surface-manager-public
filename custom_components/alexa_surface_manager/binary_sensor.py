"""Diagnostic binary sensor for AlexaSurfaceManager."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .const import DOMAIN
from .diagnostics_coordinator import async_get_diagnostics_coordinator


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
    """Report whether the latest AlexaSurfaceManager repair plan needs attention."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:alert-circle-check-outline"
    _attr_name = "Alexa Surface Manager Needs Attention"
    _attr_unique_id = f"{DOMAIN}_needs_attention"

    @property
    def available(self) -> bool:
        return bool(self.coordinator.data and self.coordinator.data.get("available"))

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data or {}
        findings_total = data.get("findings_total")
        voice_counts = data.get("voice_ready_counts") if isinstance(data.get("voice_ready_counts"), dict) else {}
        voice_attention = int(voice_counts.get("critical") or 0) + int(voice_counts.get("warnings") or 0)
        post_counts = data.get("post_discovery_counts") if isinstance(data.get("post_discovery_counts"), dict) else {}
        post_attention = (
            int(post_counts.get("drift_total") or 0)
            + int(post_counts.get("needs_diff_after_discovery") or 0)
            + int(post_counts.get("discovery_failed") or 0)
        )
        session_attention = data.get("alexa_session_status") == "error"
        attention_counts = data.get("attention_counts") if isinstance(data.get("attention_counts"), dict) else {}
        attention_attention = int(attention_counts.get("critical") or 0) + int(attention_counts.get("warnings") or 0)
        if session_attention:
            return True
        if attention_attention:
            return True
        if post_attention:
            return True
        if voice_attention:
            return True
        if findings_total is None:
            return None
        return int(findings_total) > 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        return {
            "findings_total": data.get("findings_total"),
            "sections": data.get("sections") or {},
            "repair_plan_path": data.get("repair_plan_path"),
            "last_report_path": data.get("last_report_path"),
            "alexa_session_counts": data.get("alexa_session_counts"),
            "alexa_session_path": data.get("alexa_session_path"),
            "alexa_session_status": data.get("alexa_session_status"),
            "voice_ready_counts": data.get("voice_ready_counts"),
            "voice_ready_path": data.get("voice_ready_path"),
            "voice_ready_status": data.get("voice_ready_status"),
            "post_discovery_counts": data.get("post_discovery_counts"),
            "post_discovery_path": data.get("post_discovery_path"),
            "post_discovery_status": data.get("post_discovery_status"),
            "attention_counts": data.get("attention_counts"),
            "attention_path": data.get("attention_path"),
            "attention_status": data.get("attention_status"),
        }

    @property
    def device_info(self) -> dict[str, Any]:
        return {
            "identifiers": {(DOMAIN, "diagnostics")},
            "name": "AlexaSurfaceManager",
            "manufacturer": "Codex",
        }
