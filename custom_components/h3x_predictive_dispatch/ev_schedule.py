"""EV demand allocation and phase headroom calculations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from .electrical import NOMINAL_PHASE_VOLTAGE_V

MIN_CHARGE_A = 6
METER_MARGIN_A = 5
PRICE_TOLERANCE = 0.01
DELIVERY_FACTOR = 0.9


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
    rows: list[dict], now: datetime, deadline: datetime, remaining_kwh: float,
    fuse_amps: float, maximum_amps: int, heat_pump_peak_w: float = 0,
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

    # Prefer earlier delivery among nearly equal prices. Keep meaningfully
    # cheaper slots ahead of expensive ones.
    ranked = sorted(candidates, key=lambda slot: slot.price)
    selected = []
    while ranked and remaining_kwh > 0:
        ceiling = ranked[0].price + PRICE_TOLERANCE
        count = next((i for i, slot in enumerate(ranked) if slot.price > ceiling), len(ranked))
        for slot in sorted(ranked[:count], key=lambda slot: slot.start):
            selected.append(slot)
            remaining_kwh -= slot.expected_kwh
            if remaining_kwh <= 0:
                break
        ranked = ranked[count:]
    return sorted(selected, key=lambda slot: slot.start)
