"""The appliance learning runtime: evidence, devices around the house, editing, actions and lifecycle."""
import asyncio
import json
import logging
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.cozify_han import nilm_runtime
from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm.features import FEATURES
from custom_components.cozify_han.nilm.signatures import Cycle
from custom_components.cozify_han.nilm_runtime import (
    EVENT_UNKNOWN,
    NilmRuntime,
    _load_model,
    _timestamp,
    learning_owner,
)

from .common import MockConfigEntry, async_capture_events
from .conftest import HOST

POWER = {"unit_of_measurement": "W", "device_class": "power"}


async def _setup(hass, tmp_path, options=None, entry_id="misc_entry"):
    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True, **(options or {})}, entry_id=entry_id)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _hints(hass, rt, expected):
    """The hints are written in the executor, outside the tasks block_till_done waits for."""
    for _ in range(200):
        got = {(e, s) for e, s in _rows(rt, "SELECT entity, state FROM context")}
        if len(got) >= expected:
            break
        await asyncio.sleep(0.01)
    return got


def _rows(rt, sql, *args):
    return [tuple(r) for r in rt.store.db.execute(sql, args).fetchall()]


# --- small helpers ----------------------------------------------------------------------------

def test_times_from_the_recorder_in_every_shape():
    assert _timestamp(None) is None
    assert _timestamp(1700000000) == 1700000000.0
    assert _timestamp("2026-01-01T00:00:00+00:00") == dt_util.parse_datetime("2026-01-01T00:00:00+00:00").timestamp()
    assert _timestamp("not a time") is None
    assert _timestamp(dt_util.utc_from_timestamp(5.0)) == 5.0


def test_points_skip_rows_without_a_time():
    when = dt_util.utc_from_timestamp(200.0)
    rows = [{"state": "on", "last_changed": 100}, {"state": "off", "last_changed": "garbage"},
            {"state": "x"}, {"state": "off", "last_changed": when.isoformat()},
            SimpleNamespace(state="on", last_changed=dt_util.utc_from_timestamp(300.0))]
    assert NilmRuntime._points(rows) == [(100.0, "on"), (200.0, "off"), (300.0, "on")]
    assert NilmRuntime._points(None) == []


def test_a_broken_or_foreign_model_file_is_ignored_and_a_good_one_loaded(tmp_path, caplog):
    assert _load_model(str(tmp_path / "missing.json")) is None
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with caplog.at_level(logging.INFO):
        assert _load_model(str(bad)) is None
    assert any(r.levelno == logging.WARNING and "Ignoring appliance model" in r.getMessage() for r in caplog.records)
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"format": 1, "features": FEATURES, "classes": ["kettle", "sauna"], "trees": []}),
                    encoding="utf-8")
    caplog.clear()
    with caplog.at_level(logging.INFO):
        model = _load_model(str(good))
    assert model.classes == ["kettle", "sauna"]
    assert any("Loaded appliance model (2 classes)" in r.getMessage() for r in caplog.records)


async def test_no_learning_owner_without_an_entry_that_learns(hass):
    MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={}).add_to_hass(hass)
    assert learning_owner(hass) is None


# --- evidence: a measured charger, a warm sauna ---------------------------------------------------

