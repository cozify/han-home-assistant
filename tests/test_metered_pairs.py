"""A step made by two measured devices switching together (issue #27)."""
import time
from collections import Counter
from itertools import count
from unittest.mock import patch

from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm.engine import NilmEngine
from custom_components.cozify_han.nilm.meters import Meters
from custom_components.cozify_han.nilm.signatures import Cycle
from custom_components.cozify_han.nilm.store import Store
from custom_components.cozify_han.nilm_runtime import EVENT_DETECTED, EVENT_UNKNOWN

from .common import MockConfigEntry, async_capture_events
from .conftest import HOST

T = 10_000.0
STEP = [830.0, 0.0, 855.0]          # two heaters, one on L1 and one on L3, switching on together


def _meters(*devices) -> Meters:
    """devices: (entity id, rise W, seconds from the step)"""
    m = Meters()
    for eid, rise, at in devices:
        m.add(eid, eid.title())
        m.set_value(eid, T + at, rise)
    return m


def _names(parts):
    return sorted(m.name for m, _, _ in parts)


def test_two_heaters_switching_together_are_both_named():
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 841.0, 2))
    assert m.match(T, sum(STEP)) is None                      # neither alone explains the step
    parts = m.explain(T, sum(STEP), STEP)
    assert _names(parts) == ["Heater_A", "Heater_B"]
    split = Meters.split(parts, STEP)
    # each heater gets the phase it is on, and together they are the whole step
    assert split == [[830.0, 0.0, 0.0], [0.0, 0.0, 855.0]]
    assert [sum(x) for x in zip(*split)] == STEP


def test_a_single_device_comes_first():
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 841.0, 2), ("sauna", 1700.0, 1))
    assert _names(m.explain(T, sum(STEP), STEP)) == ["Sauna"]


def test_two_pairs_that_fit_leave_the_step_unknown():
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 841.0, 2), ("heater_c", 846.0, 5))
    assert m.explain(T, sum(STEP), STEP) == []


def test_a_loose_single_and_a_pair_leave_the_step_unknown():
    # 1400 W is within the tolerance of a 1685 W step, but two heaters add up to it far better
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 841.0, 2), ("dryer", 1400.0, 0))
    assert m.explain(T, sum(STEP), STEP) == []
    # without the pair the loose single still names it, as before
    m = _meters(("dryer", 1400.0, 0))
    assert _names(m.explain(T, sum(STEP), STEP)) == ["Dryer"]


def test_changes_far_from_the_step_or_too_far_off_do_not_count():
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 841.0, 60))
    assert m.explain(T, sum(STEP), STEP) == []
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 400.0, 2))
    assert m.explain(T, sum(STEP), STEP) == []


def test_a_change_names_only_one_step():
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 841.0, 2))
    parts = m.explain(T, sum(STEP), STEP)
    m.claim(parts)
    assert m.explain(T + 5, sum(STEP), STEP) == []
    assert m.explain(T + 5, 834.0) == []                      # nor one of them alone
    m = _meters(("kettle", 2000.0, 0))
    m.claim(m.explain(T, 2000.0))
    assert m.match(T + 20, 2000.0) is None


def test_old_claims_are_forgotten_with_the_changes():
    m = _meters(("kettle", 2000.0, 0))
    m.claim(m.explain(T, 2000.0))
    for k in range(60):                                       # the device's change history rolls over
        m.set_value("kettle", T + 100 + k, 0.0 if k % 2 else 2000.0)
    m.claim([])
    assert m._claimed == set()


def test_off_steps_are_matched_with_falls():
    m = _meters(("heater_a", 834.0, -100), ("heater_b", 841.0, -100))
    m.set_value("heater_a", T - 3, 0.0)
    m.set_value("heater_b", T + 2, 0.0)
    off = [-x for x in STEP]
    assert _names(m.explain(T, sum(off), off)) == ["Heater_A", "Heater_B"]
    assert m.explain(T, sum(STEP), STEP) == []                # rises 100 s ago are out of the window
    split = Meters.split(m.explain(T, sum(off), off), off)
    assert [sum(x) for x in zip(*split)] == off


def test_a_car_and_its_charger_are_not_a_pair():
    m = _meters(("charger", 3700.0, 0), ("car", 3700.0, 5))
    m.meters["charger"].role, m.meters["car"].role = "charger", "vehicle"
    m.known_twins.add(frozenset(("charger", "car")))
    assert m.explain(T, 7400.0, [2466.0, 2467.0, 2467.0]) == []


