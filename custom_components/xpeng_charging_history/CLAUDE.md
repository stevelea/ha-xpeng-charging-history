# CLAUDE.md - XPeng Charging History Integration

This file provides guidance to Claude Code when working with this Home Assistant integration.

## Overview

A Home Assistant custom integration that tracks EV charging sessions via MQTT. Designed for XPeng vehicles but works with any backend publishing charging events in the expected format.

## Architecture

```
MQTT Message → __init__.py (subscriber) → models.py (parse) → storage.py (persist) → sensor.py (display)
```

### Key Files

| File | Purpose |
|------|---------|
| `__init__.py` | Entry point, MQTT subscription, service registration, event handling |
| `models.py` | Data classes: `ChargingSession`, `VehicleStatistics`, `VehicleData` |
| `storage.py` | `ChargingHistoryStorage` class using HA's `Store` for persistence |
| `sensor.py` | 16 sensor entities (session + statistics) |
| `config_flow.py` | UI configuration flow for adding vehicles |
| `const.py` | Constants, config keys, event names |
| `services.yaml` | Service definitions for `update_session`, `delete_session`, etc. |

### Data Flow

1. **MQTT Message Received** → `__init__.py:message_received()` callback
2. **Parse JSON** → `models.py:ChargingSession.from_mqtt_payload()`
3. **Route by Event Type** → `__init__.py:handle_charging_event()`
   - `start`: Create session, set as current, fire event
   - `update`: Update current session fields
   - `stop`: Finalize session, add to history, update stats, fire event
4. **Persist** → `storage.py:async_add_session()`
5. **Update Sensors** → Sensors poll storage every 10 seconds

### Storage Structure

Data stored in `.storage/xpeng_charging_history`:
```json
{
  "vehicles": {
    "vehicles_G6_charging": {
      "name": "G6",
      "sessions": [...],
      "statistics": {
        "total_energy_kwh": 0.0,
        "total_cost": 0.0,
        "total_sessions": 0,
        "total_duration_seconds": 0,
        "total_soc_gained": 0.0
      }
    }
  }
}
```

## MQTT Message Format

### Required Fields
```json
{
  "id": "charge_123456789",
  "startTime": "2026-01-11T12:00:00.000",
  "isActive": true
}
```

### Full Message (all supported fields)
```json
{
  "eventType": "start|update|stop",
  "id": "charge_123456789",
  "startTime": "2026-01-11T12:00:00.000",
  "endTime": "2026-01-11T12:30:00.000",
  "startCumulativeCharge": 15000.0,
  "endCumulativeCharge": 15010.0,
  "energyAddedAh": 0.0,
  "energyAddedKwh": 10.5,
  "startSoc": 50.0,
  "endSoc": 70.0,
  "socGained": 20.0,
  "startOdometer": 10000.0,
  "endOdometer": 10000.0,
  "durationSeconds": 1800,
  "averageChargingRateAh": 0.0,
  "isActive": false,
  "chargingType": "ac",
  "maxPowerKw": 11.0,
  "distanceSinceLastCharge": 50.0,
  "consumptionKwhPer100km": 15.0,
  "previousSessionOdometer": 9950.0,
  "locationName": "Home",
  "chargingCost": 3.50,
  "notes": "Charged overnight"
}
```

### Event Type Inference
If `eventType` is not provided, it's inferred from `isActive`:
- `isActive: true` + no current session → `start`
- `isActive: true` + existing session → `update`
- `isActive: false` → `stop`

## Services

### `xpeng_charging_history.update_session`
```yaml
session_id: "charge_123"  # Required
vehicle_id: "vehicles_G6_charging"  # Optional, auto-detected
charging_cost: 5.00
location_name: "Home"
notes: "Peak rate"
charging_type: "ac"  # or "dc"
```

### `xpeng_charging_history.delete_session`
```yaml
session_id: "charge_123"  # Required
vehicle_id: "vehicles_G6_charging"  # Optional
```

