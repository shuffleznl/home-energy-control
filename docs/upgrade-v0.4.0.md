# Upgrade to Home Energy Control v0.4.0

The new Home Assistant domain is `home_energy_control`. Home Assistant keeps the previous `h3x_predictive_dispatch` entry until you remove it. The new setup flow copies its data and options after it has been disabled.

1. Make a Home Assistant backup. Finish any EV charging session. Switch off **Smart EV charging** and **Automatic control** on the previous dashboard, confirm the battery reference is idle, then disable the previous integration entry in **Settings → Devices & services**. Keep the disabled entry for import.
2. Install v0.4.0 from `shuffleznl/home-energy-control` in Marketplace or HACS. Confirm that the install contains `custom_components/home_energy_control`. For a manual install, copy that directory into your Home Assistant `custom_components` folder.
3. If you use a YAML dashboard, replace the previous dashboard key and filename in `configuration.yaml` before restarting. For a storage-mode dashboard, import the new YAML and set the new URL. Update custom dashboards, automations, templates, and bookmarks that use the old namespace. [Dashboard setup](../dashboards/README.md).
4. Restart Home Assistant. Add **Home Energy Control** under **Settings → Devices & services** and confirm **Import previous settings**. Check the original Pylontech, Shelly, OCPP, weather, and local heat pump bindings in the new integration. Confirm the price plan, phase readings, and forecast are populated.
5. Enable automatic battery and EV control individually after verifying the new dashboard and limits. Remove the disabled predecessor when you have verified the new setup. If your installer left the old component directory behind, remove it separately after successful import and validation.

New optimizer entities use the `home_energy_control_*` prefix. Recorder history for previous optimizer entity IDs stays under those IDs. Native device entity IDs and their Recorder history carry forward. The new entry starts its own maintenance-charge timing, forecast cache, and EV session accounting.
