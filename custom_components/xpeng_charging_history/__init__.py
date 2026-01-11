"""The XPeng Charging History integration."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import config_validation as cv
import voluptuous as vol

from .const import (
    ATTR_CHARGING_COST,
    ATTR_CHARGING_TYPE,
    ATTR_END_DATE,
    ATTR_LIMIT,
    ATTR_LOCATION_NAME,
    ATTR_NOTES,
    ATTR_SESSION_ID,
    ATTR_START_DATE,
    ATTR_VEHICLE_ID,
    CONF_MQTT_TOPIC,
    CONF_VEHICLE_NAME,
    DOMAIN,
    EVENT_CHARGING_STARTED,
    EVENT_CHARGING_STOPPED,
    EVENT_TYPE_START,
    EVENT_TYPE_STOP,
    EVENT_TYPE_UPDATE,
)
from .models import ChargingSession
from .storage import ChargingHistoryStorage

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]


@dataclass
class XPengChargingHistoryData:
    """Runtime data for the integration."""

    storage: ChargingHistoryStorage
    unsubscribe_mqtt: Callable[[], None] | None = None
    vehicle_id: str = ""
    vehicle_name: str = ""


type XPengChargingHistoryConfigEntry = ConfigEntry[XPengChargingHistoryData]


async def async_setup_entry(
    hass: HomeAssistant, entry: XPengChargingHistoryConfigEntry
) -> bool:
    """Set up XPeng Charging History from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    mqtt_topic = entry.data[CONF_MQTT_TOPIC]
    vehicle_name = entry.data[CONF_VEHICLE_NAME]
    # Use topic as vehicle ID (unique identifier)
    vehicle_id = mqtt_topic.replace("/", "_")

    # Initialize storage (shared across all entries)
    if "storage" not in hass.data[DOMAIN]:
        storage = ChargingHistoryStorage(hass)
        await storage.async_load()
        hass.data[DOMAIN]["storage"] = storage
    else:
        storage = hass.data[DOMAIN]["storage"]

    # Ensure vehicle exists in storage
    storage.get_or_create_vehicle(vehicle_id, vehicle_name)

    # Create runtime data
    runtime_data = XPengChargingHistoryData(
        storage=storage,
        vehicle_id=vehicle_id,
        vehicle_name=vehicle_name,
    )

    # Set up MQTT subscription
    @callback
    def message_received(msg: mqtt.ReceiveMessage) -> None:
        """Handle incoming MQTT message."""
        try:
            payload = json.loads(msg.payload)
            _LOGGER.debug("Received charging event: %s", payload)
            hass.async_create_task(
                handle_charging_event(hass, storage, vehicle_id, payload)
            )
        except json.JSONDecodeError as err:
            _LOGGER.error("Failed to parse MQTT message: %s", err)
        except Exception as err:
            _LOGGER.exception("Error handling charging event: %s", err)

    runtime_data.unsubscribe_mqtt = await mqtt.async_subscribe(
        hass, mqtt_topic, message_received, qos=1
    )

    # Store runtime data
    entry.runtime_data = runtime_data
    hass.data[DOMAIN][entry.entry_id] = runtime_data

    # Register services (only once)
    if not hass.services.has_service(DOMAIN, "update_session"):
        await async_register_services(hass)

    # Set up platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def handle_charging_event(
    hass: HomeAssistant,
    storage: ChargingHistoryStorage,
    vehicle_id: str,
    payload: dict[str, Any],
) -> None:
    """Handle a charging event from MQTT."""
    event_type = payload.get("eventType", "").lower()

    # If no eventType, infer from isActive
    if not event_type:
        is_active = payload.get("isActive", False)
        current = storage.get_current_session(vehicle_id)
        if is_active and current is None:
            event_type = EVENT_TYPE_START
        elif is_active and current is not None:
            event_type = EVENT_TYPE_UPDATE
        elif not is_active:
            event_type = EVENT_TYPE_STOP

    session = ChargingSession.from_mqtt_payload(payload)

    if event_type == EVENT_TYPE_START:
        _LOGGER.info("Charging started for %s: session %s", vehicle_id, session.id)
        storage.set_current_session(vehicle_id, session)
        hass.bus.async_fire(
            EVENT_CHARGING_STARTED,
            {"vehicle_id": vehicle_id, "session_id": session.id},
        )

    elif event_type == EVENT_TYPE_UPDATE:
        current = storage.get_current_session(vehicle_id)
        if current and current.id == session.id:
            current.update_from_payload(payload)
            _LOGGER.debug("Updated session %s for %s", session.id, vehicle_id)
        else:
            # New session started without explicit start event
            storage.set_current_session(vehicle_id, session)

    elif event_type == EVENT_TYPE_STOP:
        _LOGGER.info("Charging stopped for %s: session %s", vehicle_id, session.id)
        storage.set_current_session(vehicle_id, None)
        # Add to history
        await storage.async_add_session(vehicle_id, session)
        hass.bus.async_fire(
            EVENT_CHARGING_STOPPED,
            {
                "vehicle_id": vehicle_id,
                "session_id": session.id,
                "energy_kwh": session.energy_added_kwh,
                "duration_seconds": session.duration_seconds,
                "cost": session.charging_cost,
            },
        )

    else:
        # Unknown event type - treat as update
        current = storage.get_current_session(vehicle_id)
        if current:
            current.update_from_payload(payload)
        elif session.is_active:
            storage.set_current_session(vehicle_id, session)


