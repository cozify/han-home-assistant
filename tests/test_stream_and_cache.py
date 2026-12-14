"""Fewer requests to the HAN (cached slow endpoints) and the optional live stream (1.3.0)."""
import asyncio
from datetime import timedelta
from unittest.mock import patch

from homeassistant.const import CONF_HOST
from homeassistant.util import dt as dt_util
from .common import MockConfigEntry, async_fire_time_changed

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.stream import SseParser

from .conftest import HOST

POWER_L1 = "sensor.cozify_han_power_import_l1"
SOURCE = "sensor.cozify_han_data_source"
LAST_UPDATE = "sensor.cozify_han_last_update"


def _calls(aioclient_mock, path):
    return [c for c in aioclient_mock.mock_calls if str(c[1]).endswith(path)]


async def _setup(hass, options=None):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options=options or {},
                            entry_id="stream_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


# --- caching --------------------------------------------------------------

async def test_slow_endpoints_are_not_read_on_every_poll(hass, mock_han):
    aioclient_mock = mock_han()
    await _setup(hass)
    for i in range(5):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6 * (i + 1)))
        await hass.async_block_till_done()
    assert len(_calls(aioclient_mock, "/meter")) >= 5
    assert len(_calls(aioclient_mock, "/configuration")) == 1
    # /han is also read once at startup for the device info
    assert len(_calls(aioclient_mock, "/han")) == 2

    with patch("custom_components.cozify_han.coordinator.monotonic", return_value=10**9):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=400))
        await hass.async_block_till_done()
    assert len(_calls(aioclient_mock, "/configuration")) == 2


# --- SSE parser -------------------------------------------------------------

def test_sse_parser():
    p = SseParser()
    lines = [": keep-alive", "event: HAN_METER_MESSAGE", 'data: {"type":"HAN_METER_MESSAGE",',
             'data: "ts":1}', "", "", "data: plain", ""]
    out = [m for m in (p.feed(line + "\n") for line in lines) if m]
    assert out == [("HAN_METER_MESSAGE", '{"type":"HAN_METER_MESSAGE",\n"ts":1}'), ("message", "plain")]


# --- live stream ------------------------------------------------------------

def _meter_message(p1, ts_ms):
    return ('event: HAN_METER_MESSAGE\ndata: {"type":"HAN_METER_MESSAGE","ts":%d,"ic":1000.5,"ec":0,'
            '"ric":0,"rec":0,"p":[%d,%d,200,200],"pi":[%d,%d,200,200],"pe":[0,0,0,0],'
            '"r":[0,0,0,0],"ri":[0,0,0,0],"re":[0,0,0,0],"u":[230,231,232],"i":[1,1,1]}\n\n'
            % (ts_ms, p1 + 400, p1, p1 + 400, p1))


async def test_option_off_never_opens_the_stream(hass, mock_han):
    aioclient_mock = mock_han(sse=None)
    aioclient_mock.get(f"http://{HOST}/sse", text=_meter_message(999, 1735682400000))
    await _setup(hass, {"prefer_sse": False})
    await asyncio.sleep(0)
    assert _calls(aioclient_mock, "/sse") == []
    assert hass.states.get(SOURCE) is None


async def test_stream_is_on_by_default(hass, mock_han):
    """1.9.0: the live stream is used unless it is switched off."""
    aioclient_mock = mock_han()
    await _setup(hass)
    for _ in range(5):
        await asyncio.sleep(0)
    await hass.async_block_till_done()
    assert len(_calls(aioclient_mock, "/sse")) == 1
    assert hass.states.get(SOURCE).attributes["stream_status"] == "unsupported"


async def test_stream_feeds_the_sensors(hass, mock_han):
    aioclient_mock = mock_han(sse=None)
    body = _meter_message(1234, 1735682460000)
    aioclient_mock.get(f"http://{HOST}/sse", text=body, headers={"Content-Type": "text/event-stream"})
    with patch("custom_components.cozify_han.stream.RETRY_MIN_S", 3600):
        await _setup(hass, {"prefer_sse": True})
        for _ in range(5):
            await asyncio.sleep(0)
        await hass.async_block_till_done()
    assert len(_calls(aioclient_mock, "/sse")) == 1
    assert hass.states.get(POWER_L1).state == "1234.0"
    assert hass.states.get(LAST_UPDATE).state.startswith("2024-12-31T22:01:00")   # ms timestamp
    src = hass.states.get(SOURCE)
    assert src.attributes["stream_messages"] == 1


