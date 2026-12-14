"""Text entity for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.text import TextEntity

from .naming import TYPES, NamingEntity, shared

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
        NameDetailText(coordinator, entry, rt, info, "nilm_make", "Event Make", "mdi:factory", "make"),
        NameDetailText(coordinator, entry, rt, info, "nilm_model", "Event Model", "mdi:tag-outline", "model"),
        NameDetailText(coordinator, entry, rt, info, "nilm_type_custom", "Event Other Type", "mdi:shape-plus-outline", "type"),
        EditDetailText(coordinator, entry, rt, info, "nilm_edit_type_custom", "Appliance Other Type", "mdi:shape-plus-outline", "type"),
        EditDetailText(coordinator, entry, rt, info, "nilm_edit_make", "Appliance Make", "mdi:factory", "make"),
        EditDetailText(coordinator, entry, rt, info, "nilm_edit_model", "Appliance Model", "mdi:tag-outline", "model"),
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
        """Every appliance can be renamed once it is picked."""
        return super().available and bool(self._rt.editing.get("name"))

    @property
    def native_value(self) -> str:
        return self._rt.editing.get("new") or self._rt.editing.get("name") or ""

    async def async_set_value(self, value: str) -> None:
        self._rt.async_edit(new=value.strip())


class EditDetailText(NamingEntity, TextEntity):
    """Make or model of the appliance picked for a change; filled in with what is known."""

    _attr_native_max = 60

    def __init__(self, coordinator, entry, runtime, device_info_data, key, name, icon, field):
        super().__init__(coordinator, entry, runtime, device_info_data, key, name, icon)
        self._field = field

    @property
    def available(self) -> bool:
        return super().available and bool(self._rt.editing.get("name"))

    @property
    def native_value(self) -> str:
        value = self._rt.editing.get(self._field) or ""
        return "" if self._field == "type" and value in TYPES else value

    async def async_set_value(self, value: str) -> None:
        value = value.strip()
        self._rt.async_edit(**{self._field: (value or "other") if self._field == "type" else value})


class NameDetailText(EditDetailText):
    """Make or model typed while naming an event (optional)."""

    @property
    def available(self) -> bool:
        return NamingEntity.available.fget(self)

    @property
    def native_value(self) -> str:
        value = self._rt.naming.get(self._field) or ""
        return "" if self._field == "type" and value in TYPES else value

    async def async_set_value(self, value: str) -> None:
        value = value.strip()
        self._rt.async_set_naming(**{self._field: (value or "other") if self._field == "type" else value})
