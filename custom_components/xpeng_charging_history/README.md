# XPeng Charging History

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

A Home Assistant integration that tracks charging sessions for XPeng EVs via MQTT. Records charging history, calculates statistics, and allows editing session details like cost and location.

## Features

- Track charging sessions (start, update, stop events)
- Persistent storage of charging history
- Real-time sensors for current charging session
- Lifetime statistics (total energy, cost, sessions)
- Edit session details (cost, location, notes)
- Multi-vehicle support
- Events for automations

## Requirements

- Home Assistant 2024.1.0 or newer
- MQTT broker configured in Home Assistant
- A backend that publishes charging events to MQTT (see Message Format below)

## Installation

### HACS (Recommended)

1. Open HACS in Home Assistant
2. Click the three dots in the top right corner
3. Select "Custom repositories"
4. Add this repository URL with category "Integration"
5. Click "Install"
6. Restart Home Assistant

### Manual

1. Copy the `xpeng_charging_history` folder to your `custom_components` directory
2. Restart Home Assistant

## Configuration

1. Go to Settings → Devices & Services
2. Click "Add Integration"
3. Search for "XPeng Charging History"
4. Enter:
   - **Vehicle Name**: Friendly name (e.g., "G6")
   - **MQTT Topic**: Topic where events are published (e.g., "vehicles/g6/charging")
   - **Currency**: Symbol for cost display (e.g., "$", "€")

For multiple vehicles, add the integration multiple times with different topics.

## MQTT Message Format

Your backend should publish JSON messages to the configured MQTT topic:

```json
{
  "eventType": "start|update|stop",
  "id": "charge_1768091094841",
  "startTime": "2026-01-11T11:24:54.839",
  "endTime": "2026-01-11T11:28:34.746",
  "startCumulativeCharge": 15033.0,
  "endCumulativeCharge": 15033.0,
  "energyAddedAh": 0.0,
  "energyAddedKwh": 0.30923751388888887,
  "startSoc": 63.5,
  "endSoc": 63.9,
  "socGained": 0.4,
  "startOdometer": 36442.0,
  "endOdometer": 36442.0,
  "durationSeconds": 219,
  "averageChargingRateAh": 0.0,
  "isActive": false,
  "chargingType": "ac",
  "maxPowerKw": 6.09945,
  "distanceSinceLastCharge": null,
  "consumptionKwhPer100km": null,
  "previousSessionOdometer": null,
  "locationName": null,
  "chargingCost": 0.28,
  "notes": null
}
```

### Event Types

| eventType | When to send |
|-----------|--------------|
| `start` | Charging begins |
| `update` | During charging (SOC/power changes) |
| `stop` | Charging ends |

If `eventType` is omitted, the integration infers it from the `isActive` field.

## Sensors

### Session Sensors
| Sensor | Description |
|--------|-------------|
| Charging Status | "Charging" or "Not Charging" |
| Session Energy | Energy added (kWh) |
| Session Duration | Duration (minutes) |
| Charging Power | Max power (kW) |
| Current SOC | Battery percentage |
| SOC Gained | Percentage gained |
| Session Cost | Cost of session |
| Charging Type | AC or DC |
| Last Charge Time | Timestamp |
| Charging Location | Location name |

### Statistics Sensors
| Sensor | Description |
|--------|-------------|
| Total Energy Charged | Lifetime kWh |
| Total Charging Cost | Lifetime cost |
| Total Charge Sessions | Session count |
| Average Session Energy | Average kWh per session |
| Average Session Cost | Average cost per session |
| Stored Sessions | Number of stored sessions |

## Services

### `xpeng_charging_history.update_session`
Update fields on a charging session.

| Field | Required | Description |
|-------|----------|-------------|
| session_id | Yes | Session ID to update |
| vehicle_id | No | Vehicle ID (auto-detected if omitted) |
| charging_cost | No | Cost of the session |
| location_name | No | Charging location name |
| notes | No | Notes about the session |
| charging_type | No | "ac" or "dc" |

### `xpeng_charging_history.delete_session`
Delete a session from history.

| Field | Required | Description |
|-------|----------|-------------|
| session_id | Yes | Session ID to delete |
| vehicle_id | No | Vehicle ID (auto-detected if omitted) |

### `xpeng_charging_history.get_history`
Get charging history (returns response data).

| Field | Required | Description |
|-------|----------|-------------|
| vehicle_id | Yes | Vehicle ID |
| limit | No | Max sessions to return |
| start_date | No | Filter from date (ISO format) |
| end_date | No | Filter to date (ISO format) |

### `xpeng_charging_history.recalculate_statistics`
Recalculate statistics from stored sessions.

| Field | Required | Description |
|-------|----------|-------------|
| vehicle_id | Yes | Vehicle ID |

## Events

The integration fires events for use in automations:

- `xpeng_charging_history_charging_started`
  - `vehicle_id`: Vehicle identifier
  - `session_id`: Session ID

- `xpeng_charging_history_charging_stopped`
  - `vehicle_id`: Vehicle identifier
  - `session_id`: Session ID
  - `energy_kwh`: Energy added
  - `duration_seconds`: Duration
  - `cost`: Charging cost

## Example Automation

```yaml
automation:
  - alias: "Notify when charging complete"
    trigger:
      - platform: event
        event_type: xpeng_charging_history_charging_stopped
    action:
      - service: notify.mobile_app
        data:
          title: "Charging Complete"
          message: >
            Added {{ trigger.event.data.energy_kwh | round(1) }} kWh
            in {{ (trigger.event.data.duration_seconds / 60) | round(0) }} minutes.
            Cost: ${{ trigger.event.data.cost }}
```

## License

MIT License
