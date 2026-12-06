"""1.21.4: a hint must be possible. A device called Fridge does not explain 6 kW on three phases."""
from custom_components.cozify_han.nilm import Library, NilmEngine, Store
from custom_components.cozify_han.nilm.signatures import Cycle, name_fits
from custom_components.cozify_han.nilm.meters import cycle_bucket


def _engine():
    eng = NilmEngine(Store(":memory:"), Library.load_seed("sv"))
    eng.refresh_personal()
    eng.hint_name = {"sensor.fridge": "Fridge", "sensor.sauna": "Sauna", "sensor.room": "Sovrummet"}.get
    return eng


def test_what_a_name_can_and_cannot_be():
    sigs = Library.load_seed("sv").sigs
    assert name_fits(sigs, "Fridge", 1, 110)
    assert name_fits(sigs, "Kylskåp", 1, 150)
    assert not name_fits(sigs, "Fridge", 3, 6300)       # the sauna's pulses while the fridge cooled
    assert not name_fits(sigs, "Fridge", 1, 1500)
    assert name_fits(sigs, "Sauna", 3, 6900)
    assert name_fits(sigs, "Sauna", 1, 2300)            # one element
    assert not name_fits(sigs, "Sauna", 1, 100)
    assert name_fits(sigs, "Sovrummet", 3, 6300)        # a room: nothing is known, so nothing is ruled out


def test_a_cooling_fridge_is_not_counted_for_sauna_pulses():
    eng = _engine()
    for i in range(8):
        eng.store.add_cycle(Cycle(1000.0 + i * 60, 1020.0 + i * 60, [2100.0] * 3, [0.0] * 3, 1.0))
    eng.store.add_cycle(Cycle(1200.0, 1500.0, [0.0, 110.0, 0.0], [0.0] * 3, 1.0))
    eng.late_hint("sensor.fridge", 1200.0)
    assert eng.store.best_assoc(cycle_bucket(3, 6300.0)) is None
    assert eng.store.best_assoc(cycle_bucket(1, 110.0))[0] == "sensor.fridge"
    eng.late_hint("sensor.room", 1200.0)                # an unknown name still counts everywhere
    assert eng.store.best_assoc(cycle_bucket(3, 6300.0))[0] == "sensor.room"


def test_old_impossible_hints_are_forgotten():
    eng = _engine()
    big, small = cycle_bucket(3, 6300.0), cycle_bucket(1, 110.0)
    for _ in range(7):
        eng.store.add_assoc(big, {"sensor.fridge"})
        eng.store.add_assoc(small, {"sensor.fridge"})
    cid = eng.store.add_cycle(Cycle(1000.0, 1020.0, [2100.0] * 3, [0.0] * 3, 1.0), None, 0.0, "Fridge", "auto:hint", "auto")
    ok = eng.store.add_cycle(Cycle(2000.0, 2300.0, [0.0, 110.0, 0.0], [0.0] * 3, 1.0), None, 0.0, "Fridge", "auto:hint", "auto")
    sigs = eng.library.sigs
    removed, cleared = eng.store.purge_impossible(
        lambda who, phases, watts, is_entity: name_fits(sigs, eng.hint_name(who) if is_entity else who, phases, watts))
    assert (removed, cleared) == (1, 1)
    assert eng.store.best_assoc(big) is None and eng.store.best_assoc(small)[1] == 7
    assert eng.store.get_cycle(cid)[1]["label"] is None and eng.store.get_cycle(cid)[1]["status"] == "new"
    assert eng.store.get_cycle(ok)[1]["label"] == "Fridge"
