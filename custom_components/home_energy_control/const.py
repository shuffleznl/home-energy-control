"""Constants for the Home Energy Control integration."""

from homeassistant.const import Platform

from .electrical import (
    DEFAULT_BATTERY_CIRCUIT_RATING,
    DEFAULT_GRID_CONNECTION_RATING,
)

DOMAIN = "home_energy_control"
NAME = "Home Energy Control"
NORDPOOL_DOMAIN = "nordpool"
PLATFORMS = [Platform.NUMBER, Platform.SELECT, Platform.SENSOR, Platform.SWITCH]

# Lovelace must not depend on translated entity names. These object IDs are a
# public dashboard contract and are migrated by config-entry version 7.
DASHBOARD_ENTITY_OBJECT_IDS = {
    "sensor.grid_import_7d_average": "home_energy_control_grid_import_7d_average",
    "sensor.grid_import_week_over_week": "home_energy_control_grid_import_week_over_week",
    "sensor.measured_battery_power": "home_energy_control_measured_battery_power",
    "sensor.battery_soc": "home_energy_control_battery_soc",
    "sensor.battery_supported_load_power": (
        "home_energy_control_battery_supported_load_power"
    ),
    "sensor.ev_charger_power": (
        "home_energy_control_ev_charger_power"
    ),
    "sensor.ev_discharge_status": (
        "home_energy_control_ev_discharge_status"
    ),
    "sensor.forecast_load_power": (
        "home_energy_control_forecast_load_power"
    ),
    "sensor.forecast_solar_power": (
        "home_energy_control_forecast_solar_power"
    ),
    "sensor.grid_diagnostics_status": (
        "home_energy_control_grid_diagnostics_status"
    ),
    "sensor.grid_connection_capacity": (
        "home_energy_control_grid_connection_capacity"
    ),
    "sensor.battery_circuit_capacity": (
        "home_energy_control_battery_circuit_capacity"
    ),
    "select.battery_circuit_rating": (
        "home_energy_control_battery_circuit_rating"
    ),
    "select.grid_connection_rating": (
        "home_energy_control_grid_connection_rating"
    ),
    "number.grid_import_limit": (
        "home_energy_control_grid_import_limit"
    ),
    "number.grid_export_limit": (
        "home_energy_control_grid_export_limit"
    ),
    "number.battery_circuit_limit": (
        "home_energy_control_battery_circuit_limit"
    ),
    "switch.ev_discharge_block": (
        "home_energy_control_ev_discharge_block"
    ),
    "switch.solar_input_enabled": (
        "home_energy_control_solar_input"
    ),
    "switch.heat_pump_forecast_enabled": (
        "home_energy_control_heat_pump_forecast"
    ),
    "switch.ev_control_enabled": "home_energy_control_smart_ev_charging",
    "number.ev_target_energy": "home_energy_control_ev_target_energy",
    "number.ev_target_soc": "home_energy_control_ev_target_soc",
    "number.ev_departure_hour": "home_energy_control_ev_departure_hour",
    "number.ev_max_current": "home_energy_control_ev_max_current",
    "number.ev_circuit_max_current": "home_energy_control_ev_circuit_max_current",
    "select.ev_target_mode": "home_energy_control_ev_target_mode",
    "select.ev_departure_mode": "home_energy_control_ev_departure_mode",
    "sensor.ev_charge_plan": "home_energy_control_ev_charge_plan",
    "sensor.managed_ev_power": "home_energy_control_managed_ev_power",
    "sensor.ev_applied_current": "home_energy_control_ev_applied_current",
    "number.energy_tax_per_kwh": "home_energy_control_energy_tax_per_kwh",
    "number.ev_charging_threshold": "home_energy_control_ev_detection_threshold",
    "number.forecast_risk_percentile": "home_energy_control_forecast_risk_percentile",
    "number.minimum_action_duration": "home_energy_control_minimum_action_duration",
    "number.pv_inverter_limit": "home_energy_control_pv_inverter_limit",
    "number.pv_panel_count": "home_energy_control_pv_panel_count",
    "number.pv_panel_wp": "home_energy_control_pv_panel_wp_rating",
    "number.solcast_update_interval": "home_energy_control_solcast_refresh_interval",
    "number.supplier_buy_markup": "home_energy_control_supplier_import_markup",
    "number.supplier_sell_markdown": "home_energy_control_supplier_export_deduction",
    "number.vat_percent": "home_energy_control_vat",
    "select.discharge_power_mode": "home_energy_control_discharge_power_mode",
    "select.ev_forecast_mode": "home_energy_control_ev_forecast_mode",
    "select.load_forecast_mode": "home_energy_control_load_forecast_mode",
    "select.pv_orientation": "home_energy_control_pv_orientation",
    "select.solar_forecast_source": "home_energy_control_solar_forecast_source",
    "select.strategy_profile": "home_energy_control_strategy_profile",
    "select.terminal_soc_mode": "home_energy_control_end_of_horizon_soc",
    "sensor.baseline_grid_cost": "home_energy_control_baseline_grid_cost",
    "sensor.battery_system_capacity": "home_energy_control_battery_system_capacity",
    "sensor.battery_usable_capacity": "home_energy_control_battery_usable_capacity",
    "sensor.current_price": "home_energy_control_current_price",
    "sensor.decision": "home_energy_control_decision",
    "sensor.equivalent_full_cycles": "home_energy_control_planned_equivalent_full_cycles",
    "sensor.estimated_savings_today": "home_energy_control_estimated_savings_today",
    "sensor.forecast_load_energy": "home_energy_control_forecast_load_energy",
    "sensor.forecast_solar_energy": "home_energy_control_forecast_solar_energy",
    "sensor.grid_charge_headroom": "home_energy_control_grid_charge_headroom",
    "sensor.grid_import_average_power": "home_energy_control_grid_import_15_minute_average",
    "sensor.grid_import_power": "home_energy_control_grid_import_power",
    "sensor.grid_import_trend": "home_energy_control_grid_import_trend",
    "sensor.grid_net_power": "home_energy_control_grid_net_power",
    "sensor.home_load_power": "home_energy_control_home_load_power",
    "sensor.modeled_cycle_cost": "home_energy_control_modeled_cycle_cost",
    "sensor.next_charge_slot": "home_energy_control_next_charge_slot",
    "sensor.next_discharge_slot": "home_energy_control_next_discharge_slot",
    "sensor.optimized_grid_cost": "home_energy_control_optimized_grid_cost",
    "sensor.periodic_full_charge_slot": "home_energy_control_periodic_full_charge_slot",
    "sensor.planned_battery_export_energy": "home_energy_control_planned_battery_export_energy",
    "sensor.planned_grid_charge_energy": "home_energy_control_planned_grid_charge_energy",
    "sensor.planned_self_consumption_energy": "home_energy_control_planned_self_consumption_energy",
    "sensor.planned_solar_charge_energy": "home_energy_control_planned_solar_charge_energy",
    "sensor.price_plan": "home_energy_control_price_plan",
    "sensor.solar_power": "home_energy_control_solar_power",
    "sensor.target_power": "home_energy_control_target_power",
    "switch.control_enabled": "home_energy_control_automatic_control",
    "switch.dutch_tariff_enabled": "home_energy_control_dutch_retail_tariff",
    "switch.periodic_full_charge_enabled": "home_energy_control_periodic_full_charge",
}

