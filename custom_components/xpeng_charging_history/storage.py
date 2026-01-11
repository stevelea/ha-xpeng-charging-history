"""Storage manager for XPeng Charging History."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import STORAGE_KEY, STORAGE_VERSION
from .models import ChargingSession, VehicleData, VehicleStatistics

_LOGGER = logging.getLogger(__name__)

SAVE_DELAY = 5  # Seconds to delay save for batching


class ChargingHistoryStorage:
    """Manages persistent storage of charging history."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize storage."""
        self._hass = hass
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: dict[str, VehicleData] = {}
        self._loaded = False

    async def async_load(self) -> None:
        """Load data from storage."""
        if self._loaded:
            return

        stored = await self._store.async_load()
        if stored is not None:
            vehicles = stored.get("vehicles", {})
            for vehicle_id, vehicle_data in vehicles.items():
                self._data[vehicle_id] = VehicleData.from_dict(vehicle_data)
        self._loaded = True
        _LOGGER.debug("Loaded charging history for %d vehicles", len(self._data))

    async def async_save(self) -> None:
        """Save data to storage."""
        data = {
            "vehicles": {
                vehicle_id: vehicle_data.to_dict()
                for vehicle_id, vehicle_data in self._data.items()
            }
        }
        await self._store.async_save(data)
        _LOGGER.debug("Saved charging history")

    def get_vehicle(self, vehicle_id: str) -> VehicleData | None:
        """Get vehicle data."""
        return self._data.get(vehicle_id)

    def get_or_create_vehicle(self, vehicle_id: str, name: str) -> VehicleData:
        """Get or create vehicle data."""
        if vehicle_id not in self._data:
            self._data[vehicle_id] = VehicleData(name=name)
        return self._data[vehicle_id]

    async def async_add_session(
        self, vehicle_id: str, session: ChargingSession
    ) -> None:
        """Add a completed session to history."""
        vehicle = self._data.get(vehicle_id)
        if vehicle is None:
            _LOGGER.warning("Vehicle %s not found", vehicle_id)
            return

        # Check if session already exists (update it) or add new
        existing_idx = None
        for idx, existing in enumerate(vehicle.sessions):
            if existing.id == session.id:
                existing_idx = idx
                break

        if existing_idx is not None:
            vehicle.sessions[existing_idx] = session
        else:
            vehicle.sessions.append(session)
            # Only update stats for new sessions
            vehicle.statistics.add_session(session)

        await self.async_save()

    async def async_update_session(
        self,
        vehicle_id: str,
        session_id: str,
        updates: dict[str, Any],
    ) -> ChargingSession | None:
        """Update fields on a session."""
        vehicle = self._data.get(vehicle_id)
        if vehicle is None:
            return None

        for session in vehicle.sessions:
            if session.id == session_id:
                # Apply updates
                if "charging_cost" in updates:
                    old_cost = session.charging_cost or 0.0
                    new_cost = updates["charging_cost"]
                    session.charging_cost = new_cost
                    # Update statistics
                    vehicle.statistics.total_cost += (new_cost or 0.0) - old_cost
                if "location_name" in updates:
                    session.location_name = updates["location_name"]
                if "notes" in updates:
                    session.notes = updates["notes"]
                if "charging_type" in updates:
                    session.charging_type = updates["charging_type"]

                await self.async_save()
                return session

        return None

    async def async_delete_session(
        self, vehicle_id: str, session_id: str
    ) -> bool:
        """Delete a session from history."""
        vehicle = self._data.get(vehicle_id)
        if vehicle is None:
            return False

        for idx, session in enumerate(vehicle.sessions):
            if session.id == session_id:
                vehicle.sessions.pop(idx)
                # Recalculate statistics
                vehicle.statistics.recalculate(vehicle.sessions)
                await self.async_save()
                return True

        return False

    def get_sessions(
        self,
        vehicle_id: str,
        limit: int | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> list[ChargingSession]:
        """Get sessions with optional filtering."""
        vehicle = self._data.get(vehicle_id)
        if vehicle is None:
            return []

        sessions = vehicle.sessions.copy()

        # Filter by date range
        if start_date:
            sessions = [s for s in sessions if s.start_time >= start_date]
        if end_date:
            sessions = [s for s in sessions if s.start_time <= end_date]

        # Sort by start time descending (newest first)
        sessions.sort(key=lambda s: s.start_time, reverse=True)

        # Apply limit
        if limit:
            sessions = sessions[:limit]

        return sessions

    def get_statistics(self, vehicle_id: str) -> VehicleStatistics | None:
        """Get statistics for a vehicle."""
        vehicle = self._data.get(vehicle_id)
        if vehicle is None:
            return None
        return vehicle.statistics

    async def async_recalculate_statistics(self, vehicle_id: str) -> bool:
        """Recalculate statistics from stored sessions."""
        vehicle = self._data.get(vehicle_id)
        if vehicle is None:
            return False

        vehicle.statistics.recalculate(vehicle.sessions)
        await self.async_save()
        return True

    def set_current_session(
        self, vehicle_id: str, session: ChargingSession | None
    ) -> None:
        """Set the current active session."""
        vehicle = self._data.get(vehicle_id)
        if vehicle:
            vehicle.current_session = session

    def get_current_session(self, vehicle_id: str) -> ChargingSession | None:
        """Get the current active session."""
        vehicle = self._data.get(vehicle_id)
        if vehicle:
            return vehicle.current_session
        return None

    def get_last_session(self, vehicle_id: str) -> ChargingSession | None:
        """Get the most recent completed session."""
        sessions = self.get_sessions(vehicle_id, limit=1)
        return sessions[0] if sessions else None