def test_a_car_and_its_charger_with_a_third_device_are_one_explanation():
    m = _meters(("charger", 3700.0, 0), ("car", 3700.0, 5), ("heater", 2000.0, 3))
    m.meters["charger"].role, m.meters["car"].role = "charger", "vehicle"
    m.known_twins.add(frozenset(("charger", "car")))
    assert _names(m.explain(T, 5700.0, [1900.0, 1900.0, 1900.0])) == ["Charger", "Heater"]


def test_a_heat_pumps_corrected_power_is_its_part_of_the_split():
    m = _meters(("heat_pump", 800.0, -3), ("heater", 800.0, 2))
    m.add("heat_pump", "heat_pump", sxx=1.0, sxy=[1.3, 0.0, 0.0], n=20, role="climate")  # the meter sees 1.3 x
    step = [1440.0, 0.0, 400.0]
    parts = m.explain(T, 1840.0, step)
    split = dict(zip((p[0].entity_id for p in parts), Meters.split(parts, step)))
    assert split == {"heat_pump": [1040.0, 0.0, 0.0], "heater": [400.0, 0.0, 400.0]}


def test_a_heat_pump_is_matched_by_its_corrected_power():
    m = _meters(("heat_pump", 1000.0, 0))
    m.add("heat_pump", "heat_pump", sxx=1.0, sxy=[1.5, 0.0, 0.0], n=20, role="climate")  # the meter sees 1.5 x
    assert m.match(T, 1500.0) == "heat_pump"
    assert m.match(T, 1000.0) is None


def test_a_twins_duplicate_change_is_used_up_with_it():
    m = _meters(("charger", 3700.0, -30), ("heater", 2000.0, 3))
    m.add("car", "Car", role="vehicle")
    m.meters["charger"].role = "charger"
    m.known_twins.add(frozenset(("charger", "car")))
    m.claim(m.explain(T, 5700.0, [1900.0, 1900.0, 1900.0]))
    m.set_value("car", T + 30, 3700.0)                        # the car reports the same charging later
    assert m.match(T + 40, 3700.0) is None
    m.set_value("car", T + 50, 4700.0)                        # a change of another size is its own
    assert m.match(T + 50, 1000.0) == "Car"


def test_indoor_units_of_one_heat_pump_are_one_load_in_a_pair():
    m = _meters(("unit_a", 800.0, 0), ("unit_b", 800.0, 1), ("plug", 2000.0, 3))
    for e in ("unit_a", "unit_b"):
        m.meters[e].role = "climate"
    m.known_twins.add(frozenset(("unit_a", "unit_b")))
    assert len(m.explain(T, 2800.0, [2800.0, 0.0, 0.0])) == 2   # one heat pump and the plug
    assert m.explain(T, 1600.0, [1600.0, 0.0, 0.0]) == []      # never the compressor counted twice


def test_a_heat_pump_and_the_plug_that_feeds_it_use_up_each_others_copy():
    for first, copy in (("pump", "plug"), ("plug", "pump")):
        m = _meters((first, 1200.0, 0), ("heater", 900.0, 2))
        m.add(copy, copy, role="")
        m.meters["pump"].role = "climate"
        m.known_twins.add(frozenset(("pump", "plug")))
        m.claim(m.explain(T, 2100.0, [2100.0, 0.0, 0.0]))
        m.set_value(copy, T + 20, 1200.0)                     # the twin reports the same change later
        assert m.match(T + 30, 1200.0) is None


def test_twins_calibrated_differently_are_compared_as_corrected():
    m = _meters(("unit_a", 800.0, 0), ("heater", 900.0, 2))
    m.add("unit_b", "Unit_B", role="climate")
    m.meters["unit_a"].role = "climate"
    m.meters["unit_a"].scale = lambda: 1.5                    # 800 W reported, 1200 W on the meter
    m.meters["unit_b"].scale = lambda: 1.2                    # 1000 W reported, 1200 W on the meter
    m.known_twins.add(frozenset(("unit_a", "unit_b")))
    m.claim(m.explain(T, 2100.0, [2100.0, 0.0, 0.0]))
    m.set_value("unit_b", T + 20, 1000.0)
    assert m.match(T + 30, 1200.0) is None


def test_two_equal_heaters_taken_for_one_load_still_make_a_pair():
    m = _meters(("heater_a", 834.0, -3), ("heater_b", 841.0, 2))
    m.known_twins.add(frozenset(("heater_a", "heater_b")))     # alike enough for the twin rule
    assert _names(m.explain(T, sum(STEP), STEP)) == ["Heater_A", "Heater_B"]


def test_a_copy_of_the_meter_is_not_part_of_a_pair():
    m = _meters(("heater_a", 834.0, -3), ("mirror", 841.0, 2))
    m.meters["mirror"].mirror_hits = 10
    assert m.explain(T, sum(STEP), STEP) == []


