"""Base entity for Garden Monitor."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_NAME, DOMAIN
from .coordinator import GardenCoordinator


class GardenEntity(CoordinatorEntity[GardenCoordinator]):
    """Shared device info and unique ids."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GardenCoordinator, key: str, name: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=DEFAULT_NAME,
            manufacturer="Garden Monitor",
            model="Claude grow tent analysis",
        )

    @property
    def report(self) -> dict | None:
        return self.coordinator.data.report if self.coordinator.data else None

    @property
    def available(self) -> bool:
        return super().available and self.report is not None