### `xpeng_charging_history.get_history`
```yaml
vehicle_id: "vehicles_G6_charging"  # Required
limit: 10
start_date: "2026-01-01"
end_date: "2026-01-31"
```
Returns response data with `sessions` array and `count`.

### `xpeng_charging_history.recalculate_statistics`
```yaml
vehicle_id: "vehicles_G6_charging"  # Required
```

## Events Fired

- `xpeng_charging_history_charging_started`
  - `vehicle_id`, `session_id`
- `xpeng_charging_history_charging_stopped`
  - `vehicle_id`, `session_id`, `energy_kwh`, `duration_seconds`, `cost`

## Sensors Created

Per vehicle (entity_id prefix based on vehicle name):

**Session Sensors:**
- `sensor.<name>_charging_status` - "Charging" / "Not Charging"
- `sensor.<name>_session_energy` - kWh
- `sensor.<name>_session_duration` - minutes
- `sensor.<name>_charging_power` - kW
- `sensor.<name>_current_soc` - %
- `sensor.<name>_soc_gained` - %
- `sensor.<name>_session_cost` - currency
- `sensor.<name>_charging_type` - AC/DC
- `sensor.<name>_last_charge_time` - timestamp
- `sensor.<name>_charging_location` - string

**Statistics Sensors:**
- `sensor.<name>_total_energy_charged` - lifetime kWh
- `sensor.<name>_total_charging_cost` - lifetime cost
- `sensor.<name>_total_charge_sessions` - count
- `sensor.<name>_average_session_energy` - avg kWh
- `sensor.<name>_average_session_cost` - avg cost
- `sensor.<name>_stored_sessions` - history count

## Development Notes

### Adding New Sensor
1. Add `XPengSensorEntityDescription` in `sensor.py`
2. Define `value_fn` to extract value from session/stats
3. Add to `get_session_sensors()` or `STATISTICS_SENSORS` list
4. Add translation in `translations/en.json`

### Adding New Service
1. Define schema in `__init__.py:async_register_services()`
2. Create handler function
3. Register with `hass.services.async_register()`
4. Document in `services.yaml`

### Storage Migration
If changing storage format, increment `STORAGE_VERSION` in `const.py` and handle migration in `storage.py:async_load()`.

### Testing MQTT
```bash
# Publish test start event
mosquitto_pub -t "vehicles/G6/charging" -m '{"eventType":"start","id":"test_001","startTime":"2026-01-11T12:00:00","startSoc":50,"isActive":true,"chargingType":"ac","maxPowerKw":7.0,"energyAddedKwh":0,"durationSeconds":0}'

# Publish test stop event
mosquitto_pub -t "vehicles/G6/charging" -m '{"eventType":"stop","id":"test_001","startTime":"2026-01-11T12:00:00","endTime":"2026-01-11T12:30:00","startSoc":50,"endSoc":65,"socGained":15,"isActive":false,"chargingType":"ac","maxPowerKw":7.0,"energyAddedKwh":8.5,"durationSeconds":1800,"chargingCost":2.50}'
```

### Debug Logging
Add to `configuration.yaml`:
```yaml
logger:
  default: info
  logs:
    custom_components.xpeng_charging_history: debug
```

## File Structure
```
xpeng_charging_history/
├── __init__.py          # Setup, MQTT, services
├── config_flow.py       # Configuration UI
├── const.py             # Constants
├── models.py            # Data classes
├── sensor.py            # Sensor entities
├── storage.py           # Persistence layer
├── services.yaml        # Service definitions
├── strings.json         # UI strings (copy of en.json)
├── manifest.json        # Integration metadata
├── hacs.json            # HACS metadata
├── README.md            # User documentation
├── CLAUDE.md            # This file
├── lovelace_examples.yaml  # Dashboard card examples
└── translations/
    └── en.json          # English translations
```

## Common Issues

1. **No data captured**: Check MQTT topic matches exactly (case-sensitive)
2. **Sessions not persisting**: Check `.storage/xpeng_charging_history` exists after first event
3. **Sensors show 0**: Sensors update every 10 seconds; wait or trigger manual refresh
4. **Service not found**: Restart HA after adding integration
