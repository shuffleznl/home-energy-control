# Home Energy Control dashboard

**Overview** puts live grid flow, battery status, EV progress and heat pump demand first. **Battery & prices** groups adjacent dispatch slots into windows and highlights the lowest and highest published rates. **EV Charger** shows session energy, observed phase currents, the configured and applied limits, and remaining demand by departure. **Heat pump** pairs the configured native meter with weather and forecast demand. **Settings** includes Shelly phase readings and site configuration. The dashboard stacks on narrow screens and uses two columns on wider screens.

The overview and charging session layout take inspiration from the evcc project and its creators, andig, naltatis, and premultiply. [evcc demo](https://demo.evcc.io/) · [Feature and algorithm comparison](../docs/evcc-comparison.md)

When the published tariff ends before departure, **Departure plan** shows how much charging could fit after the known prices and how much needs to be scheduled now. The later estimate uses conservative measured phase headroom and allows for interruptions. The listed charging slots all have published prices.

In **Charging controls**, set **Circuit limit** to the installed rating, starting at **25 A** for the current site and changing to **32 A** after the upgrade. **Session limit** can lower that ceiling for a vehicle. Both settings are per phase, and the live Shelly limit can reduce the applied current further.

Add this configuration to `configuration.yaml`, merging it into any existing `lovelace` configuration.

```yaml
lovelace:
  dashboards:
    home-energy-control:
      mode: yaml
      title: Home Energy Control
      icon: mdi:home-battery
      show_in_sidebar: true
      filename: custom_components/home_energy_control/dashboards/home-energy-control.yaml
```

Restart Home Assistant after changing the dashboard registration in `configuration.yaml`. The packaged YAML follows integration updates. For a dashboard imported in storage mode, reimport the YAML when upgrading and set its URL to `home-energy-control`. The Energy card uses your Home Assistant Energy settings and shows cumulative energy today. The live power tiles show instantaneous readings.

The dashboard uses the default `home_energy_control_*` entity IDs. If you rename an entity, adjust the corresponding dashboard reference. Open the official Pylontech, OCPP, or local heat pump integration for device controls and diagnostics.
