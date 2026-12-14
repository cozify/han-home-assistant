"""A ready-made dashboard: a strategy served by the integration itself.

The JavaScript strategy (frontend/cozify-han-strategy.js) is loaded on every
page, so from Home Assistant 2026.5 "Cozify HAN" is offered in the new
dashboard dialog under Community dashboards. On older versions it can be used
with `strategy: {type: custom:cozify-han}`.

The strategy asks this websocket command which entities belong to which meter,
so it works whatever the entities have been renamed to.
"""
from __future__ import annotations

from pathlib import Path

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration

from .report import PROBLEM_REPORT
from .pricing import FLAT, Pricing
from .household import answered as household_answered
from .coordinator import nilm_for
from .const import DEFAULT_PREFER_SSE, DOMAIN

URL_BASE = f"/{DOMAIN}"
JS_FILE = "cozify-han-strategy.js"
WS_TYPE = f"{DOMAIN}/dashboard"
_DONE = f"{DOMAIN}_dashboard_ready"


async def async_setup_dashboard(hass: HomeAssistant) -> None:
    """Serve the strategy and register the websocket command, once."""
    if hass.data.get(_DONE):
        return
    hass.data[_DONE] = True
    websocket_api.async_register_command(hass, ws_dashboard)
    await hass.async_add_executor_job(_seed_names)      # read the file off the event loop
    if "frontend" not in hass.config.components or getattr(hass, "http", None) is None:
        return  # no user interface (tests, or a headless install)
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    integration = await async_get_integration(hass, DOMAIN)
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL_BASE, str(folder), cache_headers=False)])
    # The version in the URL makes browsers fetch the new file after an update.
    add_extra_js_url(hass, f"{URL_BASE}/{JS_FILE}?v={integration.version}")


def _seed_names() -> list[dict]:
    """The starter library's appliance names in every language, so the dashboard can show its own."""
    global _SEED
    if _SEED is None:
        import json
        data = json.loads((Path(__file__).parent / "nilm" / "library" / "seed.json").read_text(encoding="utf-8"))
        _SEED = [s["names"] for s in data["signatures"] if s.get("names")]
    return _SEED


_SEED: list[dict] | None = None


def meters(hass: HomeAssistant) -> list[dict]:
    """Each Cozify HAN and its entities, keyed by what they are rather than their names."""
    reg = er.async_get(hass)
    out = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        prefix = f"{entry.entry_id}_"
        ents: dict[str, str] = {}
        appliances: list[str] = []
        for e in er.async_entries_for_config_entry(reg, entry.entry_id):
            if e.disabled_by is not None or not (e.unique_id or "").startswith(prefix):
                continue
            key = e.unique_id[len(prefix):]
            if key.startswith("appliance_"):
                state = hass.states.get(e.entity_id)
                if state is None or state.state != "unavailable":    # an appliance that is no longer found
                    appliances.append(e.entity_id)
            else:
                ents[key] = e.entity_id
        options = entry.options
        pricing = Pricing.from_options(options)
        out.append({
            "entry_id": entry.entry_id,
            "title": entry.title,
            "host": entry.data.get("host"),
            "loaded": entry.state is ConfigEntryState.LOADED,
            # running, not just switched on: with several HANs only one learns, and the others'
            # dashboards must not offer actions that would reach that one
            "learning": nilm_for(entry) is not None,
            "learning_elsewhere": bool(options.get("appliance_learning"))
            and hass.data.get(DOMAIN, {}).get("learning_owner") not in (None, entry.entry_id),
            "advanced": bool(options.get("dashboard_advanced")),
            "test": bool(options.get("test_device")),
            "report": PROBLEM_REPORT,
            "setup": bool(options.get("setup_done") or options.get("test_device") or household_answered(options)),     # a device on the bench: not shown as a house
            "sse": bool(options.get("prefer_sse", DEFAULT_PREFER_SSE)),
            "pricing": {"configured": pricing.configured, "tariffs": pricing.transfer_type != FLAT,
                        "low": pricing.price_low, "high": pricing.price_high, "cheap_hours": pricing.cheap_hours},
            "entities": ents,
            "appliances": sorted(appliances),
            "seed_names": _seed_names(),
        })
    return out


@callback
@websocket_api.websocket_command({vol.Required("type"): WS_TYPE})
def ws_dashboard(hass, connection, msg) -> None:
    connection.send_result(msg["id"], {"meters": meters(hass)})
