"""The HAN going away and coming back is logged once each way, never on every failed poll."""
import logging
from datetime import timedelta
from unittest.mock import patch

import aiohttp
from homeassistant.const import CONF_HOST
from homeassistant.util import dt as dt_util

from custom_components.cozify_han import coordinator as coordinator_mod
from custom_components.cozify_han.const import DOMAIN

from .common import MockConfigEntry, async_fire_time_changed
from .conftest import HOST, METER

POWER_L1 = "sensor.cozify_han_power_import_l1"


async def _setup(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={"prefer_sse": False},
                            entry_id="unavailable_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


class Clock:
    """Steps the coordinator's monotonic clock and Home Assistant's time together."""

    def __init__(self, hass):
        self.hass = hass
        self.mono = 1000.0
        self.wall = dt_util.utcnow()

    async def poll(self, seconds=6):
        self.mono += seconds
        self.wall += timedelta(seconds=seconds)
        with patch.object(coordinator_mod, "monotonic", return_value=self.mono):
            async_fire_time_changed(self.hass, self.wall)
            await self.hass.async_block_till_done()


def _meter_down(mock):
    mock.clear_requests()
    mock.get(f"http://{HOST}/meter", exc=aiohttp.ClientError("connection refused"))


def _meter_up(mock, mock_han):
    mock_han()


def _records(caplog):
    """What the integration (and its coordinator, which logs under the same logger) logged above debug."""
    return [r for r in caplog.records
            if r.name.startswith("custom_components.cozify_han") and r.levelno > logging.DEBUG]


async def test_an_outage_is_logged_once_and_the_recovery_once(hass, mock_han, caplog):
    mock = mock_han()
    await _setup(hass)
    clock = Clock(hass)
    caplog.clear()

    _meter_down(mock)
    await clock.poll()                                   # within the minute: earlier values, nothing logged
    assert hass.states.get(POWER_L1).state not in ("unavailable", "unknown")
    assert _records(caplog) == []

    for _ in range(5):                                   # past the minute: unavailable, logged once
        await clock.poll(coordinator_mod.KEEP_ON_MISS_SECONDS)
    assert hass.states.get(POWER_L1).state == "unavailable"
    down = _records(caplog)
    assert len(down) == 1
    assert "No connection to the device" in down[0].getMessage()
    assert down[0].levelno <= logging.ERROR
    caplog.clear()

    _meter_up(mock, mock_han)
    for _ in range(3):
        await clock.poll()
    assert hass.states.get(POWER_L1).state not in ("unavailable", "unknown")
    back = _records(caplog)
    assert len(back) == 1 and back[0].levelno == logging.INFO and "recovered" in back[0].getMessage()
    caplog.clear()

    # a second outage is logged again
    _meter_down(mock)
    for _ in range(4):
        await clock.poll(coordinator_mod.KEEP_ON_MISS_SECONDS)
    assert len(_records(caplog)) == 1


async def test_on_releases_with_it_the_coordinator_logs_an_unreachable_han_at_info(hass, mock_han, caplog):
    if coordinator_mod.UpdateFailedUnreachable is coordinator_mod.UpdateFailed:
        return      # before Home Assistant 2026.12 the coordinator logs the first failure as an error
    mock = mock_han()
    await _setup(hass)
    clock = Clock(hass)
    _meter_down(mock)
    await clock.poll()
    caplog.clear()
    await clock.poll(coordinator_mod.KEEP_ON_MISS_SECONDS)
    assert [r.levelno for r in _records(caplog)] == [logging.INFO]


async def test_a_stream_message_brings_the_han_back_with_one_log(hass, mock_han, caplog):
    from custom_components.cozify_han.stream import HanStream

    mock = mock_han()
    entry = await _setup(hass)
    coordinator = entry.runtime_data.coordinator
    clock = Clock(hass)
    _meter_down(mock)
    await clock.poll()
    await clock.poll(coordinator_mod.KEEP_ON_MISS_SECONDS)
    assert not coordinator.last_update_success
    caplog.clear()

    async def extras(_current=None, pushed=None):
        return {}

    stream = HanStream(None, HOST, coordinator, extras)
    body = '{"type":"HAN_METER_MESSAGE","pi":[700,300,200,200],"ts":1735682460}'
    assert await stream._handle("HAN_METER_MESSAGE", body)
    assert await stream._handle("HAN_METER_MESSAGE", body)
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    back = _records(caplog)
    assert len(back) == 1 and back[0].levelno == logging.INFO and "answers again" in back[0].getMessage()


async def test_a_stream_message_between_misses_starts_a_new_minute(hass, mock_han):
    """Readings that arrived over the stream are fresh: a later miss keeps them for a whole minute again."""
    mock = mock_han()
    entry = await _setup(hass)
    coordinator = entry.runtime_data.coordinator
    clock = Clock(hass)
    _meter_down(mock)
    await clock.poll()                                   # the first miss
    coordinator.async_set_updated_data({**coordinator.data, "realtime": {**METER, "pi": [900, 500, 200, 200]}})
    await clock.poll(coordinator_mod.KEEP_ON_MISS_SECONDS - 5)   # past the first miss's minute
    assert coordinator.last_update_success
    assert float(hass.states.get(POWER_L1).state) == 500


async def test_every_entity_follows_the_han_including_the_data_source(hass, mock_han):
    mock = mock_han()
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={"prefer_sse": True},
                            entry_id="source_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    source = "sensor.cozify_han_data_source"
    assert hass.states.get(source).state == "polling"
    clock = Clock(hass)
    _meter_down(mock)
    mock.get(f"http://{HOST}/sse", status=404)
    await clock.poll()
    await clock.poll(coordinator_mod.KEEP_ON_MISS_SECONDS)
    assert hass.states.get(source).state == "unavailable"
