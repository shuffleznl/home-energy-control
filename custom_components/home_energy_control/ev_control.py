"""Scheduled EV Charger current control through Home Assistant OCPP."""

from __future__ import annotations

import asyncio
import json
import math
from collections import deque
from datetime import datetime, timedelta
from statistics import median_low
from typing import TYPE_CHECKING

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_POWER_ENTITY,
    CONF_EV_CIRCUIT_MAX_CURRENT,
    CONF_EV_CONTROL_DEVICE,
    CONF_EV_CONTROL_ENABLED,
    CONF_EV_DEPARTURE_HOUR,
    CONF_EV_MAX_CURRENT,
    CONF_EV_TARGET_ENERGY,
    CONF_GRID_CONNECTION_RATING,
    CONF_HEAT_PUMP_PRIORITY_POWER_W,
    CONF_OCPP_PRIMARY_STATUS,
    DOMAIN,
)
from .electrical import NOMINAL_PHASE_VOLTAGE_V, rating_power_w
from .ev_schedule import (
    MAX_CHARGE_A,
    MIN_CHARGE_A,
    charger_headroom,
    estimate_unpriced_energy_kwh,
    select_charge_slots,
)
from .site_forecast import finite_number

if TYPE_CHECKING:
    from .coordinator import HomeEnergyControlCoordinator

PROFILE_ID = 7714
PROFILE_STACK = 10
PROFILE_LEASE_SECONDS = 120
CONNECTED = frozenset({"preparing", "charging", "suspendedev", "suspendedevse"})


def charge_profile(now: datetime, amps: int) -> dict:
    """Keep the station paused when the last positive profile is not renewed."""
    periods = [{"startPeriod": 0, "limit": amps, "numberPhases": 3}]
    if amps:
        periods.append({"startPeriod": PROFILE_LEASE_SECONDS, "limit": 0, "numberPhases": 3})
    return {
        "chargingProfileId": PROFILE_ID, "stackLevel": PROFILE_STACK,
        "chargingProfilePurpose": "ChargePointMaxProfile",
        "chargingProfileKind": "Absolute",
        "chargingSchedule": {
            "startSchedule": dt_util.as_utc(now).replace(microsecond=0).isoformat(),
            "chargingRateUnit": "A", "chargingSchedulePeriod": periods,
        },
    }


