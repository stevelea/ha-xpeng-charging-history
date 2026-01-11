"""Data models for XPeng Charging History."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any


@dataclass
class ChargingSession:
    """Represents a single charging session."""

    id: str
    start_time: str
    end_time: str | None = None
    start_cumulative_charge: float = 0.0
    end_cumulative_charge: float = 0.0
    energy_added_ah: float = 0.0
    energy_added_kwh: float = 0.0
    start_soc: float = 0.0
    end_soc: float = 0.0
    soc_gained: float = 0.0
    start_odometer: float = 0.0
    end_odometer: float = 0.0
    duration_seconds: int = 0
    average_charging_rate_ah: float = 0.0
    is_active: bool = False
    charging_type: str = "ac"
    max_power_kw: float = 0.0
    distance_since_last_charge: float | None = None
    consumption_kwh_per_100km: float | None = None
    previous_session_odometer: float | None = None
    location_name: str | None = None
    charging_cost: float | None = None
    notes: str | None = None

    @classmethod
    def from_mqtt_payload(cls, payload: dict[str, Any]) -> ChargingSession:
        """Create a ChargingSession from an MQTT payload."""
        return cls(
            id=payload.get("id", ""),
            start_time=payload.get("startTime", ""),
            end_time=payload.get("endTime"),
            start_cumulative_charge=payload.get("startCumulativeCharge", 0.0),
            end_cumulative_charge=payload.get("endCumulativeCharge", 0.0),
            energy_added_ah=payload.get("energyAddedAh", 0.0),
            energy_added_kwh=payload.get("energyAddedKwh", 0.0),
            start_soc=payload.get("startSoc", 0.0),
            end_soc=payload.get("endSoc", 0.0),
            soc_gained=payload.get("socGained", 0.0),
            start_odometer=payload.get("startOdometer", 0.0),
            end_odometer=payload.get("endOdometer", 0.0),
            duration_seconds=payload.get("durationSeconds", 0),
            average_charging_rate_ah=payload.get("averageChargingRateAh", 0.0),
            is_active=payload.get("isActive", False),
            charging_type=payload.get("chargingType", "ac"),
            max_power_kw=payload.get("maxPowerKw", 0.0),
            distance_since_last_charge=payload.get("distanceSinceLastCharge"),
            consumption_kwh_per_100km=payload.get("consumptionKwhPer100km"),
            previous_session_odometer=payload.get("previousSessionOdometer"),
            location_name=payload.get("locationName"),
            charging_cost=payload.get("chargingCost"),
            notes=payload.get("notes"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for storage."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChargingSession:
        """Create from stored dictionary."""
        return cls(**data)

    def update_from_payload(self, payload: dict[str, Any]) -> None:
        """Update session with new payload data."""
        if "endTime" in payload:
            self.end_time = payload["endTime"]
        if "endCumulativeCharge" in payload:
            self.end_cumulative_charge = payload["endCumulativeCharge"]
        if "energyAddedAh" in payload:
            self.energy_added_ah = payload["energyAddedAh"]
        if "energyAddedKwh" in payload:
            self.energy_added_kwh = payload["energyAddedKwh"]
        if "endSoc" in payload:
            self.end_soc = payload["endSoc"]
        if "socGained" in payload:
            self.soc_gained = payload["socGained"]
        if "endOdometer" in payload:
            self.end_odometer = payload["endOdometer"]
        if "durationSeconds" in payload:
            self.duration_seconds = payload["durationSeconds"]
        if "averageChargingRateAh" in payload:
            self.average_charging_rate_ah = payload["averageChargingRateAh"]
        if "isActive" in payload:
            self.is_active = payload["isActive"]
        if "maxPowerKw" in payload:
            self.max_power_kw = payload["maxPowerKw"]
        if "chargingCost" in payload:
            self.charging_cost = payload["chargingCost"]
        if "locationName" in payload:
            self.location_name = payload["locationName"]
        if "notes" in payload:
            self.notes = payload["notes"]


@dataclass
class VehicleStatistics:
    """Statistics for a vehicle's charging history."""

    total_energy_kwh: float = 0.0
    total_cost: float = 0.0
    total_sessions: int = 0
    total_duration_seconds: int = 0
    total_soc_gained: float = 0.0

    @property
    def average_energy_per_session(self) -> float:
        """Calculate average energy per session."""
        if self.total_sessions == 0:
            return 0.0
        return self.total_energy_kwh / self.total_sessions

    @property
    def average_cost_per_session(self) -> float:
        """Calculate average cost per session."""
        if self.total_sessions == 0:
            return 0.0
        return self.total_cost / self.total_sessions

    @property
    def average_duration_seconds(self) -> int:
        """Calculate average duration per session."""
        if self.total_sessions == 0:
            return 0
        return self.total_duration_seconds // self.total_sessions

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for storage."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VehicleStatistics:
        """Create from stored dictionary."""
        return cls(**data)

    def add_session(self, session: ChargingSession) -> None:
        """Add a session to the statistics."""
        self.total_energy_kwh += session.energy_added_kwh
        if session.charging_cost is not None:
            self.total_cost += session.charging_cost
        self.total_sessions += 1
        self.total_duration_seconds += session.duration_seconds
        self.total_soc_gained += session.soc_gained

    def recalculate(self, sessions: list[ChargingSession]) -> None:
        """Recalculate statistics from a list of sessions."""
        self.total_energy_kwh = 0.0
        self.total_cost = 0.0
        self.total_sessions = 0
        self.total_duration_seconds = 0
        self.total_soc_gained = 0.0

        for session in sessions:
            self.add_session(session)


@dataclass
class VehicleData:
    """Data for a single vehicle."""

    name: str
    sessions: list[ChargingSession] = field(default_factory=list)
    statistics: VehicleStatistics = field(default_factory=VehicleStatistics)
    current_session: ChargingSession | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "name": self.name,
            "sessions": [s.to_dict() for s in self.sessions],
            "statistics": self.statistics.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VehicleData:
        """Create from stored dictionary."""
        return cls(
            name=data.get("name", ""),
            sessions=[
                ChargingSession.from_dict(s) for s in data.get("sessions", [])
            ],
            statistics=VehicleStatistics.from_dict(
                data.get("statistics", {})
            ),
        )