CONF_NORDPOOL_CONFIG_ENTRY = "nordpool_config_entry"
CONF_AREA = "area"
CONF_CURRENCY = "currency"
CONF_RESOLUTION = "resolution"
CONF_CONTROL_ENABLED = "control_enabled"
CONF_STRATEGY_PROFILE = "strategy_profile"
CONF_LOAD_FORECAST_MODE = "load_forecast_mode"
CONF_LOAD_HISTORY_DAYS = "load_history_days"
CONF_HEAT_PUMP_FORECAST_ENABLED = "heat_pump_forecast_enabled"
CONF_HEAT_PUMP_POWER_ENTITY = "heat_pump_power_entity"
CONF_HEAT_PUMP_PRIORITY_POWER_W = "heat_pump_priority_power_w"
CONF_EV_FORECAST_MODE = "ev_forecast_mode"
CONF_EV_CONTROL_DEVICE = "ev_control_device"
CONF_EV_CONTROL_ENABLED = "ev_control_enabled"
CONF_EV_TARGET_ENERGY = "ev_target_energy_kwh"
CONF_EV_TARGET_MODE = "ev_target_mode"
CONF_EV_TARGET_SOC = "ev_target_soc"
CONF_EV_SOC_ENTITY = "ev_soc_entity"
CONF_EV_SOC_ESTIMATE_ENTITY = "ev_soc_estimate_entity"
CONF_EV_SOC_LIMIT_ENTITY = "ev_soc_limit_entity"
CONF_EV_CAPACITY_ENTITY = "ev_capacity_entity"
CONF_EV_CURRENT_LIMIT_ENTITY = "ev_current_limit_entity"
CONF_EV_RANGE_ENTITY = "ev_range_entity"
CONF_EV_USABLE_CAPACITY_KWH = "ev_usable_capacity_kwh"
CONF_EV_VEHICLE_CONFIRM_ENTITY = "ev_vehicle_confirm_entity"
CONF_EV_DEPARTURE_HOUR = "ev_departure_hour"
CONF_EV_DEPARTURE_MODE = "ev_departure_mode"
CONF_EV_DEPARTURE_ENTITY = "ev_departure_entity"
EV_TARGET_MODES = ("vehicle_limit", "vehicle_soc", "session_energy")
EV_DEPARTURE_MODES = ("no_deadline", "one_off", "daily")
CONF_EV_MAX_CURRENT = "ev_max_current_a"
CONF_EV_CIRCUIT_MAX_CURRENT = "ev_circuit_max_current_a"
CONF_EV_POWER_ENTITY = "ev_power_entity"
CONF_OCPP_PRIMARY_POWER = "ocpp_primary_power"
CONF_OCPP_PRIMARY_STATUS = "ocpp_primary_status"
CONF_OCPP_VISITOR_POWER = "ocpp_visitor_power"
CONF_OCPP_VISITOR_STATUS = "ocpp_visitor_status"
OCPP_CHANNELS = (
    (CONF_OCPP_PRIMARY_POWER, CONF_OCPP_PRIMARY_STATUS),
    (CONF_OCPP_VISITOR_POWER, CONF_OCPP_VISITOR_STATUS),
)
CONF_WEATHER_ENTITY = "weather_entity"
CONF_OUTDOOR_TEMPERATURE_ENTITY = "outdoor_temperature_entity"
CONF_HEATING_SENSITIVITY = "heating_sensitivity_w_per_c"
CONF_LOAD_CALENDAR = "load_calendar"
CONF_EV_CHARGING_THRESHOLD_W = "ev_charging_threshold_w"
CONF_BLOCK_DISCHARGE_WHILE_EV_CHARGING = (
    "block_discharge_while_ev_charging"
)

