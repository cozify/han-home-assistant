"""Tests for the appliance learning engine (no Home Assistant needed)."""
import importlib.util
import sys
from pathlib import Path

PKG = Path(__file__).parent.parent / "custom_components" / "cozify_han"
sys.path.insert(0, str(PKG))

import pytest  # noqa: E402

from nilm import NilmEngine, Store  # noqa: E402


def run(eng, segments, t0=1_700_000_000.0, step=10):
    """segments: list of (seconds, [p1,p2,p3]); returns results."""
    t, out = t0, []
    for dur, p in segments:
        for _ in range(int(dur / step)):
            out += eng.feed(t, list(p))
            t += step
    return out


@pytest.fixture
def eng(tmp_path):
    return NilmEngine(Store(tmp_path / "n.db"))


def test_single_phase_kettle_is_recognised(eng):
    res = run(eng, [(300, (200, 100, 100)), (120, (2200, 100, 100)), (300, (200, 100, 100))])
    assert len(res) == 1
    r = res[0]
    assert r.cycle.n_phases == 1
    assert 1900 < r.cycle.total_w < 2100
    assert r.label == "Vattenkokare"


def test_three_phase_sauna_is_recognised(eng):
    res = run(eng, [(300, (200, 200, 200)), (3600, (2500, 2500, 2500)), (300, (200, 200, 200))])
    assert len(res) == 1
    assert res[0].cycle.n_phases == 3
    # 1.18.0: a sauna, a charger and a water heater draw the same; power alone does not name it
    assert res[0].label is None and res[0].status == "new"
    assert "Bastuaggregat" in [s.name for s, _ in res[0].alternatives]


def test_three_phase_sauna_is_recognised_in_a_home_with_a_sauna_only(eng):
    eng.library.skip = {"ev_charger_3ph", "water_heater_3ph"}      # the household has neither
    res = run(eng, [(300, (200, 200, 200)), (3600, (2500, 2500, 2500)), (300, (200, 200, 200))])
    assert res[0].label == "Bastuaggregat"


def test_small_noise_does_not_create_events(eng):
    res = run(eng, [(600, (200, 100, 100)), (600, (230, 110, 90)), (600, (190, 95, 105))])
    assert res == []


def test_staggered_phase_steps_are_merged_into_one_event(eng):
    # three-phase load whose phases step a few seconds apart
    res = run(eng, [(300, (100, 100, 100)), (10, (2100, 100, 100)), (10, (2100, 2100, 100)),
                    (3600, (2100, 2100, 2100)), (300, (100, 100, 100))])
    assert len(res) == 1
    assert res[0].cycle.n_phases == 3


def test_unknown_cycle_is_learned_after_user_label(eng):
    seg = [(300, (200, 100, 100)), (900, (200, 100, 740)), (300, (200, 100, 100))]
    first = run(eng, seg)
    assert first and first[0].label is None            # 640 W: nothing in the seed fits
    eng.label(first[0].cycle_id, "Luftavfuktare")
    second = run(eng, seg, t0=1_700_100_000.0)
    assert second[0].label == "Luftavfuktare"
    assert second[0].score > 0.55


def test_mask_predicate_hides_known_loads(tmp_path):
    e = NilmEngine(Store(tmp_path / "m.db"), mask_pred=lambda ts: True)
    res = run(e, [(300, (200, 100, 100)), (900, (200, 100, 3700)), (300, (200, 100, 100))])
    assert res[0].label == "masked"
    assert e.store.count("new") == 0


def test_context_state_change_gives_a_hint(eng):
    """A hint device the user listed is suggested at once."""
    eng.trusted_hints = {"switch.garage_heater"}
    eng.store.add_context(1_700_000_300.0, "switch.garage_heater", "on")
    res = run(eng, [(300, (200, 100, 100)), (900, (200, 100, 740)), (300, (200, 100, 100))])
    assert res[0].label == "switch.garage_heater"


def test_ev_charger_is_masked_automatically(eng):
    eng.library.skip = {"sauna_heater", "water_heater_3ph"}        # the household has a car, no sauna
    res = run(eng, [(300, (200, 100, 100)), (7200, (2900, 2900, 2900)), (300, (200, 100, 100))])
    assert res[0].label is not None
    assert eng.store.count("masked") == 1
