"""Unloading an entry stops what it started; a reload brings everything back."""
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm_runtime import OWNER
from custom_components.cozify_han.stream import HanStream

from .common import MockConfigEntry
from .conftest import HOST

POWER_L1 = "sensor.cozify_han_power_import_l1"
SOURCE = "sensor.cozify_han_data_source"


async def _setup(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True, "prefer_sse": True}, entry_id="unload_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_unload_stops_learning_and_the_stream_and_reload_restores_them(hass, mock_han, tmp_path):
    mock_han()
    stopped = []
    original = HanStream.stop

    def stop(self):
        stopped.append(self)
        original(self)

    with patch.object(HanStream, "stop", stop):
        entry = await _setup(hass, tmp_path)
    han = entry.runtime_data
    rt = han.nilm
    assert rt is not None and hass.data[DOMAIN][OWNER] == entry.entry_id
    assert hass.states.get(SOURCE) is not None

    assert stopped == []
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert han.nilm is None
    assert OWNER not in hass.data[DOMAIN]                       # another HAN may take learning over
    assert not _usable(rt.store.db)                              # the learning database is closed
    assert hass.states.get(POWER_L1).state == "unavailable"
    assert len(stopped) == 1 and stopped[0].status == "stopped"  # the live stream ended with the entry

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.nilm is not None and entry.runtime_data.nilm is not rt
    assert hass.states.get(POWER_L1).state not in ("unavailable", "unknown")


# the platforms stay loaded in this test, so the Settings tab's switch keeps its own refresh timer
@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_learning_keeps_running_when_the_platforms_refuse_to_unload(hass, mock_han, tmp_path, expected_lingering_timers):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    with patch.object(hass.config_entries, "async_unload_platforms", AsyncMock(return_value=False)):
        assert not await hass.config_entries.async_unload(entry.entry_id)
    assert entry.runtime_data.nilm is rt and hass.data[DOMAIN][OWNER] == entry.entry_id
    # the entry cannot be unloaded after a failed unload: stop what runs, so no timer is left behind
    await entry.runtime_data.coordinator.async_shutdown()
    await rt.async_stop()
    await hass.async_block_till_done()


def _usable(db) -> bool:
    try:
        db.execute("SELECT 1")
    except Exception:  # noqa: BLE001 - sqlite3.ProgrammingError on a closed database
        return False
    return True