CONF_EMS_MODE_ENTITY = "ems_mode_entity"
CONF_POWER_REF_ENTITY = "power_ref_entity"
CONF_SOC_ENTITY = "soc_entity"
CONF_LOAD_POWER_ENTITY = "load_power_entity"
CONF_SHELLY_TOTAL_POWER_ENTITY = "shelly_total_power_entity"
CONF_SHELLY_PHASE_A_POWER_ENTITY = "shelly_phase_a_power_entity"
CONF_SHELLY_PHASE_B_POWER_ENTITY = "shelly_phase_b_power_entity"
CONF_SHELLY_PHASE_C_POWER_ENTITY = "shelly_phase_c_power_entity"
CONF_GRID_IMPORT_POWER_ENTITY = "grid_import_power_entity"
# Removed from configuration in version 3; retained only for migration cleanup.
CONF_GRID_IMPORT_AVERAGE_POWER_ENTITY = "grid_import_average_power_entity"
CONF_SOLAR_POWER_ENTITY = "solar_power_entity"
CONF_SOLAR_INPUT_ENABLED = "solar_input_enabled"
CONF_SOLAR_FORECAST_SOURCE = "solar_forecast_source"
CONF_SOLCAST_API_KEY = "solcast_api_key"
CONF_SOLCAST_RESOURCE_ID = "solcast_resource_id"
CONF_SOLCAST_UPDATE_INTERVAL_HOURS = "solcast_update_interval_hours"
CONF_PV_ORIENTATION = "pv_orientation"
CONF_PV_PANEL_COUNT = "pv_panel_count"
CONF_PV_PANEL_WP = "pv_panel_wp"
CONF_PV_INVERTER_LIMIT_W = "pv_inverter_limit_w"
CONF_BATTERY_MODULE_COUNT_ENTITY = "battery_module_count_entity"
CONF_BATTERY_SYSTEM_CAPACITY_ENTITY = "battery_system_capacity_entity"
CONF_BATTERY_USABLE_CAPACITY_ENTITY = "battery_usable_capacity_entity"
CONF_BMS_TEMP_ENTITY = "bms_temperature_entity"
CONF_CHARGE_LIMIT_SOC_ENTITY = "charge_limit_soc_entity"
CONF_DISCHARGE_LIMIT_SOC_ENTITY = "discharge_limit_soc_entity"

