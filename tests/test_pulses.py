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