async def test_firmware_without_sse_falls_back_to_polling(hass, mock_han):
    aioclient_mock = mock_han()
    await _setup(hass, {"prefer_sse": True})
    for _ in range(5):
        await asyncio.sleep(0)
    await hass.async_block_till_done()
    src = hass.states.get(SOURCE)
    assert src.state == "polling"
    assert src.attributes["stream_status"] == "unsupported"
    assert hass.states.get(POWER_L1).state == "200.0"       # from /meter polling
    before = len(_calls(aioclient_mock, "/meter"))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=30))
    await hass.async_block_till_done()
    assert len(_calls(aioclient_mock, "/meter")) > before


async def test_stream_is_retried_after_it_drops(hass, mock_han):
    """1.5.1: a lost stream is opened again quickly; the backoff restarts after a working session."""
    from custom_components.cozify_han import stream as stream_mod

    calls = {"n": 0}
    sleeps = []

    class FakeResp:
        status = 200

        def __init__(self, lines):
            self._lines = lines
            self.content = self

        def __aiter__(self):
            return self._gen()

        async def _gen(self):
            for line in self._lines:
                yield line
            raise TimeoutError("Timeout on reading data from socket")

        def release(self):
            pass

    class FakeSession:
        async def get(self, *a, **k):
            calls["n"] += 1
            if calls["n"] in (2, 3):
                raise OSError("Connect call failed")
            # the cached reading on connect, then a fresh one: a working stream
            body = (_meter_message(1000 + calls["n"], 1735682400000)
                    + _meter_message(1001 + calls["n"], 1735682410000)).encode()
            return FakeResp([line + b"\n" for line in body.split(b"\n")])

    class Coord:
        last_update_success = True
        data = {}

        def async_set_updated_data(self, d):
            self.data = d

    async def extras(_, pushed=None):
        return {}

    async def fake_sleep(s):
        sleeps.append(s)
        if len(sleeps) >= 4:
            hs.stop()

    hs = stream_mod.HanStream(FakeSession(), HOST, Coord(), extras)
    with patch.object(stream_mod.asyncio, "sleep", fake_sleep):
        await hs.run()
    # worked -> drop (5 s) -> fail (10 s) -> fail (20 s) -> worked -> drop (back to 5 s)
    assert sleeps == [5, 10, 20, 5]
    assert hs.reconnects == 2
    assert hs.messages == 4


def _flapping_stream(stream_mod, sleeps, stop_after):
    """A HAN whose stream drops right after the cached reading it sends on every connect."""

    class FakeResp:
        status = 200

        def __init__(self, lines):
            self.content = self
            self._lines = lines

        def __aiter__(self):
            return self._gen()

        async def _gen(self):
            for line in self._lines:
                yield line
            raise ConnectionResetError("closed")

        def release(self):
            pass

    class FakeSession:
        async def get(self, *a, **k):
            body = _meter_message(1000, 1735682400000).encode()
            return FakeResp([line + b"\n" for line in body.split(b"\n")])

    class Coord:
        last_update_success = True
        data = {}

        def async_set_updated_data(self, d):
            self.data = d

    async def extras(_, pushed=None):
        return {}

    hs = stream_mod.HanStream(FakeSession(), HOST, Coord(), extras)

    async def fake_sleep(s):
        sleeps.append(s)
        if len(sleeps) >= stop_after:
            hs.stop()

    return hs, fake_sleep


async def test_a_stream_that_drops_after_the_cached_reading_backs_off(hass):
    """Only the cached reading, then a drop, every time: not a working stream, so no 5 s loop."""
    from custom_components.cozify_han import stream as stream_mod

    sleeps = []
    hs, fake_sleep = _flapping_stream(stream_mod, sleeps, 5)
    with patch.object(stream_mod.asyncio, "sleep", fake_sleep):
        await hs.run()
    assert sleeps == [10, 20, 40, 80, 160]
    assert hs.reconnects == 0


