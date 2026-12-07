"""Two switches for the Settings tab of the dashboard: appliance learning and the advanced tabs."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .sensor import CozifyBaseEntity


async def async_setup_entry(hass, entry, async_add_entities):
    pair = hass.data.get(DOMAIN, {}).get(f"coordinator_{entry.entry_id}")
    if pair is None:
        return
    coordinator, info = pair
    async_add_entities([
        OptionSwitch(coordinator, entry, info, "appliance_learning", "Appliance Learning", "mdi:brain"),
        OptionSwitch(coordinator, entry, info, "dashboard_advanced", "Advanced Dashboard", "mdi:tune-variant"),
    ])


class OptionSwitch(CozifyBaseEntity, SwitchEntity):
    """An on/off setting of the integration. Changing it reloads the integration once, like in Configure."""

    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry, device_info_data, option: str, name: str, icon: str) -> None:
        super().__init__(coordinator, entry, device_info_data)
        self._option = option
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_setting_{option}"
        self._attr_icon = icon

    @property
    def is_on(self) -> bool:
        return bool(self._entry.options.get(self._option))

    def _set(self, value: bool) -> None:
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, self._option: value})

    async def async_turn_on(self, **kwargs) -> None:
        self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        self._set(False)

    def _handle_coordinator_update(self) -> None:
        """Nothing here changes with the meter readings."""