CONF_BATTERY_CAPACITY_KWH = "battery_capacity_kwh"
CONF_BATTERY_USABLE_CAPACITY_KWH = "battery_usable_capacity_kwh"
CONF_BATTERY_MODULE_COUNT = "battery_module_count"
CONF_MIN_SOC = "min_soc"
CONF_MAX_SOC = "max_soc"
CONF_RESERVE_SOC = "reserve_soc"
CONF_TERMINAL_SOC_MODE = "terminal_soc_mode"
CONF_PERIODIC_FULL_CHARGE_ENABLED = "periodic_full_charge_enabled"
CONF_PERIODIC_FULL_CHARGE_INTERVAL_DAYS = "periodic_full_charge_interval_days"
CONF_PERIODIC_FULL_CHARGE_TARGET_SOC = "periodic_full_charge_target_soc"
CONF_PERIODIC_FULL_CHARGE_THRESHOLD_SOC = "periodic_full_charge_threshold_soc"
CONF_ROUND_TRIP_EFFICIENCY = "round_trip_efficiency"
CONF_CYCLE_COST = "cycle_cost_per_kwh"
CONF_MIN_PROFIT_MARGIN = "min_profit_margin_per_kwh"
CONF_BUY_COST_ADDER = "buy_cost_adder_per_kwh"
CONF_SELL_COST_ADDER = "sell_cost_adder_per_kwh"
CONF_DUTCH_TARIFF_ENABLED = "dutch_tariff_enabled"
CONF_VAT_PERCENT = "vat_percent"
CONF_ENERGY_TAX_PER_KWH = "energy_tax_per_kwh"
CONF_SUPPLIER_BUY_MARKUP = "supplier_buy_markup_per_kwh"
CONF_SUPPLIER_SELL_MARKDOWN = "supplier_sell_markdown_per_kwh"

CONF_CONTINUOUS_POWER_W = "continuous_power_w"
CONF_PEAK_POWER_W = "peak_power_w"
CONF_ENABLE_PEAK_POWER = "enable_peak_power"
CONF_PEAK_EXTRA_MARGIN = "peak_extra_margin_per_kwh"
CONF_MAX_CHARGE_C_RATE = "max_charge_c_rate"
CONF_MAX_DISCHARGE_C_RATE = "max_discharge_c_rate"
CONF_INVERTER_FULL_SCALE_POWER_W = "inverter_full_scale_power_w"
CONF_INVERTER_RATED_POWER_ENTITY = "inverter_rated_power_entity"
CONF_BATTERY_POWER_ENTITY = "battery_power_entity"
CONF_MIN_ACTIVE_POWER_W = "min_active_power_w"
CONF_GRID_CONNECTION_RATING = "grid_connection_rating"
CONF_GRID_IMPORT_LIMIT_W = "grid_import_limit_w"
CONF_GRID_EXPORT_LIMIT_W = "grid_export_limit_w"
CONF_BATTERY_CIRCUIT_RATING = "battery_circuit_rating"
CONF_BATTERY_CIRCUIT_LIMIT_W = "battery_circuit_limit_w"
CONF_DISCHARGE_POWER_MODE = "discharge_power_mode"
CONF_DISCHARGE_SPREAD_PRICE_TOLERANCE = "discharge_spread_price_tolerance"
CONF_DISCHARGE_SPREAD_MAX_HOURS = "discharge_spread_max_hours"
CONF_MIN_ACTION_DURATION_MINUTES = "min_action_duration_minutes"
CONF_ACTION_START_COST = "action_start_cost"
CONF_DIRECTION_CHANGE_COST = "direction_change_cost"
CONF_FORECAST_RISK_PERCENTILE = "forecast_risk_percentile"

CONF_HORIZON_HOURS = "horizon_hours"
CONF_UPDATE_INTERVAL_MINUTES = "update_interval_minutes"
CONF_IDLE_EMS_MODE = "idle_ems_mode"
CONF_USER_EMS_MODE = "user_ems_mode"
CONF_MIN_CHARGE_TEMP_C = "min_charge_temperature_c"
CONF_MAX_BMS_TEMP_C = "max_bms_temperature_c"

