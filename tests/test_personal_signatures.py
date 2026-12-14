"""Naming an appliance that has several power levels, and naming earlier cycles (1.4.1)."""

from custom_components.cozify_han.nilm import NilmEngine, Store
from custom_components.cozify_han.nilm.signatures import Cycle


def _cycle(store, t, p1, p2, p3, dur=20):
    return store.add_cycle(Cycle(t, t + dur, [p1, p2, p3], [0, 0, 0], 2.0))


def test_each_power_level_gets_its_own_signature():
    store = Store(":memory:")
    engine = NilmEngine(store)
    a = _cycle(store, 0, 2290, 2290, 2290)        # all three elements
    b = _cycle(store, 100, 2270, 2270, 0)         # two of them
    c = _cycle(store, 200, 2320, 0, 0)            # one
    for cid in (a, b, c):
        engine.label(cid, "Bastun", "heating")
    sigs = sorted((s for s in engine.library.sigs if s.source == "personal"), key=lambda s: s.power_w)
    assert [round(s.power_w) for s in sigs] == [2320, 4540, 6870]
    assert {s.name for s in sigs} == {"Bastun"}
    # a new full-power cycle is recognised
    new = Cycle(1000, 1020, [2280, 2280, 2280], [0, 0, 0], 2.0)
    best = engine.library.match(new)[0]
    assert best[0].name == "Bastun" and best[1] >= 0.55


def test_same_level_is_averaged():
    store = Store(":memory:")
    engine = NilmEngine(store)
    for i, p in enumerate((2200, 2300, 2250)):
        engine.label(_cycle(store, i * 100, p, p, p), "Bastun")
    sigs = [s for s in engine.library.sigs if s.source == "personal"]
    assert len(sigs) == 1 and sigs[0].n == 3


def test_labelling_names_earlier_unknown_cycles():
    store = Store(":memory:")
    engine = NilmEngine(store)
    old = [_cycle(store, i * 60, 2290, 2290, 2290) for i in range(5)]
    other = _cycle(store, 999, 1200, 0, 0)
    engine.label(old[0], "Bastun", "heating")
    for cid in old[1:]:
        assert store.get_cycle(cid)[1]["label"] == "Bastun"
        assert store.get_cycle(cid)[1]["status"] == "auto"
    assert store.get_cycle(other)[1]["label"] is None


def test_upgrade_rebuilds_averaged_signature(tmp_path):
    """A 1.4.0 database where three power levels were averaged into one signature."""
    path = tmp_path / "old.db"
    store = Store(path)
    ids = [_cycle(store, 0, 2290, 2290, 2290), _cycle(store, 100, 2270, 2270, 0), _cycle(store, 200, 2320, 0, 0)]
    for cid in ids:
        store.set_label(cid, "Bastun", "user")
    store.db.execute("DELETE FROM personal")
    store.db.execute("INSERT INTO personal(id,name,category,phases,power_w,power_var,dur_min,dur_max,n) VALUES ('p_bastun','Bastun','heating',3,4577,0,20,20,3)")
    store.db.execute("PRAGMA user_version = 1")
    store.db.commit()
    store.close()

    upgraded = Store(path)
    rows = upgraded.db.execute("SELECT power_w, category FROM personal ORDER BY power_w").fetchall()
    assert [round(r["power_w"]) for r in rows] == [2320, 4540, 6870]
    assert {r["category"] for r in rows} == {"heating"}
    assert upgraded.db.execute("PRAGMA user_version").fetchone()[0] == 5


def test_shape_tells_a_sauna_from_a_charger(tmp_path):
    """1.14.0: same power and phases, but the sauna starts at once with no reactive power."""
    from custom_components.cozify_han.nilm import NilmEngine
    from custom_components.cozify_han.nilm.signatures import Cycle
    store = Store(tmp_path / "shape.db")
    eng = NilmEngine(store)
    eng.library.sigs = []
    for i in range(3):          # the sauna the user named: two elements on L1+L2, instant, resistive
        cid = store.add_cycle(Cycle(1000.0 * i, 1000.0 * i + 300, [2250, 2250, 0], [5, 5, 0], 0.0))
        eng.label(cid, "Bastun", "sauna")
    sig = next(s for s in eng.library.sigs if s.name == "Bastun")
    assert sig.rise_s == 0 and sig.q_ratio < 0.01 and sig.split[2] == 0
    sauna = Cycle(9000.0, None, [2260, 2240, 0], [4, 6, 0], 0.0)
    charger = Cycle(9000.0, None, [1500, 1500, 1500], [150, 150, 150], 30.0)   # ramps, balanced, some reactive
    same_power_other_phases = Cycle(9000.0, None, [0, 2250, 2250], [5, 5, 0], 0.0)
    best = lambda c: next((v for s, v in eng.library.match(c) if s.name == "Bastun"), 0.0)   # noqa: E731
    assert best(sauna) > 0.8
    assert best(charger) < 0.2 and best(same_power_other_phases) < 0.4


def test_a_short_blip_is_not_named_from_a_thin_signature():
    """A kettle or coffee machine switched on for ten seconds must not become a toaster by guess."""
    store = Store(":memory:")
    engine = NilmEngine(store)
    toast = _cycle(store, 0, 1400, 0, 0, dur=120)
    engine.label(toast, "Brödrost", "kitchen")
    blip = _cycle(store, 500, 1450, 0, 0, dur=10)
    engine.reclassify()
    assert store.get_cycle(blip)[1]["label"] is None
    # three named examples later the same blip is recognised
    for i in range(1, 3):
        engine.label(_cycle(store, 1000 * i, 1400, 0, 0, dur=10), "Brödrost", "kitchen")
    again = _cycle(store, 5000, 1420, 0, 0, dur=10)
    engine.reclassify()
    assert store.get_cycle(again)[1]["label"] == "Brödrost"
