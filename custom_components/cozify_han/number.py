"""Number settings for the Settings tab of the dashboard: update interval and the price extras.

Each one writes the same option as Configure does, so the two always agree.
"""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .pricing import DEFAULTS
from .entity import CozifyBaseEntity

# option, name, icon, min, max, step, unit ("" = the currency per month), default
SETTINGS = [
    ("update_interval", "Update Interval", "mdi:timer-outline", 5, 60, 1, "s", 10),
    ("price_margin", "Price Margin", "mdi:cash-plus", 0, 20, 0.1, "c/kWh", DEFAULTS["price_margin"]),
    ("electricity_tax", "Electricity Tax", "mdi:bank-outline", 0, 10, 0.01, "c/kWh", DEFAULTS["electricity_tax"]),
    ("fee_energy_month", "Energy Monthly Fee", "mdi:calendar-month", 0, 30, 0.1, "", DEFAULTS["fee_energy_month"]),
    ("fee_transfer_month", "Transfer Monthly Fee", "mdi:calendar-month-outline", 0, 60, 0.1, "", DEFAULTS["fee_transfer_month"]),
]


PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator, info = entry.runtime_data.coordinator, entry.runtime_data.device_info
    async_add_entities([OptionNumber(coordinator, entry, info, hass.config.currency, *row) for row in SETTINGS])
    from .alarm_entities import alarm_numbers, async_alarm_runtime
    async_add_entities(alarm_numbers(coordinator, entry, info, await async_alarm_runtime(hass, entry, coordinator)))


class OptionNumber(CozifyBaseEntity, NumberEntity):
    """A number setting of the integration. Changing it reloads the integration once, like in Configure."""

    _attr_entity_registry_visible_default = False     # edited on the dashboard's Settings tab, not in the device view
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, entry, device_info_data, currency, option, name, icon, low, high, step, unit,
                 default) -> None:
        super().__init__(coordinator, entry, device_info_data)
        self._option, self._default = option, default
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_setting_{option}"
        self._attr_icon = icon
        self._attr_native_min_value, self._attr_native_max_value, self._attr_native_step = low, high, step
        self._attr_native_unit_of_measurement = unit or f"{currency}/month"

    @property
    def native_value(self) -> float:
        try:
            return float(str(self._entry.options.get(self._option, self._default)).replace(",", "."))
        except ValueError:
            return float(self._default)

    async def async_set_native_value(self, value: float) -> None:
        stored = int(value) if self._option == "update_interval" else round(float(value), 2)
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, self._option: stored})

    def _handle_coordinator_update(self) -> None:
        """Nothing here changes with the meter readings."""
