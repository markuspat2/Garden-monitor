"""Binary sensor for Garden Monitor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import GardenEntity


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([NeedsAttention(entry.runtime_data, "needs_attention", "Needs attention")])


class NeedsAttention(GardenEntity, BinarySensorEntity):
    """On when the latest report is a warning or an alert."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        if not self.report:
            return None
        return self.report["overall_status"] != "good"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        report = self.report or {}
        return {
            "status": report.get("overall_status"),
            "issues": [f["issue"] for f in report.get("flags", [])],
        }
