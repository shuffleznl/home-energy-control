"""Robust local load and EV forecasting for quarter-hour dispatch."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, tzinfo
from statistics import median
from typing import Protocol

from .site_forecast import WeatherHour, heating_degrees, weather_at


class TimeSlot(Protocol):
    """Minimum interface required from a market slot."""

    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class PowerObservation:
    """One historical average-power observation."""

    timestamp: datetime
    load_w: float
    ev_w: float | None = None
    temperature_c: float | None = None
    heat_pump_w: float | None = None


@dataclass(frozen=True, slots=True)
class ForecastBand:
    """Probabilistic power forecast for one interval."""

    p10_w: float
    p50_w: float
    p90_w: float
    samples: int
    confidence: float
    ev_w: float = 0.0


@dataclass(frozen=True, slots=True)
class ForecastMetrics:
    """Diagnostics for a fitted historical forecast."""

    observations: int
    days_covered: int
    mae_w: float | None
    bias_w: float | None
    ev_sessions: int
    source: str


@dataclass(frozen=True, slots=True)
class LoadForecast:
    """Forecast result and quality metadata."""

    bands: list[ForecastBand]
    metrics: ForecastMetrics
    heat_pump: HeatPumpForecast | None = None


@dataclass(frozen=True, slots=True)
class HeatPumpForecast:
    """Separately modeled electricity demand included in the site total."""

    bands: list[ForecastBand]
    status: str
    history_intervals: int


def forecast_heat_pump(
    slots: list[TimeSlot],
    observations: list[PowerObservation],
    weather: list[WeatherHour],
    *,
    current_temperature_c: float | None,
    current_power_w: float | None,
    local_timezone: tzinfo,
) -> tuple[list[PowerObservation], HeatPumpForecast]:
    """Split metered demand before forecasting it and the residual house load."""
    baseline = []
    pump = []
    for row in observations:
        if row.heat_pump_w is None or row.heat_pump_w < 0:
            continue
        power_w = min(row.heat_pump_w, row.load_w)
        baseline.append(replace(row, load_w=row.load_w - power_w))
        # Ignore idle readings before the first meaningful commissioning draw.
        if pump or power_w >= 50:
            pump.append(replace(row, load_w=power_w, ev_w=None))
    count = len(pump)
    if not slots or len(baseline) < 96 or count < 8:
        return observations, HeatPumpForecast([], "learning", count)

    latest = pump[-1].timestamp
    recent = [row.load_w for row in pump if row.timestamp >= latest - timedelta(hours=24)]
    if count < 96:
        # Start with a recent average until there is enough data for a daily profile.
        low = _percentile(recent, 10)
        middle = sum(recent) / len(recent)
        high = _percentile(recent, 90)
        band = ForecastBand(min(low, middle), middle, max(high, middle), count, 0.25)
        return baseline, HeatPumpForecast([band] * len(slots), "recent_history", count)

    anchor = slots[0].start
    temperatures = {
        row.timestamp: row.temperature_c
        for row in observations if row.temperature_c is not None
    }
    relevant_weather = [
        replace(hour, start=max(hour.start, anchor))
        for hour in weather if hour.start + timedelta(hours=1) > anchor
    ]
    for hour in relevant_weather:
        if hour.temperature_c is not None:
            temperatures[hour.start] = hour.temperature_c
    if current_temperature_c is not None:
        temperatures[anchor] = current_temperature_c
    effective = _smooth_outdoor_temperatures(temperatures)
    forecaster = HistoricalLoadForecaster(
        [replace(row, temperature_c=effective.get(row.timestamp)) for row in pump],
        ev_mode="off",
        local_timezone=local_timezone,
    )
    adjustments = (
        forecaster.temperature_adjustments(
            slots,
            [replace(hour, temperature_c=effective.get(hour.start)) for hour in relevant_weather],
            effective.get(anchor),
            0.0,
        )
        if latest - pump[0].timestamp >= timedelta(days=3) else None
    )
    model = forecaster.forecast(
        slots,
        current_load_w=current_power_w if current_power_w is not None else median(recent),
        temperature_adjustments_w=adjustments,
    )
    limit = max(row.load_w for row in pump)
    bands = [
        replace(band, p10_w=min(band.p10_w, limit), p50_w=min(band.p50_w, limit),
                p90_w=min(band.p90_w, limit))
        for band in model.bands
    ]
    status = "weather_adjusted" if adjustments and any(adjustments) else "historical"
    return baseline, HeatPumpForecast(bands, status, count)


def _smooth_outdoor_temperatures(temperatures: dict[datetime, float]) -> dict[datetime, float]:
    """Filter outdoor temperatures with a six-hour thermal response."""
    result: dict[datetime, float] = {}
    previous: datetime | None = None
    for timestamp, temperature in sorted(temperatures.items(), key=lambda row: row[0].timestamp()):
        if previous is None:
            result[timestamp] = temperature
        else:
            elapsed = timestamp.timestamp() - previous.timestamp()
            weight = math.exp(-elapsed / (6 * 3600))
            result[timestamp] = weight * result[previous] + (1 - weight) * temperature
        previous = timestamp
    return result


def _percentile(values: list[float], percentile: float) -> float:
    """Return a linearly interpolated percentile without external packages."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = min(max(percentile, 0.0), 100.0) / 100 * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _slot_index(timestamp: datetime) -> int:
    """Return the local quarter-hour index for a timestamp."""
    return timestamp.hour * 4 + timestamp.minute // 15


