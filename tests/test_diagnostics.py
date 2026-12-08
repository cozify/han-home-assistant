"""Diagnostics carry the HAN's state and nothing that identifies the user, the device or the network."""
import json

from custom_components.cozify_han.diagnostics import async_get_config_entry_diagnostics

from .conftest import CONFIG, HAN_INFO, HOST
from .test_appliance_learning import _setup


async def test_diagnostics_hide_everything_private(hass, mock_han):
    mock_han()
    entry = await _setup(hass, {"house_name": "Villa Hemlig"})
    out = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(out, ensure_ascii=False)
    assert out["entry"]["minor_version"] == entry.minor_version and out["last_update_success"] is True
    assert out["device"]["status"] and out["sensors"]
    private = {HOST, "Villa Hemlig", HAN_INFO["uuid"]}
    for src in (HAN_INFO, CONFIG):
        for key, value in src.items():
            if any(w in key.lower() for w in ("mac", "serial", "ssid", "host", "uuid", "name")) \
                    and isinstance(value, str) and len(value) > 3:
                private.add(value)
    for value in private:
        assert value not in text, value
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
