"""Image entity showing the photo Claude last analyzed."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import GardenCoordinator
from .entity import GardenEntity


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([LatestCapture(entry.runtime_data)])


class LatestCapture(GardenEntity, ImageEntity):
    _attr_content_type = "image/jpeg"

    def __init__(self, coordinator: GardenCoordinator) -> None:
        GardenEntity.__init__(self, coordinator, "latest_capture", "Latest capture")
        ImageEntity.__init__(self, coordinator.hass)
        self._attr_image_last_updated = coordinator.data.image_time if coordinator.data else None

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.coordinator.data:
            self._attr_image_last_updated = self.coordinator.data.image_time
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        return self.coordinator.data.image if self.coordinator.data else None
