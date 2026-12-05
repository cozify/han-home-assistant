"""Select entities for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity

from .naming import CATEGORIES, NONE, NamingEntity, event_option, shared


async def async_setup_entry(hass, entry, async_add_entities):
    got = shared(hass, entry)
    if got is None:
        return
    rt, coordinator, info = got
    async_add_entities([
        EventSelect(coordinator, entry, rt, info, "nilm_pick", "Event To Name", "mdi:help-circle-outline"),
        CategorySelect(coordinator, entry, rt, info, "nilm_category", "Appliance Category", "mdi:shape-outline"),
    ])


class EventSelect(NamingEntity, SelectEntity):
    """The latest unknown events; picking one starts naming it."""

    def _events(self) -> list[dict]:
        return list(self._rt.stats.get("unknown_events") or [])

    @property
    def options(self) -> list[str]:
        return [NONE, *(event_option(ev) for ev in self._events())]

    @property
    def current_option(self) -> str:
        ev = self._rt.unknown_event(self._rt.naming.get("cycle_id"))
        return event_option(ev) if ev else NONE

    @property
    def extra_state_attributes(self):
        ev = self._rt.unknown_event(self._rt.naming.get("cycle_id"))
        return {"cycle_id": ev["id"] if ev else None, "suggestion": (ev or {}).get("suggestion")}

    async def async_select_option(self, option: str) -> None:
        if option == NONE:
            self._rt.async_pick(None)
            return
        for ev in self._events():
            if event_option(ev) == option:
                self._rt.async_pick(ev["id"])
                return


class CategorySelect(NamingEntity, SelectEntity):
    """The group of the appliance; it decides the icon."""

    _attr_options = CATEGORIES

    @property
    def current_option(self) -> str:
        cat = self._rt.naming.get("category") or "other"
        return cat if cat in CATEGORIES else "other"

    async def async_select_option(self, option: str) -> None:
        self._rt.async_set_naming(category=option)
