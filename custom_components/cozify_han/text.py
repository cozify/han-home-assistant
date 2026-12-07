"""Text entity for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.text import TextEntity

from .naming import NamingEntity, shared

# Actions change the shared appliance learning state: one at a time (nothing is sent to the HAN)
PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    got = shared(hass, entry)
    if got is None:
        return
    rt, coordinator, info = got
    async_add_entities([
        ApplianceNameText(coordinator, entry, rt, info, "nilm_name", "Appliance Name", "mdi:tag-text"),
        NewNameText(coordinator, entry, rt, info, "nilm_edit_name", "New Appliance Name", "mdi:rename"),
    ])


class ApplianceNameText(NamingEntity, TextEntity):
    """The name to give the picked event. Use the same name for the same appliance."""

    _attr_native_max = 40

    @property
    def native_value(self) -> str:
        return self._rt.naming.get("name") or ""

    async def async_set_value(self, value: str) -> None:
        self._rt.async_set_naming(name=value.strip())


class NewNameText(NamingEntity, TextEntity):
    """The new name of the appliance picked for a change; an existing name merges the two."""

    _attr_native_max = 40

    @property
    def available(self) -> bool:
        """Everything can be renamed but an appliance seen in its own temperature (it has the sensor's name)."""
        name = self._rt.editing.get("name")
        return super().available and (not name or self._rt.source(name) != "derived")

    @property
    def native_value(self) -> str:
        return self._rt.editing.get("new") or ""

    async def async_set_value(self, value: str) -> None:
        self._rt.async_edit(new=value.strip())
