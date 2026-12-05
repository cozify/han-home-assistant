"""Text entity for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.text import TextEntity

from .naming import NamingEntity, shared


async def async_setup_entry(hass, entry, async_add_entities):
    got = shared(hass, entry)
    if got is None:
        return
    rt, coordinator, info = got
    async_add_entities([ApplianceNameText(coordinator, entry, rt, info, "nilm_name",
                                          "Appliance Name", "mdi:tag-text")])


class ApplianceNameText(NamingEntity, TextEntity):
    """The name to give the picked event. Use the same name for the same appliance."""

    _attr_native_max = 40

    @property
    def native_value(self) -> str:
        return self._rt.naming.get("name") or ""

    async def async_set_value(self, value: str) -> None:
        self._rt.async_set_naming(name=value.strip())
