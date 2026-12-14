"""Edge cases of the small modules: what happens when data or the HAN is not what was expected."""
import asyncio
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.cozify_han import coordinator as coordinator_mod
from custom_components.cozify_han import names
from custom_components.cozify_han import stream as stream_mod
from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm import series

from .common import MockConfigEntry, async_fire_time_changed
from .conftest import CONFIG, HAN_INFO, HOST, METER, PRICES


async def _setup(hass, options=None, entry_id="edge_entry", unique_id=None):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={"prefer_sse": False, **(options or {})},
                            entry_id=entry_id, unique_id=unique_id)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _mock(aioclient_mock, han=HAN_INFO, han_status=200, conf_status=200, meter_id_exc=None, prices_exc=None):
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"http://{HOST}/han", json=han, status=han_status)
    aioclient_mock.get(f"http://{HOST}/meter", json=METER)
    aioclient_mock.get(f"http://{HOST}/configuration", json=CONFIG, status=conf_status)
    if meter_id_exc:
        aioclient_mock.get(f"http://{HOST}/meter/id", exc=meter_id_exc)
    else:
        aioclient_mock.get(f"http://{HOST}/meter/id", json={"manufacturerId": "ACME", "deviceType": "T1"})
    if prices_exc:
        aioclient_mock.get(f"http://{HOST}/prices", exc=prices_exc)
    else:
        aioclient_mock.get(f"http://{HOST}/prices", json=PRICES)


# --- coordinator ------------------------------------------------------------------------------

async def test_unreadable_prices_and_meter_identity_do_not_stop_the_readings(hass, aioclient_mock):
    _mock(aioclient_mock, meter_id_exc=aiohttp.ClientError("boom"), prices_exc=aiohttp.ClientError("boom"))
    entry = await _setup(hass)
    data = entry.runtime_data.coordinator.data
    assert data["realtime"] == METER
    assert data["prices"] == {} and data["meter_id"] == {}


async def test_a_failed_status_refresh_keeps_the_earlier_status(hass, aioclient_mock):
    _mock(aioclient_mock)
    entry = await _setup(hass)
    han = entry.runtime_data
    assert han.coordinator.data["config"] == CONFIG
    _mock(aioclient_mock, conf_status=500)
    with patch.object(coordinator_mod, "monotonic", return_value=10**9):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done()
        assert han.coordinator.last_update_success
        assert han.coordinator.data["config"] == CONFIG            # an error page did not replace it
        # what the stream and the polls ask for meanwhile: still the earlier values
        extras = await han.extras()
    assert extras["config"] == CONFIG and extras["prices"] == PRICES


async def test_status_pushed_by_the_han_replaces_the_cached_copy(hass, aioclient_mock):
    _mock(aioclient_mock)
    entry = await _setup(hass)
    pushed = {"status": {**HAN_INFO, "online": False}, "realtime": {"ignored": True}}
    extras = await entry.runtime_data.extras(None, pushed)
    assert extras["status"]["online"] is False and "realtime" not in extras


async def test_the_unique_id_is_set_when_the_han_tells_its_identity_later(hass, aioclient_mock):
    """A HAN that answers /han without its identity at first gets its unique id from a later status."""
    _mock(aioclient_mock, han={})
    entry = await _setup(hass)
    assert entry.unique_id is None
    _mock(aioclient_mock)
    with patch.object(coordinator_mod, "monotonic", return_value=10**9):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done()
    assert entry.unique_id == HAN_INFO["uuid"]


# --- entity -----------------------------------------------------------------------------------

async def test_the_device_shows_the_meter_maker_type_and_fuse(hass, aioclient_mock):
    from homeassistant.helpers import device_registry as dr

    _mock(aioclient_mock)
    entry = await _setup(hass)
    device = next(iter(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)))
    assert device.hw_version == "ACME, type T1, fuse 25A"


def test_an_entity_without_a_name_stays_without_one():
    from custom_components.cozify_han.entity import CozifyBaseEntity

    class Coordinator:
        data = None

        def async_add_listener(self, *_a, **_k):
            return lambda: None

    class Entry:
        entry_id = "edge_entry"

        def __init__(self):
            self.options = {}

    ent = CozifyBaseEntity.__new__(CozifyBaseEntity)
    ent.coordinator, ent._entry = Coordinator(), Entry()
    assert ent.name is None


# --- names and household data files -----------------------------------------------------------

def test_a_missing_names_file_leaves_the_english_names():
    names.load.cache_clear()
    try:
        with patch.object(Path, "read_text", side_effect=OSError("gone")):
            assert names.load() == {}
            assert names.local("Cozify HAN Power Import L1", "fi") == "Cozify HAN Power Import L1"
    finally:
        names.load.cache_clear()
    assert names.local("", "fi") == ""
    assert names.local(None, "sv") is None


def test_a_broken_seed_file_gives_no_kinds():
    from custom_components.cozify_han import household

    with patch.object(Path, "read_text", return_value="{not json"):
        assert household._seed_kinds() == {}


