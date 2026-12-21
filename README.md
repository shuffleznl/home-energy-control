# Home Energy Control

Home Energy Control plans battery dispatch and EV charging using Nord Pool prices, Shelly Pro 3EM readings, solar generation, weather, and demand history. It uses the official Pylontech Force H3X integration for battery telemetry and commands and the OCPP integration for EV charging. Automatic control is off on a new installation.

Upgrading from v0.3.x requires importing your settings into the renamed Home Assistant integration. [Upgrade to v0.4.0](docs/upgrade-v0.4.0.md).

<!-- ha-marketplace:exclude-start -->
## Install

[![Open Home Energy Control in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=shuffleznl&repository=home-energy-control&category=integration)

On Home Assistant 2026.11 and later, open **Settings → Marketplace** and add `shuffleznl/home-energy-control` as a custom integration repository. On older supported versions, add the same repository in HACS. Home Assistant uses the integration's packaged dashboard as a YAML source if you configure it to do so. [Install the dashboard](dashboards/README.md).
<!-- ha-marketplace:exclude-end -->

## Connect the inputs

1. Set up Nord Pool and the [official Pylontech Force H3X integration](https://github.com/Pylontech-Research/HA-pylontech-force-H3X), domain `pylontech_fh3x`. Enable its engineering diagnostics for module count and battery measurements. Use the manufacturer integration's device page for EMS mode, SOC limits and current. Give one automation ownership of economic battery dispatch.
2. [Add Home Energy Control](https://my.home-assistant.io/redirect/config_flow_start/?domain=home_energy_control). Review the bound Pylontech entity IDs. Verify the inverter's rated-power telemetry or set the fallback **Inverter reference full scale** to the nameplate rating. A 15 kW H3X uses 15,000 W as the reference full scale, independently of grid and branch limits.
3. Map the [Shelly Pro 3EM](https://www.home-assistant.io/integrations/shelly/) installed at the point of common coupling. Use its signed total active power for grid power, with import positive. Map all three signed phase active-power entities from the same meter for the battery's phase guard. Map the SMA AC PV power measurement and retain power statistics for the Shelly, SMA and H3X in Recorder. For Home Assistant's Energy configuration, map the Shelly cumulative imported and exported energy, solar production and official Pylontech charge/discharge energy to their respective channels. [Energy dashboard guide](https://www.home-assistant.io/docs/energy/).
4. Select an hourly `weather` entity with temperature and cloud coverage, such as [Open-Meteo](https://www.home-assistant.io/integrations/open_meteo). Select an outdoor temperature sensor retained in Recorder. Leave **Heating sensitivity** at 0 to learn it after comparable cold and warm periods, or enter a measured W/°C slope for the new heat pump. For PV, use Solcast when configured or set panel count, Wp, orientation and inverter cap for the cloud-adjusted local model.
5. For EVs and large new loads, follow the site commissioning guide. Review **Overview**, **Battery & prices**, and **Settings** in Home Energy Control. Enable automatic battery control once the readings and observed charge/discharge response agree. [Site commissioning guide](docs/site-commissioning.md)

## How Home Energy Control plans

- It uses **signed Shelly grid watts + SMA AC PV watts + signed H3X battery watts** to estimate gross load. H3X discharge is positive. Recorder statistics must align across all three sources. If no balance source is configured, a separate gross-load sensor can supply history. A partial set of phases cannot stand in for the site meter.
- The rolling quarter-hour forecast learns weekday/weekend and time-of-day patterns and exposes low, median, and high demand scenarios. Weather adjusts heating demand and the local PV forecast. A timed calendar event adds the average incremental watts over its overlap with each slot. OCPP connector status identifies charging, while active import power provides magnitude and usage history. Saved legacy EV modes remain available.
- The default EV mode, **Detect**, treats a live Shelly load of at least **9 kW** as likely EV charging when each phase carries at least **25%** of the total after accounting for balanced battery output or charging. Other balanced three-phase appliances can produce the same signature. Select **OCPP** when the charger can report its connector status and power.
- Every planning update solves the remaining published Nord Pool horizon using separate import and export tariffs, conversion losses, battery wear, a minimum economic margin and action-change costs. The live slot is reconciled against measured demand, PV, temperature, SOC and grid headroom. It makes sense to fill spare battery capacity with solar or inexpensive grid energy when that energy is worth more later. The optimizer keeps a usable plan during a demand spike it cannot fully offset.
- The SOC, power, price and cycle estimates are available even with automated control disabled. Savings are modeled from the same forecast with and without dispatch. Measured battery power and current establish whether a charge command produced energy flow.

### Power and trends

**Net grid** is the signed Shelly reading at the grid connection. Positive values are import and negative values are export. **Home load** estimates gross site consumption by adding solar generation and signed battery output to net grid power. An offline PV sensor is treated as zero in verified darkness. Daylight intervals with missing PV are excluded from balance training.

During a confirmed PV outage, turn **Solar input** off under **Settings → Forecast configuration and status**. Home Energy Control then uses zero solar for live calculations and every forecast interval. Turn it back on when generation returns to resume the configured measurement and forecast source.

To model a metered heat pump, choose its native **electrical input power** sensor, an outdoor temperature sensor, and an hourly weather entity in the integration options. For a DeWarmte PompMP with **Pomp MP Local**, select its local electrical input sensor. Enable **Heat pump forecast** on the dashboard with the historical load model selected. The optimizer subtracts metered heat pump demand from aligned Recorder site-load samples before forecasting the two loads and combining them. It uses recent operating history during commissioning and learns a weather response once temperature and operating history cover enough conditions. A six-hour temperature filter models the slower response of a thermally heavy building without requiring thermostat set-point changes. Set **Heat pump priority electrical peak** to allocate headroom for pump demand before battery or EV charging.

The **Settings** view shows the 7-day average grid import based on the Shelly import-energy counter, the change from the previous seven days, and a 30-day chart of daily grid import power. The energy comparison uses completed Recorder hours and requires at least 80% coverage in a period. The current Shelly reading and the 15-minute average continue to govern battery charging headroom.

### Electrical limits

Set **Grid connection rating** and **Battery circuit rating** independently. A verified 3×40 A supply is 27.6 kW nominal at 230 V per phase. A 3×20 A battery branch is 13.8 kW nominal. The optional export cap can lower the grid export limit. The current Shelly sample and rolling import average inform charging headroom. When all three phase sensors are mapped, the tightest phase also limits the balanced H3X setpoint. Readings older than three minutes are treated as unavailable for grid dispatch.

The phase guard uses active watts and nominal phase voltage. Protective devices and the charger's local load management handle current, apparent power, power factor, and events between Home Assistant updates.

### Pylontech and BMS v0.36

Keep the official Pylontech backend. A negative signed reference commands charging in User mode. The Overview separates requested and measured battery power. For commissioning after a firmware change, compare negative battery watts, battery current, and the change in Shelly net power during a supervised test. Confirm the H3X charge limits and enabled modules before relying on scheduled maintenance charging.

### Further reading

- [Site commissioning and OCPP](docs/site-commissioning.md)
- [EV targets, departures and BMW CarData](docs/ev-vehicle-and-departure.md)
- [Dashboard setup](dashboards/README.md)
- [Comparison with evcc](docs/evcc-comparison.md)
- [Release notes](RELEASE_NOTES.md)

## Earlier load-forecast simulation

A controlled simulation was run to determine whether household-load forecasting adds enough economic value to justify its complexity, or whether a simpler PV/price policy with fewer battery cycles performs just as well. Every policy received the same price and PV information; only its knowledge of future household demand changed.

### Inputs And Assumptions

- 672 actual Dutch quarter-hour day-ahead prices for 27 July through 2 August 2026 from the [Fraunhofer Energy-Charts API](https://api.energy-charts.info/price?bzn=NL&start=2026-07-27&end=2026-08-02). Wholesale prices ranged from `-0.00452 EUR/kWh` to `0.33901 EUR/kWh`.
- A six-module Force H3 battery with a `21.85 kWh` modeled operating span, `11 kW` charge/discharge power and `90%` round-trip efficiency.
- The integration's Dutch retail tariff transformation and `0.035 EUR/kWh` modeled battery cycle cost.
- A synthetic electrified-home load profile totaling `255.5 kWh/week`, containing morning and evening demand, heat-pump background load, random appliance/water-heating events and measurement noise.
- A synthetic modest PV installation producing `78.5 kWh/week`, with different cloud factors per day. PV generation was identical for all policies so the experiment isolated load-forecast value.
- Initial and terminal battery energy were both `15 kWh`, preventing a policy from reporting artificial savings by simply emptying the battery at the end.

The simulation supplied the complete price week to every policy, rather than reproducing the integration's rolling 36-hour information boundary. Its absolute savings should therefore be treated as an optimistic controlled comparison, not an annual return forecast. The load and PV profiles are representative synthetic data, not Recorder data from this installation. Fixed charges, the annual tax rebate, inverter standby consumption and supplier-specific export restrictions were excluded.

### Results

Net savings are electricity-bill savings after modeled battery wear. Equivalent full cycles (`EFC`) use the modeled `21.85 kWh` operating span. A charge/discharge window is one contiguous non-idle action and is not itself a full cycle.

| Policy | Net savings/week | EFC/week | Charge/discharge windows |
| --- | ---: | ---: | ---: |
| Perfect household-load foresight | `17.91 EUR` | `5.72` | `20` |
| Historical morning/evening load profile | `17.13 EUR` | `5.69` | `19` |
| Flat average household load | `14.14 EUR` | `5.15` | `14` |
| Optimized price/PV policy with no load knowledge | `8.46 EUR` | `3.50` | `10` |
| PV-only charging with one daily peak discharge period | `7.23 EUR` | `1.15` | `20` |

The historical quarter-hour pattern retained `95.7%` of the perfect-foresight savings. Perfect appliance-level prediction was worth only another `0.78 EUR` during this test week, while replacing the historical shape with one flat average lost `2.99 EUR`. Removing load knowledge entirely lost `8.67 EUR`, approximately half the forecast-aware result.

The main cause is Dutch tariff asymmetry. Battery energy used behind the meter can avoid the wholesale import price, energy tax, supplier markup and VAT. Export normally earns only the export tariff. A load-unaware controller can therefore export stored energy during a wholesale peak and later repurchase taxed electricity for household demand. A coarse load forecast helps retain the right amount of energy for morning/evening self-consumption without requiring exact appliance prediction.

### Fewer-Cycle Sensitivity

The historical-profile policy was rerun with stronger action-start and direction-change penalties plus a longer minimum action duration:

| Setting | Net savings/week | EFC/week | Charge/discharge windows |
| --- | ---: | ---: | ---: |
| Current-style anti-chatter settings | `17.13 EUR` | `5.69` | `19` |
| Moderate anti-cycling settings | `16.98 EUR` | `5.49` | `15` |

Moderate anti-cycling removed `21%` of action windows and reduced throughput by about `3.5%`, while sacrificing only `0.15 EUR`, or `0.9%`, of net savings. Raising the penalties further produced the same schedule, indicating that the remaining cycles cleared a meaningful economic threshold.

### Interpretation

- Retain a coarse Recorder-trained weekday/weekend and quarter-hour load forecast. It materially improves energy reservation for taxed self-consumption.
- Keep live-load correction and rolling re-optimization. With a large `30 kWh` battery, these feedback mechanisms make precise appliance-level forecasting less valuable.
- Prefer explicit minimum-duration, action-start, direction-change and minimum-profit constraints over deleting load forecasting as a way to reduce battery activity.
- Do not infer annual savings from this one volatile summer week. A trustworthy site-specific decision requires replaying at least one year of actual Shelly load, SMA PV, Nord Pool prices and realized battery behavior.

Related Home Assistant energy optimizers provide useful reference points. [Predbat documentation](https://springfall2008.github.io/batpred/) describes battery/PV prediction, actual-versus-predicted calibration, cost tracking and automatic re-planning. [EMHASS documentation](https://emhass.readthedocs.io/en/latest/) describes a configurable linear-programming energy manager with load/PV forecasts, batteries, deferrable loads and model-predictive operation. Broader forecasting evidence includes [Using solar and load predictions in battery scheduling at the residential level](https://arxiv.org/abs/1810.11178) and Stanford's [Home Battery Dispatch under a Tiered Peak Power Tariff](https://web.stanford.edu/~boyd/papers/hbd.html). These projects and studies informed the comparison criteria; this integration does not copy their control code and the results above are not cross-project benchmarks.
