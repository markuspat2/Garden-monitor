"""Sensors for Garden Monitor."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import STATUSES
from .entity import GardenEntity


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            StatusSensor(coordinator, "status", "Status"),
            SummarySensor(coordinator, "summary", "Summary"),
            FlagCountSensor(coordinator, "flag_count", "Flags"),
            LastAnalyzedSensor(coordinator, "last_analyzed", "Last analyzed"),
        ]
    )


class StatusSensor(GardenEntity, SensorEntity):
    """good / warning / alert, with the full report as attributes."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUSES
    _attr_icon = "mdi:sprout"

    @property
    def native_value(self) -> str | None:
        return self.report["overall_status"] if self.report else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        report = self.report or {}
        return {
            "summary": report.get("summary"),
            "observations": report.get("observations", []),
            "flags": report.get("flags", []),
            "recommendations": report.get("recommendations", []),
            "image_quality": report.get("image_quality"),
            "image_notes": report.get("image_notes"),
            "sensor_readings": report.get("sensor_readings", {}),
            "skipped_reason": self.coordinator.data.skipped_reason,
        }


class SummarySensor(GardenEntity, SensorEntity):
    _attr_icon = "mdi:text-box-outline"

    @property
    def native_value(self) -> str | None:
        # States are capped at 255 characters.
        return self.report["summary"][:255] if self.report else None


class FlagCountSensor(GardenEntity, SensorEntity):
    _attr_icon = "mdi:flag-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        return len(self.report["flags"]) if self.report else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"issues": [f["issue"] for f in (self.report or {}).get("flags", [])]}


class LastAnalyzedSensor(GardenEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        return dt_util.parse_datetime(self.report["analyzed_at"]) if self.report else None
