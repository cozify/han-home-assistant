"""Switches for the Settings tab of the dashboard: appliance learning, the advanced tabs and the live stream."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .const import DOMAIN
from .entity import CozifyBaseEntity


PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator, info = entry.runtime_data.coordinator, entry.runtime_data.device_info
    async_add_entities([
        OptionSwitch(coordinator, entry, info, "appliance_learning", "Appliance Learning", "mdi:brain"),
        OptionSwitch(coordinator, entry, info, "dashboard_advanced", "Advanced Dashboard", "mdi:tune-variant"),
        OptionSwitch(coordinator, entry, info, "prefer_sse", "Live Stream", "mdi:broadcast", default=True),
        *([LibrarySwitch(coordinator, entry, info, lib, "share", "Shared Library", "mdi:book-open-variant")]
          if (lib := hass.data.get(DOMAIN, {}).get("library")) else []),
    ])
    from homeassistant.helpers import entity_registry as er       # the old second switch is gone
    reg = er.async_get(hass)
    old = reg.async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_setting_use_library")
    if old:
        reg.async_remove(old)


class OptionSwitch(CozifyBaseEntity, SwitchEntity):
    """An on/off setting of the integration. Changing it reloads the integration once, like in Configure."""

    _attr_entity_registry_visible_default = False     # edited on the dashboard's Settings tab, not in the device view
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry, device_info_data, option: str, name: str, icon: str,
                 default: bool = False) -> None:
        super().__init__(coordinator, entry, device_info_data)
        self._option = option
        self._default = default
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_setting_{option}"
        self._attr_icon = icon

    @property
    def is_on(self) -> bool:
        return bool(self._entry.options.get(self._option, self._default))

    def _set(self, value: bool) -> None:
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, self._option: value})

    async def async_turn_on(self, **kwargs) -> None:
        self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        self._set(False)

    def _handle_coordinator_update(self) -> None:
        """Nothing here changes with the meter readings."""


class LibrarySwitch(CozifyBaseEntity, SwitchEntity):
    """Join the shared library: share my list and use what others share. Kept in the integration's own storage: no reload."""

    _attr_entity_registry_visible_default = False     # edited on the dashboard's Settings tab, not in the device view
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, entry, device_info_data, lib, pref: str, name: str, icon: str) -> None:
        super().__init__(coordinator, entry, device_info_data)
        self._lib, self._pref, self._entry_ref = lib, pref, entry
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_setting_{pref}"
        self._attr_icon = icon

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._lib.add_listener(self._refresh)
        self._rows: list = []
        if True:                            # the preview includes the usage summary, read from the learning store
            from homeassistant.helpers.event import async_call_later, async_track_time_interval
            self.async_on_remove(async_call_later(self.hass, 45, self._load_rows))
            self.async_on_remove(async_track_time_interval(self.hass, self._load_rows, timedelta(hours=1)))

    async def _load_rows(self, _now=None) -> None:
        from . import contribute
        rt = getattr(self._entry_ref.runtime_data, "nilm", None)
        if rt is not None:
            self._rows = await self.hass.async_add_executor_job(contribute.rows_of, rt)
            self._refresh()

    def _refresh(self) -> None:
        if self.hass is not None:
            self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        return self._lib.share

    @property
    def extra_state_attributes(self) -> dict:
        from . import contribute
        items = contribute.appliances(dict(self._entry_ref.options), self._rows)
        return {**self._lib.status(), "preview": contribute.preview(items), "count": len(items),
                "sending": contribute.may_send(self._lib), "receiver_set": bool(contribute.CONTRIBUTE_URL)}

    async def async_turn_on(self, **kwargs) -> None:
        self._lib.set_pref("share", True)
        self.hass.async_create_task(self._lib.async_pull())

    async def async_turn_off(self, **kwargs) -> None:
        self._lib.set_pref("share", False)

    def _handle_coordinator_update(self) -> None:
        """Nothing here changes with the meter readings."""