async def test_a_sauna_step_needs_a_warm_sauna_and_a_measured_charger_takes_its_own_steps(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    now = time.time()
    sauna = SimpleNamespace(source="personal", name="Sauna", category="sauna", kind=None, id="p_sauna")
    car = SimpleNamespace(source="personal", name="Car", category="ev", kind=None, id="p_car")
    cyc = Cycle(now - 600, now - 10, [2000.0, 2000.0, 2000.0], [0.0, 0.0, 0.0], 0.0)

    assert rt._sauna_hot(Cycle(now - 9000, now - 8000, [1, 1, 1], [0, 0, 0], 0.0)) is None   # an old cycle
    assert rt._sauna_hot(cyc) is None                                     # no sauna temperature
    rt._kind["sensor.sauna_temperature"] = "temperature"
    rt._names["sensor.sauna_temperature"] = "Sauna"
    rt._kind["sensor.sauna_floor_temperature"] = "temperature"            # no reading: not counted
    hass.states.async_set("sensor.sauna_temperature", "25")
    assert rt._sauna_hot(cyc) is False
    assert rt._judge(sauna, cyc) == "new"                                  # a cold sauna is not the sauna
    rt.trends._hist["sensor.sauna_temperature"] = [(now - 600, 22.0)]
    assert rt._sauna_hot(cyc) is True                                      # getting warmer
    assert rt._judge(sauna, cyc) is None

    charger = rt.meters.add("sensor.wallbox_power", "Wallbox", role="charger")
    assert rt._judge(car, cyc) == "new"                                    # charging is measured, not guessed
    charger.changes.append((cyc.start, 6000.0))
    assert rt._judge(car, cyc) == "masked"
    rt.trends._hist["sensor.sauna_temperature"] = []
    assert rt._judge(sauna, cyc) == "masked"                               # the charger, not a cold sauna

    rt._mask_spans.append((now - 100, now + 100))
    assert rt._masked(now) is True


# --- counters and energy --------------------------------------------------------------------------

async def test_a_devices_own_counter_gives_its_energy_in_any_unit(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    m = rt.meters.add("sensor.heater_power", "Heater")
    m.wh = 100.0
    rt._names["sensor.heater_power"] = "Heater"
    rt._counters["sensor.heater_power"] = "sensor.heater_energy"
    assert rt._counter_kwh("sensor.heater_energy") is None                 # no state yet
    assert rt.meter_kwh(m) == pytest.approx(0.1)                           # what was added up
    hass.states.async_set("sensor.heater_energy", "12500", {"unit_of_measurement": "Wh"})
    assert rt._counter_kwh("sensor.heater_energy") == pytest.approx(12.5)
    hass.states.async_set("sensor.heater_energy", "0.0125", {"unit_of_measurement": "MWh"})
    assert rt._counter_kwh("sensor.heater_energy") == pytest.approx(12.5)
    hass.states.async_set("sensor.heater_energy", "14.5", {"unit_of_measurement": "kWh"})
    rt._counter_base["sensor.heater_power"] = 12.5
    assert rt.meter_kwh(m) == pytest.approx(2.0)
    assert rt.energy_kwh("Heater") == pytest.approx(2.0)
    await hass.async_add_executor_job(rt._read_counters)

    # a new day: the counters start again from what they show now
    rt._energy_day = "2000-01-01"
    await hass.async_add_executor_job(rt.refresh_energy)
    assert rt._counter_base["sensor.heater_power"] == pytest.approx(14.5)
    assert rt._energy_day == dt_util.now().date().isoformat()


async def test_one_device_is_not_a_group(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    m = rt.meters.add("sensor.lamp_power", "Lamp")
    rt._name_group("sensor.lamp_power")                  # no estimates: not a heat pump unit
    rt._name_group("sensor.not_followed")
    assert m.name == "Lamp" and rt.store.meter_names() == {}


# --- devices around the house ----------------------------------------------------------------------

async def test_devices_around_the_house_are_found_and_named(hass, mock_han, tmp_path):
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg, devs, areas = er.async_get(hass), dr.async_get(hass), ar.async_get(hass)
    source = MockConfigEntry(domain="test_source", entry_id="source_entry")
    source.add_to_hass(hass)
    living = areas.async_create("Living room")

    fridge_dev = devs.async_get_or_create(config_entry_id=source.entry_id, identifiers={("test_source", "fridge")},
                                          name="Kitchen Fridge")
    reg.async_get_or_create("sensor", "test_source", "fridge-t", device_id=fridge_dev.id,
                            suggested_object_id="kitchen_fridge_temperature",
                            original_device_class="temperature", original_name="Temperature")
    reg.async_get_or_create("sensor", "test_source", "room-t", suggested_object_id="living_temperature",
                            original_device_class="temperature", original_name="Living Temperature")
    reg.async_update_entity("sensor.living_temperature", area_id=living.id)

    heater_dev = devs.async_get_or_create(config_entry_id=source.entry_id, identifiers={("test_source", "heater")},
                                          name="Garage Heater")
    reg.async_get_or_create("sensor", "test_source", "heater-p", device_id=heater_dev.id,
                            suggested_object_id="garage_heater_power", original_device_class="power")
    reg.async_get_or_create("sensor", "test_source", "heater-e", device_id=heater_dev.id,
                            suggested_object_id="garage_heater_energy", original_device_class="energy",
                            capabilities={"state_class": "total_increasing"})
    nameless = devs.async_get_or_create(config_entry_id=source.entry_id, identifiers={("test_source", "x")}, name="?")
    reg.async_get_or_create("sensor", "test_source", "nameless-p", device_id=nameless.id,
                            suggested_object_id="nameless_power", original_device_class="power")
    reg.async_get_or_create("sensor", "test_source", "off-p", suggested_object_id="disabled_power",
                            original_device_class="power", disabled_by=er.RegistryEntryDisabler.USER)
    hass.states.async_set("sensor.garage_heater_power", "1.2", {"unit_of_measurement": "kW", "device_class": "power"})

    # energy measured earlier today is kept over a restart
    from custom_components.cozify_han.nilm.store import Store
    db = Store(nilm_runtime.db_path(hass, "found_entry"))
    db.save_daily(dt_util.now().date().isoformat(), [("sensor.garage_heater_power", 750.0, 0.2)])
    db.close()

    entry = await _setup(hass, tmp_path, entry_id="found_entry")
    rt = entry.runtime_data.nilm
    assert rt._names["sensor.kitchen_fridge_temperature"] == "Kitchen Fridge"
    assert rt._names["sensor.living_temperature"] == "Living room"
    assert rt._kind["sensor.living_temperature"] == "temperature"
    heater = rt.meters.meters["sensor.garage_heater_power"]
    assert heater.name == "Garage Heater" and heater.watts == 1200.0 and heater.wh == 750.0
    assert rt._counters["sensor.garage_heater_power"] == "sensor.garage_heater_energy"
    assert "sensor.nameless_power" not in rt.meters.meters
    assert "sensor.disabled_power" not in rt._kind
    assert rt._watts(SimpleNamespace(state="unavailable", attributes={})) is None


async def test_only_so_many_devices_are_followed(hass, mock_han, tmp_path):
    mock_han()
    reg = er.async_get(hass)
    for i in range(3):
        reg.async_get_or_create("switch", "test_source", f"s{i}", suggested_object_id=f"relay_{i}")
    with patch.object(nilm_runtime, "MAX_AUTO_ENTITIES", 2):
        entry = await _setup(hass, tmp_path)
    assert len(entry.runtime_data.nilm._kind) == 2


async def test_changes_of_followed_devices_become_hints(hass, mock_han, tmp_path):
    mock_han()
    reg = er.async_get(hass)
    reg.async_get_or_create("sensor", "test_source", "p", suggested_object_id="dryer_power",
                            original_device_class="power", original_name="Dryer")
    reg.async_get_or_create("sensor", "test_source", "t", suggested_object_id="boiler_temperature",
                            original_device_class="temperature", original_name="Boiler")
    reg.async_get_or_create("climate", "test_source", "c", suggested_object_id="heat_pump")
    reg.async_get_or_create("switch", "test_source", "s", suggested_object_id="pump")
    hass.states.async_set("sensor.dryer_power", "0", POWER)
    hass.states.async_set("climate.heat_pump", "heat", {"hvac_action": "idle"})
    hass.states.async_set("switch.pump", "off")
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    assert rt._kind["sensor.dryer_power"] == "power" and rt._kind["climate.heat_pump"] == "climate"

    clock = iter(range(int(time.time()), int(time.time()) + 100000, 60))
    with patch.object(nilm_runtime, "_now", lambda: next(clock)):
        hass.states.async_set("sensor.dryer_power", "1500", POWER)
        hass.states.async_set("climate.heat_pump", "heat", {"hvac_action": "heating"})
        hass.states.async_set("switch.pump", "on")
        hass.states.async_set("switch.pump", "on", {"changed": "attribute only"})    # no change of state
        hass.states.async_set("sensor.dryer_power", "unavailable", POWER)
        hass.states.async_remove("switch.pump")
        for value in (40.0, 40.1, 41.0, 42.5, 44.0, 46.0, 48.0, 50.0):                 # the boiler heats
            hass.states.async_set("sensor.boiler_temperature", str(value))
        await hass.async_block_till_done()
    got = await _hints(hass, rt, 4)
    assert ("sensor.dryer_power", "on") in got and ("climate.heat_pump", "heating") in got
    assert ("switch.pump", "on") in got and ("sensor.boiler_temperature", "heating") in got
    assert list(rt.meters.meters["sensor.dryer_power"].changes)[-1][1] == 0.0        # unknown from then on


async def test_hint_rows_show_one_row_per_device(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    rt._names.update({"switch.a": "Pump", "switch.b": "Pump"})
    rt.store.db.executemany("INSERT INTO assoc VALUES (?,?,?)",
                            [("1:30", "switch.a", 9), ("1:30", "switch.b", 5), ("x:y", "switch.c", 3)])
    rows = await hass.async_add_executor_job(rt.hint_rows)
    assert rows == [{"name": "Pump", "entity": "switch.a", "phases": 1, "power_w": round(1.2 ** 30), "count": 9},
                    {"name": "switch.c", "entity": "switch.c", "phases": None, "power_w": None, "count": 3}]


async def test_devices_the_meter_never_answers_are_logged_once(hass, mock_han, tmp_path, caplog):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    with patch.object(rt.engine, "update_reliability", return_value={"switch.far"}), caplog.at_level(logging.INFO):
        rt.refresh_reliability()
        rt.refresh_reliability()
    assert len([r for r in caplog.records if "never reacts to" in r.getMessage()]) == 1


async def test_stale_and_impossible_hints_are_forgotten_with_a_log(hass, mock_han, tmp_path, caplog):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    with patch.object(rt.store, "purge_hints", return_value=(2, 1)), \
            patch.object(rt.store, "purge_impossible", return_value=(1, 1)), caplog.at_level(logging.INFO):
        await hass.async_add_executor_job(rt.purge_stale_hints)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "Forgot 2 hint counts and 1 suggestions" in text and "Forgot 1 hint counts and 1 names" in text


# --- what is shown -----------------------------------------------------------------------------------

async def test_a_measured_charger_and_a_watched_fridge_hide_the_guesses(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    now = time.time()
    rt.engine.label(rt.store.add_cycle(Cycle(now - 7200, now - 3600, [3600.0, 3600.0, 3600.0], [0, 0, 0], 0.0)),
                    "My car", "ev")
    rt.engine.refresh_personal()
    assert "My car" in rt.appliances()
    m = rt.meters.add("sensor.wallbox_power", "Wallbox", role="charger")
    m.peak = m.watts = 7000.0
    rt._auto_names.update({"Charging": "ev", "Freezer": "cooling", "Kettle": "kitchen"})
    rt.thermal = {"Fridge": {"power_w": 90, "running": False, "kwh": 0.5, "day": 0}}
    shown = rt.appliances()
    assert "My car" not in shown and "Charging" not in shown and "Freezer" not in shown
    assert shown["Fridge"] == "cooling" and shown["Kettle"] == "kitchen"


async def test_an_open_step_tells_whether_an_appliance_runs(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    now = time.time()
    mine = SimpleNamespace(name="Kettle", source="personal", dur_max_s=300.0)
    seed = SimpleNamespace(name="Kettle", source="seed", dur_max_s=200.0)
    other = SimpleNamespace(name="Oven", source="personal", dur_max_s=300.0)
    step = lambda age: SimpleNamespace(ts=now - age)
    cases = [
        ([(step(10), None, 0.9), (step(10), other, 0.9)], False),     # not this appliance
        ([(step(5000), mine, 0.9)], False),                            # it never runs this long
        ([(step(300), seed, 0.9)], False),                             # nor does this kind of appliance
        ([(step(10), mine, 0.5)], False),                              # too unsure
        ([(step(10), mine, 0.9)], True),
    ]
    for estimates, expected in cases:
        with patch.object(rt, "active_estimates", return_value=estimates), \
                patch.object(rt.engine.library, "sigs", [mine, other]):
            assert rt.running("Kettle", now=now) is expected


# --- correcting from the dashboard ---------------------------------------------------------------------

async def _recognised(rt, hass):
    now = time.time()
    step = lambda t: Cycle(t, t + 900, [0.0, 2100.0, 0.0], [0.0, 0.0, 0.0], 0.0)
    labels = {rt.engine._close(step(now - 9000 + i * 1000)).label for i in range(6)}
    await hass.async_add_executor_job(rt.refresh_stats)
    (guess,) = labels
    assert rt.source(guess) == "recognised"
    return guess


async def test_renaming_a_guess_makes_it_your_own(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    guess = await _recognised(rt, hass)
    await rt.async_rename(guess, "Water heater in the shed")
    assert rt.source("Water heater in the shed") == "named" and guess not in rt.appliances()
    with pytest.raises(ServiceValidationError) as err:
        await rt.async_rename("Water heater in the shed", "  ")
    assert err.value.translation_key == "enter_name"
    with pytest.raises(ServiceValidationError) as err:
        await rt.async_confirm("Nothing like this")
    assert err.value.translation_key == "pick_appliance"


async def test_what_you_measure_or_watch_cannot_be_renamed_or_removed_here(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    rt.thermal = {"Fridge": {"power_w": 90, "running": False, "kwh": 0.5, "day": 0}}
    with pytest.raises(ServiceValidationError) as err:        # what you watch can be renamed, not removed
        await rt.async_forget("Fridge")
    assert err.value.translation_key == "measured_name"
    with pytest.raises(ServiceValidationError) as err:
        await rt.async_forget("Nothing like this")
    assert err.value.translation_key == "pick_appliance"


async def test_a_one_tap_name_of_a_known_appliance_takes_its_category(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    now = time.time()
    rt.engine.label(rt.store.add_cycle(Cycle(now - 9000, now - 8700, [0.0, 0.0, 640.0], [0, 0, 0], 0.0)),
                    "Dehumidifier", "laundry")
    rt.engine.refresh_personal()
    cid = rt.store.add_cycle(Cycle(now - 600, now - 300, [0.0, 0.0, 900.0], [0, 0, 0], 0.0))
    rt.stats = {**rt.stats, "unknown_events": [{"id": cid, "choices": ["Dehumidifier"], "suggestion": None,
                                                "start": now - 600, "end": now - 300, "power_w": 900}]}
    rt.async_pick(cid)
    with patch.object(rt, "async_label_picked", return_value="Dehumidifier") as label:
        assert await rt.async_choose(0) == "Dehumidifier"
    label.assert_awaited_once()
    assert rt.naming["name"] == "Dehumidifier" and rt.naming["category"] == "laundry"


# --- readings in ----------------------------------------------------------------------------------------

async def test_readings_that_cannot_be_read_are_skipped(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    with patch.object(rt, "_feed") as feed:
        await rt.async_process({"realtime": {"pi": [100]}})
        await rt.async_process({"realtime": {"pi": [300, "x", 100, 100]}})
    feed.assert_not_called()


async def test_an_event_named_by_a_hint_is_offered_as_the_suggestion(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    unknown = async_capture_events(hass, EVENT_UNKNOWN)
    now = time.time()
    res = SimpleNamespace(cycle_id=7, cycle=Cycle(now - 300, now, [1200.0, 0, 0], [0, 0, 0], 0.0),
                          label="Garage heater", score=0.4, alternatives=[], status="new", source="context")
    masked = SimpleNamespace(**{**vars(res), "cycle_id": 8, "status": "masked"})
    with patch.object(rt, "_feed", return_value=[masked, res]):
        await rt.async_process({"realtime": {"pi": [1400, 1200, 100, 100]}})
    await hass.async_block_till_done()
    assert [e.data["cycle_id"] for e in unknown] == [7]
    assert unknown[0].data["suggestion"] == "Garage heater"


# --- learning from history ------------------------------------------------------------------------------

async def test_history_is_refused_while_it_runs_and_without_the_phase_sensors(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    rt._replaying = True
    with pytest.raises(HomeAssistantError, match="already running"):
        await rt.async_learn_from_history(1)
    rt._replaying = False
    with patch.object(rt, "_own_entity", return_value=None), pytest.raises(HomeAssistantError, match="L1-L3"):
        await rt.async_learn_from_history(1)
    assert rt._replaying is False


async def test_history_reads_the_charger_and_the_hints_first(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path, {"appliance_mask_entities": ["sensor.wallbox_status"],
                                          "appliance_context_entities": ["switch.pump"]})
    rt = entry.runtime_data.nilm
    end = time.time()
    start = end - 3 * 3600
    power = ["sensor.l1", "sensor.l2", "sensor.l3"]

    async def states(_start, _end, ids):
        if ids == ["sensor.wallbox_status", "switch.pump"]:
            return {"sensor.wallbox_status": [{"state": "charging", "last_changed": start + 60},
                                              {"state": "available", "last_changed": start + 900}],
                    "switch.pump": [{"state": "off", "last_changed": start},
                                    {"state": "on", "last_changed": start + 120},
                                    {"state": "off", "last_changed": start + 600}]}
        return {eid: [{"state": "100", "last_changed": start}] for eid in ids}

    with patch.object(rt, "_async_states", states):
        result = await rt.async_learn_from_history(1, power)
    assert result["hint_changes"] >= 1 and result["cycles_found"] == 0
    assert ("switch.pump", "on") in {(e, s) for e, s in _rows(rt, "SELECT entity, state FROM context")}
    spans, _added = rt._prepare_small(await states(None, None, ["sensor.wallbox_status", "switch.pump"]),
                                      ["sensor.wallbox_status"], [], end)
    assert spans and spans[0][0] <= start + 60 <= spans[0][1]


async def test_a_replayed_cycle_with_a_hint_counts_as_suggested(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    hit = SimpleNamespace(status="new", source="context")
    engine = SimpleNamespace(feed=lambda ts, p, q: [hit] if ts == 0 else [], skipped=0)
    from collections import Counter
    summary = Counter()
    rows = {"sensor.l1": [{"state": "100", "last_changed": 0}]}
    rt._replay_chunk(engine, rows, ["sensor.l1"], [], [], 0.0, 30.0, 10.0, summary)
    assert summary["cycles"] == 1 and summary["suggested"] == 1 and summary["new"] == 1


# --- lifecycle and actions ----------------------------------------------------------------------------------

async def test_a_start_that_fails_late_stops_what_it_started(hass, mock_han, tmp_path, caplog):
    mock_han()
    stopped = []
    original = NilmRuntime.async_stop

    async def stop(self):
        stopped.append(self)
        await original(self)

    with patch.object(NilmRuntime, "purge_stale_hints", side_effect=RuntimeError("broken")), \
            patch.object(NilmRuntime, "async_stop", stop):
        entry = await _setup(hass, tmp_path)
    assert entry.runtime_data.nilm is None and len(stopped) == 1
    assert hass.states.get("sensor.cozify_han_power_import_l1") is not None


async def test_a_failing_cleanup_after_a_failed_start_is_only_logged(hass, mock_han, tmp_path, caplog):
    mock_han()
    with patch.object(nilm_runtime, "NilmRuntime", side_effect=RuntimeError("broken")), \
            patch.object(nilm_runtime.Store, "close", side_effect=OSError("disk gone")), \
            caplog.at_level(logging.DEBUG):
        entry = await _setup(hass, tmp_path)
    assert entry.runtime_data.nilm is None
    assert any("failed too" in r.getMessage() for r in caplog.records)
    assert nilm_runtime.OWNER not in hass.data.get(DOMAIN, {})


async def test_actions_need_learning_and_the_right_han(hass, mock_han, tmp_path):
    mock_han()
    plain = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={}, entry_id="plain_entry")
    plain.add_to_hass(hass)
    hass.config.config_dir = str(tmp_path)
    assert await hass.config_entries.async_setup(plain.entry_id)
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError, match="not turned on"):
        await hass.services.async_call(DOMAIN, "ignore_cycle", {"cycle_id": 1}, blocking=True)
    assert await hass.config_entries.async_unload(plain.entry_id)

    entry = await _setup(hass, tmp_path)
    with pytest.raises(HomeAssistantError, match="another Cozify HAN"):
        await hass.services.async_call(DOMAIN, "learn_from_history", {"days": 1, "entry_id": "other"},
                                       blocking=True, return_response=True)
    rt = entry.runtime_data.nilm
    now = time.time()
    cid = rt.store.add_cycle(Cycle(now - 600, now - 300, [0.0, 0.0, 900.0], [0, 0, 0], 0.0))
    await hass.services.async_call(DOMAIN, "ignore_cycle", {"cycle_id": cid}, blocking=True)
    assert _rows(rt, "SELECT status FROM cycles WHERE id=?", cid) == [("ignored",)]


async def test_a_charger_status_masks_its_steps_and_a_hint_device_is_recorded(hass, mock_han, tmp_path):
    mock_han()
    hass.states.async_set("sensor.wallbox_status", "available")
    hass.states.async_set("switch.pump", "off")
    entry = await _setup(hass, tmp_path, {"appliance_mask_entities": ["sensor.wallbox_status"],
                                          "appliance_context_entities": ["switch.pump"]})
    rt = entry.runtime_data.nilm
    t0 = 1_800_000_000.0
    with patch.object(nilm_runtime, "_now", return_value=t0):
        hass.states.async_set("sensor.wallbox_status", "charging")
        hass.states.async_set("switch.pump", "on")
        hass.states.async_set("switch.pump", "on", {"changed": "attribute only"})
    with patch.object(nilm_runtime, "_now", return_value=t0 + 3600):
        hass.states.async_set("sensor.wallbox_status", "unavailable")      # a short drop keeps it charging
        assert rt._masked(t0 + 1800) is True
        hass.states.async_set("sensor.wallbox_status", "available")
    await hass.async_block_till_done()
    assert rt._mask_spans[-1] == (t0 - 60, t0 + 3660) and not rt._mask_open
    assert rt._masked(t0 + 1800) is True and not rt._masked(t0 + 7200)
    assert await _hints(hass, rt, 1) == {("switch.pump", "on")}


async def test_dashboard_actions_without_a_pick_are_refused(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    for action, key in ((rt.async_rename("Nothing like this", "New"), "pick_appliance"),
                        (rt.async_ignore_picked(), "pick_event")):
        with pytest.raises(ServiceValidationError) as err:
            await action
        assert err.value.translation_key == key
    guess = await _recognised(rt, hass)
    await rt.async_confirm(guess)
    with pytest.raises(ServiceValidationError) as err:
        await rt.async_confirm(guess)                     # it is yours now
    assert err.value.translation_key == "nothing_to_confirm"


async def test_an_appliance_picked_for_a_change_closes_by_itself(hass, mock_han, tmp_path):
    """The pick is shared by every screen, so it closes after EDIT_OPEN_S; the timer runs in the event loop."""
    from datetime import timedelta

    from .common import async_fire_time_changed

    mock_han()
    entry = await _setup(hass, tmp_path)
    rt = entry.runtime_data.nilm
    guess = await _recognised(rt, hass)
    rt.async_edit(name=guess)
    rt.async_edit(new="Shed")                                   # a second change restarts the timer
    assert rt.editing["name"] == guess and rt.editing["new"] == "Shed"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=nilm_runtime.EDIT_OPEN_S + 1))
    await hass.async_block_till_done()
    assert rt.editing["name"] is None and rt.editing["new"] == ""
