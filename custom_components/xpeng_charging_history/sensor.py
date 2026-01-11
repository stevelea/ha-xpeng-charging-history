"""Sensor platform for XPeng Charging History."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTime,
    PERCENTAGE,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval

from . import XPengChargingHistoryData
from .const import CONF_CURRENCY, CONF_VEHICLE_NAME, DEFAULT_CURRENCY, DOMAIN
from .models import ChargingSession, VehicleStatistics
from .storage import ChargingHistoryStorage

_LOGGER = logging.getLogger(__name__)

# Update interval for sensors (seconds)
from datetime import timedelta
UPDATE_INTERVAL = timedelta(seconds=10)


@dataclass(frozen=True, kw_only=True)
class XPengSensorEntityDescription(SensorEntityDescription):
    """Describes XPeng sensor entity."""

    value_fn: Callable[[ChargingSession | None, VehicleStatistics | None, str], Any]
    attr_fn: Callable[[ChargingSession | None, VehicleStatistics | None], dict[str, Any]] | None = None
    is_statistics: bool = False


def get_session_sensors(currency: str) -> list[XPengSensorEntityDescription]:
    """Get session sensor descriptions."""
    return [
        XPengSensorEntityDescription(
            key="charging_status",
            name="Charging Status",
            icon="mdi:ev-station",
            value_fn=lambda s, _, __: "Charging" if s and s.is_active else "Not Charging",
        ),
        XPengSensorEntityDescription(
            key="current_session_energy",
            name="Session Energy",
            native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
            device_class=SensorDeviceClass.ENERGY,
            state_class=SensorStateClass.TOTAL,
            value_fn=lambda s, _, __: round(s.energy_added_kwh, 2) if s else 0,
        ),
        XPengSensorEntityDescription(
            key="current_session_duration",
            name="Session Duration",
            native_unit_of_measurement=UnitOfTime.MINUTES,
            device_class=SensorDeviceClass.DURATION,
            icon="mdi:timer",
            value_fn=lambda s, _, __: round(s.duration_seconds / 60, 1) if s else 0,
        ),
        XPengSensorEntityDescription(
            key="current_session_power",
            name="Charging Power",
            native_unit_of_measurement=UnitOfPower.KILO_WATT,
            device_class=SensorDeviceClass.POWER,
            state_class=SensorStateClass.MEASUREMENT,
            value_fn=lambda s, _, __: round(s.max_power_kw, 2) if s else 0,
        ),
        XPengSensorEntityDescription(
            key="current_session_soc",
            name="Current SOC",
            native_unit_of_measurement=PERCENTAGE,
            device_class=SensorDeviceClass.BATTERY,
            state_class=SensorStateClass.MEASUREMENT,
            value_fn=lambda s, _, __: round(s.end_soc, 1) if s else None,
        ),
        XPengSensorEntityDescription(
            key="current_session_soc_gained",
            name="SOC Gained",
            native_unit_of_measurement=PERCENTAGE,
            icon="mdi:battery-plus",
            value_fn=lambda s, _, __: round(s.soc_gained, 1) if s else 0,
        ),
        XPengSensorEntityDescription(
            key="current_session_cost",
            name="Session Cost",
            icon="mdi:currency-usd",
            value_fn=lambda s, _, c: round(s.charging_cost, 2) if s and s.charging_cost else 0,
            attr_fn=lambda s, _: {"currency": "configured"} if s else {},
        ),
        XPengSensorEntityDescription(
            key="charging_type",
            name="Charging Type",
            icon="mdi:ev-plug-type2",
            value_fn=lambda s, _, __: s.charging_type.upper() if s else "Unknown",
        ),
        XPengSensorEntityDescription(
            key="last_charge_time",
            name="Last Charge Time",
            device_class=SensorDeviceClass.TIMESTAMP,
            value_fn=lambda s, _, __: None,  # Special handling in entity
        ),
        XPengSensorEntityDescription(
            key="session_location",
            name="Charging Location",
            icon="mdi:map-marker",
            value_fn=lambda s, _, __: s.location_name if s and s.location_name else "Unknown",
        ),
    ]


STATISTICS_SENSORS: list[XPengSensorEntityDescription] = [
    XPengSensorEntityDescription(
        key="total_energy_charged",
        name="Total Energy Charged",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightning-bolt",
        value_fn=lambda _, stats, __: round(stats.total_energy_kwh, 2) if stats else 0,
        is_statistics=True,
    ),
    XPengSensorEntityDescription(
        key="total_charging_cost",
        name="Total Charging Cost",
        icon="mdi:cash-multiple",
        value_fn=lambda _, stats, __: round(stats.total_cost, 2) if stats else 0,
        is_statistics=True,
    ),
    XPengSensorEntityDescription(
        key="total_charge_sessions",
        name="Total Charge Sessions",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda _, stats, __: stats.total_sessions if stats else 0,
        is_statistics=True,
    ),
    XPengSensorEntityDescription(
        key="average_session_energy",
        name="Average Session Energy",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        icon="mdi:chart-bar",
        value_fn=lambda _, stats, __: round(stats.average_energy_per_session, 2) if stats else 0,
        is_statistics=True,
    ),
    XPengSensorEntityDescription(
        key="average_session_cost",
        name="Average Session Cost",
        icon="mdi:cash",
        value_fn=lambda _, stats, __: round(stats.average_cost_per_session, 2) if stats else 0,
        is_statistics=True,
    ),
    XPengSensorEntityDescription(
        key="charging_history_count",
        name="Stored Sessions",
        icon="mdi:history",
        value_fn=lambda _, stats, __: stats.total_sessions if stats else 0,
        is_statistics=True,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up XPeng Charging History sensors."""
    data: XPengChargingHistoryData = hass.data[DOMAIN][entry.entry_id]
    currency = entry.data.get(CONF_CURRENCY, DEFAULT_CURRENCY)
    vehicle_name = entry.data[CONF_VEHICLE_NAME]

    entities: list[XPengChargingHistorySensor] = []

    # Add session sensors
    for description in get_session_sensors(currency):
        entities.append(
            XPengChargingHistorySensor(
                hass=hass,
                entry=entry,
                description=description,
                storage=data.storage,
                vehicle_id=data.vehicle_id,
                vehicle_name=vehicle_name,
                currency=currency,
            )
        )

    # Add statistics sensors
    for description in STATISTICS_SENSORS:
        entities.append(
            XPengChargingHistorySensor(
                hass=hass,
                entry=entry,
                description=description,
                storage=data.storage,
                vehicle_id=data.vehicle_id,
                vehicle_name=vehicle_name,
                currency=currency,
            )
        )

    async_add_entities(entities)