def test_known_phases_must_fit_the_step():
    m = Meters()
    for eid in ("heater_a", "heater_b"):
        m.add(eid, eid, sxx=1.0, sxy=[1.0, 0.0, 0.0], n=10)   # both learned to be on L1
    m.set_value("heater_a", T - 3, 834.0)
    m.set_value("heater_b", T + 2, 841.0)
    assert m.explain(T, sum(STEP), STEP) == []                # the step is on L1 and L3
    m.meters["heater_b"].sxy = [0.0, 0.0, 1.0]                 # one on L3: it fits, phase by phase
    parts = m.explain(T, sum(STEP), STEP)
    assert len(parts) == 2
    split = Meters.split(parts, STEP)
    assert split[[p[0].entity_id for p in parts].index("heater_a")] == [830.0, 0.0, 0.0]
    # a device known to be on L2 alone cannot be part of a step with nothing on L2
    m.meters["heater_b"].sxy = [0.0, 1.0, 0.0]
    m.meters["heater_a"].sxx = 0.0                             # heater_a not known
    assert m.explain(T, sum(STEP), STEP) == []


def test_one_device_takes_the_whole_step():
    m = _meters(("sauna", 1700.0, 1))
    assert Meters.split(m.explain(T, sum(STEP), STEP), STEP) == [STEP]


def test_a_device_known_on_one_phase_gets_that_phase_in_the_split():
    m = _meters(("heater_a", 800.0, -3), ("heater_b", 800.0, 2))
    m.add("heater_a", "heater_a", sxx=1.0, sxy=[0.0, 0.0, 1.0], n=10)      # known to be on L3
    step = [800.0, 0.0, 800.0]
    parts = m.explain(T, 1600.0, step)
    split = Meters.split(parts, step)
    assert split[[p[0].entity_id for p in parts].index("heater_a")] == [0.0, 0.0, 800.0]


def test_a_single_device_on_another_phase_does_not_take_the_step():
    m = _meters(("heater_a", 800.0, -3), ("heater_b", 800.0, 2), ("oven", 1600.0, 0))
    m.add("oven", "oven", sxx=1.0, sxy=[0.0, 1.0, 0.0], n=10)               # known to be on L2
    step = [800.0, 0.0, 800.0]
    assert _names(m.explain(T, 1600.0, step)) == ["Heater_A", "Heater_B"]
    assert m.match(T, 1600.0) == "oven"                                      # without phases, as before


def test_a_known_rise_does_not_fit_a_fall_on_its_phase():
    m = _meters(("heater_a", 800.0, -3), ("boiler", 2000.0, 2))
    m.add("heater_a", "heater_a", sxx=1.0, sxy=[1.0, 0.0, 0.0], n=10)      # known on L1, boiler not
    assert m.explain(T, 2800.0, [-400.0, 1400.0, 1000.0]) == []          # L1 fell


def test_a_known_device_takes_its_part_first_and_the_other_the_rest():
    m = _meters(("heater_a", 800.0, -3), ("heater_b", 800.0, 2))
    m.add("heater_a", "heater_a", sxx=1.0, sxy=[1.0, 0.0, 0.0], n=10)      # known on L1
    step = [1200.0, 0.0, 400.0]
    parts = m.explain(T, 1600.0, step)
    split = dict(zip((p[0].entity_id for p in parts), Meters.split(parts, step)))
    assert split == {"heater_a": [800.0, 0.0, 0.0], "heater_b": [400.0, 0.0, 400.0]}


def test_split_in_proportion_when_the_phases_cannot_be_told():
    m = _meters(("heater_a", 800.0, -3), ("heater_b", 800.0, 2))
    step = [1600.0, 0.0, 0.0]                                  # both on L1
    parts = m.explain(T, 1600.0, step)
    assert [round(x) for x in Meters.split(parts, step)[0]] == [800, 0, 0]


def test_the_engine_stores_an_event_for_each_device(tmp_path):
    store = Store(tmp_path / "n.db")
    engine = NilmEngine(store)
    engine.namer = lambda cyc: [("Heater A", [830.0, 0.0, 0.0]), ("Heater B", [0.0, 0.0, 855.0])]
    got = engine._close(Cycle(T, T + 300, list(STEP), [10.0, 0.0, 10.0]))
    assert [r.label for r in got] == ["Heater A", "Heater B"]
    rows = store.db.execute("SELECT label, label_src, status, dp1, dp3, dq1 FROM cycles ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [("Heater A", "metered", "auto", 830.0, 0.0, 830 / 1685 * 10),
                                        ("Heater B", "metered", "auto", 0.0, 855.0, 855 / 1685 * 10)]
    store.close()


