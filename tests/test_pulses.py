"""1.19.0: short pulses. The fixture is a real coffee (Jura E8 behind a plug, 2026-12-06 09:47 UTC)."""
import pytest

from custom_components.cozify_han.nilm import Library, NilmEngine, Store
from custom_components.cozify_han.nilm.detector import StepDetector
from custom_components.cozify_han.nilm.meters import Meters
from custom_components.cozify_han.nilm.signatures import Cycle

# Phase L2 every 10 s from 09:46:32; L1 and L3 had no steps.
L2 = [220, 201, 193, 164, 168, 179, 171, 135, 181, 1600, 140, 213, 178, 1622, 166, 1574, 1621, 1720,
      153, 1591, 564, 1574, 226, 199, 149, 184, 197]


def _engine():
    eng = NilmEngine(Store(":memory:"), Library.load_seed("sv"))
    # the cold start the user named the same morning: 1490 W on L2 for 50 s
    eng.label(eng.store.add_cycle(Cycle(1000.0, 1050.0, [0.0, 1490.0, 0.0], [0.0, 0.0, 0.0], 0.0)),
              "Jura E8 kaffemaskin", "kitchen")
    return eng


@pytest.mark.parametrize("lead", [0, 1, 8])        # also right after a reload: the tracker has no base
def test_a_coffee_is_all_pulses_of_the_coffee_machine(lead):
    eng = _engine()
    t0 = 100000.0
    for i, w in enumerate(L2[8 - lead:] + [190, 185, 180, 188]):
        eng.feed(t0 + i * 10, [521.0, float(w), 207.0])
    rows = eng.store.db.execute("SELECT * FROM cycles WHERE start >= ?", (t0,)).fetchall()
    named = [r for r in rows if r["label"] == "Jura E8 kaffemaskin"]
    assert 4 <= len(named) <= 6
    assert not [r for r in rows if r["label"] != "Jura E8 kaffemaskin"]      # nothing left to ask about
    on_time = sum(r["end"] - r["start"] for r in named)
    assert 60 <= on_time <= 90
    wh = sum((r["end"] - r["start"]) * abs(r["dp2"]) / 3600.0 for r in named)
    assert 24 <= wh <= 33                                                    # the plug's counter says 29; a reading across an edge counts whole


def test_one_noisy_sample_is_not_a_pulse_but_a_short_kettle_is():
    det = StepDetector()
    out = []
    for i, w in enumerate([200, 205, 198, 330, 201, 199, 204, 2200, 2210, 203, 198, 201, 200]):
        out += det.feed(i * 10.0, [float(w), 100.0, 100.0])
    assert [round(e.total, -2) for e in out] == [2000.0, -2000.0]


def test_a_plug_that_pulses_is_not_subtracted_and_stays_running_between_pulses():
    m = Meters()
    m.add("sensor.plug", "Jura E8 kaffemaskin")
    plug = m.meters["sensor.plug"]
    plug.sxx, plug.sxy, plug.n = 1e6, [0.0, 1e6, 0.0], 10             # its phase is known
    assert plug.shares()
    t = 1000.0
    for watts in (1431, 5, 1457, 1414, 5):                           # reported every 30 s
        m.set_value("sensor.plug", t, float(watts))
        m.han_sample(t, [500.0, 200.0, 200.0])
        t += 30
    assert plug.pulsed and plug.shares() is None and not m.subtracted()
    assert m.running(plug)                                           # 5 W between pulses is still one coffee
    m.han_sample(t + 600, [500.0, 200.0, 200.0])
    assert not m.running(plug)


def test_a_pulse_after_a_small_drift_and_phases_that_fall_a_reading_apart():
    """Seen live 2026-12-06 10:23 UTC: a 2 kW hob pulse was lost after the level had drifted 50 W,
    and a two-phase pulse left its on-step open (shown as running for hours)."""
    det = StepDetector()
    out = []
    for i, w in enumerate([475, 481, 525, 548, 527, 2627, 2596, 1681, 532, 538, 537, 539, 523]):
        out += det.feed(i * 10.0, [float(w), 100.0, 100.0])
    assert [round(e.total, -2) for e in out] == [2100.0, -2100.0]
    eng = NilmEngine(Store(":memory:"), Library.load_seed("sv"))
    two = [(240, 240), (240, 240), (260, 262), (274, 274), (263, 264), (1313, 1314), (1298, 1298),
           (1149, 266), (266, 266), (269, 269), (268, 269), (270, 269), (268, 268)]
    for i, (a, b) in enumerate(two):
        eng.feed(i * 10.0, [float(a), float(b), 100.0])
    assert not eng.open                                   # nothing is left "running"
    (row,) = eng.store.db.execute("SELECT * FROM cycles").fetchall()
    assert 20 <= row["end"] - row["start"] <= 30 and round(abs(row["dp1"]) + abs(row["dp2"]), -2) == 2100


async def test_a_toaster_on_the_coffee_machines_phase_is_not_the_coffee_machine(hass, mock_han, tmp_path):
    """Seen live 2026-12-06 18:01: 1397 W on L2 for 140 s was named Jura while its plug showed 0 W."""
    import time
    from custom_components.cozify_han.const import DOMAIN
    from .test_appliance_learning import _setup
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    rt.engine.label(rt.store.add_cycle(Cycle(1000.0, 1050.0, [0.0, 1490.0, 0.0], [0.0, 0.0, 0.0], 0.0)),
                    "Jura E8 kaffemaskin", "kitchen")
    rt.meters.add("sensor.plug_power", "Jura E8 kaffemaskin")
    plug = rt.meters.meters["sensor.plug_power"]
    plug.peak = 1450.0
    now = time.time()
    sig = next(s for s in rt.engine.library.sigs if s.name == "Jura E8 kaffemaskin")
    toast = Cycle(now - 150, now - 10, [0.0, 1397.0, 0.0], [0.0, 0.0, 0.0], 0.0)
    assert rt._judge(sig, toast) == "new"                     # the plug saw nothing: left for the user to name
    rt.meters.set_value("sensor.plug_power", now - 100, 1440.0)
    assert rt._judge(sig, toast) is None                      # the plug drew power then: it is the coffee machine
    pulse = Cycle(now - 20, now - 10, [0.0, 1440.0, 0.0], [0.0, 0.0, 0.0], 0.0)
    plug.last_on = 0.0
    assert rt._judge(sig, pulse) is None                      # too short for a slow plug to have reported