class XPengChargingHistorySensor(SensorEntity):
    """Representation of an XPeng Charging History sensor."""

    entity_description: XPengSensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        description: XPengSensorEntityDescription,
        storage: ChargingHistoryStorage,
        vehicle_id: str,
        vehicle_name: str,
        currency: str,
    ) -> None:
        """Initialize the sensor."""
        self.entity_description = description
        self._storage = storage
        self._vehicle_id = vehicle_id
        self._vehicle_name = vehicle_name
        self._currency = currency
        self._entry = entry
        self._hass = hass

        self._attr_unique_id = f"{vehicle_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, vehicle_id)},
            name=vehicle_name,
            manufacturer="XPeng",
            model="EV",
        )

        self._unsub_update: Callable[[], None] | None = None

    async def async_added_to_hass(self) -> None:
        """Run when entity is added to hass."""
        await super().async_added_to_hass()

        # Set up periodic updates
        @callback
        def _scheduled_update(_: datetime) -> None:
            """Update the sensor."""
            self.async_schedule_update_ha_state(True)

        self._unsub_update = async_track_time_interval(
            self._hass, _scheduled_update, UPDATE_INTERVAL
        )

        # Initial update
        self.async_schedule_update_ha_state(True)

    async def async_will_remove_from_hass(self) -> None:
        """Run when entity is removed from hass."""
        if self._unsub_update:
            self._unsub_update()
        await super().async_will_remove_from_hass()

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        description = self.entity_description

        if description.is_statistics:
            stats = self._storage.get_statistics(self._vehicle_id)
            return description.value_fn(None, stats, self._currency)
        else:
            # For session sensors, prefer current session, fall back to last
            session = self._storage.get_current_session(self._vehicle_id)
            if session is None:
                session = self._storage.get_last_session(self._vehicle_id)

            # Special handling for last charge time
            if description.key == "last_charge_time":
                last = self._storage.get_last_session(self._vehicle_id)
                if last and last.end_time:
                    try:
                        return datetime.fromisoformat(last.end_time.replace("Z", "+00:00"))
                    except (ValueError, AttributeError):
                        return None
                return None

            return description.value_fn(session, None, self._currency)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra state attributes."""
        attrs: dict[str, Any] = {}
        description = self.entity_description

        if description.is_statistics:
            stats = self._storage.get_statistics(self._vehicle_id)
            if stats:
                attrs["total_duration_hours"] = round(
                    stats.total_duration_seconds / 3600, 1
                )
                attrs["total_soc_gained"] = round(stats.total_soc_gained, 1)
        else:
            session = self._storage.get_current_session(self._vehicle_id)
            if session is None:
                session = self._storage.get_last_session(self._vehicle_id)

            if session:
                attrs["session_id"] = session.id
                attrs["is_active"] = session.is_active
                if description.attr_fn:
                    attrs.update(description.attr_fn(session, None))

        attrs["vehicle_id"] = self._vehicle_id
        attrs["currency"] = self._currency

        return attrs
