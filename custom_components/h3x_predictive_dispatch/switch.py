"""Switch controls for Pylontech H3X energy arbitrage."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_BLOCK_DISCHARGE_WHILE_EV_CHARGING,
    CONF_CONTROL_ENABLED,
    CONF_DUTCH_TARIFF_ENABLED,
    CONF_EV_CONTROL_ENABLED,
    CONF_HEAT_PUMP_FORECAST_ENABLED,
    CONF_PERIODIC_FULL_CHARGE_ENABLED,
    CONF_SOLAR_INPUT_ENABLED,
    DASHBOARD_ENTITY_OBJECT_IDS,
    DOMAIN,
    NAME,
)
from .coordinator import H3XPredictiveDispatchCoordinator


@dataclass(frozen=True, kw_only=True)
class H3XPredictiveDispatchSwitchDescription(SwitchEntityDescription):
    """Describe an arbitrage switch control."""

    option_key: str


SWITCHES: tuple[H3XPredictiveDispatchSwitchDescription, ...] = (
    H3XPredictiveDispatchSwitchDescription(
        key="control_enabled",
        translation_key="control_enabled",
        name="Automatic control",
        icon="mdi:auto-mode",
        option_key=CONF_CONTROL_ENABLED,
    ),
    H3XPredictiveDispatchSwitchDescription(
        key="dutch_tariff_enabled",
        translation_key="dutch_tariff_enabled",
        name="Dutch retail tariff",
        icon="mdi:currency-eur",
        option_key=CONF_DUTCH_TARIFF_ENABLED,
    ),
    H3XPredictiveDispatchSwitchDescription(
        key="periodic_full_charge_enabled",
        translation_key="periodic_full_charge_enabled",
        name="Periodic full charge",
        icon="mdi:battery-sync",
        option_key=CONF_PERIODIC_FULL_CHARGE_ENABLED,
    ),
    H3XPredictiveDispatchSwitchDescription(
        key="ev_discharge_block",
        translation_key="ev_discharge_block",
        name="Block battery discharge while EV charging",
        icon="mdi:battery-lock",
        option_key=CONF_BLOCK_DISCHARGE_WHILE_EV_CHARGING,
    ),
    H3XPredictiveDispatchSwitchDescription(
        key="solar_input_enabled",
        translation_key="solar_input_enabled",
        name="Solar input",
        icon="mdi:solar-power",
        option_key=CONF_SOLAR_INPUT_ENABLED,
    ),
    H3XPredictiveDispatchSwitchDescription(
        key="heat_pump_forecast_enabled",
        translation_key="heat_pump_forecast_enabled",
        name="Heat pump forecast",
        icon="mdi:heat-pump",
        option_key=CONF_HEAT_PUMP_FORECAST_ENABLED,
    ),
    H3XPredictiveDispatchSwitchDescription(
        key="ev_control_enabled",
        translation_key="ev_control_enabled",
        name="Smart EV charging",
        icon="mdi:ev-station",
        option_key=CONF_EV_CONTROL_ENABLED,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up switch controls from a config entry."""
    coordinator: H3XPredictiveDispatchCoordinator = entry.runtime_data
    async_add_entities(
        H3XPredictiveDispatchSwitch(coordinator, entry, description)
        for description in SWITCHES
    )


class H3XPredictiveDispatchSwitch(CoordinatorEntity[H3XPredictiveDispatchCoordinator], SwitchEntity):
    """A runtime switch control for the arbitrage optimizer."""

    entity_description: H3XPredictiveDispatchSwitchDescription
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: H3XPredictiveDispatchCoordinator,
        entry: ConfigEntry,
        description: H3XPredictiveDispatchSwitchDescription,
    ) -> None:
        """Initialize the switch control."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        contract_key = f"switch.{description.key}"
        if object_id := DASHBOARD_ENTITY_OBJECT_IDS.get(contract_key):
            self.entity_id = f"switch.{object_id}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": NAME,
            "manufacturer": "Local",
            "model": "Predictive Energy Optimizer",
        }

    @property
    def is_on(self) -> bool:
        """Return whether the option is enabled."""
        return bool(self.coordinator._option(self.entity_description.option_key))

    async def async_turn_on(self, **kwargs: object) -> None:
        """Enable the option."""
        await self.coordinator.async_set_option(self.entity_description.option_key, True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: object) -> None:
        """Disable the option."""
        await self.coordinator.async_set_option(self.entity_description.option_key, False)
        self.async_write_ha_state()
