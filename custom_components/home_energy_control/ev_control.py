"""Scheduled EV Charger current control through Home Assistant OCPP."""

from __future__ import annotations

import asyncio
import json
import math
from collections import deque
from datetime import datetime, timedelta, timezone
from statistics import median_low
from typing import TYPE_CHECKING

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_POWER_ENTITY,
    CONF_EV_CAPACITY_ENTITY,
    CONF_EV_CIRCUIT_MAX_CURRENT,
    CONF_EV_CONTROL_DEVICE,
    CONF_EV_CONTROL_ENABLED,
    CONF_EV_CURRENT_LIMIT_ENTITY,
    CONF_EV_DEPARTURE_ENTITY,
    CONF_EV_DEPARTURE_HOUR,
    CONF_EV_DEPARTURE_MODE,
    CONF_EV_MAX_CURRENT,
    CONF_EV_RANGE_ENTITY,
    CONF_EV_SOC_ENTITY,
    CONF_EV_SOC_ESTIMATE_ENTITY,
    CONF_EV_SOC_LIMIT_ENTITY,
    CONF_EV_TARGET_ENERGY,
    CONF_EV_TARGET_MODE,
    CONF_EV_TARGET_SOC,
    CONF_EV_USABLE_CAPACITY_KWH,
    CONF_EV_VEHICLE_CONFIRM_ENTITY,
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
SOC_INITIAL_MAX_AGE = timedelta(hours=2)
SOC_CHARGE_EFFICIENCY = 0.9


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
        deadline, departure_status = self._departure(now)
        delivered = await self._delivered_energy(
            device, detached=status == "available" and max(currents) <= 1,
        )
        result = {
            "enabled": True, "status": "waiting_for_prices", "charger_status": status,
            "phase_currents_a": currents, "power_w": power_w,
            "deadline": deadline.isoformat() if deadline else None,
            "departure_status": departure_status, "delivered_kwh": round(delivered, 3),
            "windows": [],
        }
        remaining = await self._charging_budget(result, now, status, delivered)
        result["remaining_kwh"] = round(remaining, 3) if remaining is not None else None
        data = self.coordinator.data or {}
        attrs = data.get("attributes") or {}
        rows = attrs.get("dispatch_plan") or []
        plan_updated = dt_util.parse_datetime(str(data.get("updated_at", "")))
        rating = str(self.option(CONF_GRID_CONNECTION_RATING))
        watts = rating_power_w(rating) if rating.startswith("3x") else None
        session_limit = int(self.option(CONF_EV_MAX_CURRENT))
        circuit_limit = int(self.option(CONF_EV_CIRCUIT_MAX_CURRENT))
        maximum = min(
            MAX_CHARGE_A, session_limit, circuit_limit,
            result.get("vehicle_current_limit_a", MAX_CHARGE_A),
        )
        result["configured_max_a"] = maximum
        battery = self.hass.states.get(str(self.option(CONF_BATTERY_POWER_ENTITY)))
        battery_w = finite_number(battery.state) if battery and now - battery.last_reported < timedelta(seconds=45) else None
        limit = 0
        if not phases or watts is None or battery_w is None or not status:
            result["status"] = "awaiting_meter_or_charger"
        elif status not in CONNECTED:
            result["status"] = "awaiting_vehicle"
        elif result["status"] in {
            "configure_vehicle_soc", "waiting_for_vehicle_soc", "waiting_for_vehicle_confirmation",
        }:
            pass
        elif remaining is not None and remaining <= 0:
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

    def _departure(self, now: datetime) -> tuple[datetime | None, str]:
        """Resolve the selected local departure without rolling an expired one-off."""
        mode = self.option(CONF_EV_DEPARTURE_MODE)
        local_now = dt_util.as_local(now)
        if mode == "daily":
            end = local_now.replace(
                hour=int(self.option(CONF_EV_DEPARTURE_HOUR)), minute=0, second=0, microsecond=0,
            )
            return (end + timedelta(days=1) if end.timestamp() <= now.timestamp() else end), mode
        if mode != "one_off":
            return None, "no_deadline"
        entity = str(self.option(CONF_EV_DEPARTURE_ENTITY)).strip()
        state = self.hass.states.get(entity)
        end = dt_util.parse_datetime(state.state) if state and len(state.state) >= 16 else None
        if end is None:
            return None, "departure_unavailable"
        if end.tzinfo is None:
            end = end.replace(tzinfo=local_now.tzinfo)
        if end.timestamp() <= now.timestamp():
            return None, "departure_passed"
        return dt_util.as_local(end), mode

    async def _charging_budget(
        self, result: dict, now: datetime, status: str, delivered: float,
    ) -> float | None:
        """Use an optional metered energy or identified vehicle SOC target."""
        mode = self.option(CONF_EV_TARGET_MODE)
        result["target_source"] = mode
        if mode == "session_energy":
            target = float(self.option(CONF_EV_TARGET_ENERGY))
            result["target_kwh"] = target
            return max(target - delivered, 0)
        if mode != "vehicle_soc" or status not in CONNECTED:
            return None

        sensor = str(self.option(CONF_EV_SOC_ENTITY)).strip()
        estimate_entity = str(self.option(CONF_EV_SOC_ESTIMATE_ENTITY)).strip()
        confirmation = str(self.option(CONF_EV_VEHICLE_CONFIRM_ENTITY)).strip()
        target_soc = finite_number(self.option(CONF_EV_TARGET_SOC))
        if not sensor or not confirmation or target_soc is None or not 0 < target_soc <= 100:
            result["status"] = "configure_vehicle_soc"
            return None
        confirmed = self.hass.states.get(confirmation)
        if confirmed is None or confirmed.state != "on":
            if self._state.pop("vehicle_soc", None) is not None:
                await self._store.async_save(self._state)
            if confirmed and confirmed.state == "off":
                result["target_source"] = "vehicle_limit"
            else:
                result["status"] = "waiting_for_vehicle_confirmation"
            return None

        capacity = finite_number(self.option(CONF_EV_USABLE_CAPACITY_KWH))
        reported, unit = self._vehicle_number(CONF_EV_CAPACITY_ENTITY, {"kWh", "Wh"})
        if reported is not None:
            reported = reported / 1000 if unit == "Wh" else reported
        if reported is not None and 0 < reported <= 300:
            capacity = reported
            result["vehicle_capacity_source"] = "vehicle"
        else:
            result["vehicle_capacity_source"] = "configured"
        if capacity is None or not 0 < capacity <= 300:
            result["status"] = "configure_vehicle_soc"
            return None
        result["vehicle_capacity_kwh"] = capacity

        reported_target, _ = self._vehicle_number(CONF_EV_SOC_LIMIT_ENTITY, {"%"})
        if reported_target is not None and 0 < reported_target <= 100:
            result["vehicle_reported_target_soc"] = reported_target
            target_soc = min(target_soc, reported_target)
        result["target_soc"] = target_soc
        current, _ = self._vehicle_number(CONF_EV_CURRENT_LIMIT_ENTITY, {"A"})
        if current is not None and MIN_CHARGE_A <= current <= MAX_CHARGE_A:
            result["vehicle_current_limit_a"] = int(current)
        distance, unit = self._vehicle_number(CONF_EV_RANGE_ENTITY, {"km", "mi"})
        if distance is not None and distance >= 0:
            result.update(vehicle_range=distance, vehicle_range_unit=unit)

        measured, measured_at = self._vehicle_soc_reading(sensor)
        if measured is not None:
            result["vehicle_soc"] = round(measured, 1)
            if measured_at is not None and 0 < measured_at <= now.timestamp() + 60:
                result["vehicle_soc_measured_at"] = datetime.fromtimestamp(
                    measured_at, tz=timezone.utc,
                ).isoformat()
        anchor = self._state.get("vehicle_soc")
        if anchor and (
            anchor["entity"] != sensor or anchor["confirmation"] != confirmation
            or anchor.get("estimate_entity", "") != estimate_entity
        ):
            anchor = None
        reading, observed_at, source = measured, measured_at, "measured"
        if (
            anchor is None and estimate_entity
            and not self._fresh_soc(now, reading, observed_at)
        ):
            reading, observed_at = self._vehicle_soc_reading(estimate_entity)
            source = "vehicle_estimate"
        if (
            reading is not None and observed_at is not None
            and self._fresh_soc(now, reading, observed_at)
            and (
                anchor is None
                or (
                    observed_at > anchor["observed_at"]
                    and (reading != anchor["soc"] or anchor.get("source") == "vehicle_estimate")
                )
            )
        ):
            anchor = {
                "entity": sensor, "estimate_entity": estimate_entity, "confirmation": confirmation,
                "observed_at": observed_at, "source": source, "soc": reading,
                "delivered_kwh": delivered,
            }
            self._state["vehicle_soc"] = anchor
            await self._store.async_save(self._state)
        if anchor is None:
            result["status"] = "waiting_for_vehicle_soc"
            return None

        additional_grid_kwh = max(delivered - anchor["delivered_kwh"], 0)
        estimated_soc = min(
            anchor["soc"] + additional_grid_kwh * SOC_CHARGE_EFFICIENCY * 100 / capacity, 100,
        )
        result.update(
            vehicle_soc_estimate=round(estimated_soc, 1),
            vehicle_soc_source=anchor.get("source", "measured"),
            vehicle_soc_sampled_at=datetime.fromtimestamp(anchor["observed_at"], tz=timezone.utc).isoformat(),
        )
        return max((target_soc - estimated_soc) * capacity / (100 * SOC_CHARGE_EFFICIENCY), 0)

    def _vehicle_number(self, option: str, units: set[str]) -> tuple[float | None, str | None]:
        """Read a configured vehicle field in one of the expected units."""
        entity_id = str(self.option(option)).strip()
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or (unit := state.attributes.get("unit_of_measurement")) not in units:
            return None, None
        return finite_number(state.state), unit

    def _vehicle_soc_reading(self, entity: str) -> tuple[float | None, float | None]:
        """Prefer the provider's source timestamp over when HA received the state."""
        state = self.hass.states.get(entity)
        if state is None or state.attributes.get("unit_of_measurement") != "%":
            return None, None
        soc = finite_number(state.state)
        if soc is None or not 0 <= soc <= 100:
            return None, None
        stamp = state.attributes.get("timestamp", state.last_updated)
        observed_at = finite_number(stamp)
        if observed_at is None and stamp is not None:
            try:
                observed_at = dt_util.as_timestamp(stamp)
            except (TypeError, ValueError):
                pass
        return soc, observed_at

    @staticmethod
    def _fresh_soc(now: datetime, soc: float | None, observed_at: float | None) -> bool:
        return (
            soc is not None and observed_at is not None
            and -60 <= now.timestamp() - observed_at <= SOC_INITIAL_MAX_AGE.total_seconds()
        )

    def _scheduled_limit(
        self, result: dict, data: dict, rows: list[dict], now: datetime,
        deadline: datetime | None, remaining: float | None, grid_w: float, maximum: int,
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
        planning_end = deadline or priced_until
        partial_prices = remaining is not None and planning_end > priced_until
        unpriced_kwh = 0.0
        if partial_prices:
            # Use the lower quartile of recent idle-battery headroom so one
            # favorable reading cannot defer the whole session.
            recent = sorted(amps for _, amps in self._headroom_samples)
            conservative_amps = recent[(len(recent) - 1) // 4] if recent else limit
            unpriced_amps = min(planning_maximum, conservative_amps)
            unpriced_kwh = estimate_unpriced_energy_kwh(priced_until, planning_end, unpriced_amps)
            result["prices_available_until"] = priced_until.isoformat()
            result["unpriced_capacity_kwh"] = round(unpriced_kwh, 3)
        priced_kwh = None if remaining is None else max(remaining - unpriced_kwh, 0)
        if partial_prices:
            result["needed_in_priced_slots_kwh"] = round(priced_kwh, 3)
        windows = select_charge_slots(
            rows, now, planning_end, priced_kwh, fuse_amps, planning_maximum,
            float(self.option(CONF_HEAT_PUMP_PRIORITY_POWER_W)),
            trim_last_slot=partial_prices,
        )
        result["windows"] = [window.as_dict() for window in windows]
        result["planning_max_a"] = planning_maximum
        if remaining is not None:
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
