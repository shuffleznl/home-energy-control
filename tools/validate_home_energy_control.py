#!/usr/bin/env python3
"""Deterministic simulations for the predictive dispatch engine."""

from __future__ import annotations

import importlib.util
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "home_energy_control"
PACKAGE = "home_energy_control_validation"
package = types.ModuleType(PACKAGE)
package.__path__ = [str(INTEGRATION)]  # type: ignore[attr-defined]
sys.modules[PACKAGE] = package


def load_module(name: str):
    """Load a pure integration module without importing Home Assistant."""
    spec = importlib.util.spec_from_file_location(
        f"{PACKAGE}.{name}", INTEGRATION / f"{name}.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


forecast_module = load_module("forecast")
electrical_module = load_module("electrical")
solcast_module = load_module("solcast")
optimizer_module = load_module("optimizer")
tariff_module = load_module("tariff")
ForecastBand = forecast_module.ForecastBand
HistoricalLoadForecaster = forecast_module.HistoricalLoadForecaster
PowerObservation = forecast_module.PowerObservation
time_weighted_average = forecast_module.time_weighted_average
OptimizerSettings = optimizer_module.OptimizerSettings
OptimizerSlot = optimizer_module.OptimizerSlot
PredictiveDispatchOptimizer = optimizer_module.PredictiveDispatchOptimizer
live_solar_charge_target_w = optimizer_module.live_solar_charge_target_w
TariffSettings = tariff_module.TariffSettings
retail_price = tariff_module.retail_price
align_solcast_forecasts = solcast_module.align_solcast_forecasts
parse_solcast_forecasts = solcast_module.parse_solcast_forecasts
effective_rating_limit_w = electrical_module.effective_rating_limit_w
infer_grid_connection_rating = electrical_module.infer_grid_connection_rating
rating_power_w = electrical_module.rating_power_w


def slots(prices: list[float], load_w: float = 1200.0) -> list[OptimizerSlot]:
    """Build quarter-hour test slots."""
    start = datetime(2026, 8, 3, tzinfo=timezone.utc)
    result = []
    for index, price in enumerate(prices):
        begin = start + timedelta(minutes=15 * index)
        band = ForecastBand(load_w * 0.8, load_w, load_w * 1.25, 10, 0.8)
        result.append(
            OptimizerSlot(
                start=begin,
                end=begin + timedelta(minutes=15),
                wholesale_price=price,
                buy_price=price,
                sell_price=price,
                load=band,
                solar=ForecastBand(0.0, 0.0, 0.0, 0, 0.5),
            )
        )
    return result


def validate_electrical_ratings() -> None:
    """Validate nominal EU connection and dedicated-circuit limits."""
    assert rating_power_w("3x25 A") == 17250.0
    assert rating_power_w("3x40 A") == 27600.0
    assert rating_power_w("3x20 A") == 13800.0
    assert rating_power_w("1x40 A") == 9200.0
    assert effective_rating_limit_w("3x20 A", 9999.0) == 13800.0
    assert effective_rating_limit_w("custom", 16400.0) == 16400.0
    assert infer_grid_connection_rating(17500.0) == "3x25 A"
    assert infer_grid_connection_rating(19100.0) == "custom"


def retail_slots(
    wholesale_prices: list[float],
    load_w: float,
) -> list[OptimizerSlot]:
    """Build slots with separate Dutch retail import and export prices."""
    result = slots(wholesale_prices, load_w=load_w)
    for index, wholesale_price in enumerate(wholesale_prices):
        price = retail_price(wholesale_price, TariffSettings())
        original = result[index]
        result[index] = OptimizerSlot(
            start=original.start,
            end=original.end,
            wholesale_price=wholesale_price,
            buy_price=price.buy,
            sell_price=price.sell,
            load=original.load,
            solar=original.solar,
        )
    return result


def settings(**overrides: object) -> OptimizerSettings:
    """Return a six-module H3 test configuration."""
    values: dict[str, object] = {
        "min_energy_kwh": 4.4,
        "max_energy_kwh": 26.25,
        "initial_energy_kwh": 15.0,
        "terminal_energy_kwh": 15.0,
        "charge_efficiency": 0.95,
        "discharge_efficiency": 0.95,
        "max_charge_power_w": 11000.0,
        "max_discharge_power_w": 11000.0,
        "min_active_power_w": 500.0,
        "grid_import_limit_w": 17500.0,
        "grid_export_limit_w": 0.0,
        "cycle_cost_per_kwh": 0.035,
        "min_profit_margin_per_kwh": 0.015,
        "action_start_cost": 0.035,
        "direction_change_cost": 0.08,
        "min_action_duration_minutes": 30.0,
        "risk_percentile": 70.0,
        "power_profile": "typical",
    }
    values.update(overrides)
    return OptimizerSettings(**values)  # type: ignore[arg-type]


def validate_tariff() -> None:
    """Validate 2026 Dutch import tax and VAT treatment."""
    price = retail_price(0.08, TariffSettings())
    expected = (0.08 + 0.09161 + 0.02) * 1.21
    assert abs(price.buy - expected) < 1e-9
    assert price.sell == 0.08


def validate_flat_prices_do_not_cycle() -> None:
    """Wear and conversion losses must reject pointless movement."""
    result = PredictiveDispatchOptimizer().optimize(slots([0.20] * 32), settings())
    assert all(row.action == "idle" for row in result.schedule)


def validate_two_peak_schedule() -> None:
    """The optimizer may use two economic valleys/peaks in one day."""
    prices = [0.09] * 8 + [0.34] * 8 + [0.07] * 8 + [0.38] * 8
    result = PredictiveDispatchOptimizer().optimize(
        slots(prices),
        settings(initial_energy_kwh=10.0, terminal_energy_kwh=10.0),
    )
    charge_windows = _windows(result.schedule, "charge")
    discharge_windows = _windows(result.schedule, "discharge")
    assert len(charge_windows) >= 2, charge_windows
    assert len(discharge_windows) >= 2, discharge_windows
    assert result.estimated_savings > 0


def validate_night_charge_for_morning_peak() -> None:
    """Cheap night imports must cover an expensive morning household load."""
    prices = [0.01] * 16 + [0.16] * 12 + [0.07] * 8
    result = PredictiveDispatchOptimizer().optimize(
        retail_slots(prices, load_w=3000.0),
        settings(initial_energy_kwh=10.0, terminal_energy_kwh=10.0),
    )
    assert any(row.action == "charge" for row in result.schedule[:16])
    assert any(row.action == "discharge" for row in result.schedule[16:28])
    assert result.estimated_savings > 0


def validate_night_charge_export_threshold() -> None:
    """Night charging for export must require a materially larger spread."""
    moderate_prices = [0.01] * 16 + [0.16] * 12 + [0.07] * 8
    moderate = PredictiveDispatchOptimizer().optimize(
        retail_slots(moderate_prices, load_w=0.0),
        settings(initial_energy_kwh=10.0, terminal_energy_kwh=10.0),
    )
    assert not any(row.action != "idle" for row in moderate.schedule)

    export_prices = [0.01] * 16 + [0.32] * 12 + [0.07] * 8
    export = PredictiveDispatchOptimizer().optimize(
        retail_slots(export_prices, load_w=0.0),
        settings(initial_energy_kwh=10.0, terminal_energy_kwh=10.0),
    )
    assert any(row.action == "charge" for row in export.schedule[:16])
    assert any(row.action == "discharge" for row in export.schedule[16:28])
    assert export.estimated_savings > 0


def validate_grid_limit() -> None:
    """High household demand must reduce the feasible charge set."""
    near_limit = slots([0.03] * 8 + [0.40] * 8, load_w=13000.0)
    result = PredictiveDispatchOptimizer().optimize(
        near_limit,
        settings(initial_energy_kwh=8.0, terminal_energy_kwh=8.0),
    )
    assert len(result.schedule) == len(near_limit)
    assert any(row.action == "charge" for row in result.schedule)
    for row in result.schedule:
        assert row.load_p90_w + max(row.target_power_w, 0.0) <= 17500.0 + 1e-6

    overload = slots([0.03] * 8 + [0.40] * 8, load_w=34000.0)
    result = PredictiveDispatchOptimizer().optimize(
        overload,
        settings(initial_energy_kwh=20.0, terminal_energy_kwh=5.0),
    )
    assert len(result.schedule) == len(overload)
    assert all(row.action != "charge" for row in result.schedule)
    assert any(row.action == "discharge" for row in result.schedule)


def validate_site_forecast() -> None:
    """Combine the cold-weather rise and a partially overlapping timed heater."""
    weather = load_module("site_forecast")
    future = slots([0.1, 0.1, 0.1])
    start = future[0].start
    hours = weather.parse_weather([
        {"datetime": start.isoformat(), "temperature": 32, "cloud_coverage": 95},
    ], "°F")
    assert hours[0].temperature_c == 0
    adjustments = HistoricalLoadForecaster([]).temperature_adjustments(future, hours, 10, 300)
    assert adjustments == [3000, 3000, 3000]
    loads = weather.parse_scheduled_loads([
        {"start": (start + timedelta(minutes=5)).isoformat(), "end": future[0].end.isoformat(),
         "summary": "Barn heater | 9 kW"},
        {"start": start.date().isoformat(), "end": start.date().isoformat(), "summary": "Holiday | 9 kW"},
    ])
    assert len(loads) == 1
    assert weather.scheduled_power_w(loads, start, future[0].end) == 6000


def validate_ev_detection() -> None:
    """Repeated rectangular evening loads are separated and forecast as EV demand."""
    start = datetime(2026, 7, 20, tzinfo=timezone.utc)
    observations = []
    for day in range(14):
        for quarter in range(96):
            timestamp = start + timedelta(days=day, minutes=15 * quarter)
            ev = 7400.0 if 72 <= quarter < 84 and day % 2 == 0 else 0.0
            observations.append(PowerObservation(timestamp, 900.0 + ev))
    target = [
        type("Slot", (), {
            "start": start + timedelta(days=14, minutes=15 * quarter),
            "end": start + timedelta(days=14, minutes=15 * (quarter + 1)),
        })()
        for quarter in range(96)
    ]
    forecast = HistoricalLoadForecaster(
        observations, ev_mode="detect", ev_threshold_w=2800.0
    ).forecast(target, current_load_w=900.0)
    assert forecast.metrics.ev_sessions >= 6
    assert max(band.ev_w for band in forecast.bands) > 1000.0


def validate_ev_sensor_threshold() -> None:
    """Dedicated-sensor standby power below the threshold is ordinary load."""
    start = datetime(2026, 8, 3, tzinfo=timezone.utc)
    forecaster = HistoricalLoadForecaster(
        [
            PowerObservation(start, 2100.0, ev_w=1400.0),
            PowerObservation(
                start + timedelta(minutes=15),
                8300.0,
                ev_w=7400.0,
            ),
        ],
        ev_mode="sensor",
        ev_threshold_w=2800.0,
    )
    separated = forecaster._separate_ev_load()
    assert separated[0][1:] == (2100.0, 0.0)
    assert separated[1][1:] == (900.0, 7400.0)


def validate_ev_discharge_block() -> None:
    """EV-protected optimizer slots must never discharge the battery."""
    prices = [0.03] * 8 + [0.50] * 8
    unblocked_slots = slots(prices, load_w=8300.0)
    blocked_slots = []
    for index, slot in enumerate(unblocked_slots):
        ev_w = 7400.0 if index >= 8 else 0.0
        blocked_slots.append(
            OptimizerSlot(
                start=slot.start,
                end=slot.end,
                wholesale_price=slot.wholesale_price,
                buy_price=slot.buy_price,
                sell_price=slot.sell_price,
                load=ForecastBand(
                    slot.load.p10_w,
                    slot.load.p50_w,
                    slot.load.p90_w,
                    slot.load.samples,
                    slot.load.confidence,
                    ev_w=ev_w,
                ),
                solar=slot.solar,
                discharge_allowed=index < 8,
            )
        )
    optimizer = PredictiveDispatchOptimizer()
    unblocked = optimizer.optimize(unblocked_slots, settings())
    blocked = optimizer.optimize(blocked_slots, settings())
    assert any(row.action == "discharge" for row in unblocked.schedule[8:])
    assert all(row.action != "discharge" for row in blocked.schedule[8:])
    assert all(
        row.as_dict()["ev_discharge_blocked"]
        for row in blocked.schedule[8:]
    )
    assert blocked.diagnostics["ev_discharge_blocked_slots"] == 8


def validate_solcast_alignment() -> None:
    """Solcast half-hours must be overlap-weighted into market quarters."""
    payload = {
        "forecasts": [
            {
                "period_end": "2026-08-03T00:30:00Z",
                "period": "PT30M",
                "pv_estimate": 1.5,
                "pv_estimate10": 1.0,
                "pv_estimate90": 2.0,
            }
        ]
    }
    intervals = parse_solcast_forecasts(payload)
    target = [
        type(
            "Slot",
            (),
            {
                "start": datetime(2026, 8, 3, 0, 0, tzinfo=timezone.utc),
                "end": datetime(2026, 8, 3, 0, 15, tzinfo=timezone.utc),
            },
        )()
    ]
    aligned = align_solcast_forecasts(intervals, target)
    assert aligned[0] is not None
    assert aligned[0].p10_w == 1000.0
    assert aligned[0].p50_w == 1500.0
    assert aligned[0].p90_w == 2000.0


def validate_live_solar_surplus_target() -> None:
    """Live PV loss must retain only the economically optimized grid component."""
    assert live_solar_charge_target_w(4000.0, 3000.0, 1200.0) == 1700.0
    assert live_solar_charge_target_w(4000.0, 1000.0, 1200.0) == 0.0
    assert live_solar_charge_target_w(4000.0, None, 1200.0) == 0.0
    assert (
        live_solar_charge_target_w(
            4000.0,
            3000.0,
            1200.0,
            economic_grid_charge_w=900.0,
        )
        == 2600.0
    )
    assert (
        live_solar_charge_target_w(
            4000.0,
            0.0,
            1200.0,
            economic_grid_charge_w=900.0,
        )
        == 900.0
    )
    assert (
        live_solar_charge_target_w(
            4000.0,
            None,
            1200.0,
            economic_grid_charge_w=900.0,
        )
        == 900.0
    )


def validate_low_solar_grid_charge() -> None:
    """Cheap grid energy must charge before an expensive no-solar window."""
    result = PredictiveDispatchOptimizer().optimize(
        slots([0.03] * 8 + [0.48] * 8),
        settings(initial_energy_kwh=8.0, terminal_energy_kwh=8.0),
    )
    charge_rows = [row for row in result.schedule[:8] if row.action == "charge"]
    assert charge_rows
    assert all(row.intent == "grid_arbitrage" for row in charge_rows)
    assert any(row.action == "discharge" for row in result.schedule[8:])


def validate_partial_first_slot() -> None:
    """The last minute of the current slot cannot stretch the whole plan."""
    from dataclasses import replace

    horizon = slots([0.03] * 8 + [0.48] * 8)
    horizon[0] = replace(horizon[0], start=horizon[0].end - timedelta(minutes=1))
    result = PredictiveDispatchOptimizer().optimize(
        horizon,
        settings(initial_energy_kwh=8.0, terminal_energy_kwh=8.0, min_action_duration_minutes=30),
    )
    assert result.diagnostics["minimum_action_slots"] == 2
    assert any(row.action == "charge" for row in result.schedule[:8])
    assert any(row.action == "discharge" for row in result.schedule[8:])


def validate_time_weighted_grid_average() -> None:
    """Irregular grid samples must not receive equal statistical weight."""
    start = datetime(2026, 8, 3, tzinfo=timezone.utc)
    end = start + timedelta(minutes=15)
    average = time_weighted_average(
        [(start, 1000.0), (start + timedelta(minutes=5), 2000.0)],
        start=start,
        end=end,
    )
    assert average is not None
    assert abs(average - 1666.6666667) < 0.001


def _windows(schedule: list[object], action: str) -> list[int]:
    """Return starting indexes of contiguous action windows."""
    starts = []
    previous = "idle"
    for index, row in enumerate(schedule):
        current = row.action
        if current == action and previous != action:
            starts.append(index)
        previous = current
    return starts


def main() -> None:
    validate_electrical_ratings()
    validate_tariff()
    validate_flat_prices_do_not_cycle()
    validate_two_peak_schedule()
    validate_night_charge_for_morning_peak()
    validate_night_charge_export_threshold()
    validate_grid_limit()
    validate_site_forecast()
    validate_ev_detection()
    validate_ev_sensor_threshold()
    validate_ev_discharge_block()
    validate_solcast_alignment()
    validate_live_solar_surplus_target()
    validate_low_solar_grid_charge()
    validate_partial_first_slot()
    validate_time_weighted_grid_average()
    print("Home Energy Control dispatch simulations passed")


if __name__ == "__main__":
    main()