DEFAULT_NORDPOOL_ENTRY = "auto"
DEFAULT_AREA = "auto"
DEFAULT_CURRENCY = "auto"
DEFAULT_RESOLUTION = 15
DEFAULT_STRATEGY_PROFILE = "typical"
DEFAULT_LOAD_FORECAST_MODE = "historical"
DEFAULT_EV_FORECAST_MODE = "detect"
SHELLY_EV_DETECTION_THRESHOLD_W = 9000.0

DEFAULT_EMS_MODE_ENTITY = ""
DEFAULT_POWER_REF_ENTITY = ""
DEFAULT_SOC_ENTITY = ""
DEFAULT_LOAD_POWER_ENTITY = ""
DEFAULT_SHELLY_TOTAL_POWER_ENTITY = ""
DEFAULT_SHELLY_PHASE_A_POWER_ENTITY = ""
DEFAULT_SHELLY_PHASE_B_POWER_ENTITY = ""
DEFAULT_SHELLY_PHASE_C_POWER_ENTITY = ""
DEFAULT_GRID_IMPORT_POWER_ENTITY = ""
DEFAULT_SOLAR_POWER_ENTITY = ""
DEFAULT_SOLAR_FORECAST_SOURCE = "auto"
DEFAULT_PV_ORIENTATION = "S"
DEFAULT_PV_PANEL_COUNT = 0.0
DEFAULT_PV_PANEL_WP = 400.0
DEFAULT_PV_INVERTER_LIMIT_W = 2000.0
DEFAULT_BATTERY_MODULE_COUNT_ENTITY = ""
DEFAULT_BATTERY_SYSTEM_CAPACITY_ENTITY = ""
DEFAULT_BATTERY_USABLE_CAPACITY_ENTITY = ""
DEFAULT_BMS_TEMP_ENTITY = ""
DEFAULT_CHARGE_LIMIT_SOC_ENTITY = ""
DEFAULT_DISCHARGE_LIMIT_SOC_ENTITY = ""

