# Home Energy Control dashboard

**Overview** shows live site power, battery dispatch, EV charging and heat pump demand. **Battery & prices** shows the rolling tariff and battery plan. **EV charging** shows the charging budget, departure hour, Webasto current limit, and selected tariff windows. **Heat pump** shows electrical input, training history, and forecast demand. **Settings** includes Shelly phase readings and site configuration.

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

Restart Home Assistant after changing the dashboard configuration. The packaged YAML follows integration updates. For a dashboard imported in storage mode, reimport the YAML when upgrading and set its URL to `home-energy-control`. The Energy card uses your Home Assistant Energy settings and shows cumulative energy today. The live power tiles show instantaneous readings.

The dashboard uses the default `home_energy_control_*` entity IDs. If you rename an entity, adjust the corresponding dashboard reference. Open the official Pylontech, OCPP, or local heat pump integration for device controls and diagnostics.
