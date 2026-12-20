"""Config and options flow for Garden Monitor."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .analysis import AnalysisError, AuthError, validate_key
from .const import (
    CONF_API_KEY,
    CONF_ARCHIVE,
    CONF_CAMERA,
    CONF_INTERVAL,
    CONF_LIGHT_ENTITY,
    CONF_LIGHT_THRESHOLD,
    CONF_MODEL,
    CONF_SENSORS,
    CONF_STORAGE_DIR,
    DEFAULT_ARCHIVE,
    DEFAULT_INTERVAL,
    DEFAULT_LIGHT_THRESHOLD,
    DEFAULT_MODEL,
    DEFAULT_NAME,
    DEFAULT_STORAGE_DIR,
    DOMAIN,
)

LIGHT_DOMAINS = ["light", "switch", "binary_sensor", "input_boolean", "sensor"]


def _settings_schema(defaults: Mapping[str, Any]) -> dict:
    """Fields shared by setup and options."""
    schema: dict = {
        vol.Required(
            CONF_INTERVAL, default=defaults.get(CONF_INTERVAL, DEFAULT_INTERVAL)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=5, max=720, step=5, unit_of_measurement="min",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        vol.Required(
            CONF_MODEL, default=defaults.get(CONF_MODEL, DEFAULT_MODEL)
        ): selector.TextSelector(),
        vol.Required(
            CONF_STORAGE_DIR, default=defaults.get(CONF_STORAGE_DIR, DEFAULT_STORAGE_DIR)
        ): selector.TextSelector(),
        vol.Required(
            CONF_ARCHIVE, default=defaults.get(CONF_ARCHIVE, DEFAULT_ARCHIVE)
        ): selector.BooleanSelector(),
    }
    light_key = (
        vol.Optional(CONF_LIGHT_ENTITY, description={"suggested_value": defaults[CONF_LIGHT_ENTITY]})
        if defaults.get(CONF_LIGHT_ENTITY)
        else vol.Optional(CONF_LIGHT_ENTITY)
    )
    schema[light_key] = selector.EntitySelector(selector.EntitySelectorConfig(domain=LIGHT_DOMAINS))
    schema[
        vol.Required(
            CONF_LIGHT_THRESHOLD,
            default=defaults.get(CONF_LIGHT_THRESHOLD, DEFAULT_LIGHT_THRESHOLD),
        )
    ] = selector.NumberSelector(
        selector.NumberSelectorConfig(min=0, max=100000, unit_of_measurement="lx",
                                      mode=selector.NumberSelectorMode.BOX)
    )
    schema[
        vol.Optional(CONF_SENSORS, default=list(defaults.get(CONF_SENSORS, [])))
    ] = selector.EntitySelector(
        selector.EntitySelectorConfig(domain=["sensor", "binary_sensor"], multiple=True)
    )
    return schema


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    data = dict(user_input)
    data[CONF_INTERVAL] = int(data[CONF_INTERVAL])
    if not data.get(CONF_LIGHT_ENTITY):
        data.pop(CONF_LIGHT_ENTITY, None)
    return data


class GardenMonitorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up Garden Monitor from the UI."""

    VERSION = 1

    async def _check_key(self, api_key: str) -> str | None:
        try:
            await validate_key(async_get_clientsession(self.hass), api_key)
        except AuthError:
            return "invalid_auth"
        except AnalysisError:
            return "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_CAMERA])
            self._abort_if_unique_id_configured()
            if error := await self._check_key(user_input[CONF_API_KEY]):
                errors["base"] = error
            else:
                return self.async_create_entry(title=DEFAULT_NAME, data=_clean(user_input))

        schema = {
            vol.Required(CONF_API_KEY): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            ),
            vol.Required(CONF_CAMERA): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="camera")
            ),
            **_settings_schema(user_input or {}),
        }
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema), errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if error := await self._check_key(user_input[CONF_API_KEY]):
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_API_KEY): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return GardenMonitorOptionsFlow()


class GardenMonitorOptionsFlow(OptionsFlow):
    """Change schedule, model, light gate, sensors and storage after setup."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_clean(user_input))
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(_settings_schema(current))
        )
