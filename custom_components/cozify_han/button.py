"""Buttons for naming appliance events (see naming.py)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .naming import NamingEntity, shared


async def async_setup_entry(hass, entry, async_add_entities):
    got = shared(hass, entry)
    if got is None:
        return
    rt, coordinator, info = got
    async_add_entities([
        LabelButton(coordinator, entry, rt, info, "nilm_label", "Name Event", "mdi:tag-check"),
        IgnoreButton(coordinator, entry, rt, info, "nilm_ignore", "Ignore Event", "mdi:eye-off"),
        SkipButton(coordinator, entry, rt, info, "nilm_skip", "Skip Event", "mdi:skip-next"),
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
