"""Garden Monitor: camera snapshots analyzed by Claude, exposed as Home Assistant entities."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, SERVICE_ANALYZE_NOW
from .coordinator import GardenCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.IMAGE]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type GardenConfigEntry = ConfigEntry[GardenCoordinator]

ANALYZE_SCHEMA = vol.Schema({vol.Optional("config_entry_id"): cv.string})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the analyze_now action."""

    async def analyze_now(call: ServiceCall) -> None:
        wanted = call.data.get("config_entry_id")
        entries = [
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.state is ConfigEntryState.LOADED and (wanted is None or e.entry_id == wanted)
        ]
        if not entries:
            raise HomeAssistantError("No loaded Garden Monitor entry found")
        for entry in entries:
            await entry.runtime_data.async_analyze_now()

    hass.services.async_register(DOMAIN, SERVICE_ANALYZE_NOW, analyze_now, ANALYZE_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GardenConfigEntry) -> bool:
    coordinator = GardenCoordinator(hass, entry)
    await coordinator.async_load_saved()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GardenConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: GardenConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
