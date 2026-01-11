"""Config flow for XPeng Charging History integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_CURRENCY,
    CONF_MQTT_TOPIC,
    CONF_VEHICLE_NAME,
    DEFAULT_CURRENCY,
    DEFAULT_MQTT_TOPIC,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


def get_user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Get the schema for user input."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_VEHICLE_NAME,
                default=defaults.get(CONF_VEHICLE_NAME, ""),
            ): cv.string,
            vol.Required(
                CONF_MQTT_TOPIC,
                default=defaults.get(CONF_MQTT_TOPIC, DEFAULT_MQTT_TOPIC),
            ): cv.string,
            vol.Optional(
                CONF_CURRENCY,
                default=defaults.get(CONF_CURRENCY, DEFAULT_CURRENCY),
            ): cv.string,
        }
    )


class XPengChargingHistoryConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for XPeng Charging History."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Get the options flow for this handler."""
        return XPengChargingHistoryOptionsFlow(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            # Validate input
            vehicle_name = user_input[CONF_VEHICLE_NAME].strip()
            mqtt_topic = user_input[CONF_MQTT_TOPIC].strip()

            if not vehicle_name:
                errors["base"] = "invalid_vehicle_name"
            elif not mqtt_topic:
                errors["base"] = "invalid_mqtt_topic"
            else:
                # Use topic as unique ID to prevent duplicates
                await self.async_set_unique_id(mqtt_topic)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=vehicle_name,
                    data={
                        CONF_VEHICLE_NAME: vehicle_name,
                        CONF_MQTT_TOPIC: mqtt_topic,
                        CONF_CURRENCY: user_input.get(CONF_CURRENCY, DEFAULT_CURRENCY),
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=get_user_schema(),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle reconfiguration."""
        errors: dict[str, str] = {}
        config_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )

        if user_input is not None:
            vehicle_name = user_input[CONF_VEHICLE_NAME].strip()
            mqtt_topic = user_input[CONF_MQTT_TOPIC].strip()

            if not vehicle_name:
                errors["base"] = "invalid_vehicle_name"
            elif not mqtt_topic:
                errors["base"] = "invalid_mqtt_topic"
            else:
                return self.async_update_reload_and_abort(
                    config_entry,
                    unique_id=mqtt_topic,
                    data={
                        CONF_VEHICLE_NAME: vehicle_name,
                        CONF_MQTT_TOPIC: mqtt_topic,
                        CONF_CURRENCY: user_input.get(CONF_CURRENCY, DEFAULT_CURRENCY),
                    },
                    reason="reconfigure_successful",
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=get_user_schema(dict(config_entry.data)),
            errors=errors,
        )


class XPengChargingHistoryOptionsFlow(OptionsFlow):
    """Handle options flow for XPeng Charging History."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize options flow."""
        self.config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle options flow."""
        if user_input is not None:
            # Merge with existing data and reload
            new_data = {**self.config_entry.data, **user_input}
            self.hass.config_entries.async_update_entry(
                self.config_entry, data=new_data
            )
            return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_CURRENCY,
                        default=self.config_entry.data.get(
                            CONF_CURRENCY, DEFAULT_CURRENCY
                        ),
                    ): cv.string,
                }
            ),
        )
