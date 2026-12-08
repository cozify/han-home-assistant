"""Diagnostics: what the HAN and the integration report, with nothing that says who or where the user is."""
from __future__ import annotations

import json
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .report import _PRIVATE, _options, _sensors, scrub


def _private_keys(value: Any) -> set[str]:
    """Every key in the HAN's answers that names the user, the device or the network."""
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, inner in value.items():
            low = str(key).lower()
            if any(p in low for p in _PRIVATE) or low.endswith("ip"):
                keys.add(key)
            keys |= _private_keys(inner)
    elif isinstance(value, list):
        for inner in value:
            keys |= _private_keys(inner)
    return keys


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    integration = await async_get_integration(hass, DOMAIN)
    han = getattr(entry, "runtime_data", None)
    data = (han.coordinator.data if han is not None else None) or {}
    device = {key: data.get(key) for key in ("status", "config", "meter_id", "realtime") if data.get(key)}
    out = {
        "integration": {"version": str(integration.version)},
        "entry": {"version": entry.version, "minor_version": entry.minor_version, "state": str(entry.state),
                  "options": _options(entry.options)},
        "device": async_redact_data(device, _private_keys(device)),
        "sensors": _sensors(hass, entry),
        "last_update_success": han.coordinator.last_update_success if han is not None else None,
        "issues": sorted(i.translation_key or i.issue_id for (domain, _), i in ir.async_get(hass).issues.items()
                         if domain == DOMAIN and i.active),
    }
    # what is left in values (an address inside a text, a serial in a message) is masked as in the problem report
    return json.loads(scrub(json.dumps(out, ensure_ascii=False, default=str), free=True))
