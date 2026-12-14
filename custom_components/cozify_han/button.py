"""Buttons for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .naming import NamingEntity, shared

# Actions change the shared appliance learning state: one at a time (nothing is sent to the HAN)
PARALLEL_UPDATES = 1


async def async_setup_entry(hass, entry, async_add_entities):
    got = shared(hass, entry)
    if got is None:
        return
    rt, coordinator, info = got
    async_add_entities([
        LabelButton(coordinator, entry, rt, info, "nilm_label", "Name Event", "mdi:tag-check"),
        IgnoreButton(coordinator, entry, rt, info, "nilm_ignore", "Ignore Event", "mdi:eye-off"),
        SkipButton(coordinator, entry, rt, info, "nilm_skip", "Skip Event", "mdi:skip-next"),
        EditButton(coordinator, entry, rt, info, "nilm_rename", "Rename Appliance", "mdi:rename", "rename"),
        EditButton(coordinator, entry, rt, info, "nilm_confirm", "Confirm Appliance", "mdi:check-decagram", "confirm"),
        EditButton(coordinator, entry, rt, info, "nilm_forget", "Remove Appliance", "mdi:delete-outline", "forget"),
        *(ChoiceButton(coordinator, entry, rt, info, f"nilm_choice_{i + 1}", f"Suggested Name {i + 1}", "mdi:tag", i)
          for i in range(3)),
    ])


class LabelButton(NamingEntity, ButtonEntity):
    async def async_press(self) -> None:
        await self._rt.async_label_picked()


class IgnoreButton(NamingEntity, ButtonEntity):
    async def async_press(self) -> None:
        await self._rt.async_ignore_picked()


class SkipButton(NamingEntity, ButtonEntity):
    """Not now: ask about the next event instead."""

    async def async_press(self) -> None:
        await self._rt.async_skip_picked()


class ChoiceButton(NamingEntity, ButtonEntity):
    """One of the names offered for the picked event; pressing it names the event."""

    def __init__(self, coordinator, entry, runtime, info, key, name, icon, index: int) -> None:
        super().__init__(coordinator, entry, runtime, info, key, name, icon)
        self._index = index

    async def async_press(self) -> None:
        await self._rt.async_choose(self._index)


class EditButton(NamingEntity, ButtonEntity):
    """Rename (or merge), confirm or remove the appliance picked for a change."""

    def __init__(self, coordinator, entry, runtime, info, key, name, icon, action: str) -> None:
        super().__init__(coordinator, entry, runtime, info, key, name, icon)
        self._action = action

    async def async_press(self) -> None:
        await self._rt.async_edit_apply(self._action)
