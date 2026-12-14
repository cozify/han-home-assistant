"""Optional help from the user's own AI Task (a Home Assistant AI service).

Off unless the user picks an AI Task entity. When it is on, the words the user wrote about an
appliance (its name, brand and model, and the free text) are sent to that service, and it answers
with what kind of appliance it is, when it is used and how long it runs. The answer is checked
here and only fills what the built-in word list did not understand; it never overrides it. If the
service fails or answers badly, nothing changes. Nothing else leaves Home Assistant: no readings,
no names of rooms, no addresses.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from .describe import _words

_LOGGER = logging.getLogger(__name__)

AI_TASK = True                      # the optional AI Task help; off unless the user picks an AI Task entity
AI_ENTITY = "ai_task_entity"        # option: an ai_task.* entity id, empty = off
TIMEOUT_S = 40
MAX_TEXT = 600


def _instructions(name: str, model: str, text: str) -> str:
    return (
        "A household electricity appliance is described by its owner. Answer only from what is written; "
        "if something is not written, leave it out. Never guess a brand or a model.\n"
        f"Name: {name[:80]}\nBrand and model: {model[:80]}\nDescription: {text[:MAX_TEXT]}")


def _structure() -> dict:
    kinds = list((_words().get("kinds") or {}))
    return {
        "kind": {"description": "The kind of appliance, one of the listed ones; leave out if none fits.",
                 "required": False, "selector": {"select": {"options": kinds}}},
        "when": {"description": "When it is mostly used: night or day; leave out if not written.",
                 "required": False, "selector": {"select": {"options": ["night", "day"]}}},
        "minutes_min": {"description": "Shortest run in minutes, if written.", "required": False,
                        "selector": {"number": {"min": 1, "max": 1440}}},
        "minutes_max": {"description": "Longest run in minutes, if written.", "required": False,
                        "selector": {"number": {"min": 1, "max": 1440}}},
    }


def clean(data: Any) -> dict:
    """Keep only what is valid: a known kind, night or day, and a sane time span in minutes."""
    out: dict = {}
    if not isinstance(data, dict):
        return out
    if data.get("kind") in (_words().get("kinds") or {}):
        out["kind"] = data["kind"]
    if data.get("when") in ("night", "day"):
        out["when"] = data["when"]
    try:
        lo, hi = float(data.get("minutes_min")), float(data.get("minutes_max") or data.get("minutes_min"))
    except (TypeError, ValueError):
        return out
    if 1 <= lo <= hi <= 1440:
        out["minutes"] = [lo, hi]
    return out


async def async_understand(hass, entity_id: str | None, name: str, model: str, text: str) -> dict:
    """What the AI Task made of the description, checked; {} when off, failed or nothing useful."""
    if not entity_id or not (text or model):
        return {}
    try:
        async with asyncio.timeout(TIMEOUT_S):
            result = await hass.services.async_call(
                "ai_task", "generate_data",
                {"entity_id": entity_id, "task_name": "Cozify HAN appliance",
                 "instructions": _instructions(name or "", model or "", text or ""), "structure": _structure()},
                blocking=True, return_response=True)
    except Exception as err:        # a service that is missing, slow or wrong must never break the flow
        _LOGGER.debug("AI Task did not answer: %s", err)
        return {}
    return clean((result or {}).get("data"))
