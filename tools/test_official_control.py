"""Exercise actual coordinator services with official-shaped HA states."""

import importlib
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
package = ModuleType("official_dispatch_test")
package.__path__ = [str(ROOT / "custom_components/home_energy_control")]
sys.modules[package.__name__] = package
module = importlib.import_module(package.__name__ + ".coordinator")
integration_setup = importlib.import_module(package.__name__ + ".__init__")
config_flow = importlib.import_module(package.__name__ + ".config_flow")
ev_control = importlib.import_module(package.__name__ + ".ev_control")


class NamespaceUpgradeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.legacy = SimpleNamespace(
            data={
                "heat_pump_power_entity": "sensor.pomp_mp_electrical_input",
                "control_enabled": True,
                "ev_control_enabled": True,
                "ev_max_current_a": 32,
            },
            options={
                "solar_input_enabled": False,
                "ev_max_current_a": 16,
                "ocpp_primary_status": "sensor.ev_charger_status_connector",
            },
            disabled_by="user",
        )
        self.flow = config_flow.HomeEnergyControlConfigFlow()
        self.flow.hass = SimpleNamespace(config_entries=SimpleNamespace(
            async_entries=lambda domain: (
                [self.legacy] if domain == config_flow.LEGACY_DOMAIN else []
            ),
        ))
        self.flow.context = {"source": "user"}

    async def test_import_needs_confirmation_and_keeps_native_bindings(self):
        form = await self.flow.async_step_user()
        self.assertEqual(form["step_id"], "import_legacy")
        # The flow manager normally records and checks the new unique ID.
        with patch.object(self.flow, "async_set_unique_id", AsyncMock()) as unique_id:
            result = await self.flow.async_step_import_legacy({})
        unique_id.assert_awaited_once_with("home_energy_control")
        self.assertEqual(result["title"], "Home Energy Control")
        self.assertEqual(result["data"], {
            "control_enabled": False,
            "ev_control_enabled": False,
            "ev_target_mode": "session_energy",
            "ev_departure_mode": "daily",
            "solar_input_enabled": False,
            "ev_max_current_a": 16,
            "heat_pump_power_entity": "sensor.pomp_mp_electrical_input",
            "ocpp_primary_status": "sensor.ev_charger_status_connector",
        })
        self.assertTrue(self.legacy.data["control_enabled"])

    async def test_import_requires_predecessor_to_stay_disabled(self):
        self.legacy.disabled_by = None
        result = await self.flow.async_step_import_legacy({})
        self.assertEqual(result["reason"], "legacy_entry_enabled")

    async def test_existing_entry_keeps_the_daily_session_energy_plan(self):
        entry = SimpleNamespace(
            version=7, data={"ev_departure_hour": 7},
            options={"ev_target_energy_kwh": 60, "ev_control_enabled": True},
        )
        entries = SimpleNamespace(async_update_entry=Mock())
        self.assertTrue(await integration_setup.async_migrate_entry(
            SimpleNamespace(config_entries=entries), entry,
        ))
        entries.async_update_entry.assert_called_once_with(
            entry, version=8,
            data={"ev_target_mode": "session_energy", "ev_departure_mode": "daily", "ev_departure_hour": 7},
        )

    def test_bavariandata_suggestions_stay_on_the_selected_vehicle(self):
        desc = config_flow.VEHICLE_SENSOR_DESCRIPTORS

        def row(device, entity, descriptor):
            return SimpleNamespace(
                device_id=device, entity_id=entity, unique_id=f"{device}_{descriptor}",
                platform="bavariandata", disabled_by=None,
            )

        ix = row("ix", "sensor.ix_soc", desc["ev_soc_entity"])
        other = row("other", "sensor.other_soc", desc["ev_soc_entity"])
        target = row("ix", "sensor.ix_target", desc["ev_soc_limit_entity"])
        capacity = row("other", "sensor.other_capacity", desc["ev_capacity_entity"])
        entries = [ix, other, target, capacity]

        self.assertEqual(config_flow._bavariandata_vehicle_bindings(entries, ""), {})
        self.assertEqual(
            config_flow._bavariandata_vehicle_bindings(entries, "sensor.ix_soc"),
            {"ev_soc_entity": "sensor.ix_soc", "ev_soc_limit_entity": "sensor.ix_target"},
        )
        self.assertEqual(config_flow._bavariandata_vehicle_bindings(entries, "sensor.custom_soc"), {})