async def async_register_services(hass: HomeAssistant) -> None:
    """Register integration services."""

    async def handle_update_session(call: ServiceCall) -> None:
        """Handle update_session service call."""
        session_id = call.data[ATTR_SESSION_ID]
        vehicle_id = call.data.get(ATTR_VEHICLE_ID)

        # Find the vehicle if not specified
        storage: ChargingHistoryStorage = hass.data[DOMAIN]["storage"]
        if not vehicle_id:
            # Search all vehicles for the session
            for vid, entry_data in hass.data[DOMAIN].items():
                if vid == "storage":
                    continue
                if isinstance(entry_data, XPengChargingHistoryData):
                    sessions = storage.get_sessions(entry_data.vehicle_id)
                    if any(s.id == session_id for s in sessions):
                        vehicle_id = entry_data.vehicle_id
                        break

        if not vehicle_id:
            _LOGGER.error("Could not find session %s", session_id)
            return

        updates = {}
        if ATTR_CHARGING_COST in call.data:
            updates["charging_cost"] = call.data[ATTR_CHARGING_COST]
        if ATTR_LOCATION_NAME in call.data:
            updates["location_name"] = call.data[ATTR_LOCATION_NAME]
        if ATTR_NOTES in call.data:
            updates["notes"] = call.data[ATTR_NOTES]
        if ATTR_CHARGING_TYPE in call.data:
            updates["charging_type"] = call.data[ATTR_CHARGING_TYPE]

        result = await storage.async_update_session(vehicle_id, session_id, updates)
        if result:
            _LOGGER.info("Updated session %s", session_id)
        else:
            _LOGGER.warning("Failed to update session %s", session_id)

    async def handle_delete_session(call: ServiceCall) -> None:
        """Handle delete_session service call."""
        session_id = call.data[ATTR_SESSION_ID]
        vehicle_id = call.data.get(ATTR_VEHICLE_ID)

        storage: ChargingHistoryStorage = hass.data[DOMAIN]["storage"]
        if not vehicle_id:
            for vid, entry_data in hass.data[DOMAIN].items():
                if vid == "storage":
                    continue
                if isinstance(entry_data, XPengChargingHistoryData):
                    sessions = storage.get_sessions(entry_data.vehicle_id)
                    if any(s.id == session_id for s in sessions):
                        vehicle_id = entry_data.vehicle_id
                        break

        if not vehicle_id:
            _LOGGER.error("Could not find session %s", session_id)
            return

        result = await storage.async_delete_session(vehicle_id, session_id)
        if result:
            _LOGGER.info("Deleted session %s", session_id)
        else:
            _LOGGER.warning("Failed to delete session %s", session_id)

    async def handle_get_history(call: ServiceCall) -> dict[str, Any]:
        """Handle get_history service call."""
        vehicle_id = call.data[ATTR_VEHICLE_ID]
        limit = call.data.get(ATTR_LIMIT)
        start_date = call.data.get(ATTR_START_DATE)
        end_date = call.data.get(ATTR_END_DATE)

        storage: ChargingHistoryStorage = hass.data[DOMAIN]["storage"]
        sessions = storage.get_sessions(
            vehicle_id,
            limit=limit,
            start_date=start_date,
            end_date=end_date,
        )

        return {
            "sessions": [s.to_dict() for s in sessions],
            "count": len(sessions),
        }

    async def handle_recalculate_statistics(call: ServiceCall) -> None:
        """Handle recalculate_statistics service call."""
        vehicle_id = call.data[ATTR_VEHICLE_ID]

        storage: ChargingHistoryStorage = hass.data[DOMAIN]["storage"]
        result = await storage.async_recalculate_statistics(vehicle_id)
        if result:
            _LOGGER.info("Recalculated statistics for %s", vehicle_id)
        else:
            _LOGGER.warning("Failed to recalculate statistics for %s", vehicle_id)

    # Register services
    hass.services.async_register(
        DOMAIN,
        "update_session",
        handle_update_session,
        schema=vol.Schema(
            {
                vol.Required(ATTR_SESSION_ID): cv.string,
                vol.Optional(ATTR_VEHICLE_ID): cv.string,
                vol.Optional(ATTR_CHARGING_COST): vol.Coerce(float),
                vol.Optional(ATTR_LOCATION_NAME): cv.string,
                vol.Optional(ATTR_NOTES): cv.string,
                vol.Optional(ATTR_CHARGING_TYPE): vol.In(["ac", "dc"]),
            }
        ),
    )

    hass.services.async_register(
        DOMAIN,
        "delete_session",
        handle_delete_session,
        schema=vol.Schema(
            {
                vol.Required(ATTR_SESSION_ID): cv.string,
                vol.Optional(ATTR_VEHICLE_ID): cv.string,
            }
        ),
    )

    hass.services.async_register(
        DOMAIN,
        "get_history",
        handle_get_history,
        schema=vol.Schema(
            {
                vol.Required(ATTR_VEHICLE_ID): cv.string,
                vol.Optional(ATTR_LIMIT): vol.Coerce(int),
                vol.Optional(ATTR_START_DATE): cv.string,
                vol.Optional(ATTR_END_DATE): cv.string,
            }
        ),
        supports_response=True,
    )

    hass.services.async_register(
        DOMAIN,
        "recalculate_statistics",
        handle_recalculate_statistics,
        schema=vol.Schema(
            {
                vol.Required(ATTR_VEHICLE_ID): cv.string,
            }
        ),
    )


async def async_unload_entry(
    hass: HomeAssistant, entry: XPengChargingHistoryConfigEntry
) -> bool:
    """Unload a config entry."""
    # Unsubscribe from MQTT
    if entry.runtime_data.unsubscribe_mqtt:
        entry.runtime_data.unsubscribe_mqtt()

    # Unload platforms
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

        # If no more entries, remove storage and services
        remaining = [
            k for k in hass.data[DOMAIN].keys() if k != "storage"
        ]
        if not remaining:
            hass.data[DOMAIN].pop("storage", None)
            # Unregister services
            for service in ["update_session", "delete_session", "get_history", "recalculate_statistics"]:
                hass.services.async_remove(DOMAIN, service)

    return unload_ok