def _day_class(timestamp: datetime) -> int:
    """Separate weekdays and weekends while retaining weekday proximity."""
    return 1 if timestamp.weekday() >= 5 else 0


def time_weighted_average(
    samples: list[tuple[datetime, float]],
    *,
    start: datetime,
    end: datetime,
) -> float | None:
    """Average irregular state samples by the time each value was active."""
    if not samples:
        return None
    ordered = sorted(samples)
    if len(ordered) < 2:
        return ordered[0][1]
    weighted_sum = 0.0
    duration_sum = 0.0
    for index, (timestamp, value) in enumerate(ordered):
        next_timestamp = ordered[index + 1][0] if index + 1 < len(ordered) else end
        active_from = max(timestamp, start)
        active_until = min(next_timestamp, end)
        duration = max((active_until - active_from).total_seconds(), 0.0)
        weighted_sum += value * duration
        duration_sum += duration
    return weighted_sum / duration_sum if duration_sum > 0 else ordered[-1][1]


class HistoricalLoadForecaster:
    """Recency-weighted robust ensemble with optional EV separation.

    The forecaster intentionally uses transparent local statistics instead of a
    black-box model. Heat pumps, hot-water cycles and occupancy peaks are learned
    through weekday/weekend and quarter-hour seasonality. Extreme observations
    are retained in the uncertainty band but have limited influence on p50.
    """

    def __init__(
        self,
        observations: Iterable[PowerObservation],
        *,
        ev_mode: str = "detect",
        ev_threshold_w: float = 2800.0,
        local_timezone: tzinfo | None = None,
    ) -> None:
        self._observations = sorted(observations, key=lambda row: row.timestamp)
        self._local_timezone = local_timezone
        self._ev_mode = ev_mode
        self._ev_threshold_w = max(ev_threshold_w, 500.0)
        self._residuals: list[float] = []
        self._ev_sessions = 0

    def forecast(
        self,
        slots: list[TimeSlot],
        *,
        current_load_w: float | None,
        current_ev_w: float | None = None,
        temperature_adjustments_w: list[float] | None = None,
    ) -> LoadForecast:
        """Forecast slots and expose confidence/error diagnostics."""
        if not slots:
            return LoadForecast([], self._metrics("historical_empty"))
        if len(self._observations) < 96:
            fallback = max(current_load_w or 0.0, 0.0)
            bands = []
            for index, slot in enumerate(slots):
                correction = temperature_adjustments_w[index] if temperature_adjustments_w else 0.0
                power = max(fallback + correction, 0.0)
                offset = (slot.start - slots[0].start).total_seconds() / 3600
                ev_w = min(current_ev_w or 0.0, power) if self._ev_mode != "off" and offset < 1 else 0.0
                if offset >= 1 and self._ev_mode in {"sensor", "ocpp"}:
                    power = max(power - (current_ev_w or 0.0), 0.0)
                bands.append(ForecastBand(power, power, power, 0, 0.0, ev_w))
            return LoadForecast(bands, self._metrics("live_flat_insufficient_history"))

        cleaned = self._separate_ev_load()
        latest = self._observations[-1].timestamp
        buckets: dict[tuple[int, int], list[tuple[float, float]]] = {}
        broad: dict[int, list[tuple[float, float]]] = {}
        for timestamp, base_w, _ev_w in cleaned:
            age_days = max((latest - timestamp).total_seconds() / 86400, 0.0)
            recency = math.exp(-age_days / 14.0)
            key = (_day_class(timestamp), _slot_index(timestamp))
            buckets.setdefault(key, []).append((base_w, recency))
            broad.setdefault(_slot_index(timestamp), []).append((base_w, recency * 0.55))

        raw_bands: list[ForecastBand] = []
        for index, slot in enumerate(slots):
            midpoint = (slot.start + (slot.end - slot.start) / 2).astimezone(
                self._local_timezone or slot.start.tzinfo
            )
            exact = buckets.get((_day_class(midpoint), _slot_index(midpoint)), [])
            candidates = exact if len(exact) >= 3 else exact + broad.get(_slot_index(midpoint), [])
            values = self._weighted_expand(candidates)
            if not values:
                values = [max(current_load_w or 0.0, 0.0)]
            ev_w = self._expected_ev_power(midpoint, cleaned, current_ev_w, slots[0].start)
            correction = temperature_adjustments_w[index] if temperature_adjustments_w else 0.0
            p10 = _percentile(values, 10) + ev_w + correction
            p50 = _percentile(values, 50) + ev_w + correction
            p90 = _percentile(values, 90) + ev_w + correction
            confidence = min(len(exact) / 10.0, 1.0)
            raw_bands.append(
                ForecastBand(
                    p10_w=max(p10, 0.0),
                    p50_w=max(p50, 0.0),
                    p90_w=max(p90, p50, 0.0),
                    samples=len(exact),
                    confidence=confidence,
                    ev_w=max(ev_w, 0.0),
                )
            )

        bands = self._apply_live_residual(raw_bands, current_load_w)
        self._calculate_backtest_residuals(cleaned)
        return LoadForecast(bands, self._metrics("historical_robust_ensemble"))

    def temperature_adjustments(
        self,
        slots: list[TimeSlot],
        hours: list[WeatherHour],
        current_temp_c: float | None,
        sensitivity_w_per_c: float,
    ) -> list[float]:
        """Estimate changes in heating demand against the learned load profile."""
        by_quarter: dict[int, list[PowerObservation]] = {}
        for row in self._observations:
            if row.temperature_c is not None:
                by_quarter.setdefault(_slot_index(row.timestamp), []).append(row)
        if sensitivity_w_per_c == 0:
            estimates = []
            for rows in by_quarter.values():
                if len(rows) < 6:
                    continue
                ordered = sorted(rows, key=lambda row: row.temperature_c)
                group_size = len(ordered) // 3
                cold, warm = ordered[:group_size], ordered[-group_size:]
                delta = median(heating_degrees(row.temperature_c) for row in cold) - median(
                    heating_degrees(row.temperature_c) for row in warm
                )
                if delta >= 3:
                    cold_w = median(max(row.load_w - (row.ev_w or 0), 0) for row in cold)
                    warm_w = median(max(row.load_w - (row.ev_w or 0), 0) for row in warm)
                    estimates.append((cold_w - warm_w) / delta)
            if len(estimates) >= 12:
                sensitivity_w_per_c = min(max(median(estimates), 0), 3000)

        adjustments = []
        for slot in slots:
            midpoint = slot.start + (slot.end - slot.start) / 2
            hour = weather_at(hours, midpoint)
            reference = current_temp_c
            if len(self._observations) >= 96:
                local = midpoint.astimezone(self._local_timezone or midpoint.tzinfo)
                samples = by_quarter.get(_slot_index(local), [])
                if samples:
                    reference = median(row.temperature_c for row in samples)
            adjustment = (
                (heating_degrees(hour.temperature_c) - heating_degrees(reference))
                * sensitivity_w_per_c
                if hour and hour.temperature_c is not None and reference is not None
                else 0.0
            )
            adjustments.append(adjustment)
        return adjustments

    @staticmethod
    def _weighted_expand(values: list[tuple[float, float]]) -> list[float]:
        """Approximate weighted quantiles with a bounded deterministic expansion."""
        expanded: list[float] = []
        for value, weight in values:
            copies = max(1, min(round(weight * 10), 10))
            expanded.extend([max(value, 0.0)] * copies)
        return expanded

    def _separate_ev_load(self) -> list[tuple[datetime, float, float]]:
        """Separate explicit or detected EV power from normal household demand."""
        rows: list[tuple[datetime, float, float]] = []
        active = False
        sessions = 0
        recent_base: list[float] = []
        for observation in self._observations:
            load_w = max(observation.load_w, 0.0)
            if self._ev_mode == "off":
                ev_w = 0.0
            elif self._ev_mode in {"sensor", "ocpp"}:
                measured_ev_w = min(max(observation.ev_w or 0.0, 0.0), load_w)
                ev_w = (
                    measured_ev_w
                    if measured_ev_w >= self._ev_threshold_w
                    else 0.0
                )
            else:
                baseline = median(recent_base[-32:]) if recent_base else min(load_w, 800.0)
                excess = max(load_w - baseline, 0.0)
                ev_w = excess if excess >= self._ev_threshold_w else 0.0
            is_active = ev_w >= self._ev_threshold_w
            if is_active and not active:
                sessions += 1
            active = is_active
            base_w = max(load_w - ev_w, 0.0)
            recent_base.append(base_w)
            rows.append((observation.timestamp, base_w, ev_w))
        self._ev_sessions = sessions
        return rows

    def _expected_ev_power(
        self,
        target: datetime,
        rows: list[tuple[datetime, float, float]],
        current_ev_w: float | None,
        now: datetime,
    ) -> float:
        """Return probability-weighted EV power for the target quarter."""
        if self._ev_mode == "off":
            return 0.0
        if current_ev_w is not None:
            delta_h = (target.timestamp() - now.timestamp()) / 3600
            if -0.25 <= delta_h <= 1.0 and current_ev_w >= self._ev_threshold_w:
                return max(current_ev_w, 0.0)
        active_values: list[float] = []
        for timestamp, _base_w, ev_w in rows:
            if _day_class(timestamp) != _day_class(target):
                continue
            if _slot_index(timestamp) != _slot_index(target):
                continue
            if ev_w >= self._ev_threshold_w:
                active_values.append(ev_w)
        possible_days = max(len({row[0].date() for row in rows if _day_class(row[0]) == _day_class(target)}), 1)
        probability = min(len(active_values) / possible_days, 1.0)
        active_power = median(active_values) if active_values else 0.0
        return active_power * probability

    @staticmethod
    def _apply_live_residual(
        bands: list[ForecastBand], current_load_w: float | None
    ) -> list[ForecastBand]:
        """Blend the current deviation out over two hours."""
        if not bands or current_load_w is None:
            return bands
        residual = current_load_w - bands[0].p50_w
        corrected: list[ForecastBand] = []
        for index, band in enumerate(bands):
            gain = max(1.0 - index / 8.0, 0.0) * 0.75
            adjustment = residual * gain
            corrected.append(
                ForecastBand(
                    p10_w=max(band.p10_w + adjustment, 0.0),
                    p50_w=max(band.p50_w + adjustment, 0.0),
                    p90_w=max(band.p90_w + adjustment, 0.0),
                    samples=band.samples,
                    confidence=band.confidence,
                    ev_w=band.ev_w,
                )
            )
        return corrected

    def _calculate_backtest_residuals(
        self, rows: list[tuple[datetime, float, float]]
    ) -> None:
        """Compute a cheap leave-recent-day-out forecast score."""
        if len(rows) < 7 * 24:
            return
        cutoff = rows[-1][0].date()
        training = [row for row in rows if row[0].date() != cutoff]
        test = [row for row in rows if row[0].date() == cutoff]
        by_slot: dict[tuple[int, int], list[float]] = {}
        for timestamp, base_w, ev_w in training:
            by_slot.setdefault((_day_class(timestamp), _slot_index(timestamp)), []).append(base_w + ev_w)
        self._residuals = []
        for timestamp, base_w, ev_w in test:
            values = by_slot.get((_day_class(timestamp), _slot_index(timestamp)), [])
            if values:
                self._residuals.append(base_w + ev_w - median(values))

    def _metrics(self, source: str) -> ForecastMetrics:
        """Build forecast quality metadata."""
        dates = {row.timestamp.date() for row in self._observations}
        mae = (
            sum(abs(value) for value in self._residuals) / len(self._residuals)
            if self._residuals
            else None
        )
        bias = (
            sum(self._residuals) / len(self._residuals)
            if self._residuals
            else None
        )
        return ForecastMetrics(
            observations=len(self._observations),
            days_covered=len(dates),
            mae_w=mae,
            bias_w=bias,
            ev_sessions=self._ev_sessions,
            source=source,
        )


def select_risk_forecast(band: ForecastBand, percentile: float) -> float:
    """Interpolate p50..p90 according to the configured risk percentile."""
    percentile = min(max(percentile, 50.0), 90.0)
    fraction = (percentile - 50.0) / 40.0
    return band.p50_w + (band.p90_w - band.p50_w) * fraction
