"""Naming appliance events from a dashboard, without scripts or developer tools.

Four entities work together (appliance learning must be on):
  select  "Event to name"  - the latest unknown events, newest first
  text    "Appliance name" - filled in with the suggestion, if there is one
  select  "Category"       - decides the icon of the appliance
  button  "Name event" / "Ignore event"
"""
from __future__ import annotations

from homeassistant.core import callback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .sensor import CozifyBaseEntity

NONE = "–"   # nothing picked; shown instead of "unknown"
CATEGORIES = ["other", "heating", "sauna", "kitchen", "laundry", "cooling", "water", "ev"]


def event_option(ev: dict) -> str:
    """One unknown event as a short, language-neutral line: '#42 5.12. 08:12, 2.1 kW'."""
    start = dt_util.as_local(dt_util.utc_from_timestamp(ev["start"]))
    return f"#{ev['id']} {start.day}.{start.month}. {start:%H:%M}, {ev['power_w'] / 1000:.1f} kW"


def shared(hass, entry):
    """Runtime and coordinator for the entry, or None when appliance learning is off."""
    data = hass.data.get(DOMAIN, {})
    rt = data.get(f"nilm_{entry.entry_id}")
    pair = data.get(f"coordinator_{entry.entry_id}")
    if rt is None or pair is None:
        return None
    return rt, pair[0], pair[1]


class NamingEntity(CozifyBaseEntity):
    """Common base: refreshed with the background statistics and when naming changes."""

    _attr_should_poll = False
    is_status = True
    is_naming = True

    def __init__(self, coordinator, entry, runtime, device_info_data, key: str, name: str, icon: str):
        super().__init__(coordinator, entry, device_info_data)
        self._rt = runtime
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_icon = icon

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._rt.listeners.append(self)

    async def async_will_remove_from_hass(self) -> None:
        if self in self._rt.listeners:
            self._rt.listeners.remove(self)
        await super().async_will_remove_from_hass()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Nothing here changes with the meter readings."""
