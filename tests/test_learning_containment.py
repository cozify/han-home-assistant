"""Appliance learning is experimental: it must never take the meter down, and it runs for one HAN."""
import os
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.dashboard import meters

from .conftest import HOST
from .test_appliance_learning import _setup

POWER_L1 = "sensor.cozify_han_power_import_l1"


async def test_a_failing_learning_start_leaves_the_meter_working(hass, mock_han, tmp_path):
    mock_han()
    with patch("custom_components.cozify_han.nilm_runtime.Store", side_effect=OSError("disk full")):
        entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    assert entry.state is ConfigEntryState.LOADED
    assert f"nilm_{entry.entry_id}" not in hass.data[DOMAIN]
    assert "learning_owner" not in hass.data[DOMAIN]
    assert hass.states.get(POWER_L1) is not None
    assert meters(hass)[0]["learning_elsewhere"] is False       # not "runs for another HAN" when it failed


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
    # the second HAN's dashboard offers no learning actions (they would reach the first HAN)
    learning = {m["entry_id"]: (m["learning"], m["learning_elsewhere"]) for m in meters(hass)}
    assert learning == {first.entry_id: (True, False), "second_entry": (False, True)}
    first_db = hass.data[DOMAIN][f"nilm_{first.entry_id}"].store.path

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
    # ... in a database of its own: the first HAN's learned appliances are left alone
    second_db = hass.data[DOMAIN]["nilm_second_entry"].store.path
    assert second_db != first_db and os.path.exists(first_db)


async def test_the_shared_database_of_development_builds_goes_to_the_first_learning_han(hass, mock_han, tmp_path):
    mock_han()
    legacy = tmp_path / ".storage" / f"{DOMAIN}_appliances.db"
    legacy.parent.mkdir(parents=True)
    import sqlite3
    sqlite3.connect(legacy).close()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    assert hass.data[DOMAIN][f"nilm_{entry.entry_id}"].store.path.endswith(f"{DOMAIN}_appliances_{entry.entry_id}.db")
    assert not legacy.exists()