class OfficialControlTests(unittest.IsolatedAsyncioTestCase):
    def test_ev_charger_reserves_the_tightest_phase_and_battery_charge(self):
        phases = [(21, 4830, 230), (30, 6900, 230), (19, 4370, 230)]
        amps = ev_control.charger_headroom(
            phases, [12, 12, 12], 40, 32, battery_w=-3450, planned_charge_w=6900,
        )
        self.assertEqual(amps, 12)
        amps = ev_control.charger_headroom(
            phases, [0, 0, 0], 40, 32, battery_w=3450, planned_charge_w=0,
        )
        self.assertEqual(amps, 0)

    def test_ev_charger_uses_the_cheapest_feasible_non_overlap_window(self):
        start = datetime(2026, 12, 19, 23, tzinfo=timezone.utc)
        rows = []
        for index, (action, price) in enumerate((
            ("discharge", 0.18), ("idle", 0.27), ("charge", 0.25), ("idle", 0.38),
        )):
            slot_start = start + timedelta(minutes=15 * index)
            rows.append({
                "start": slot_start.isoformat(),
                "end": (slot_start + timedelta(minutes=15)).isoformat(),
                "action": action, "buy_price": price, "sell_price": 0.05,
                "target_power_w": 6900 if action == "charge" else 0,
                "load_p90_w": 4140,
            })
        deadline = start + timedelta(hours=1)
        planned = ev_control.select_charge_slots(rows, start, deadline, 1, 40, 32)
        self.assertEqual(len(planned), 1)
        self.assertEqual(planned[0].price, 0.25)
        self.assertEqual(planned[0].amps, 19)
        self.assertGreater(planned[0].expected_kwh, 1)

    def test_long_charge_uses_earlier_similar_prices_and_detects_short_capacity(self):
        start = datetime(2026, 12, 19, 22, tzinfo=timezone.utc)
        rows = []
        for index, price in enumerate((0.291, 0.284, 0.39, 0.280)):
            slot_start = start + timedelta(hours=index)
            rows.append({
                "start": slot_start.isoformat(),
                "end": (slot_start + timedelta(hours=1)).isoformat(),
                "action": "discharge" if index == 3 else "idle",
                "buy_price": price, "target_power_w": 0, "load_p90_w": 4000,
            })
        end = start + timedelta(hours=4)
        selected = ev_control.select_charge_slots(rows, start, end, 8, 40, 16, 3680)
        self.assertEqual([slot.start for slot in selected], [start])
        selected = ev_control.select_charge_slots(rows, start, end, 35, 40, 16, 3680)
        self.assertEqual(len(selected), 3)
        self.assertLess(sum(slot.expected_kwh for slot in selected), 35)

    def test_ev_plan_budgets_for_measured_phase_headroom(self):
        now = datetime(2026, 12, 19, 22, tzinfo=timezone.utc)
        end = now + timedelta(hours=2)
        control = object.__new__(ev_control.EvChargeController)
        control.coordinator = SimpleNamespace(_heat_pump_priority_reserve_w=lambda: 0)
        control.option = lambda key: 0
        control._headroom_samples = ev_control.deque()
        rows = [{
            "start": now.isoformat(), "end": end.isoformat(), "action": "idle",
            "buy_price": 0.30, "target_power_w": 0, "load_p90_w": 2500,
        }]
        result = {}
        amps = control._scheduled_limit(
            result, {"action": "idle"}, rows, now, end, 20, 27600, 16, 0,
            [(22, 5060, 230), (8, 1840, 230), (10, 2300, 230)], [0, 0, 0],
            "preparing",
        )
        self.assertEqual(amps, 13)
        self.assertEqual(result["planning_max_a"], 13)
        self.assertGreater(result["shortfall_kwh"], 0)

    def test_running_ev_keeps_earlier_slot_near_marginal_price(self):
        start = datetime(2026, 12, 19, 22, 30, tzinfo=timezone.utc)
        prices = (0.30273, 0.28267, 0.30111, 0.39)
        rows = []
        for index, price in enumerate(prices):
            slot_start = start + timedelta(hours=index)
            rows.append({
                "start": slot_start.isoformat(),
                "end": (slot_start + timedelta(hours=1)).isoformat(),
                "action": "idle", "buy_price": price, "target_power_w": 0, "load_p90_w": 3500,
            })
        planned = ev_control.select_charge_slots(rows, start, start + timedelta(hours=4), 16, 40, 14)
        self.assertEqual([slot.price for slot in planned], [0.30273, 0.28267])

    async def test_partial_prices_start_early_only_for_required_energy(self):
        now = datetime(2026, 12, 21, 22, tzinfo=timezone.utc)
        priced_until = now + timedelta(hours=1)
        rows = [{
            "start": now.isoformat(), "end": priced_until.isoformat(), "action": "idle",
            "buy_price": 0.30, "target_power_w": 0, "load_p90_w": 3500,
        }]
        options = {
            "ocpp_primary_status": "sensor.connector",
            "battery_power_entity": "sensor.battery_power",
            "ev_departure_hour": 0,
            "ev_departure_mode": "daily",
            "ev_target_mode": "session_energy",
            "ev_target_energy_kwh": 10,
            "ev_max_current_a": 16,
            "ev_circuit_max_current_a": 25,
            "grid_connection_rating": "3x40 A",
            "heat_pump_priority_power_w": 2300,
        }
        control = object.__new__(ev_control.EvChargeController)
        control.option = options.__getitem__
        control.hass = SimpleNamespace(states={
            "sensor.connector": SimpleNamespace(state="preparing"),
            "sensor.battery_power": SimpleNamespace(state="0", last_reported=now),
        })
        control.coordinator = SimpleNamespace(
            _heat_pump_priority_reserve_w=lambda: 2300,
            data={"action": "idle", "updated_at": now.isoformat(), "attributes": {"dispatch_plan": rows}},
            update_interval=timedelta(minutes=5),
        )
        control._configuration = AsyncMock(side_effect=["[0,0,0]", "12000", "[0,0,0]"])
        control._last_energy_at = None
        control._headroom_samples = ev_control.deque()
        control._phase_readings = Mock(return_value=[(14, 3220, 230), (8, 1840, 230), (10, 2300, 230)])
        control._delivered_energy = AsyncMock(side_effect=[4, 8])
        control._apply_limit = AsyncMock()

        with patch.object(ev_control.dt_util, "as_local", side_effect=lambda ts: ts):
            early = await control._plan_and_apply("ev_charger", now)
            defer = await control._plan_and_apply("ev_charger", now + timedelta(seconds=12))

        self.assertEqual(early["status"], "charging")
        self.assertEqual(early["configured_max_a"], 16)
        self.assertEqual(early["prices_available_until"], priced_until.isoformat())
        self.assertAlmostEqual(early["unpriced_capacity_kwh"], 5.123, places=3)
        self.assertAlmostEqual(early["needed_in_priced_slots_kwh"], 0.877, places=3)
        self.assertLess(datetime.fromisoformat(early["windows"][0]["end"]), priced_until)
        self.assertAlmostEqual(early["planned_kwh"], early["needed_in_priced_slots_kwh"], places=3)
        control._apply_limit.assert_any_await("ev_charger", 11, now)
        self.assertEqual(defer["status"], "waiting_for_prices")
        self.assertEqual(defer["windows"], [])
        self.assertEqual(defer["shortfall_kwh"], 0)
        control._apply_limit.assert_awaited_with("ev_charger", 0, now + timedelta(seconds=12))

    async def test_ev_circuit_limit_updates_the_plan_and_command(self):
        now = datetime(2026, 12, 21, 22, 30, tzinfo=timezone.utc)
        end = now + timedelta(minutes=30)
        options = {
            "ocpp_primary_status": "sensor.connector",
            "battery_power_entity": "sensor.battery_power",
            "ev_departure_hour": 23,
            "ev_departure_mode": "daily",
            "ev_target_mode": "session_energy",
            "ev_target_energy_kwh": 60,
            "ev_max_current_a": 32,
            "grid_connection_rating": "3x40 A",
            "heat_pump_priority_power_w": 0,
        }
        control = object.__new__(ev_control.EvChargeController)
        control.option = lambda key: options[key] if key in options else module.DEFAULTS[key]
        control.hass = SimpleNamespace(states={
            "sensor.connector": SimpleNamespace(state="preparing"),
            "sensor.battery_power": SimpleNamespace(state="0", last_reported=now),
        })
        control.coordinator = SimpleNamespace(
            _heat_pump_priority_reserve_w=lambda: 0,
            data={
                "action": "idle", "updated_at": now.isoformat(),
                "attributes": {"dispatch_plan": [{
                    "start": now.isoformat(), "end": end.isoformat(), "action": "idle",
                    "buy_price": 0.30, "target_power_w": 0, "load_p90_w": 0,
                }]},
            },
            update_interval=timedelta(minutes=5),
        )
        control._configuration = AsyncMock(side_effect=[
            "[0,0,0]", "12000", "[0,0,0]", "[0,0,0]", "[0,0,0]",
        ])
        control._last_energy_at = None
        control._headroom_samples = ev_control.deque()
        control._phase_readings = Mock(return_value=[(0, 0, 230)] * 3)
        control._delivered_energy = AsyncMock(return_value=0)
        control._apply_limit = AsyncMock()

        with patch.object(ev_control.dt_util, "as_local", side_effect=lambda ts: ts):
            current = await control._plan_and_apply("ev-primary", now)
            options["ev_circuit_max_current_a"] = 32
            upgraded = await control._plan_and_apply("ev-primary", now + timedelta(seconds=12))
            options["ev_max_current_a"] = 16
            lower_session = await control._plan_and_apply("ev-primary", now + timedelta(seconds=24))
            options.update(ev_target_mode="vehicle_limit", ev_departure_mode="no_deadline")
            visitor = await control._plan_and_apply("ev-primary", now + timedelta(seconds=36))

        for result, limit, offset in ((current, 25, 0), (upgraded, 32, 12), (lower_session, 16, 24)):
            self.assertEqual(result["configured_max_a"], limit)
            self.assertEqual(result["windows"][0]["amps"], limit)
            control._apply_limit.assert_any_await("ev-primary", limit, now + timedelta(seconds=offset))
        self.assertIsNone(visitor["remaining_kwh"])
        self.assertIsNone(visitor["deadline"])
        self.assertEqual(visitor["target_source"], "vehicle_limit")
        self.assertEqual(visitor["status"], "charging")
        control._apply_limit.assert_awaited_with("ev-primary", 16, now + timedelta(seconds=36))

    def test_one_off_departure_uses_the_local_date_and_never_rolls_forward(self):
        now = datetime(2026, 12, 21, 21, tzinfo=timezone.utc)
        tz = ZoneInfo("Europe/Amsterdam")
        control = object.__new__(ev_control.EvChargeController)
        control.option = {
            "ev_departure_mode": "one_off",
            "ev_departure_entity": "input_datetime.ev_departure",
        }.__getitem__
        helper = SimpleNamespace(state="2026-12-22 07:15:00")
        control.hass = SimpleNamespace(states={"input_datetime.ev_departure": helper})
        with patch.object(ev_control.dt_util, "as_local", side_effect=lambda ts: ts.astimezone(tz)):
            end, mode = control._departure(now)
            self.assertEqual(end, datetime(2026, 12, 22, 6, 15, tzinfo=timezone.utc))
            self.assertEqual(mode, "one_off")
            self.assertEqual(control._departure(end + timedelta(minutes=1)), (None, "departure_passed"))
            helper.state = "2026-12-22"
            self.assertEqual(control._departure(now), (None, "departure_unavailable"))

    async def test_vehicle_soc_uses_meter_delta_until_a_new_confirmed_measurement(self):
        now = datetime(2026, 12, 21, 22, tzinfo=timezone.utc)
        control = object.__new__(ev_control.EvChargeController)
        options = {
            "ev_target_mode": "vehicle_soc", "ev_soc_entity": "sensor.ev_measured_soc",
            "ev_vehicle_confirm_entity": "binary_sensor.ev_identified",
            "ev_usable_capacity_kwh": 100.0, "ev_target_soc": 80.0,
        }
        control.option = lambda key: options[key] if key in options else module.DEFAULTS[key]
        confirmed = SimpleNamespace(state="on")
        source = SimpleNamespace(
            state="40", last_updated=now,
            attributes={"unit_of_measurement": "%", "timestamp": now.isoformat()},
        )
        control.hass = SimpleNamespace(states={
            "binary_sensor.ev_identified": confirmed, "sensor.ev_measured_soc": source,
        })
        control._state = {}
        control._store = SimpleNamespace(async_save=AsyncMock())
        self.assertAlmostEqual(await control._charging_budget({}, now, "charging", 2), 40 / 0.9)
        later = now + timedelta(hours=3)
        estimated = {}
        self.assertAlmostEqual(await control._charging_budget(estimated, later, "charging", 12), 40 / 0.9 - 10)
        self.assertEqual(estimated["vehicle_soc"], 40)
        self.assertEqual(estimated["vehicle_soc_estimate"], 49)
        source.attributes["timestamp"] = (later - timedelta(minutes=1)).isoformat()
        repeated = {}
        self.assertAlmostEqual(await control._charging_budget(repeated, later, "charging", 12), 40 / 0.9 - 10)
        self.assertEqual(repeated["vehicle_soc_estimate"], 49)
        source.state = "54"
        source.attributes["timestamp"] = later.isoformat()
        updated = {}
        self.assertAlmostEqual(await control._charging_budget(updated, later, "charging", 15), 26 / 0.9)
        self.assertEqual(updated["vehicle_soc_estimate"], 54)

        confirmed.state = "off"
        visitor = {}
        self.assertIsNone(await control._charging_budget(visitor, later, "charging", 15))
        self.assertEqual(visitor["target_source"], "vehicle_limit")
        self.assertNotIn("vehicle_soc", control._state)
        confirmed.state = "on"
        stale = {}
        await control._charging_budget(stale, later + timedelta(hours=3), "charging", 0)
        self.assertEqual(stale["status"], "waiting_for_vehicle_soc")

    async def test_vehicle_estimate_and_bmw_limits_when_measured_soc_is_stale(self):
        now = datetime(2026, 12, 21, 10, 52, tzinfo=timezone.utc)
        control = object.__new__(ev_control.EvChargeController)
        options = {
            "ev_target_mode": "vehicle_soc", "ev_soc_entity": "sensor.ix_soc",
            "ev_soc_estimate_entity": "sensor.ix_estimate", "ev_soc_limit_entity": "sensor.ix_target",
            "ev_capacity_entity": "sensor.ix_capacity", "ev_current_limit_entity": "sensor.ix_current",
            "ev_range_entity": "sensor.ix_range", "ev_vehicle_confirm_entity": "binary_sensor.ix_confirmed",
            "ev_usable_capacity_kwh": 105.2, "ev_target_soc": 90.0,
        }
        control.option = lambda key: options[key] if key in options else module.DEFAULTS[key]

        def sensor(value, unit, age):
            return SimpleNamespace(
                state=str(value), last_updated=now,
                attributes={"unit_of_measurement": unit, "timestamp": (now - age).isoformat()},
            )

        measured = sensor(80, "%", timedelta(hours=9, minutes=28))
        control.hass = SimpleNamespace(states={
            "binary_sensor.ix_confirmed": SimpleNamespace(state="on"),
            "sensor.ix_soc": measured,
            "sensor.ix_estimate": sensor(80, "%", timedelta(minutes=3)),
            "sensor.ix_target": sensor(80, "%", timedelta(hours=9)),
            "sensor.ix_capacity": sensor(101000, "Wh", timedelta(hours=9)),
            "sensor.ix_current": sensor(7, "A", timedelta(hours=9)),
            "sensor.ix_range": sensor(394, "km", timedelta(hours=9)),
        })
        control._state = {}
        control._store = SimpleNamespace(async_save=AsyncMock())
        result = {}

        self.assertEqual(await control._charging_budget(result, now, "suspendedevse", 17.443), 0)
        self.assertEqual(result["target_soc"], 80)
        self.assertEqual(result["vehicle_capacity_kwh"], 101)
        self.assertEqual(result["vehicle_current_limit_a"], 7)
        self.assertEqual(result["vehicle_range"], 394)
        self.assertEqual(result["vehicle_soc_source"], "vehicle_estimate")
        self.assertNotEqual(result["vehicle_soc_measured_at"], result["vehicle_soc_sampled_at"])

        measured.state = "79"
        measured.attributes["timestamp"] = now.isoformat()
        result = {}
        self.assertAlmostEqual(await control._charging_budget(result, now, "charging", 17.443), 101 / 90)
        self.assertEqual(result["vehicle_soc_source"], "measured")

    def test_partial_prices_keep_discharge_interlock_and_report_shortfall(self):
        now = datetime(2026, 12, 21, 22, tzinfo=timezone.utc)
        priced_until = now + timedelta(minutes=15)
        deadline = priced_until + timedelta(hours=1)
        control = object.__new__(ev_control.EvChargeController)
        control.coordinator = SimpleNamespace(_heat_pump_priority_reserve_w=lambda: 2300)
        control.option = lambda key: 2300
        control._headroom_samples = ev_control.deque()
        rows = [{
            "start": now.isoformat(), "end": priced_until.isoformat(), "action": "idle",
            "buy_price": 0.32, "target_power_w": 0, "load_p90_w": 3500,
        }]
        result = {}

        amps = control._scheduled_limit(
            result, {"action": "idle"}, rows, now, deadline, 18, 27600, 16, 1400,
            [(14, 3220, 230), (8, 1840, 230), (10, 2300, 230)], [0, 0, 0],
            "charging",
        )

        self.assertEqual(amps, 0)
        self.assertEqual(result["status"], "battery_discharging")
        self.assertGreater(result["shortfall_kwh"], 0)
        self.assertGreater(result["planned_kwh"], 0)

    def test_ev_charger_profile_has_a_zero_current_tail(self):
        now = datetime.now(timezone.utc)
        profile = ev_control.charge_profile(now, 16)
        periods = profile["chargingSchedule"]["chargingSchedulePeriod"]
        self.assertEqual(periods[0]["limit"], 16)
        self.assertEqual(periods[1]["limit"], 0)
        self.assertEqual(periods[1]["startPeriod"], 120)
        self.assertNotIn("duration", profile["chargingSchedule"])

    def setUp(self):
        self.calls = []
        self.options = {
            "ems_mode_entity": "select.device",
            "power_ref_entity": "number.reference",
            "user_ems_mode": "User mode",
            "idle_ems_mode": "user",
        }
        self.states = {
            "select.device": SimpleNamespace(
                state="self_consumption",
                attributes={"options": ["user", "self_consumption"]},
            ),
            "number.reference": SimpleNamespace(state="unavailable", attributes={}),
        }

        async def call(domain, service, data, **kwargs):
            self.calls.append((domain, service, data))
            if domain == "select":
                self.states["select.device"].state = data["option"]
                self.states["number.reference"].state = (
                    "0.0" if data["option"] == "user" else "unavailable"
                )
            else:
                assert self.states["select.device"].state == "user"
                self.states["number.reference"].state = str(data["value"])

        self.coordinator = object.__new__(module.HomeEnergyControlCoordinator)
        self.coordinator.hass = SimpleNamespace(
            states=SimpleNamespace(get=self.states.get),
            services=SimpleNamespace(async_call=call),
        )
        self.coordinator._option = self.options.get
        self.coordinator._stabilize_runtime_action = lambda decision: None
        self.coordinator._set_soc_limits = AsyncMock()
        self.coordinator._last_applied_action = None
        self.coordinator._last_power_percent = None
        self.coordinator._last_ems_mode = None

    async def test_negative_and_positive_numbers_are_not_raw_registers(self):
        for action, percent in (("charge", -20), ("discharge", 20)):
            decision = module.Decision(
                action=action, target_power_percent=percent, target_power_w=3000
            )
            await self.coordinator._apply_decision(decision)
            self.assertTrue(decision.applied, decision.apply_error)
            self.assertEqual(
                self.calls[-1], ("number", "set_value", {"value": percent})
            )

    async def test_idle_selects_user_before_zero(self):
        self.states["number.reference"].state = "-20"
        # Switching mode updates availability and reads back a nonzero reference.
        original = self.coordinator.hass.services.async_call

        async def call(domain, service, data, **kwargs):
            await original(domain, service, data, **kwargs)
            if domain == "select":
                self.states["number.reference"].state = "-20"

        self.coordinator.hass.services.async_call = call
        decision = module.Decision(action="idle")
        await self.coordinator._apply_decision(decision)
        self.assertTrue(decision.applied, decision.apply_error)
        self.assertEqual(
            self.calls,
            [
                ("select", "select_option", {"option": "user"}),
                ("number", "set_value", {"value": 0.0}),
            ],
        )
        self.assertEqual(self.states["select.device"].state, "user")

    async def test_actual_reference_overrides_cached_intent(self):
        self.states["select.device"].state = "user"
        self.states["number.reference"].state = "-5"
        self.coordinator._last_power_percent = -20
        await self.coordinator._set_power_ref(-20)
        self.assertEqual(self.calls[-1][2], {"value": -20})

    async def test_unavailable_reference_is_not_success(self):
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            await self.coordinator._set_power_ref(-20)
        self.assertEqual(self.calls, [])

    async def test_unavailable_mode_is_not_success(self):
        self.states["select.device"].state = "unavailable"
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            await self.coordinator._set_ems_mode("user")

    async def test_unknown_ems_pauses_before_any_device_write(self):
        self.states["select.device"].state = "unknown"
        decision = module.Decision(action="discharge", target_power_w=3000)
        await self.coordinator._apply_decision(decision)
        self.assertFalse(decision.applied)
        self.assertEqual(decision.action, "discharge")
        self.assertIn("unrecognized EMS mode", decision.attributes["control_blocked_reason"])
        self.coordinator._set_soc_limits.assert_not_awaited()
        self.assertEqual(self.calls, [])

    def test_reported_rating_not_grid_connection_for_percent(self):
        self.options.update(
            {
                "inverter_rated_power_entity": "sensor.rated",
                "inverter_full_scale_power_w": 17500,
            }
        )
        self.states["sensor.rated"] = SimpleNamespace(
            state="15000", attributes={"unit_of_measurement": "W"}
        )
        self.assertEqual(self.coordinator._power_to_percent("charge", 3000), -20)
        self.assertEqual(self.coordinator._power_to_percent("discharge", 3000), 20)

    def test_headroom_does_not_credit_undelivered_charge_request(self):
        self.options["battery_power_entity"] = "sensor.measured"
        self.states["sensor.measured"] = SimpleNamespace(
            state="0", attributes={"unit_of_measurement": "W"}
        )
        self.coordinator._grid_connection_limit_w = lambda: 17500
        self.coordinator._last_power_percent = -100
        self.assertEqual(
            self.coordinator._grid_charge_headroom_w(
                load_power_w=None,
                grid_import_power_w=16000,
                grid_import_average_power_w=15000,
            ),
            1500,
        )
        self.states["sensor.measured"].state = "-3000"
        self.assertEqual(
            self.coordinator._grid_charge_headroom_w(
                load_power_w=None,
                grid_import_power_w=16000,
                grid_import_average_power_w=15000,
            ),
            4500,
        )
        self.states["sensor.measured"].state = "3000"
        self.assertEqual(
            self.coordinator._grid_charge_headroom_w(
                load_power_w=None,
                grid_import_power_w=16000,
                grid_import_average_power_w=15000,
            ),
            0,
        )

    def test_six_modules_keep_nominal_and_usable_separate(self):
        self.options.update(
            {
                "battery_module_count_entity": "sensor.modules",
                "battery_system_capacity_entity": "sensor.nominal",
                "battery_usable_capacity_entity": "",
            }
        )
        self.states["sensor.modules"] = SimpleNamespace(state="6", attributes={})
        self.states["sensor.nominal"] = SimpleNamespace(
            state="30.72", attributes={"unit_of_measurement": "kWh"}
        )
        configuration = self.coordinator._battery_configuration()
        self.assertEqual(configuration.module_count, 6)
        self.assertEqual(configuration.system_capacity_kwh, 30.72)
        self.assertEqual(configuration.usable_capacity_kwh, 29.17)
        self.assertIsNone(configuration.warning)

    def test_shelly_site_balance_and_tightest_phase(self):
        now = datetime.now(timezone.utc)
        self.options.update(module.DEFAULTS | self.options)
        self.options.update({
            "grid_import_power_entity": "sensor.pcc",
            "battery_power_entity": "sensor.battery",
            "solar_power_entity": "sensor.pv",
            "grid_connection_rating": "3x40 A",
            "shelly_phase_a_power_entity": "sensor.phase_a",
            "shelly_phase_b_power_entity": "sensor.phase_b",
            "shelly_phase_c_power_entity": "sensor.phase_c",
        })
        for key, value in {
            "pcc": 4000, "battery": -2000, "pv": 1500,
            "phase_a": 8600, "phase_b": -2500, "phase_c": -2100,
        }.items():
            self.states[f"sensor.{key}"] = SimpleNamespace(
                state=str(value), attributes={"unit_of_measurement": "W"}, last_reported=now,
            )
        self.assertEqual(self.coordinator._home_load_power_w(), (3500, "shelly_ac_power_balance"))
        # L1 allows less than 2.5 kW of balanced charging despite ample aggregate headroom.
        self.assertAlmostEqual(self.coordinator._phase_headroom_w("charge", -2000), 2420)
        self.states["sensor.phase_c"].last_reported = now - timedelta(minutes=4)
        self.assertEqual(self.coordinator._phase_headroom_w("charge", -2000), 0)
        self.states["sensor.pv"].state = "unavailable"
        self.states["sun.sun"] = SimpleNamespace(state="below_horizon")
        with patch.object(module, "autodetect_sma_pv_power", return_value=""):
            self.assertEqual(self.coordinator._home_load_power_w(), (2000, "shelly_ac_power_balance"))

    async def test_solar_input_off_zeros_live_and_forecast_pv(self):
        self.options.update(
            module.DEFAULTS | self.options | {
                "solar_input_enabled": False,
                "solar_power_entity": "sensor.pv",
                "solcast_api_key": "configured",
            }
        )
        self.states["sensor.pv"] = SimpleNamespace(
            state="2500", attributes={"unit_of_measurement": "W"}
        )
        self.coordinator._solar_power_model_w = Mock(side_effect=AssertionError)
        self.assertEqual(self.coordinator._solar_power_measurement(), (0.0, "", "solar_input_disabled"))
        bands, source, _ = self.coordinator._solar_forecast_for_slots([object()] * 2, 2500)
        self.assertEqual(source, "solar_input_disabled")
        self.assertEqual([(b.p10_w, b.p50_w, b.p90_w) for b in bands], [(0, 0, 0)] * 2)
        self.assertEqual(self.coordinator._solcast_status(), "solar_input_disabled")
        await self.coordinator._async_refresh_solcast_forecast()
        self.assertEqual(
            self.coordinator._solar_power_measurement(for_history=True),
            (2500, "sensor.pv", "configured_sma_pv_power"),
        )
        self.options["solar_input_enabled"] = True
        self.assertEqual(
            self.coordinator._solar_power_measurement(),
            (2500, "sensor.pv", "configured_sma_pv_power"),
        )

    def test_forecast_edit_accepts_existing_inverter_settings(self):
        stored = module.DEFAULTS | {
            "inverter_full_scale_power_w": 15000.0,
            "peak_power_w": 17500.0,
        }
        updated = stored | {"heat_pump_power_entity": "sensor.pump"}
        self.assertNotIn(
            "inverter_full_scale_power_w",
            config_flow._validate_user_input(updated, current=stored),
        )
        self.assertIn("inverter_full_scale_power_w", config_flow._validate_user_input(updated))
        self.assertIn(
            "inverter_full_scale_power_w",
            config_flow._validate_user_input(updated | {"peak_power_w": 18000.0}, current=stored),
        )

    def test_heat_pump_forecast_counts_metered_load_once(self):
        start = datetime(2026, 12, 12, tzinfo=timezone.utc)
        self.options.update(
            module.DEFAULTS | self.options | {
                "heat_pump_forecast_enabled": True,
                "heat_pump_power_entity": "sensor.pump",
            }
        )
        self.states["sensor.pump"] = SimpleNamespace(
            state="0.7", attributes={"unit_of_measurement": "kW"}
        )
        self.coordinator._weather_hours = []
        self.coordinator._scheduled_loads = []
        self.coordinator._historical_observations = [
            module.PowerObservation(
                start + timedelta(minutes=15 * index),
                3000 + (700 if index >= 190 else 0),
                heat_pump_w=700 if index >= 190 else 0,
            )
            for index in range(202)
        ]
        now = start + timedelta(minutes=15 * 202)
        slots = [
            module.PriceSlot(now + timedelta(minutes=15 * index),
                             now + timedelta(minutes=15 * (index + 1)), 0.1)
            for index in range(16)
        ]
        forecast = self.coordinator._forecast_load(slots, 3700, None)
        self.assertEqual(forecast.heat_pump.status, "recent_history")
        self.assertEqual(forecast.heat_pump.history_intervals, 12)
        self.assertTrue(all(b.p50_w == 700 for b in forecast.heat_pump.bands))
        self.assertTrue(all(b.p50_w == 3700 for b in forecast.bands))
        self.options["heat_pump_forecast_enabled"] = False
        aggregate = self.coordinator._forecast_load(slots, 3700, None)
        self.assertIsNone(aggregate.heat_pump)
        self.assertEqual(aggregate.bands[0].p50_w, 3700)

    def test_heat_pump_learns_a_delayed_weather_response(self):
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        history = []
        for day in range(10):
            temperature = 3.0 if day < 5 else 11.0
            pump = 1300 if day < 5 else 450
            for index in range(96):
                time = start + timedelta(days=day, minutes=15 * index)
                history.append(module.PowerObservation(
                    time, 2500 + pump, temperature_c=temperature, heat_pump_w=pump
                ))
        now = start + timedelta(days=10)
        slots = [
            module.PriceSlot(now + timedelta(hours=index), now + timedelta(hours=index + 1), 0.1)
            for index in range(18)
        ]

        def forecast(temperature):
            weather = [module.WeatherHour(slot.start, temperature, None) for slot in slots]
            return module.forecast_heat_pump(
                slots, history, weather, current_temperature_c=11,
                current_power_w=450, local_timezone=timezone.utc,
            )

        baseline, warm = forecast(11)
        _, cold = forecast(3)
        self.assertTrue(all(row.load_w == 2500 for row in baseline))
        self.assertEqual(cold.status, "weather_adjusted")
        self.assertAlmostEqual(cold.bands[0].p50_w, warm.bands[0].p50_w)
        self.assertGreater(cold.bands[-1].p50_w, warm.bands[-1].p50_w)
        self.assertLessEqual(cold.bands[-1].p90_w, 1300)

    def test_shelly_ev_detection_requires_nine_kw_across_all_phases(self):
        now = datetime.now(timezone.utc)
        self.options.update(
            module.DEFAULTS | self.options | {
                "battery_power_entity": "sensor.battery",
                "shelly_phase_a_power_entity": "sensor.phase_a",
                "shelly_phase_b_power_entity": "sensor.phase_b",
                "shelly_phase_c_power_entity": "sensor.phase_c",
            }
        )
        self.assertEqual(self.options["ev_forecast_mode"], "detect")
        for key in ("battery", "phase_a", "phase_b", "phase_c"):
            self.states[f"sensor.{key}"] = SimpleNamespace(
                state="0", attributes={"unit_of_measurement": "W"}, last_reported=now
            )

        def set_power(battery, a, b, c):
            for key, watts in zip(("battery", "phase_a", "phase_b", "phase_c"), (battery, a, b, c)):
                self.states[f"sensor.{key}"].state = str(watts)

        set_power(0, 3000, 3000, 3000)
        self.assertEqual(self.coordinator._ev_measurement(), (9000, False, False))
        set_power(3000, 2000, 2000, 2000)
        self.assertEqual(self.coordinator._ev_measurement(), (9000, False, False))
        set_power(-9000, 3100, 3200, 3300)
        self.assertEqual(self.coordinator._ev_measurement(), (0, False, False))
        set_power(0, 2999, 3000, 3000)
        self.assertEqual(self.coordinator._ev_measurement(), (0, False, False))
        set_power(0, 7000, 1000, 1000)
        self.assertEqual(self.coordinator._ev_measurement(), (0, False, False))
        self.states["sensor.phase_c"].last_reported = now - timedelta(minutes=4)
        self.assertEqual(self.coordinator._ev_measurement(), (None, False, False))

    def test_ocpp_status_and_two_power_streams(self):
        self.options.update(module.DEFAULTS | self.options)
        self.options.update({
            "ev_forecast_mode": "ocpp",
            "ocpp_primary_power": "sensor.ev_charger_power",
            "ocpp_primary_status": "sensor.ev_charger_status",
            "ocpp_visitor_power": "sensor.halo_power",
            "ocpp_visitor_status": "sensor.halo_status",
        })
        for name, value, attrs in (
            ("ev_charger_power", "6.5", {"unit_of_measurement": "kW"}),
            ("ev_charger_status", "Charging", {}),
            ("halo_power", "3500", {"unit_of_measurement": "W"}),
            ("halo_status", "Charging", {}),
        ):
            self.states[f"sensor.{name}"] = SimpleNamespace(state=value, attributes=attrs)
        self.assertEqual(self.coordinator._ev_measurement(), (10000, True, False))
        self.states["sensor.ev_charger_power"].state = "unavailable"
        self.assertEqual(self.coordinator._ev_measurement(), (3500, True, False))
        self.states["sensor.ev_charger_status"].state = "unavailable"
        self.assertEqual(self.coordinator._ev_measurement(), (3500, True, True))
        self.states["sensor.halo_status"].state = "Available"
        self.assertEqual(self.coordinator._ev_measurement(), (0, False, True))

    def test_recorder_balance_keeps_export_sign_and_rejects_partial_intervals(self):
        start = datetime(2026, 12, 9, 15, tzinfo=timezone.utc)
        missing_pv = start + timedelta(minutes=5)
        loader = module.RecorderHistoryLoader(self.coordinator.hass)
        series = {
            "sensor.pcc": {start: -1500, missing_pv: 3000},
            "sensor.battery": {start: -500, missing_pv: -500},
            "sensor.pv": {start: 4000},
            "sensor.ev_charger_power": {start: 500},
            "sensor.halo_power": {},
        }
        rows = loader._join_demand(
            series, dict.fromkeys(("sensor.pcc", "sensor.battery", "sensor.pv"), 1.0),
            ("sensor.ev_charger_power", "sensor.halo_power"), "",
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].load_w, 2000)
        self.assertIsNone(rows[0].ev_w)

        def sun_event(hass, event, day):
            return start.replace(hour=8 if event == "sunrise" else 15, minute=0)

        with patch.object(sys.modules[module.RecorderHistoryLoader.__module__], "get_astral_event_date", sun_event):
            rows = loader._join_demand(
                series, dict.fromkeys(("sensor.pcc", "sensor.battery", "sensor.pv"), 1.0),
                (), "", solar_entity_id="sensor.pv",
            )
        self.assertEqual([row.load_w for row in rows], [2000, 2500])

    async def test_weekly_import_uses_completed_hours_and_requires_coverage(self):
        end = datetime(2026, 12, 10, tzinfo=timezone.utc)
        entity = "sensor.shelly_import_energy"
        stats = [
            {"start": (end - timedelta(hours=hour)).timestamp(), "change": 2 if hour <= 168 else 1}
            for hour in range(1, 337)
        ]
        recorder = SimpleNamespace(async_add_executor_job=AsyncMock(return_value={entity: stats}))
        loader = module.RecorderHistoryLoader(self.coordinator.hass)
        with patch.object(sys.modules[module.RecorderHistoryLoader.__module__], "get_instance", return_value=recorder):
            result = await loader.async_load_weekly_grid_import(entity, end)
            self.assertEqual(result["grid_import_7d_average_w"], 2000)
            self.assertEqual(result["grid_import_week_over_week_w"], 1000)
            recorder.async_add_executor_job.return_value = {entity: stats[:120] + stats[168:]}
            sparse = await loader.async_load_weekly_grid_import(entity, end)
            self.assertIsNone(sparse["grid_import_7d_average_w"])
            self.assertIsNone(sparse["grid_import_week_over_week_w"])

    async def test_setup_merges_real_stored_options_without_resetting_settings(self):
        reference = {
            "platform": "pylontech_fh3x",
            "entity_id": "number.reference",
            "unique_id": "test_charge_discharge_power_reference",
            "config_entry_id": "official",
        }
        registry = SimpleNamespace(entities={"number.reference": reference})
        data = {
            "solar_power_entity": "sensor.sma",
            "grid_import_limit_w": 17500,
            "buy_cost_adder": 0.14,
        }
        options = {
            "power_ref_entity": "number.pylontech_h3x_bridge_charge_discharge_power_ref",
            "solcast_api_key": "test-placeholder",
            "battery_circuit_limit_w": 13800,
            "control_enabled": True,
        }
        entry = SimpleNamespace(
            data=data.copy(),
            options=options.copy(),
            add_update_listener=Mock(),
            async_on_unload=Mock(),
        )

        def update(actual, **changes):
            actual.options = changes["options"]

        hass = SimpleNamespace(
            config_entries=SimpleNamespace(
                async_update_entry=update, async_forward_entry_setups=AsyncMock()
            )
        )
        coordinator = SimpleNamespace(async_config_entry_first_refresh=AsyncMock())
        with (
            patch.object(integration_setup.er, "async_get", return_value=registry),
            patch.object(
                integration_setup,
                "HomeEnergyControlCoordinator",
                return_value=coordinator,
            ),
        ):
            await integration_setup.async_setup_entry(hass, entry)
        self.assertEqual(entry.data, data)
        for key in options.keys() - {"power_ref_entity", "control_enabled"}:
            self.assertEqual(entry.options[key], options[key])
        self.assertEqual(entry.options["power_ref_entity"], "number.reference")
        self.assertFalse(entry.options["control_enabled"])


if __name__ == "__main__":
    unittest.main()