class EvChargeController:
    """Run the charging schedule and per-phase guard independently of battery refreshes."""

    def __init__(self, coordinator: HomeEnergyControlCoordinator) -> None:
        self.coordinator = coordinator
        self.hass = coordinator.hass
        self.option = coordinator._option
        self._store = Store(self.hass, 1, f"{DOMAIN}_{coordinator.entry.entry_id}_ev")
        self._unsubscribe = None
        self._lock = asyncio.Lock()
        self._state: dict | None = None
        self._last_energy_at: datetime | None = None
        self._energy_kwh: float | None = None
        self._last_command_at: datetime | None = None
        self._applied_amps: int | None = None
        self._last_device = ""
        self._meter_at: datetime | None = None
        self._last_currents: list[float] = []
        self._headroom_samples: deque[tuple[datetime, int]] = deque()
        self.data: dict = {}

    def start(self) -> None:
        self._unsubscribe = async_track_time_interval(
            self.hass, self._tick, timedelta(seconds=12),
        )

    def stop(self) -> None:
        if self._unsubscribe:
            self._unsubscribe()
            self._unsubscribe = None

    def measured_power(self, device_status: str) -> float | None:
        """Return recent charger power for the battery's EV discharge policy."""
        if not self._meter_at or dt_util.utcnow() - self._meter_at > timedelta(seconds=36):
            return None
        return self.data.get("power_w") if device_status in CONNECTED else 0.0

    def battery_interlock_active(self) -> bool:
        """Hold battery discharge while the car can still draw charging current."""
        return bool(self._applied_amps) or (
            bool(self.option(CONF_EV_CONTROL_ENABLED))
            and any(amps > 1 for amps in self._last_currents)
        )

    async def _configuration(self, device: str, key: str):
        async with asyncio.timeout(7):
            reply = await self.hass.services.async_call(
                "ocpp", "get_configuration", {"devid": device, "ocpp_key": key},
                blocking=True, return_response=True,
            )
        return reply["value"]

    async def _apply_limit(self, device: str, limit: int, now: datetime) -> None:
        recent = self._last_command_at is not None
        age = (now - self._last_command_at).total_seconds() if recent else math.inf
        if device == self._last_device and self._applied_amps is not None:
            if limit == self._applied_amps and (not limit or age < 75):
                return
            if limit > self._applied_amps and self._applied_amps and age < 36:
                return
        async with asyncio.timeout(8):
            await self.hass.services.async_call(
                "ocpp", "set_charge_rate",
                {"devid": device, "conn_id": 0, "custom_profile": charge_profile(now, limit)},
                blocking=True,
            )
        self._applied_amps = limit
        self._last_command_at = now
        self._last_device = device

    async def _tick(self, now: datetime) -> None:
        if self._lock.locked():
            return
        async with self._lock:
            device = str(self.option(CONF_EV_CONTROL_DEVICE)).strip()
            enabled = bool(self.option(CONF_EV_CONTROL_ENABLED))
            result = {"enabled": enabled, "status": "disabled", "limit_a": self._applied_amps}
            try:
                if device and enabled:
                    result = await self._plan_and_apply(device, now)
                elif self._last_device and self._applied_amps:
                    await self._apply_limit(self._last_device, 0, now)
                elif enabled:
                    result["status"] = "configure_ev_charger"
            except (HomeAssistantError, TimeoutError, ValueError, KeyError, TypeError) as error:
                result.update(status="control_unavailable", error=str(error))
                if device and enabled:
                    try:
                        await self._apply_limit(device, 0, now)
                    except (HomeAssistantError, TimeoutError, ValueError):
                        pass  # The most recent positive profile falls back to zero.
            result["limit_a"] = self._applied_amps
            self.data = result
            if self.coordinator.data:
                self.coordinator.data.setdefault("attributes", {})["ev_control"] = self.data
                self.coordinator.async_update_listeners()

    def _phase_readings(self, now: datetime) -> list[tuple[float, float, float]]:
        readings = []
        for power_id in self.coordinator._grid_phase_entities():
            if not power_id.endswith("_power"):
                return []
            entity_base = power_id.removesuffix("_power")
            states = [self.hass.states.get(entity) for entity in (
                f"{entity_base}_current", power_id, f"{entity_base}_voltage",
            )]
            if any(state is None or now - state.last_reported > timedelta(seconds=30) for state in states):
                return []
            amps, watts, volts = (finite_number(state.state) for state in states)
            if amps is None or watts is None or volts is None or not 180 <= volts <= 265 or amps < 0:
                return []
            readings.append((amps, watts, volts))
        return readings if len(readings) == 3 else []

    async def _plan_and_apply(self, device: str, now: datetime) -> dict:
        current_json = await self._configuration(device, "OcppMeterCurrent")
        currents = [finite_number(part) for part in json.loads(current_json)]
        if len(currents) != 3 or any(amps is None or not 0 <= amps <= 36 for amps in currents):
            raise ValueError("Invalid EV Charger phase-current measurement")
        self._last_currents = currents
        if self._last_energy_at is None or now - self._last_energy_at >= timedelta(minutes=1):
            total_wh = finite_number(await self._configuration(device, "OcppMeterEnergy"))
            if total_wh is None or total_wh < 0:
                raise ValueError("Invalid EV Charger import energy")
            self._energy_kwh = total_wh / 1000
            self._last_energy_at = now
        self._meter_at = now
        phases = self._phase_readings(now)
        power_w = (
            sum(currents) * (sum(volts for _, _, volts in phases) / len(phases))
            if phases else None
        )
        state = self.hass.states.get(str(self.option(CONF_OCPP_PRIMARY_STATUS)))
        status = str(state.state).lower() if state else ""
        local_now = dt_util.as_local(now)
        deadline = local_now.replace(hour=int(self.option(CONF_EV_DEPARTURE_HOUR)), minute=0, second=0, microsecond=0)
        if deadline <= local_now:
            deadline += timedelta(days=1)
        delivered = await self._delivered_energy(
            device, detached=status == "available" and max(currents) <= 1,
        )
        target = float(self.option(CONF_EV_TARGET_ENERGY))
        remaining = max(target - delivered, 0)
        result = {
            "enabled": True, "status": "waiting_for_prices", "charger_status": status,
            "phase_currents_a": currents, "power_w": power_w, "deadline": deadline.isoformat(),
            "target_kwh": target, "delivered_kwh": round(delivered, 3),
            "remaining_kwh": round(remaining, 3), "windows": [],
        }
        data = self.coordinator.data or {}
        attrs = data.get("attributes") or {}
        rows = attrs.get("dispatch_plan") or []
        plan_updated = dt_util.parse_datetime(str(data.get("updated_at", "")))
        rating = str(self.option(CONF_GRID_CONNECTION_RATING))
        watts = rating_power_w(rating) if rating.startswith("3x") else None
        session_limit = int(self.option(CONF_EV_MAX_CURRENT))
        circuit_limit = int(self.option(CONF_EV_CIRCUIT_MAX_CURRENT))
        maximum = min(MAX_CHARGE_A, session_limit, circuit_limit)
        result["configured_max_a"] = maximum
        battery = self.hass.states.get(str(self.option(CONF_BATTERY_POWER_ENTITY)))
        battery_w = finite_number(battery.state) if battery and now - battery.last_reported < timedelta(seconds=45) else None
        limit = 0
        if not phases or watts is None or battery_w is None or not status:
            result["status"] = "awaiting_meter_or_charger"
        elif remaining <= 0:
            result["status"] = "target_reached"
        elif (
            rows
            and plan_updated
            and now - plan_updated < self.coordinator.update_interval + timedelta(minutes=2)
            and datetime.fromisoformat(rows[-1]["end"]) > now
        ):
            limit = self._scheduled_limit(
                result, data, rows, now, deadline, remaining, watts, maximum,
                battery_w, phases, currents, status,
            )
        await self._apply_limit(device, limit, now)
        return result

    def _scheduled_limit(
        self, result: dict, data: dict, rows: list[dict], now: datetime,
        deadline: datetime, remaining: float, grid_w: float, maximum: int,
        battery_w: float, phases: list[tuple[float, float, float]], currents: list[float],
        status: str,
    ) -> int:
        fuse_amps = grid_w / (3 * NOMINAL_PHASE_VOLTAGE_V)
        planned_w = float(data.get("target_power_w", 0)) if data.get("action") == "charge" else 0
        live_reserve_w = self.coordinator._heat_pump_priority_reserve_w()
        phase_limit = charger_headroom(
            phases, currents, fuse_amps, MAX_CHARGE_A,
            battery_w=battery_w, planned_charge_w=planned_w, priority_reserve_w=live_reserve_w,
        )
        limit = min(phase_limit, maximum)
        # Forecasts already account for individual battery charge windows.
        # Learn the site's recurring phase imbalance while the battery is idle.
        while self._headroom_samples and now - self._headroom_samples[0][0] > timedelta(minutes=6):
            self._headroom_samples.popleft()
        if abs(battery_w) < 300 and not planned_w:
            self._headroom_samples.append((now, phase_limit))
        planning_maximum = min(
            maximum,
            max(MIN_CHARGE_A, median_low([amps for _, amps in self._headroom_samples]))
            if self._headroom_samples else maximum,
        )
        priced_until = datetime.fromisoformat(rows[-1]["end"])
        partial_prices = priced_until < deadline
        unpriced_kwh = 0.0
        if partial_prices:
            # Use the lower quartile of recent idle-battery headroom so one
            # favorable reading cannot defer the whole session.
            recent = sorted(amps for _, amps in self._headroom_samples)
            conservative_amps = recent[(len(recent) - 1) // 4] if recent else limit
            unpriced_amps = min(planning_maximum, conservative_amps)
            unpriced_kwh = estimate_unpriced_energy_kwh(priced_until, deadline, unpriced_amps)
            result["prices_available_until"] = priced_until.isoformat()
            result["unpriced_capacity_kwh"] = round(unpriced_kwh, 3)
        priced_kwh = max(remaining - unpriced_kwh, 0)
        if partial_prices:
            result["needed_in_priced_slots_kwh"] = round(priced_kwh, 3)
        windows = select_charge_slots(
            rows, now, deadline, priced_kwh, fuse_amps, planning_maximum,
            float(self.option(CONF_HEAT_PUMP_PRIORITY_POWER_W)),
            trim_last_slot=partial_prices,
        )
        result["windows"] = [window.as_dict() for window in windows]
        result["planning_max_a"] = planning_maximum
        scheduled = min(sum(window.expected_kwh for window in windows), remaining)
        result["planned_kwh"] = round(scheduled, 3)
        result["shortfall_kwh"] = round(max(remaining - scheduled - unpriced_kwh, 0), 3)
        current_slot = next((window for window in windows if window.start <= now < window.end), None)
        if status not in CONNECTED:
            result["status"] = "awaiting_vehicle"
        elif partial_prices and not priced_kwh:
            result["status"] = "waiting_for_prices"
        elif not current_slot:
            result["status"] = "waiting_for_cheaper_window" if windows else "no_feasible_window"
        elif battery_w > 300 or data.get("action") == "discharge":
            result["status"] = "battery_discharging"
        else:
            limit = min(limit, current_slot.amps)
            result["headroom_a"] = limit
            if limit >= MIN_CHARGE_A:
                result["status"] = "charging"
                return limit
            result["status"] = "phase_headroom"
        return 0

    async def _delivered_energy(self, device: str, *, detached: bool) -> float:
        if self._state is None:
            self._state = await self._store.async_load() or {}
        if self._energy_kwh is None:
            raise ValueError("Waiting for EV Charger energy meter")
        baseline = self._state.get("baseline_kwh")
        was_detached = bool(self._state.get("detached"))
        reset = self._state.get("device") != device or baseline is None or self._energy_kwh < baseline
        if reset or was_detached != detached:
            self._state = {
                "device": device, "detached": detached,
                "baseline_kwh": self._energy_kwh if reset or was_detached else baseline,
            }
            await self._store.async_save(self._state)
        return 0.0 if detached else self._energy_kwh - self._state["baseline_kwh"]
