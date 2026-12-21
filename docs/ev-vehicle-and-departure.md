# Vehicle charge targets and departures

The old **Energy target** was the total energy the wallbox should deliver during one connection. It was never the EV battery's capacity or state of charge. A 60 kWh target with 18 kWh already delivered leaves 42 kWh to schedule. Use it as an optional session budget for a vehicle without telemetry.

## Choose a target on the EV Charger tab

| Target type | How it behaves |
| --- | --- |
| Vehicle limit | No energy budget is assigned. Charging can run in eligible published slots as site headroom allows, and the vehicle decides when to stop. Useful for visitors. |
| Vehicle state of charge | Set the desired percentage. Home Energy Control calculates the energy still needed from the measured high-voltage SoC and the configured **usable** battery capacity. It uses a 90% AC-to-battery estimate. |
| Session energy | Enter how many kWh the wallbox should deliver during this connection. The charger meter subtracts energy already delivered. Set the value for the vehicle using the charger. |

For SoC planning, configure a measured percentage sensor, usable capacity, and a Home Assistant binary sensor or input boolean that confirms the matching vehicle at the charger. The confirmation can be a manually selected helper for the session, or a template verifying a dedicated RFID identity and an active local charging session. Use the connector state and a reliable session signal so a retained RFID value cannot identify the next car. Reset a manual helper on disconnect before using the charger for a different vehicle. An explicit off confirmation falls back to the vehicle's own limit. An unavailable confirmation or missing initial SoC holds a SoC-controlled session.

The first reading must be recent. If the measured SoC is stale, an optional fresh BMW estimate can start the plan. The dashboard identifies the source and shows the timestamp of the last measured value. The charger meter accounts for energy added after the initial reading. A new measured sample replaces the earlier estimate. An optional reported vehicle current limit and charge target can lower the configured limits. Set the vehicle's onboard limit to your intended upper bound.

## Choose a departure plan

- **No departure set** plans an energy or SoC target within published prices, with no promise of completion by a particular time.
- **One-off date and time** reads a Home Assistant **Date and/or time** helper. Create one with both a date and a time under **Settings → Devices & services → Helpers**, then bind its entity ID in the Home Energy Control options. Set the actual departure on the helper. Once that departure passes, planning continues with no deadline until you choose a new one. [Home Assistant date and time helper](https://www.home-assistant.io/integrations/input_datetime/)
- **Daily hour (legacy)** uses the next occurrence of the configured local hour. Existing installations retain their saved daily hour and session-energy budget on upgrade. The daily-hour field appears on the dashboard for this mode.

For a deadline with a numeric target, the partial-price planner continues to estimate capacity after the known tariff horizon and schedule any required early energy in published slots. Phase limits, heat-pump headroom and the battery-discharge interlock apply to all target types.

## BMW iX state of charge in Home Assistant

The old BMW Connected Drive integration was removed from Home Assistant. For an eligible BMW, use BMW's official CarData feed through the community **BavarianData** Marketplace integration. Eligibility is confirmed by the **BMW CarData** tile for your vehicle in My BMW. The descriptors available and how often the iX sends them depend on the car and account. [Home Assistant removal notice](https://www.home-assistant.io/blog/2026/04/01/release-20264/#farewell-to-the-following) · [BavarianData supported cars](https://justchr.github.io/BavarianData/docs/supported-cars/)

1. In My BMW, open the vehicle's CarData settings. Create a CarData client and enable API and Streaming read access. Install BavarianData from Marketplace, add it under **Devices & services**, and complete BMW's device authorization. [Portal setup](https://justchr.github.io/BavarianData/docs/bmw-portal-setup/) · [Home Assistant authorization](https://justchr.github.io/BavarianData/docs/add-and-authorize/)
2. Select the high-voltage battery data. Home Energy Control uses the native BavarianData entities directly. You can keep BavarianData's evcc MQTT export for evcc. In Home Energy Control options, matching vehicle fields are suggested when there is one identifiable BavarianData vehicle or the selected measured SoC sensor belongs to one. [Entity guide](https://justchr.github.io/BavarianData/docs/entities-and-devices/#which-state-of-charge-entity-to-use) · [evcc MQTT bridge](https://justchr.github.io/BavarianData/docs/evcc-and-wallbox-bridge/)
3. Check the suggested readings and set the vehicle confirmation. Keep OCPP charger control assigned to one controller. A BMW cable sensor only indicates that the car is plugged in, so use a separate confirmation of the correct car at this connector. Enter a manual usable capacity as a fallback if desired. BMW's xDrive50 specification lists **105.2 kWh net** and **111.5 kWh gross**. From 40% to 80%, 105.2 kWh usable implies about 42.1 kWh into the battery or 46.8 kWh from the wallbox at the planner's efficiency assumption. [BMW iX xDrive50 specifications](https://www.press.bmwgroup.com/global/article/attachment/T0327077EN/633486#page=3)

| Home Energy Control input | BavarianData entity on the iX |
| --- | --- |
| Measured vehicle SoC | Battery HV State Of Charge |
| Backup vehicle SoC estimate | Charging EV Predicted State Of Charge |
| Vehicle charge limit | Battery EV Target state of charge |
| Reported usable capacity | Battery HV Energy content |
| Vehicle current limit | Battery EV Charging current limit |
| Remaining range | Range EV Remaining range |

Use the BMW-reported estimate in the second row. BavarianData's separate **Predicted on Integration side** sensor can already extrapolate from wallbox energy. Home Energy Control applies its own wallbox adjustment to the BMW estimate.
