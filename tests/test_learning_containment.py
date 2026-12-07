"""Appliance learning is experimental: it must never take the meter down, and it runs for one HAN."""
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cozify_han.const import DOMAIN

from .conftest import HOST
from .test_appliance_learning import _setup

POWER_L1 = "sensor.cozify_han_power_import_l1"


async def test_a_failing_learning_start_leaves_the_meter_working(hass, mock_han, tmp_path):
    mock_han()
    with patch("custom_components.cozify_han.nilm_runtime.Store", side_effect=OSError("disk full")):
        entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    assert entry.state is ConfigEntryState.LOADED
    assert f"nilm_{entry.entry_id}" not in hass.data[DOMAIN]
    assert "nilm_owner" not in hass.data[DOMAIN]
    assert hass.states.get(POWER_L1) is not None


async def test_learning_runs_for_one_han_at_a_time(hass, mock_han, tmp_path):
    mock_han()
    first = await _setup(hass, {"appliance_learning": True}, tmp_path)
    second = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={"appliance_learning": True},
                             entry_id="second_entry")
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert second.state is ConfigEntryState.LOADED
    assert f"nilm_{first.entry_id}" in hass.data[DOMAIN]
    assert "nilm_second_entry" not in hass.data[DOMAIN]

    # The owner does not change because the other HAN starts first (a restart, a reload)
    assert await hass.config_entries.async_unload(first.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(second.entry_id)
    await hass.async_block_till_done()
    assert "nilm_second_entry" not in hass.data[DOMAIN]
    # Only when the first HAN no longer learns does the second one
    hass.config_entries.async_update_entry(first, options={"appliance_learning": False})
    assert await hass.config_entries.async_reload(second.entry_id)
    await hass.async_block_till_done()
    assert "nilm_second_entry" in hass.data[DOMAIN]