# --- in Home Assistant --------------------------------------------------------------

def _plug(reg, hass, key, name):
    plug = reg.async_get_or_create("sensor", "shelly", key, suggested_object_id=f"{key}_power",
                                   original_device_class="power", original_name=name)
    hass.states.async_set(plug.entity_id, "0", {"unit_of_measurement": "W", "device_class": "power",
                                                "friendly_name": name})
    return plug.entity_id


W = {"unit_of_measurement": "W", "device_class": "power"}


async def test_two_plugs_name_a_step_together_live(hass, mock_han, tmp_path):
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    a = _plug(reg, hass, "heater_a", "Heater A")
    b = _plug(reg, hass, "heater_b", "Heater B")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True}, entry_id="pair_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = entry.runtime_data.nilm
    assert {a, b} <= set(rt.meters.meters)
    detected = async_capture_events(hass, EVENT_DETECTED)
    unknown = async_capture_events(hass, EVENT_UNKNOWN)

    start = (int(time.time()) // 60 + 1000) * 60 + 5
    clock = count(start, 10)
    meter = lambda l1, l3: {"pi": [l1 + 100 + l3, l1, 100, l3], "pe": [0, 0, 0, 0], "r": [0, 0, 0, 0]}
    with patch("custom_components.cozify_han.nilm_runtime._now", lambda: next(clock)):
        for _ in range(30):
            await rt.async_process({"realtime": meter(100, 100)})
        hass.states.async_set(a, "834", W)                    # one plug reports before the meter ...
        await hass.async_block_till_done()
        await rt.async_process({"realtime": meter(930, 955)})
        hass.states.async_set(b, "841", W)                    # ... the other after it
        await hass.async_block_till_done()
        for _ in range(30):
            await rt.async_process({"realtime": meter(930, 955)})
        hass.states.async_set(a, "0", W)
        hass.states.async_set(b, "0", W)
        await hass.async_block_till_done()
        for _ in range(30):
            await rt.async_process({"realtime": meter(100, 100)})
    await hass.async_block_till_done()
    assert unknown == []
    assert sorted(e.data["label"] for e in detected) == ["Heater A", "Heater B"]
    rows = rt.store.db.execute("SELECT label, label_src, status, dp1, dp2, dp3 FROM cycles ORDER BY label").fetchall()
    assert [(r["label"], r["label_src"], r["status"]) for r in rows] == [
        ("Heater A", "metered", "auto"), ("Heater B", "metered", "auto")]
    assert rows[0]["dp3"] == 0.0 and rows[1]["dp1"] == 0.0     # each on its own phase
    assert round(sum(abs(r[k]) for r in rows for k in ("dp1", "dp2", "dp3"))) == 1685


async def test_replay_reads_the_devices_past_the_end_of_a_day_once(hass, mock_han, tmp_path):
    """A short step at the end of one day is named from a reading just after it; the next day's
    overlapping readings are not fed twice."""
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    a = _plug(reg, hass, "kettle", "Kettle")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True}, entry_id="replay_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = entry.runtime_data.nilm
    rt.store.db.execute("DELETE FROM cycles")
    engine = rt._history_engine([])
    S = 1_000_000.0
    phases = ["p1", "p2", "p3"]

    def han(rows):
        return {eid: [{"state": str(v[i]), "last_changed": S + t} for t, *v in rows] for i, eid in enumerate(phases)}

    day1 = han([(0, 100, 100, 100), (560, 1100, 100, 100), (580, 100, 100, 100)])
    day1[a] = [{"state": "0", "last_changed": S}, {"state": "1000", "last_changed": S + 603},
               {"state": "0", "last_changed": S + 640}]
    day2 = han([(600, 100, 100, 100)])
    day2[a] = [{"state": "0", "last_changed": S + 600}, {"state": "1000", "last_changed": S + 603},
               {"state": "0", "last_changed": S + 640}]
    summary = Counter()
    await hass.async_add_executor_job(rt._replay_chunk, engine, day1, phases, [], [], S, S + 600, 10.0, summary)
    await hass.async_add_executor_job(rt._replay_chunk, engine, day2, phases, [], [], S + 600, S + 1200, 10.0,
                                      summary)
    rows = rt.store.db.execute("SELECT label, label_src FROM cycles").fetchall()
    assert [tuple(r) for r in rows] == [("Kettle", "metered")]
    assert [d for _, d in engine.history_meters.meters[a].changes] == [1000.0, -1000.0]