# --- dashboard --------------------------------------------------------------------------------

async def test_the_dashboard_lists_found_appliances_and_skips_disabled_and_lost_ones(hass, aioclient_mock):
    from custom_components.cozify_han import dashboard

    _mock(aioclient_mock)
    entry = await _setup(hass)
    reg = er.async_get(hass)
    found = reg.async_get_or_create("binary_sensor", DOMAIN, f"{entry.entry_id}_appliance_sauna",
                                    config_entry=entry, suggested_object_id="cozify_han_sauna")
    lost = reg.async_get_or_create("binary_sensor", DOMAIN, f"{entry.entry_id}_appliance_kettle",
                                   config_entry=entry, suggested_object_id="cozify_han_kettle")
    off = reg.async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_off_sensor", config_entry=entry,
                                  disabled_by=er.RegistryEntryDisabler.USER)
    hass.states.async_set(found.entity_id, "off")
    hass.states.async_set(lost.entity_id, "unavailable")
    meter = next(m for m in dashboard.meters(hass) if m["entry_id"] == entry.entry_id)
    assert meter["appliances"] == [found.entity_id]
    assert off.entity_id not in str(meter)


# --- series -----------------------------------------------------------------------------------

def test_a_temperature_with_gaps_or_short_runs_proves_nothing():
    temps = [(0.0, 5.0), (300.0, 4.8)]
    assert series.temp_at(temps, 300.0 + series.MAX_GAP_S + 1) is None       # too old a reading
    assert series.effect(temps, 0.0, series.MIN_ON_S - 1) is None              # too short a run
    assert series.judge(temps, [(0.0, 400.0)]) is None                         # nothing measurable
    assert series._shares([], [(0.0, 600.0)]) == (0, 0.0, 0.0, 0.0)


def test_few_runs_are_not_judged_and_each_sensor_names_one_kind():
    from .test_series import _fridge

    runs, temps = _fridge()
    # the same runs twice: the fridge is given to one kind only; a kind with few runs is not judged
    best = series.best_matches({"sensor.fridge": temps}, {"a": runs, "b": list(runs), "few": runs[:3]})
    assert len(best) == 1 and next(iter(best.values()))[0] == "sensor.fridge"


def test_run_power_explains_why_it_found_nothing():
    detail = {}
    assert series.run_power([], [(0.0, 600.0)], detail) is None
    assert detail == {"valid": 0, "median": None, "share": 0.0}


# --- stream -----------------------------------------------------------------------------------

class _Resp:
    def __init__(self, status=200, lines=(), on_line=None):
        self.status = status
        self._lines = lines
        self._on_line = on_line
        self.content = self
        self.released = False

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for line in self._lines:
            if self._on_line:
                self._on_line()
            yield line

    def release(self):
        self.released = True


class _Coord:
    last_update_success = True

    def __init__(self):
        self.data = {}

    def async_set_updated_data(self, data):
        self.data = data


async def _no_extras(_current=None, pushed=None):
    return {}


async def test_an_error_page_is_an_error_and_unknown_messages_are_ignored():
    resp = _Resp(status=500)

    class Session:
        async def get(self, *_a, **_k):
            return resp

    hs = stream_mod.HanStream(Session(), HOST, _Coord(), _no_extras)
    assert await hs._connect_once() is False
    assert hs.status == "error" and hs.last_error == "HTTP 500" and resp.released
    assert await hs._handle("message", "not json") is False
    assert await hs._handle("message", "[1, 2]") is False
    assert await hs._handle("OTHER", '{"type": "SOMETHING_ELSE"}') is False
    assert hs.messages == 0


async def test_stopping_ends_the_stream_between_lines():
    hs = None
    body = [b"event: HAN_STATE_MESSAGE\n", b'data: {"online": true}\n', b"\n", b": more\n"]
    resp = _Resp(lines=body, on_line=lambda: hs.stop() if body else None)

    class Session:
        async def get(self, *_a, **_k):
            return resp

    hs = stream_mod.HanStream(Session(), HOST, _Coord(), _no_extras)
    await hs.run()
    assert hs.status == "stopped" and resp.released


async def test_cancelling_the_stream_marks_it_stopped():
    class Session:
        async def get(self, *_a, **_k):
            await asyncio.sleep(3600)

    hs = stream_mod.HanStream(Session(), HOST, _Coord(), _no_extras)
    task = asyncio.ensure_future(hs.run())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert hs.status == "stopped"


async def test_firmware_without_sse_is_asked_again_after_the_long_wait():
    sleeps = []
    resp = _Resp(status=404)

    class Session:
        async def get(self, *_a, **_k):
            return resp

    hs = stream_mod.HanStream(Session(), HOST, _Coord(), _no_extras)

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            hs.stop()

    with patch.object(stream_mod.asyncio, "sleep", fake_sleep):
        await hs.run()
    assert sleeps == [stream_mod.UNSUPPORTED_RETRY_S, stream_mod.UNSUPPORTED_RETRY_S]
