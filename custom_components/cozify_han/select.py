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
        EditSelect(coordinator, entry, rt, info, "nilm_edit", "Appliance To Change", "mdi:pencil"),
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
        ev = ev or {}
        return {"cycle_id": ev.get("id"), "suggestion": ev.get("suggestion"), "choices": ev.get("choices") or [],
                "similar": ev.get("similar"), "start": ev.get("start"), "end": ev.get("end"),
                "power_w": ev.get("power_w"), "phases": ev.get("phases"),
                "waiting": max(0, len(self._events()) - 1) if ev else 0}

    async def async_select_option(self, option: str) -> None:
        if option == NONE:
            self._rt.async_pick(None)
            return
        for ev in self._events():
            if event_option(ev) == option:
                self._rt.async_pick(ev["id"])
                return


class EditSelect(NamingEntity, SelectEntity):
    """The appliance to rename, merge, confirm or remove."""

    @property
    def options(self) -> list[str]:
        measured = set(self._rt.metered_appliances())
        return [NONE, *sorted(n for n in self._rt.appliances() if n not in measured)]

    @property
    def current_option(self) -> str:
        name = self._rt.editing.get("name")
        return name if name in self._rt.appliances() else NONE

    @property
    def extra_state_attributes(self):
        name = self._rt.editing.get("name")
        return {"source": self._rt.source(name) if name in self._rt.appliances() else None}

    async def async_select_option(self, option: str) -> None:
        self._rt.async_edit(name=None if option == NONE else option, new="")


class CategorySelect(NamingEntity, SelectEntity):
    """The group of the appliance; it decides the icon."""

    _attr_options = CATEGORIES

    @property
    def current_option(self) -> str:
        cat = self._rt.naming.get("category") or "other"
        return cat if cat in CATEGORIES else "other"

    async def async_select_option(self, option: str) -> None:
        self._rt.async_set_naming(category=option)