async def test_pushed_state_wins_and_a_stalled_refresh_does_not_hold_the_stream(hass):
    from custom_components.cozify_han import stream as stream_mod

    class Coord:
        last_update_success = True
        data = {"status": {"online": True, "fw": "1"}, "config": {"tariff": "fixed"}}

        def async_set_updated_data(self, d):
            self.data = d

    # like sensor.async_extras: the 5-minute cache, updated by what the HAN pushes
    cache = {"status": {"online": True, "fw": "1"}, "config": {"tariff": "fixed"}}

    async def stale_extras(_, pushed=None):
        if pushed:
            cache.update({k: v for k, v in pushed.items() if k in ("status", "config")})
        return {**cache, "prices": {}}

    coord = Coord()
    hs = stream_mod.HanStream(None, HOST, coord, stale_extras)
    await hs._handle("HAN_STATE_MESSAGE", '{"type":"HAN_STATE_MESSAGE","online":false}')
    assert coord.data["status"]["online"] is False and coord.data["status"]["fw"] == "1"
    await hs._handle("HAN_CONFIGURATION_MESSAGE", '{"type":"HAN_CONFIGURATION_MESSAGE","tariff":"spot"}')
    assert coord.data["config"]["tariff"] == "spot"
    assert coord.data["status"]["online"] is False          # the earlier push survives the next message
    await hs._handle("HAN_METER_MESSAGE", _meter_message(5, 1735682400000).split("data: ")[1].strip())
    assert coord.data["status"]["online"] is False and coord.data["config"]["tariff"] == "spot"

    async def stalled(_, pushed=None):
        await asyncio.sleep(3600)

    hs2 = stream_mod.HanStream(None, HOST, coord, stalled)
    with patch.object(stream_mod, "EXTRAS_TIMEOUT_S", 0.01):
        assert await hs2._handle("HAN_METER_MESSAGE", _meter_message(5, 1735682400000).split("data: ")[1].strip())
    assert coord.data["realtime"]["pi"][1] == 5


def test_an_event_that_never_ends_is_bounded():
    from custom_components.cozify_han import stream as stream_mod

    p = stream_mod.SseParser()
    for _ in range(stream_mod.MAX_EVENT_LINES * 3):
        assert p.feed("data: x") is None
    assert len(p._data) <= stream_mod.MAX_EVENT_LINES
    # its tail is not published as an event of its own; the next event is read normally
    assert p.feed('data: {"type":"HAN_STATE_MESSAGE","online":false}') is None
    assert p.feed("") is None
    assert p.feed("data: next") is None and p.feed("") == ("message", "next")


def test_firmware_without_sse_is_rechecked_every_15_minutes():
    from custom_components.cozify_han import stream as stream_mod

    assert stream_mod.UNSUPPORTED_RETRY_S == 900
    assert stream_mod.READ_TIMEOUT_S == 30


# --- 1.23.4: a meter that misses a reading now and then -----------------------------------------

async def test_one_missed_reading_does_not_make_the_sensors_unavailable(hass, mock_han):
    """Many things read the same meter; it timed out about every third minute and every sensor blinked."""
    import aiohttp
    from custom_components.cozify_han import coordinator as sensor_mod
    mock = mock_han()
    await _setup(hass, {"use_sse": False})
    before = hass.states.get(POWER_L1).state
    assert before not in ("unavailable", "unknown")
    mock.clear_requests()
    mock.get(f"http://{HOST}/meter", exc=aiohttp.ClientError())
    mock.get(f"http://{HOST}/sse", status=404)
    with patch.object(sensor_mod, "monotonic", return_value=1000.0):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
        await hass.async_block_till_done()
        assert hass.states.get(POWER_L1).state == before            # kept
    with patch.object(sensor_mod, "monotonic", return_value=1000.0 + sensor_mod.KEEP_ON_MISS_SECONDS + 1):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=12))
        await hass.async_block_till_done()
        assert hass.states.get(POWER_L1).state == "unavailable"     # a minute without an answer is a fault


async def test_the_import_counter_does_not_step_back_by_a_rounding(hass, mock_han):
    from .conftest import METER
    mock = mock_han()
    await _setup(hass, {"use_sse": False})
    counter = "sensor.cozify_han_total_power_imported"
    first = float(hass.states.get(counter).state)
    mock.clear_requests()
    mock.get(f"http://{HOST}/meter", json={**METER, "ic": first - 0.002})
    mock.get(f"http://{HOST}/sse", status=404)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    assert float(hass.states.get(counter).state) == first
