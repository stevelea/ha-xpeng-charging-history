"""Constants for the XPeng Charging History integration."""

from typing import Final

DOMAIN: Final = "xpeng_charging_history"

# Configuration keys
CONF_VEHICLE_NAME: Final = "vehicle_name"
CONF_MQTT_TOPIC: Final = "mqtt_topic"
CONF_CURRENCY: Final = "currency"

# Default values
DEFAULT_CURRENCY: Final = "$"
DEFAULT_MQTT_TOPIC: Final = "vehicles/xpeng/charging"

# Storage
STORAGE_KEY: Final = "xpeng_charging_history"
STORAGE_VERSION: Final = 1

# Event types from MQTT
EVENT_TYPE_START: Final = "start"
EVENT_TYPE_UPDATE: Final = "update"
EVENT_TYPE_STOP: Final = "stop"

# Home Assistant events
EVENT_CHARGING_STARTED: Final = f"{DOMAIN}_charging_started"
EVENT_CHARGING_STOPPED: Final = f"{DOMAIN}_charging_stopped"

# Charging types
CHARGING_TYPE_AC: Final = "ac"
CHARGING_TYPE_DC: Final = "dc"

# Attributes
ATTR_SESSION_ID: Final = "session_id"
ATTR_VEHICLE_ID: Final = "vehicle_id"
ATTR_CHARGING_COST: Final = "charging_cost"
ATTR_LOCATION_NAME: Final = "location_name"
ATTR_NOTES: Final = "notes"
ATTR_CHARGING_TYPE: Final = "charging_type"
ATTR_START_DATE: Final = "start_date"
ATTR_END_DATE: Final = "end_date"
ATTR_LIMIT: Final = "limit"
