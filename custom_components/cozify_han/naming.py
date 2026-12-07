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

from .entity import CozifyBaseEntity

NONE = "–"   # nothing picked; shown instead of "unknown"
CATEGORIES = ["other", "heating", "sauna", "kitchen", "laundry", "cooling", "water", "ev"]

# What kind of appliance it is: the most common household appliances (type -> the group that decides
# the icon). A type that is not in the list is typed in, and is kept as written.
from .appliance_types import KIND_TYPE, TYPE_KEYS, TYPE_KIND, TYPES  # noqa: F401
_TYPE_WORDS = {
    "washing_machine": ("tvättmaskin", "pesukone", "washing machine", "washer"),
    "tumble_dryer": ("torktumlare", "kuivausrumpu", "tumble", "dryer"),
    "dishwasher": ("diskmaskin", "astianpesu", "dishwasher"), "oven": ("ugn", "uuni", "oven"),
    "hob": ("spis", "häll", "liesi", "keittotaso", "hob", "cooktop"), "microwave_oven": ("mikro", "microwave"),
    "refrigerator": ("kylskåp", "jääkaappi", "fridge", "refrigerator"), "freezer": ("frys", "pakastin", "freezer"),
    "coffee_machine": ("kaffe", "kahvi", "coffee"), "kettle": ("vattenkokare", "vedenkeitin", "kettle"),
    "toaster": ("brödrost", "leivänpaahdin", "toaster"), "sauna_heater": ("bastu", "kiuas", "sauna"),
    "ev_charger": ("laddbox", "wallbox", "elbil", "latausasema", "charger"),
    "air_heat_pump": ("luftvärmepump", "ilmalämpöpumppu", "heat pump", "värmepump"),
    "water_heater": ("varmvatten", "lämminvesi", "water heater", "boiler"),
    "floor_heating": ("golvvärme", "lattialämmitys", "floor heating"),
    "electric_heater": ("element", "patteri", "radiator", "heater"), "tv": ("tv", "televis"),
    "computer": ("dator", "tietokone", "computer", "pc"), "vacuum_cleaner": ("dammsug", "imuri", "vacuum"),
}


def guess_type(name: str) -> str:
    """A likely type from the name the user gave ("Torktumlaren" -> tumble_dryer), or "other"."""
    text = (name or "").lower()
    return next((t for t, words in _TYPE_WORDS.items() if any(w in text for w in words)), "other")


def category_of_type(kind: str | None, name: str = "") -> str:
    """The icon group of a type; a typed type is read like a name."""
    if kind in TYPES and kind != "other":
        return TYPES[kind]
    if kind and kind != "other":
        from .nilm.categories import guess_category
        return guess_category(kind)
    return "other"


def event_option(ev: dict) -> str:
    """One unknown event as a short, language-neutral line: '#42 5.12. 08:12, 2.1 kW'."""
    start = dt_util.as_local(dt_util.utc_from_timestamp(ev["start"]))
    return f"#{ev['id']} {start.day}.{start.month}. {start:%H:%M}, {ev['power_w'] / 1000:.1f} kW"


def shared(hass, entry):
    """Runtime and coordinator for the entry, or None when appliance learning is off."""
    han = entry.runtime_data
    if han.nilm is None:
        return None
    return han.nilm, han.coordinator, han.device_info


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
