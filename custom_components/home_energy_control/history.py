"""Home Assistant Recorder adapter for local energy forecasting."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from .forecast import PowerObservation
from .site_forecast import finite_number, temperature_c

LOGGER = logging.getLogger(__name__)


class RecorderHistoryLoader:
    """Read short-term mean power statistics without blocking HA's event loop."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    async def async_load_recent_power_samples(
        self,
        entity_ids: str | list[str] | tuple[str, ...],
        *,
        minutes: int = 15,
    ) -> list[PowerObservation]:
        """Return recent raw meter samples, summing synchronized phase entities."""
        if isinstance(entity_ids, str):
            normalized_ids = [entity_ids] if entity_ids else []
        else:
            normalized_ids = [entity_id for entity_id in entity_ids if entity_id]
        if not normalized_ids:
            return []
        end = dt_util.utcnow()
        start = end - timedelta(minutes=min(max(minutes, 5), 60))
        try:
            result = await get_instance(self._hass).async_add_executor_job(
                get_significant_states,
                self._hass,
                start,
                end,
                normalized_ids,
                None,
                True,
                False,
                False,
                True,
                False,
            )
        except Exception:
            LOGGER.warning("Unable to load recent grid-meter history", exc_info=True)
            return []

        events: dict[datetime, dict[str, float]] = {}
        for entity_id in normalized_ids:
            factor = self._power_factor(entity_id)
            for row in result.get(entity_id, []):
                try:
                    value = row.state if hasattr(row, "state") else row.get("state")
                    timestamp_value = (
                        row.last_updated
                        if hasattr(row, "last_updated")
                        else row.get("last_updated")
                    )
                    timestamp = self._timestamp(timestamp_value)
                    events.setdefault(timestamp, {})[entity_id] = float(value) * factor
                except (AttributeError, TypeError, ValueError, OverflowError):
                    continue

        current_values: dict[str, float] = {}
        samples: list[PowerObservation] = []
        for timestamp, updates in sorted(events.items()):
            current_values.update(updates)
            if len(current_values) != len(normalized_ids):
                continue
            samples.append(
                PowerObservation(
                    timestamp=timestamp,
                    load_w=max(sum(current_values.values()), 0.0),
                )
            )
        return samples

    async def async_load_weekly_grid_import(
        self, entity_id: str, end: datetime
    ) -> dict[str, Any]:
        """Read two completed seven-day periods from the grid import counter."""
        week = timedelta(days=7)
        boundary = end - week
        start = boundary - week
        try:
            result = await get_instance(self._hass).async_add_executor_job(
                statistics_during_period,
                self._hass,
                start,
                end,
                {entity_id},
                "hour",
                {"energy": "kWh"},
                {"change"},
            )
        except Exception:
            LOGGER.debug("Unable to load grid import energy statistics", exc_info=True)
            result = {}
        hours: dict[datetime, float] = {}
        for row in result.get(entity_id, []):
            value = finite_number(row.get("change"))
            try:
                at = self._timestamp(row.get("start"))
            except (TypeError, ValueError, OverflowError):
                continue
            if value is not None and value >= 0 and start <= at < end:
                hours[at] = value
        recent = [value for at, value in hours.items() if at >= boundary]
        previous = [value for at, value in hours.items() if at < boundary]
        # With sparse data, recorded hours can substantially bias the average.
        recent_w = sum(recent) * 1000 / len(recent) if len(recent) >= 135 else None
        previous_w = sum(previous) * 1000 / len(previous) if len(previous) >= 135 else None
        return {
            "grid_import_7d_average_w": recent_w,
            "grid_import_week_over_week_w": (
                recent_w - previous_w if recent_w is not None and previous_w is not None else None
            ),
            "grid_import_7d_hours": len(recent),
            "grid_import_previous_7d_hours": len(previous),
        }

    async def async_load_power_history(
        self,
        load_entity_id: str,
        *,
        days: int,
        balance_entities: dict[str, float] | None = None,
        ev_entity_ids: tuple[str, ...] = (),
        outdoor_entity_id: str = "",
        solar_entity_id: str = "",
        heat_pump_entity_id: str = "",
    ) -> list[PowerObservation]:
        """Return aligned load and optional EV observations.

        Five-minute short-term statistics are preferred and aggregated by the
        forecaster into quarter-hours. Recorder retention may provide fewer days
        than requested; this is a normal warm-up condition, not a failure.
        """
        demand_sources = balance_entities or ({load_entity_id: 1.0} if load_entity_id else {})
        if not demand_sources:
            return []
        end = dt_util.utcnow()
        start = end - timedelta(days=min(max(days, 2), 90))
        ev_sources = tuple(dict.fromkeys(ev_entity_ids))
        power_entities = set(demand_sources) | set(ev_sources)
        if heat_pump_entity_id:
            power_entities.add(heat_pump_entity_id)
        entity_ids = power_entities | ({outdoor_entity_id} if outdoor_entity_id else set())
        try:
            result = await get_instance(self._hass).async_add_executor_job(
                statistics_during_period,
                self._hass,
                start,
                end,
                entity_ids,
                "5minute",
                None,
                {"mean"},
            )
        except Exception:
            LOGGER.debug("Unable to load Recorder power statistics", exc_info=True)
            result = {}

        series = {
            entity: self._rows_by_timestamp(result.get(entity, []), self._power_factor(entity))
            for entity in entity_ids
        }
        observations = self._join_demand(
            series, demand_sources, ev_sources, outdoor_entity_id,
            solar_entity_id=solar_entity_id,
            heat_pump_entity_id=heat_pump_entity_id,
        )
        if observations:
            return self._aggregate_quarter_hours(observations)

        # Raw state sample means are unsuitable for a multi-meter power balance.
        if len(demand_sources) != 1 or balance_entities:
            return []
        try:
            result = await get_instance(self._hass).async_add_executor_job(
                get_significant_states,
                self._hass,
                start,
                end,
                list(entity_ids),
                None,
                False,
                False,
                False,
                True,
                False,
            )
        except Exception:
            LOGGER.debug("Unable to load raw Recorder load history", exc_info=True)
            return []
        series = {
            entity: self._raw_quarter_buckets(result.get(entity, []), self._power_factor(entity))
            for entity in entity_ids
        }
        return self._join_demand(
            series, demand_sources, ev_sources, outdoor_entity_id,
            heat_pump_entity_id=heat_pump_entity_id,
        )

    def _join_demand(
        self,
        series: dict[str, dict[datetime, float]],
        demand_sources: dict[str, float],
        ev_sources: tuple[str, ...],
        outdoor_entity_id: str,
        *,
        solar_entity_id: str = "",
        heat_pump_entity_id: str = "",
    ) -> list[PowerObservation]:
        """Join comparable intervals, filling missing PV only in verified darkness."""
        required = [entity for entity in demand_sources if entity != solar_entity_id]
        if not required:
            return []
        aligned = set.intersection(*(set(series[entity]) for entity in required))
        daylight = {}
        heat_pump = series.get(heat_pump_entity_id, {})
        outdoor = self._hass.states.get(outdoor_entity_id) if outdoor_entity_id else None
        outdoor_unit = outdoor.attributes.get("unit_of_measurement") if outdoor else None
        observations = []
        for timestamp in sorted(aligned):
            solar = series.get(solar_entity_id, {}).get(timestamp)
            if solar_entity_id and solar is None:
                day = dt_util.as_local(timestamp).date()
                if day not in daylight:
                    daylight[day] = (
                        get_astral_event_date(self._hass, "sunrise", day),
                        get_astral_event_date(self._hass, "sunset", day),
                    )
                sunrise, sunset = daylight[day]
                if not sunrise or not sunset or (
                    timestamp < sunset and timestamp + timedelta(minutes=5) > sunrise
                ):
                    continue
            demand = sum(series[entity][timestamp] * demand_sources[entity] for entity in required)
            demand += solar or 0.0
            ev_values = [series[entity].get(timestamp) for entity in ev_sources]
            ev_w = (
                sum(max(value, 0.0) for value in ev_values)
                if ev_values and all(value is not None for value in ev_values)
                else None
            )
            weather = series.get(outdoor_entity_id, {}).get(timestamp)
            # Convert only the outdoor stream. This entity is a temperature sensor.
            observations.append(PowerObservation(
                dt_util.as_local(timestamp), max(demand, 0.0), ev_w,
                temperature_c(weather, outdoor_unit), heat_pump.get(timestamp),
            ))
        return observations

    @staticmethod
    def _raw_quarter_buckets(rows: list[Any], factor: float) -> dict[datetime, float]:
        """Average raw State values into local quarter-hour buckets."""
        buckets: dict[datetime, list[float]] = {}
        for row in rows:
            try:
                state_value = row.state if hasattr(row, "state") else row.get("state")
                timestamp_value = (
                    row.last_updated if hasattr(row, "last_updated") else row.get("last_updated")
                )
                timestamp = RecorderHistoryLoader._timestamp(timestamp_value)
                quarter = timestamp.replace(
                    minute=(timestamp.minute // 15) * 15,
                    second=0,
                    microsecond=0,
                )
                value = finite_number(state_value)
                if value is not None:
                    buckets.setdefault(quarter, []).append(value * factor)
            except (AttributeError, TypeError, ValueError, OverflowError):
                continue
        return {
            timestamp: sum(values) / len(values)
            for timestamp, values in buckets.items()
            if values
        }

    @staticmethod
    def _rows_by_timestamp(
        rows: list[dict[str, Any]], factor: float
    ) -> dict[datetime, float]:
        """Normalize Recorder rows and their units to watts."""
        values: dict[datetime, float] = {}
        for row in rows:
            mean = row.get("mean")
            start = row.get("start")
            if mean is None or start is None:
                continue
            try:
                timestamp = RecorderHistoryLoader._timestamp(start)
                value = finite_number(mean)
                if value is not None:
                    values[timestamp] = value * factor
            except (TypeError, ValueError, OverflowError):
                continue
        return values

    def _power_factor(self, entity_id: str) -> float:
        """Convert the entity's displayed power unit to watts."""
        state = self._hass.states.get(entity_id)
        unit = str((state.attributes if state else {}).get("unit_of_measurement") or "W")
        return {"W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}.get(unit, 1.0)

    @staticmethod
    def _timestamp(value: Any) -> datetime:
        """Parse current and legacy Recorder timestamp forms."""
        if isinstance(value, datetime):
            timestamp = value
        elif isinstance(value, (float, int)):
            epoch = float(value) / 1000 if value > 1e12 else float(value)
            timestamp = datetime.fromtimestamp(epoch, tz=dt_util.UTC)
        else:
            timestamp = dt_util.parse_datetime(str(value))
            if timestamp is None:
                raise ValueError("invalid Recorder timestamp")
        return dt_util.as_utc(timestamp)

    @staticmethod
    def _aggregate_quarter_hours(
        observations: list[PowerObservation],
    ) -> list[PowerObservation]:
        """Average 5-minute observations into stable local quarter-hours."""
        buckets: dict[datetime, list[PowerObservation]] = {}
        for row in observations:
            utc = dt_util.as_utc(row.timestamp)
            start = utc.replace(
                minute=(utc.minute // 15) * 15,
                second=0,
                microsecond=0,
            )
            buckets.setdefault(start, []).append(row)
        result: list[PowerObservation] = []
        for timestamp, rows in sorted(buckets.items()):
            if len(rows) < 2:
                continue
            ev_values = [row.ev_w for row in rows if row.ev_w is not None]
            outdoor_values = [row.temperature_c for row in rows if row.temperature_c is not None]
            heat_pump_values = [row.heat_pump_w for row in rows if row.heat_pump_w is not None]
            result.append(
                PowerObservation(
                    timestamp=dt_util.as_local(timestamp),
                    load_w=sum(row.load_w for row in rows) / len(rows),
                    ev_w=sum(ev_values) / len(ev_values) if len(ev_values) == len(rows) else None,
                    temperature_c=sum(outdoor_values) / len(outdoor_values) if outdoor_values else None,
                    heat_pump_w=(
                        sum(heat_pump_values) / len(heat_pump_values)
                        if len(heat_pump_values) == len(rows) else None
                    ),
                )
            )
        return result
