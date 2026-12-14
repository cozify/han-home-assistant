"""Appliance learning reads the recorder: peaks, counters, chargers, fridges, temperature series and past days.

The statistics are fed in the shape the recorder returns them (checked against a real recorder on
Home Assistant 2026.10 and 2026.12): {statistic_id: [{"start": epoch, "end": epoch, "mean": ...}, ...]}.
"""
import logging
from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm.signatures import Cycle

from .common import MockConfigEntry, async_wait_recording_done
from .conftest import HOST

STATS = "homeassistant.components.recorder.statistics.statistics_during_period"
ENTRY_ID = "rec_entry"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder must be set up before hass in these tests."""
    yield


@pytest.fixture(autouse=True)
def no_learning_setup_poll():
    """Keep the live poll from feeding the engine while the test controls the data."""
    with patch("custom_components.cozify_han.nilm_runtime.NilmRuntime.async_process",
               autospec=True, return_value=None):
        yield


async def _runtime(hass, mock_han, tmp_path, options=None):
    mock_han()
    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True, "prefer_sse": False, **(options or {})},
                            entry_id=ENTRY_ID)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data.nilm


def _stats(table: dict, calls: list | None = None):
    """A statistics_during_period that answers from a table: statistic id -> rows."""

    def fake(hass, start, end, ids, period, units, types):
        if calls is not None:
            calls.append((set(ids or ()), period, set(types)))
        return {i: list(table[i]) for i in (ids or ()) if i in table}

    return fake


def _failing(*_args, **_kwargs):
    raise RuntimeError("database is busy")


def _own(hass, key: str) -> str:
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{ENTRY_ID}_{key}")


def _row(ts: float, **values) -> dict:
    return {"start": float(ts), "end": float(ts) + 300.0, **values}


# --- peaks ------------------------------------------------------------------------------------

async def test_peaks_come_from_statistics_or_else_from_recent_history(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    now = dt_util.utcnow().timestamp()
    hass.states.async_set("sensor.plug_kw", "0.2", {"unit_of_measurement": "kW"})
    plug_kw = rt.meters.add("sensor.plug_kw", "Heater plug")
    plug_w = rt.meters.add("sensor.plug_w", "Coffee plug")
    plug_w.watts = 5.0                                  # no statistics: its history is read instead
    base = dt_util.utcnow() - timedelta(hours=2)
    for offset, value in [(0, "5"), (60, "1450"), (240, "5")]:
        hass.states.async_set("sensor.plug_w", value, {"unit_of_measurement": "W"},
                              timestamp=(base + timedelta(seconds=offset)).timestamp())
        await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    table = {"sensor.plug_kw": [_row(now - 86400, max=1.8), _row(now, max=None)],
             "sensor.not_measured": [_row(now, max=9.0)]}
    with patch(STATS, _stats(table)):
        await rt._async_peaks(["sensor.plug_kw", "sensor.plug_w"])
    assert "sensor.not_measured" not in rt.meters.meters
    assert plug_kw.peak == pytest.approx(1800.0)        # kW statistics in W
    assert plug_w.peak == pytest.approx(1450.0)


async def test_peaks_stay_when_the_recorder_cannot_answer(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    plug = rt.meters.add("sensor.plug_w", "Coffee plug")
    plug.peak, plug.watts = 300.0, 5.0
    with patch(STATS, _failing):
        await rt._async_peaks(["sensor.plug_w"])
    assert plug.peak == 300.0
    with patch(STATS, _stats({})), patch.object(rt, "_async_states", AsyncMock(side_effect=RuntimeError("purged"))):
        await rt._async_peaks(["sensor.plug_w"])
    assert plug.peak == 300.0


# --- energy counters at midnight ---------------------------------------------------------------

async def test_counter_readings_at_midnight_in_kwh_whatever_the_unit(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    midnight = dt_util.start_of_local_day()
    rt._counters = {"sensor.a_power": "sensor.a_energy", "sensor.b_power": "sensor.b_energy",
                    "sensor.c_power": "sensor.c_energy", "sensor.d_power": "sensor.d_energy"}
    hass.states.async_set("sensor.a_energy", "1300", {"unit_of_measurement": "Wh"})
    hass.states.async_set("sensor.b_energy", "0.02", {"unit_of_measurement": "MWh"})
    hass.states.async_set("sensor.c_energy", "12.5", {"unit_of_measurement": "kWh"})
    # sensor.d_energy has no state and no rows: it gets no base
    ts = (midnight - timedelta(hours=1)).timestamp()
    table = {"sensor.a_energy": [_row(ts, state=1234.0)], "sensor.b_energy": [_row(ts, state=0.0125)],
             "sensor.c_energy": [_row(ts, state=10.0)]}
    calls = []
    with patch(STATS, _stats(table, calls)):
        await rt._async_counter_bases(midnight)
    assert calls[0][1] == "hour" and calls[0][2] == {"state"}
    assert rt._counter_base == {"sensor.a_power": pytest.approx(1.234), "sensor.b_power": pytest.approx(12.5),
                                "sensor.c_power": pytest.approx(10.0)}


async def test_counter_readings_are_skipped_without_counters_or_statistics(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    rt._counters = {}
    with patch(STATS, _failing):
        await rt._async_counter_bases(dt_util.start_of_local_day())     # nothing to read: not asked at all
        rt._counters = {"sensor.a_power": "sensor.a_energy"}
        await rt._async_counter_bases(dt_util.start_of_local_day())
    assert rt._counter_base == {}


# --- old events that were a measured charger -----------------------------------------------------

async def test_big_old_events_while_a_charger_drew_as_much_are_the_chargers(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    rt.meters.add("sensor.wallbox_power", "Wallbox", role="charger")
    hass.states.async_set("sensor.wallbox_power", "0", {"unit_of_measurement": "kW"})
    t = dt_util.utcnow().timestamp() - 6 * 3600
    charged = rt.store.add_cycle(Cycle(t, t + 3600, [3700.0, 3700.0, 3700.0]))
    alone = rt.store.add_cycle(Cycle(t + 7200, t + 9000, [3700.0, 3700.0, 3700.0]))
    small = rt.store.add_cycle(Cycle(t + 60, t + 600, [0.0, 0.0, 800.0]))
    table = {"sensor.wallbox_power": [_row(t - 100, max=11.0), _row(t + 7200, max=None, mean=0.4)]}
    with patch(STATS, _stats(table)):
        await rt._async_mask_charged()
    assert rt.store.get_cycle(charged)[1]["status"] == "masked"
    assert rt.store.get_cycle(charged)[1]["label"] == "Wallbox"
    assert rt.store.get_cycle(alone)[1]["status"] == "new"     # the charger was idle then
    assert rt.store.get_cycle(small)[1]["status"] == "new"     # too small to be a charger


async def test_charger_check_needs_a_charger_big_events_and_statistics(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    t = dt_util.utcnow().timestamp() - 3600
    with patch(STATS, _failing):
        await rt._async_mask_charged()                               # no charger: nothing to read
        rt.meters.add("sensor.wallbox_power", "Wallbox", role="charger")
        small = rt.store.add_cycle(Cycle(t, t + 600, [0.0, 0.0, 800.0]))
        await rt._async_mask_charged()                               # no big event: nothing to read
        big = rt.store.add_cycle(Cycle(t + 900, t + 2000, [3700.0, 3700.0, 3700.0]))
        await rt._async_mask_charged()                               # the recorder fails: nothing changes
    assert {rt.store.get_cycle(c)[1]["status"] for c in (small, big)} == {"new"}


# --- fridges and freezers from their own temperature ----------------------------------------------

def _fridge_days(now: float, days: float = 2.5):
    """A fridge that cools for 20 minutes every hour and draws 100 W more meanwhile (5-minute rows)."""
    step = 300.0
    start = now - days * 86400
    start -= start % 3600
    shape = [5.0, 4.85, 4.7, 4.55, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 5.0, 5.0]   # one hour
    temps, power = [], []
    t = start
    while t < now - step:
        i = int((t - start) // step) % 12
        temps.append(_row(t, mean=shape[i], min=shape[i]))
        t += step
    # the runs as cooling_runs finds them: from half a step before the first falling reading to half after
    # the last; the house draws 100 W more from LAG_S before the air turns
    runs = []
    hour = start
    while hour < now:
        runs.append((hour + step - step / 2 - 300.0, hour + 4 * step + step / 2 - 300.0))
        hour += 3600
    t = start
    while t < now - step:
        on = any(a <= t < b for a, b in runs)
        power.append(_row(t, min=400.0 if on else 300.0, mean=400.0 if on else 300.0))
        t += step
    return temps, power


async def test_a_fridge_is_found_in_its_own_temperature(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    rt._kind["sensor.kitchen_fridge_temperature"] = "temperature"
    rt._names["sensor.kitchen_fridge_temperature"] = "Kitchen fridge"
    rt.price_at = lambda ts: 10.0                       # c/kWh
    seen = []
    rt.on_new_appliance = lambda: seen.append(True)
    now = dt_util.utcnow().timestamp()
    temps, power = _fridge_days(now)
    table = {"sensor.kitchen_fridge_temperature": temps, _own(hass, "pi_0"): power}
    with patch(STATS, _stats(table)):
        await rt.async_refresh_thermal()
    fridge = rt.thermal["Kitchen fridge"]
    assert fridge["entity"] == "sensor.kitchen_fridge_temperature"
    assert fridge["power_w"] == 100
    assert fridge["pattern"]["runs"] > 40 and fridge["pattern"]["every_min"] == 60
    assert seen == [True]                               # a new appliance to show
    assert rt.appliances()["Kitchen fridge"] == "cooling"
    # the whole days before today are kept for the week and month views (the first, partial one is not)
    yesterday = (dt_util.start_of_local_day() - timedelta(days=1)).date().isoformat()
    kwh, _cost = rt.store.usage_since(yesterday)["Kitchen fridge"]
    assert kwh == pytest.approx(0.8, abs=0.15)          # 24 runs of 20 minutes at 100 W, give or take a day edge

    with patch(STATS, _stats(table)):                   # read again: the same fridge, nothing new to show
        await rt.async_refresh_thermal()
    assert seen == [True]

    rt._rejected.add("Kitchen fridge")                   # removed by the user: not found again
    with patch(STATS, _stats(table)):
        await rt.async_refresh_thermal()
    assert rt.thermal == {} and seen == [True, True]


async def test_no_fridge_without_a_cooling_sensor_or_statistics(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    await rt.async_refresh_thermal()
    assert rt.thermal_note.startswith("sensors 0") and rt.thermal == {}
    rt._kind["sensor.freezer_temperature"] = "temperature"
    rt._names["sensor.freezer_temperature"] = "Freezer"
    with patch(STATS, _failing):
        await rt.async_refresh_thermal()
    assert rt.thermal_note.startswith("no statistics") and rt.thermal == {}


# --- temperature series that follow one kind of run -------------------------------------------------

def _runs_and_temperature(rt, now: float, falls: bool = True, n: int = 12):
    """n runs of 10 minutes every 3 hours; the temperature falls 1 °C after each and recovers in an hour."""
    first = now - (n + 1) * 10800
    runs = []
    for k in range(n):
        s = first + k * 10800
        runs.append((s, s + 600))
        rt.store.add_cycle(Cycle(s, s + 600, [0.0, 0.0, 120.0]))
    temps = []
    t = first - 3600
    while t < now:
        value = 5.0
        for s, e in runs:
            if s + 300 <= t <= e + 300:
                value = 5.0 - (t - s - 300) / 600 * (1.0 if falls else -1.0)
            elif e + 300 < t <= e + 3900:
                value = 4.0 + (t - e - 300) / 3600 if falls else 6.0 - (t - e - 300) / 3600
        temps.append((t, value))
        t += 60
    return temps


async def test_runs_a_fridge_temperature_follows_get_the_fridges_name(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    now = dt_util.utcnow().timestamp()
    temps = _runs_and_temperature(rt, now)
    rt._names["sensor.cellar_fridge"] = "Cellar fridge"
    found = await rt.async_match_series(days=3, temps={"sensor.cellar_fridge": temps, "sensor.short": temps[:10]})
    assert len(found) == 1
    rule = next(iter(found.values()))
    assert rule["name"] == "Cellar fridge" and rule["direction"] == "cooling" and rule["runs"] >= 10
    assert rt.store.load_series()[rule["bucket"]]["name"] == "Cellar fridge"
    named = {r["label"] for r in rt.store.runs_since(now - 4 * 86400)}
    assert named == {"Cellar fridge"}


async def test_a_room_temperature_names_the_run_by_the_room(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    now = dt_util.utcnow().timestamp()
    temps = _runs_and_temperature(rt, now)
    rt._names["sensor.hallway_temperature"] = "Hallway"
    found = await rt.async_match_series(temps={"sensor.hallway_temperature": temps})
    assert [r["name"] for r in found.values()] == ["Hallway: cooling"]
    rt._rejected.add("Hallway: cooling")                 # removed by the user: not named again
    assert await rt.async_match_series(temps={"sensor.hallway_temperature": temps}) == {}
    hass.config.language = "fi"
    assert rt._series_name("sensor.hallway_temperature", "heating") == "Hallway: lämmitys"
    hass.config.language = "sv"
    assert rt._series_name("sensor.hallway_temperature", "cooling") == "Hallway: kyla"


async def test_with_district_heating_a_warmer_room_is_not_an_electric_heater(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path, {"household_heating": "district"})
    now = dt_util.utcnow().timestamp()
    temps = _runs_and_temperature(rt, now, falls=False)
    rt._names["sensor.bedroom_temperature"] = "Bedroom"
    assert await rt.async_match_series(temps={"sensor.bedroom_temperature": temps}) == {}


async def test_series_are_read_from_the_statistics(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    assert await rt.async_match_series() == {}           # no temperature followed: nothing to read
    now = dt_util.utcnow().timestamp()
    temps = _runs_and_temperature(rt, now)
    rt._kind["sensor.cellar_fridge"] = "temperature"
    rt._names["sensor.cellar_fridge"] = "Cellar fridge"
    rows = [_row(t, mean=v) for t, v in temps[::5]] + [_row(now, mean=None)]
    with patch(STATS, _stats({"sensor.cellar_fridge": rows})):
        found = await rt.async_match_series()
    assert [r["name"] for r in found.values()] == ["Cellar fridge"]


# --- past days for the week and month views -------------------------------------------------------

async def test_past_days_are_split_between_measured_devices_named_appliances_and_always_on(
        hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    rt.price_for = lambda energy_price, when: energy_price + 5.0       # c/kWh with transfer and tax
    today = dt_util.start_of_local_day()
    day = today - timedelta(days=2)
    day_key = day.date().isoformat()
    noon = (day + timedelta(hours=12)).timestamp()

    # a measured plug with an energy counter in Wh
    plug = rt.meters.add("sensor.plug_power", "Heater plug")
    plug.peak = 900.0
    rt._counters["sensor.plug_power"] = "sensor.plug_energy"
    hass.states.async_set("sensor.plug_energy", "0", {"unit_of_measurement": "Wh"})
    # a named appliance: two hours of 2 kW at noon (4 kWh estimated from its cycles)
    cid = rt.store.add_cycle(Cycle(noon, noon + 7200, [0.0, 0.0, 2000.0]))
    rt.engine.label(cid, "Sauna", "sauna")
    rt.meters.base_w = None

    table = {
        _own(hass, "ic"): [_row(day.timestamp(), change=10.0), _row(today.timestamp(), change=3.0),
                           _row(day.timestamp() - 86400, change=None)],
        _own(hass, "pi_0"): [_row(day.timestamp() + 3 * 3600, mean=150.0), _row(noon, mean=2500.0),
                             _row(today.timestamp() + 60, mean=180.0), _row(noon + 3600, mean=None)],
        _own(hass, "price_current"): [_row(noon, mean=10.0), _row(noon + 3600, mean=None)],
        "sensor.plug_energy": [_row(noon, change=2000.0), _row(noon + 3600, change=None)],
    }
    with patch(STATS, _stats(table)):
        await rt._async_history_usage()
    got = rt.store.usage_since(day_key)
    assert got["__total__"][0] == pytest.approx(10.0)
    assert got["Heater plug"] == (pytest.approx(2.0), pytest.approx(0.3))     # 2 kWh at 15 c/kWh
    assert got["Sauna"][0] == pytest.approx(4.0)                               # fits in what the meter saw
    assert got["Sauna"][1] == pytest.approx(0.6)
    assert got["__base__"][0] == pytest.approx(3.6)                            # 150 W around the clock
    today_total = rt.store.usage_since(today.date().isoformat()).get("__total__", (None,))[0]
    assert today_total != pytest.approx(3.0)                                   # today still counts live
    assert rt.meters.base_w == pytest.approx(180.0)                            # today's always-on at once


async def test_estimated_appliances_are_scaled_down_to_what_the_meter_saw(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    today = dt_util.start_of_local_day()
    day = today - timedelta(days=3)
    noon = (day + timedelta(hours=12)).timestamp()
    cid = rt.store.add_cycle(Cycle(noon, noon + 7200, [0.0, 0.0, 3000.0]))     # 6 kWh by its cycles
    rt.engine.label(cid, "Sauna", "sauna")
    hass.states.async_set(_own(hass, "ic"), "1000", {"unit_of_measurement": "Wh"})
    table = {_own(hass, "ic"): [_row(day.timestamp(), change=3000.0)]}        # the meter saw 3 kWh
    with patch(STATS, _stats(table)):
        await rt._async_history_usage()
    got = rt.store.usage_since(day.date().isoformat())
    assert got["__total__"][0] == pytest.approx(3.0)
    assert got["Sauna"] == (pytest.approx(3.0), None)                          # no price known that day
    assert got["__base__"][0] == 0.0


# --- today after a restart, and the work that follows it ---------------------------------------

async def test_backfill_counts_today_and_survives_every_bonus_failing(hass, mock_han, tmp_path, caplog):
    rt = await _runtime(hass, mock_han, tmp_path)
    plug = rt.meters.add("sensor.plug_power", "Heater plug")
    hass.states.async_set("sensor.plug_power", "0", {"unit_of_measurement": "W"})
    start = dt_util.start_of_local_day().timestamp()
    now = dt_util.utcnow().timestamp()
    t0 = max(start, now - 1800)
    rows = {
        "sensor.plug_power": [
            {"state": "1000", "last_changed": t0},
            {"state": "1000", "last_changed": None, "last_updated": None},      # no time: skipped
            {"state": "unavailable", "last_changed": t0 + 600},
        ],
        "sensor.gone": [{"state": "5", "last_changed": t0}],                    # no longer measured
    }
    rt.store.rejudge = True
    rt.price_at = lambda ts: 20.0
    shown = []
    rt.on_new_appliance = lambda: shown.append(True)
    failing = AsyncMock(side_effect=RuntimeError("busy"))
    with patch.object(rt, "_async_states", AsyncMock(return_value=rows)), \
            patch.object(rt, "async_refresh_thermal", failing), \
            patch.object(rt, "async_match_series", failing), \
            patch.object(rt, "_async_history_usage", failing), \
            patch.object(rt, "_async_mask_charged", failing), \
            caplog.at_level(logging.WARNING, logger="custom_components.cozify_han.nilm_runtime"):
        await rt.async_backfill_today()
    assert rt.store.rejudge is False
    assert plug.wh == pytest.approx(1000.0 * (min(600.0, now - t0)) / 3600.0, rel=0.01)
    assert plug.cost == pytest.approx(plug.wh / 1000.0 * 0.2, rel=0.01)
    assert plug.peak == 1000.0
    warned = [r.getMessage() for r in caplog.records
              if r.levelno == logging.WARNING and r.name == "custom_components.cozify_han.nilm_runtime"]
    assert len(warned) == 4                              # fridges, series, past days, chargers: one each
    assert rt._ready and shown == [True]


async def test_backfill_waits_for_live_data_when_the_recorder_fails(hass, mock_han, tmp_path):
    rt = await _runtime(hass, mock_han, tmp_path)
    rt._ready = False
    plug = rt.meters.add("sensor.plug_power", "Heater plug")
    with patch.object(rt, "_async_states", AsyncMock(side_effect=RuntimeError("purged"))):
        await rt.async_backfill_today()
    assert plug.wh == 0.0 and rt._ready is False
