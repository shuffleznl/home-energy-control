# Home Energy Control 0.4.2

- Choose how each EV charge is planned. Use the vehicle’s own limit, a measured SoC target, or an optional wallbox energy budget for the connection.
- EV departure can be unset, a one-off date and time from a Home Assistant helper, or the existing daily hour. Existing installations retain their departure and session energy settings.
- Native BavarianData entities can supply the iX’s measured SoC, BMW’s separate SoC estimate, usable capacity, onboard charge limit, current limit, and range. The options flow suggests matching entities from an unambiguous vehicle. The planner requires a confirmed vehicle association before using its data.
- A fresh vehicle estimate can start the plan when the measured SoC is stale. The dashboard identifies the source, and metered wallbox energy updates the estimate until a new measurement arrives.

[EV targets, departures and BavarianData setup](docs/ev-vehicle-and-departure.md)

## Home Energy Control 0.4.1

- The EV Charger planner can reserve energy in published tariff slots when the estimated capacity after the price horizon falls short of the departure target. It shows the later capacity estimate, the requirement in priced slots, and any projected shortfall.
- The EV Charger has separate session and circuit current limits adjustable from 6 to 32 A per phase. The circuit limit defaults to 25 A. Existing session settings are retained. The lower limit and measured Shelly phase headroom govern charging, with headroom reserved for the heat pump and battery charging.
- The redesigned dashboard puts live power and EV session progress first, distinguishes measured battery power from the dispatch request, and brings together tariff extremes, battery windows, and heat pump demand. Design inspiration is credited to evcc.

[EV Charger setup](docs/site-commissioning.md) · [Dashboard setup](dashboards/README.md)

## Home Energy Control 0.4.0

- The Home Assistant domain, component directory and default optimization entity IDs now use `home_energy_control`. The packaged dashboard and its URL use `home-energy-control`.
- The OCPP EV Charger planner budgets charging energy by departure time, uses measured Shelly phase headroom, and takes earlier slots when their prices are close to the marginal tariff. Smart charging respects concurrent battery charging and pauses during battery discharge. The EV tab shows planned windows and projected shortfalls.
- Heat pump demand has first claim on charging headroom. The optional weather-aware forecast adds metered heat pump demand once. Bind the native Pomp MP Local power sensor when available.
- The redesigned dashboard has an overview for battery, EV, and heat pump activity plus dedicated Battery & prices, EV charging, Heat pump, and Settings views.

Existing installations can copy their saved device bindings and settings through the new integration's setup flow. [Upgrade guide](docs/upgrade-v0.4.0.md).

## Predictive Dispatch 0.3.3

- Add a **Heat pump forecast** toggle and electrical input sensor configuration for metered heat pumps such as the DeWarmte PompMP.
- Learn heat pump demand separately from aligned Recorder history and include it once in the whole-site forecast. Use recent operating data during commissioning and learn the weather response as the operating history grows.
- Apply a six-hour outdoor-temperature filter for the slower response of thermally heavy buildings. Show the heat pump model, training intervals and forecast energy on the dashboard.
- Allow forecast options to be saved when existing inverter power settings predate the current validation rules. Validate new power settings when they are edited.

## Predictive Dispatch 0.3.2

- Add a **Solar input** switch under **Controls & diagnostics → Forecast configuration and status**. Turn it off during a confirmed PV outage to use zero live and forecast solar, then turn it back on to resume the configured sources.
- Default new installations to **Detect** EV mode. The Shelly fallback flags likely EV charging at **9 kW or more**, with at least **25% of total load on each phase** after accounting for balanced battery power.
- Keep forecast and price diagnostics visible when unavailable EV telemetry blocks a discharge.

## Predictive Dispatch 0.3.1

- Pause automatic writes when the official EMS entity reports an unrecognized mode, and show the reason alongside the independently computed plan.
- Use the Shelly site balance overnight when the external PV meter is offline, and retain valid nighttime demand intervals in Recorder training.
- Calculate minimum action windows using the full price intervals so a short remaining current slot does not stretch every window in the plan.
- Add 7-day average grid import, week-over-week change, and a 30-day daily power chart. Keep the 15-minute charging guard.

## Predictive Dispatch 0.3.0

- Learn gross demand from aligned Shelly grid, SMA solar and official Pylontech battery statistics. Apply signed live and per-phase Shelly grid limits.
- Add hourly weather, Recorder-derived heating sensitivity, timed calendar loads and primary/visitor OCPP connector inputs. Keep the optimizer feasible when the site's own load exceeds a forecast grid limit.
- Reorganize the native dashboard around live power, battery response, dispatch forecasts and controls. Add Marketplace metadata, branding and validation workflows.
- See the [commissioning guide](docs/site-commissioning.md) for charger setup and how to stage the new loads.

## Earlier release notes

### Predictive Dispatch 0.2.14

- Recheck bridge ownership before and after each awaited EMS/SOC/power service call, including a takeover inside service dispatch.
- Treat manual/weather preemption as an expected pause, reset action/power/mode caches and preserve genuine failures when no override is active.
- Separate control intent from measured charging response on both dashboard copies. Add the last competing entity and actual Modbus-command failure.
- Require H3X Bridge 0.4.2 for these diagnostics. CI exercises real Home Assistant entity services, authenticated manual actions, takeover races and dashboard attributes.

Requires H3X Bridge 0.4.2 and Home Assistant 2025.3 or newer. Update both integrations and restart Home Assistant. Refresh storage-mode dashboards from `custom_components/h3x_predictive_dispatch/dashboards/h3x-predictive-dispatch.yaml`; YAML mode referencing that file follows HACS package updates. Existing configuration and entity IDs are preserved.

Register verification is not proof of physical charging; check measured battery power/status. No physical inverter was connected during validation.