DEFAULTS = {
    CONF_NORDPOOL_CONFIG_ENTRY: DEFAULT_NORDPOOL_ENTRY,
    CONF_AREA: DEFAULT_AREA,
    CONF_CURRENCY: DEFAULT_CURRENCY,
    CONF_RESOLUTION: DEFAULT_RESOLUTION,
    CONF_CONTROL_ENABLED: False,
    CONF_STRATEGY_PROFILE: DEFAULT_STRATEGY_PROFILE,
    CONF_LOAD_FORECAST_MODE: DEFAULT_LOAD_FORECAST_MODE,
    CONF_LOAD_HISTORY_DAYS: 28.0,
    CONF_HEAT_PUMP_FORECAST_ENABLED: False,
    CONF_HEAT_PUMP_POWER_ENTITY: "",
    CONF_HEAT_PUMP_PRIORITY_POWER_W: 0.0,
    CONF_EV_FORECAST_MODE: DEFAULT_EV_FORECAST_MODE,
    CONF_EV_CONTROL_DEVICE: "",
    CONF_EV_CONTROL_ENABLED: False,
    CONF_EV_TARGET_ENERGY: 20.0,
    CONF_EV_TARGET_MODE: "vehicle_limit",
    CONF_EV_TARGET_SOC: 80.0,
    CONF_EV_SOC_ENTITY: "",
    CONF_EV_SOC_ESTIMATE_ENTITY: "",
    CONF_EV_SOC_LIMIT_ENTITY: "",
    CONF_EV_CAPACITY_ENTITY: "",
    CONF_EV_CURRENT_LIMIT_ENTITY: "",
    CONF_EV_RANGE_ENTITY: "",
    CONF_EV_USABLE_CAPACITY_KWH: 0.0,
    CONF_EV_VEHICLE_CONFIRM_ENTITY: "",
    CONF_EV_DEPARTURE_HOUR: 7.0,
    CONF_EV_DEPARTURE_MODE: "no_deadline",
    CONF_EV_DEPARTURE_ENTITY: "",
    CONF_EV_MAX_CURRENT: 32.0,
    CONF_EV_CIRCUIT_MAX_CURRENT: 25.0,
    CONF_EV_POWER_ENTITY: "",
    CONF_OCPP_PRIMARY_POWER: "",
    CONF_OCPP_PRIMARY_STATUS: "",
    CONF_OCPP_VISITOR_POWER: "",
    CONF_OCPP_VISITOR_STATUS: "",
    CONF_WEATHER_ENTITY: "",
    CONF_OUTDOOR_TEMPERATURE_ENTITY: "",
    CONF_HEATING_SENSITIVITY: 0.0,
    CONF_LOAD_CALENDAR: "",
    CONF_EV_CHARGING_THRESHOLD_W: 2800.0,
    CONF_BLOCK_DISCHARGE_WHILE_EV_CHARGING: False,
    CONF_EMS_MODE_ENTITY: DEFAULT_EMS_MODE_ENTITY,
    CONF_POWER_REF_ENTITY: DEFAULT_POWER_REF_ENTITY,
    CONF_SOC_ENTITY: DEFAULT_SOC_ENTITY,
    CONF_LOAD_POWER_ENTITY: DEFAULT_LOAD_POWER_ENTITY,
    CONF_SHELLY_TOTAL_POWER_ENTITY: DEFAULT_SHELLY_TOTAL_POWER_ENTITY,
    CONF_SHELLY_PHASE_A_POWER_ENTITY: DEFAULT_SHELLY_PHASE_A_POWER_ENTITY,
    CONF_SHELLY_PHASE_B_POWER_ENTITY: DEFAULT_SHELLY_PHASE_B_POWER_ENTITY,
    CONF_SHELLY_PHASE_C_POWER_ENTITY: DEFAULT_SHELLY_PHASE_C_POWER_ENTITY,
    CONF_GRID_IMPORT_POWER_ENTITY: DEFAULT_GRID_IMPORT_POWER_ENTITY,
    CONF_SOLAR_POWER_ENTITY: DEFAULT_SOLAR_POWER_ENTITY,
    CONF_SOLAR_INPUT_ENABLED: True,
    CONF_SOLAR_FORECAST_SOURCE: DEFAULT_SOLAR_FORECAST_SOURCE,
    CONF_SOLCAST_API_KEY: "",
    CONF_SOLCAST_RESOURCE_ID: "",
    CONF_SOLCAST_UPDATE_INTERVAL_HOURS: 6.0,
    CONF_PV_ORIENTATION: DEFAULT_PV_ORIENTATION,
    CONF_PV_PANEL_COUNT: DEFAULT_PV_PANEL_COUNT,
    CONF_PV_PANEL_WP: DEFAULT_PV_PANEL_WP,
    CONF_PV_INVERTER_LIMIT_W: DEFAULT_PV_INVERTER_LIMIT_W,
    CONF_BATTERY_MODULE_COUNT_ENTITY: DEFAULT_BATTERY_MODULE_COUNT_ENTITY,
    CONF_BATTERY_SYSTEM_CAPACITY_ENTITY: DEFAULT_BATTERY_SYSTEM_CAPACITY_ENTITY,
    CONF_BATTERY_USABLE_CAPACITY_ENTITY: DEFAULT_BATTERY_USABLE_CAPACITY_ENTITY,
    CONF_BMS_TEMP_ENTITY: DEFAULT_BMS_TEMP_ENTITY,
    CONF_CHARGE_LIMIT_SOC_ENTITY: DEFAULT_CHARGE_LIMIT_SOC_ENTITY,
    CONF_DISCHARGE_LIMIT_SOC_ENTITY: DEFAULT_DISCHARGE_LIMIT_SOC_ENTITY,
    CONF_BATTERY_MODULE_COUNT: 6.0,
    CONF_BATTERY_CAPACITY_KWH: 30.72,
    CONF_BATTERY_USABLE_CAPACITY_KWH: 29.17,
    CONF_MIN_SOC: 15.0,
    CONF_MAX_SOC: 90.0,
    CONF_RESERVE_SOC: 20.0,
    CONF_TERMINAL_SOC_MODE: "preserve_current",
    CONF_PERIODIC_FULL_CHARGE_ENABLED: True,
    CONF_PERIODIC_FULL_CHARGE_INTERVAL_DAYS: 7.0,
    CONF_PERIODIC_FULL_CHARGE_TARGET_SOC: 100.0,
    CONF_PERIODIC_FULL_CHARGE_THRESHOLD_SOC: 99.0,
    CONF_ROUND_TRIP_EFFICIENCY: 0.90,
    CONF_CYCLE_COST: 0.035,
    CONF_MIN_PROFIT_MARGIN: 0.015,
    CONF_BUY_COST_ADDER: 0.0,
    CONF_SELL_COST_ADDER: 0.0,
    # 2026 Dutch first-band electricity tax, excluding VAT. The fixed annual
    # tax rebate is intentionally excluded because dispatch cannot change it.
    CONF_DUTCH_TARIFF_ENABLED: True,
    CONF_VAT_PERCENT: 21.0,
    CONF_ENERGY_TAX_PER_KWH: 0.09161,
    CONF_SUPPLIER_BUY_MARKUP: 0.02,
    CONF_SUPPLIER_SELL_MARKDOWN: 0.0,
    CONF_CONTINUOUS_POWER_W: 11000.0,
    CONF_PEAK_POWER_W: 13800.0,
    CONF_ENABLE_PEAK_POWER: True,
    CONF_PEAK_EXTRA_MARGIN: 0.05,
    CONF_MAX_CHARGE_C_RATE: 0.5,
    CONF_MAX_DISCHARGE_C_RATE: 0.45,
    CONF_INVERTER_FULL_SCALE_POWER_W: 15000.0,
    CONF_INVERTER_RATED_POWER_ENTITY: "",
    CONF_BATTERY_POWER_ENTITY: "",
    CONF_MIN_ACTIVE_POWER_W: 500.0,
    CONF_GRID_CONNECTION_RATING: DEFAULT_GRID_CONNECTION_RATING,
    CONF_GRID_IMPORT_LIMIT_W: 17250.0,
    CONF_GRID_EXPORT_LIMIT_W: 0.0,
    CONF_BATTERY_CIRCUIT_RATING: DEFAULT_BATTERY_CIRCUIT_RATING,
    CONF_BATTERY_CIRCUIT_LIMIT_W: 13800.0,
    CONF_DISCHARGE_POWER_MODE: "spread",
    CONF_DISCHARGE_SPREAD_PRICE_TOLERANCE: 10.0,
    CONF_DISCHARGE_SPREAD_MAX_HOURS: 3.0,
    CONF_MIN_ACTION_DURATION_MINUTES: 30.0,
    CONF_ACTION_START_COST: 0.035,
    CONF_DIRECTION_CHANGE_COST: 0.08,
    CONF_FORECAST_RISK_PERCENTILE: 70.0,
    CONF_HORIZON_HOURS: 36.0,
    CONF_UPDATE_INTERVAL_MINUTES: 5.0,
    CONF_IDLE_EMS_MODE: "user",
    CONF_USER_EMS_MODE: "user",
    CONF_MIN_CHARGE_TEMP_C: 5.0,
    CONF_MAX_BMS_TEMP_C: 45.0,
}

