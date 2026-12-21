"""EV demand allocation and phase headroom calculations."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from .electrical import NOMINAL_PHASE_VOLTAGE_V

MIN_CHARGE_A = 6
MAX_CHARGE_A = 32
METER_MARGIN_A = 5
PRICE_TOLERANCE = 0.01
DELIVERY_FACTOR = 0.9
# Leave part of the unpriced period free for loads and battery dispatch that
# may reduce usable charging time after the next forecast arrives.
UNPRICED_TIME_FACTOR = 0.75
MIN_PARTIAL_CHARGE_TIME = timedelta(minutes=5)


@dataclass(frozen=True)
class ChargeSlot:
    start: datetime
    end: datetime
    price: float
    amps: int
    expected_kwh: float

    def as_dict(self) -> dict:
        return {
            "start": self.start.isoformat(), "end": self.end.isoformat(),
            "price": self.price, "amps": self.amps, "expected_kwh": round(self.expected_kwh, 3),
        }


def estimate_unpriced_energy_kwh(
    priced_until: datetime, deadline: datetime, amps: int,
) -> float:
    """Estimate delivery after the tariff horizon with a downtime allowance."""
    if amps < MIN_CHARGE_A:
        return 0.0
    hours = max((deadline.timestamp() - priced_until.timestamp()) / 3600, 0)
    expected_kw = amps * 3 * NOMINAL_PHASE_VOLTAGE_V / 1000 * DELIVERY_FACTOR
    return expected_kw * hours * UNPRICED_TIME_FACTOR


def charger_headroom(
    phases: list[tuple[float, float, float]],
    charger_amps: list[float],
    fuse_amps: float,
    maximum_amps: int,
    *,
    battery_w: float,
    planned_charge_w: float,
    priority_reserve_w: float = 0,
) -> int:
    """Reserve grid current on every phase for an equal current EV limit."""
    room = []
    reserved_w = max(planned_charge_w - max(-battery_w, 0), 0) + max(battery_w, 0)
    # The charger's phase rotation is not always reported. Credit only the
    # current known to be present on every phase.
    ev_amps = min(charger_amps)
    for amps, watts, volts in phases:
        # Remove verified EV current from the active component only. Retain the
        # other current components and disregard net export as EV headroom.
        active = min(max(watts / volts, -amps), amps)
        reactive = math.sqrt(max(amps ** 2 - active ** 2, 0))
        base_active = (
            max(active - ev_amps, 0) + reserved_w / (3 * volts) + priority_reserve_w / volts
        )
        cap = max(fuse_amps - METER_MARGIN_A, 0)
        room.append(math.sqrt(max(cap ** 2 - reactive ** 2, 0)) - base_active)
    return max(0, min(maximum_amps, math.floor(min(room))))


def select_charge_slots(
    rows: list[dict], now: datetime, deadline: datetime, remaining_kwh: float | None,
    fuse_amps: float, maximum_amps: int, heat_pump_peak_w: float = 0, *,
    trim_last_slot: bool = False,
) -> list[ChargeSlot]:
    """Use the lowest feasible prices before departure, including battery reservations."""
    candidates = []
    nominal_w_per_amp = 3 * NOMINAL_PHASE_VOLTAGE_V
    for row in rows:
        start = datetime.fromisoformat(row["start"])
        end = min(datetime.fromisoformat(row["end"]), deadline)
        hours = (end - max(now, start)).total_seconds() / 3600
        if hours <= 0 or row["action"] == "discharge":
            continue
        battery_charge = row["target_power_w"] if row["action"] == "charge" else 0
        projected = row["load_p90_w"] + battery_charge
        heat_reserve = max(heat_pump_peak_w - (row.get("heat_pump_w") or 0), 0)
        amps = min(maximum_amps, math.floor(
            fuse_amps - METER_MARGIN_A - projected / nominal_w_per_amp
            - heat_reserve / NOMINAL_PHASE_VOLTAGE_V
        ))
        if amps < MIN_CHARGE_A:
            continue
        energy_kwh = amps * nominal_w_per_amp * hours / 1000 * DELIVERY_FACTOR
        candidates.append(ChargeSlot(start, end, row["buy_price"], amps, energy_kwh))

    if remaining_kwh is None:
        return sorted(candidates, key=lambda slot: slot.start)
    if not candidates or remaining_kwh <= 0:
        return []
    ranked = sorted(candidates, key=lambda slot: slot.price)
    capacity = 0.0
    for marginal in ranked:
        capacity += marginal.expected_kwh
        if capacity >= remaining_kwh:
            break
    else:
        return sorted(candidates, key=lambda slot: slot.start)

    # Keep substantially cheaper energy. For the slots that decide when the
    # target can be met, compare with the marginal price rather than fixed bands.
    cheaper = marginal.price - PRICE_TOLERANCE
    selected = [slot for slot in ranked if slot.price < cheaper]
    remaining_kwh -= sum(slot.expected_kwh for slot in selected)
    comparable = [
        slot for slot in ranked
        if cheaper <= slot.price <= marginal.price + PRICE_TOLERANCE
    ]
    for slot in sorted(comparable, key=lambda slot: slot.start):
        if remaining_kwh <= 0:
            break
        if trim_last_slot and remaining_kwh < slot.expected_kwh:
            start = max(now, slot.start)
            duration = slot.end - start
            needed = duration * (remaining_kwh / slot.expected_kwh)
            used = min(duration, max(needed, MIN_PARTIAL_CHARGE_TIME))
            slot = replace(
                slot, start=start, end=start + used,
                expected_kwh=slot.expected_kwh * (used / duration),
            )
        selected.append(slot)
        remaining_kwh -= slot.expected_kwh
    return sorted(selected, key=lambda slot: slot.start)
