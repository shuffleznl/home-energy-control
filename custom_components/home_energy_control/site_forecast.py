"""Weather and scheduled-load inputs for the rolling site forecast."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

_EVENT_POWER = re.compile(r".+\|\s*(\d+(?:[.,]\d+)?)\s*(kW|W)\s*$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class WeatherHour:
    start: datetime
    temperature_c: float | None
    cloud_cover: float | None


@dataclass(frozen=True, slots=True)
class ScheduledLoad:
    start: datetime
    end: datetime
    power_w: float


def finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) else None


def temperature_c(value: Any, unit: str | None) -> float | None:
    number = finite_number(value)
    if number is None:
        return None
    if unit == "°F":
        return (number - 32) * 5 / 9
    return number


def _timestamp(value: str) -> datetime | None:
    try:
        timestamp = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        return None
    return timestamp if timestamp.tzinfo is not None else None


def parse_weather(rows: list[dict[str, Any]], unit: str | None) -> list[WeatherHour]:
    hours = []
    for row in rows:
        start = _timestamp(row.get("datetime"))
        if start is None:
            continue
        temperature = temperature_c(row.get("temperature"), unit)
        clouds = finite_number(row.get("cloud_coverage"))
        hours.append(WeatherHour(start, temperature, clouds if clouds is not None and 0 <= clouds <= 100 else None))
    return sorted(hours, key=lambda hour: hour.start)


def weather_at(hours: list[WeatherHour], target: datetime) -> WeatherHour | None:
    return next(
        (hour for hour in reversed(hours) if hour.start <= target < hour.start + timedelta(hours=1)),
        None,
    )


def parse_scheduled_loads(rows: list[dict[str, Any]]) -> list[ScheduledLoad]:
    """Accept timed events named e.g. 'Barn heater | 9 kW'."""
    loads = []
    for row in rows:
        power = _EVENT_POWER.fullmatch(str(row.get("summary", "")))
        start, end = _timestamp(row.get("start")), _timestamp(row.get("end"))
        if power is None or start is None or end is None or end <= start:
            continue
        watts = float(power[1].replace(",", ".")) * (1000 if power[2].lower() == "kw" else 1)
        if 0 < watts <= 100_000:
            loads.append(ScheduledLoad(start, end, watts))
    return loads


def scheduled_power_w(loads: list[ScheduledLoad], start: datetime, end: datetime) -> float:
    return sum(
        load.power_w
        * max((min(load.end, end) - max(load.start, start)).total_seconds(), 0)
        / (end - start).total_seconds()
        for load in loads
    )


def heating_degrees(temperature: float) -> float:
    """Approximate heating demand below the building's balance temperature."""
    return max(16 - temperature, 0)