NORDPOOL_AREAS = (
    "auto",
    "EE",
    "LT",
    "LV",
    "AT",
    "BE",
    "FR",
    "GER",
    "NL",
    "PL",
    "DK1",
    "DK2",
    "FI",
    "NO1",
    "NO2",
    "NO3",
    "NO4",
    "NO5",
    "SE1",
    "SE2",
    "SE3",
    "SE4",
    "SYS",
)

CURRENCIES = ("auto", "DKK", "EUR", "NOK", "PLN", "SEK")
RESOLUTIONS = (15, 30, 60)
TERMINAL_SOC_MODES = ("preserve_current", "reserve_only")
DISCHARGE_POWER_MODES = ("spread", "max_economic")
LOAD_FORECAST_MODES = ("historical", "live_flat")
EV_FORECAST_MODES = ("off", "ocpp", "detect", "sensor")
PV_ORIENTATIONS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
SOLAR_FORECAST_SOURCES = ("auto", "solcast", "panel_model")
EMS_MODE_OPTIONS = (
    "self_consumption",
    "backup",
    "off_grid",
    "feed_in_priority",
    "user",
    "pn_customer",
    "Self-Consumption",
    "Back up mode",
    "Off-Grid mode",
    "Feed in priority mode",
    "User mode",
    "PN-Customer mode",
)
FORCE_H3_MODULE_CAPACITY_KWH = 5.12
FORCE_H3_USABLE_DOD = 0.95
FORCE_H3_SYSTEM_CAPACITY_KWH = {
    2: 10.24,
    3: 15.36,
    4: 20.48,
    5: 25.60,
    6: 30.72,
    7: 35.84,
}
FORCE_H3_USABLE_CAPACITY_KWH = {
    2: 9.69,
    3: 14.73,
    4: 19.48,
    5: 24.32,
    6: 29.17,
    7: 34.01,
}
FORCE_H3_MIN_MODULES = 2
FORCE_H3_MAX_MODULES = 7
STRATEGY_PROFILES = ("conservative", "typical", "spread", "aggressive", "custom")
STRATEGY_PROFILE_SETTINGS = {
    "conservative": {
        CONF_TERMINAL_SOC_MODE: "preserve_current",
        CONF_PERIODIC_FULL_CHARGE_ENABLED: True,
        CONF_DISCHARGE_POWER_MODE: "spread",
        CONF_DISCHARGE_SPREAD_PRICE_TOLERANCE: 20.0,
        CONF_DISCHARGE_SPREAD_MAX_HOURS: 4.0,
        CONF_MIN_SOC: 20.0,
        CONF_MAX_SOC: 85.0,
        CONF_RESERVE_SOC: 25.0,
        CONF_MIN_PROFIT_MARGIN: 0.03,
        CONF_ENABLE_PEAK_POWER: False,
        CONF_MAX_CHARGE_C_RATE: 0.35,
        CONF_MAX_DISCHARGE_C_RATE: 0.35,
        CONF_MIN_ACTION_DURATION_MINUTES: 60.0,
        CONF_ACTION_START_COST: 0.06,
        CONF_DIRECTION_CHANGE_COST: 0.14,
        CONF_FORECAST_RISK_PERCENTILE: 85.0,
    },
    "typical": {
        CONF_TERMINAL_SOC_MODE: "preserve_current",
        CONF_PERIODIC_FULL_CHARGE_ENABLED: True,
        CONF_DISCHARGE_POWER_MODE: "spread",
        CONF_DISCHARGE_SPREAD_PRICE_TOLERANCE: 10.0,
        CONF_DISCHARGE_SPREAD_MAX_HOURS: 3.0,
        CONF_MIN_SOC: 15.0,
        CONF_MAX_SOC: 90.0,
        CONF_RESERVE_SOC: 20.0,
        CONF_MIN_PROFIT_MARGIN: 0.015,
        CONF_ENABLE_PEAK_POWER: True,
        CONF_MAX_CHARGE_C_RATE: 0.5,
        CONF_MAX_DISCHARGE_C_RATE: 0.45,
        CONF_MIN_ACTION_DURATION_MINUTES: 30.0,
        CONF_ACTION_START_COST: 0.035,
        CONF_DIRECTION_CHANGE_COST: 0.08,
        CONF_FORECAST_RISK_PERCENTILE: 70.0,
    },
    "spread": {
        CONF_TERMINAL_SOC_MODE: "preserve_current",
        CONF_PERIODIC_FULL_CHARGE_ENABLED: True,
        CONF_DISCHARGE_POWER_MODE: "spread",
        CONF_DISCHARGE_SPREAD_PRICE_TOLERANCE: 18.0,
        CONF_DISCHARGE_SPREAD_MAX_HOURS: 5.0,
        CONF_MIN_SOC: 15.0,
        CONF_MAX_SOC: 90.0,
        CONF_RESERVE_SOC: 20.0,
        CONF_MIN_PROFIT_MARGIN: 0.012,
        CONF_ENABLE_PEAK_POWER: False,
        CONF_MAX_CHARGE_C_RATE: 0.4,
        CONF_MAX_DISCHARGE_C_RATE: 0.3,
        CONF_MIN_ACTION_DURATION_MINUTES: 45.0,
        CONF_ACTION_START_COST: 0.045,
        CONF_DIRECTION_CHANGE_COST: 0.1,
        CONF_FORECAST_RISK_PERCENTILE: 70.0,
    },
    "aggressive": {
        CONF_TERMINAL_SOC_MODE: "reserve_only",
        CONF_PERIODIC_FULL_CHARGE_ENABLED: False,
        CONF_DISCHARGE_POWER_MODE: "max_economic",
        CONF_MIN_SOC: 15.0,
        CONF_MAX_SOC: 100.0,
        CONF_RESERVE_SOC: 15.0,
        CONF_MIN_PROFIT_MARGIN: 0.0,
        CONF_ENABLE_PEAK_POWER: True,
        CONF_MAX_CHARGE_C_RATE: 0.5,
        CONF_MAX_DISCHARGE_C_RATE: 0.5,
        CONF_MIN_ACTION_DURATION_MINUTES: 15.0,
        CONF_ACTION_START_COST: 0.01,
        CONF_DIRECTION_CHANGE_COST: 0.025,
        CONF_FORECAST_RISK_PERCENTILE: 55.0,
    },
}

NORDPOOL_CONF_AREAS = "areas"
NORDPOOL_CONF_CURRENCY = "currency"
