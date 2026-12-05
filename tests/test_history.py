"""Learning from recorded history (1.2.0)."""
from custom_components.cozify_han.nilm import NilmEngine, Store
from custom_components.cozify_han.nilm.history import (
    context_changes, context_state, on_spans, resample)


# --- pure helpers -------------------------------------------------------

def test_resample_forward_fills_and_skips_unavailable():
    l1 = [(0, 100.0), (25, 1100.0), (60, None), (75, 100.0)]
    l2 = [(0, 50.0)]
    l3 = [(0, 50.0)]
    out = list(resample([l1, l2, l3], 0, 100, 10))
    ts = [t for t, _, _ in out]
    assert ts == [0, 10, 20, 30, 40, 50, 80, 90]          # 60 and 70: L1 unavailable
    assert out[3][1] == [1100.0, 50.0, 50.0]               # change at 25 is seen at 30
    assert out[-1][1] == [100.0, 50.0, 50.0]
    assert out[0][2] is None                                # no reactive series given


def test_resample_subtracts_export_and_passes_reactive():
    p = [[(0, 500.0)], [(0, 0.0)], [(0, 0.0)]]
    e = [[(0, 200.0)], [(0, 0.0)], [(0, 0.0)]]
    q = [[(0, -10.0)], [(0, 0.0)], [(0, 0.0)]]
    (_, net, react), = list(resample(p, 0, 10, 10, e, q))
    assert net == [300.0, 0.0, 0.0]
    assert react == [-10.0, 0.0, 0.0]


def test_on_spans_for_ev_charging():
    states = [(100, "Available"), (200, "Charging"), (900, "Finishing"), (1000, "Charging")]
    assert on_spans(states, {"charging"}, end=1500, pad=60) == [(140, 960), (940, 1560)]


def test_context_changes_power_sensor_as_on_off():
    states = [(0, "0.5"), (10, "1.0"), (20, "1200"), (30, "1180"), (40, "unavailable"), (50, "2")]
    assert context_changes(states) == [(20, "on"), (50, "off")]
    assert context_state("heat") == "heat"
    assert context_state("unknown") is None


def test_engine_skips_cycles_it_already_has():
    store = Store(":memory:")

    def run(engine):
        out = []
        t = 0
        for n, p in [(10, 100), (30, 1600), (10, 100)]:
            for _ in range(n):
                out += engine.feed(t, [p, 100.0, 100.0])
                t += 10
        return out

    first = run(NilmEngine(store))
    assert len(first) == 1
    again = NilmEngine(store)
    again.skip_existing = True
    assert run(again) == []
    assert again.skipped == 1
