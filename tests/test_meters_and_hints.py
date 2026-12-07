"""Metered devices, temperature trends and learned hints (1.6.0)."""
import time
from itertools import count
from unittest.mock import patch

from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm import NilmEngine, Store
from custom_components.cozify_han.nilm.meters import Meters, TrendTracker
from custom_components.cozify_han.nilm.signatures import Cycle
from custom_components.cozify_han.nilm_runtime import EVENT_DETECTED

from .conftest import HOST


# --- pure helpers -----------------------------------------------------------

def _charge(meters, charger, t0, minutes, kw_by_minute, base=(300.0, 300.0, 300.0)):
    """Simulate a 3-phase charger that splits its power evenly, sampled every 10 s."""
    t = t0
    for minute in range(minutes):
        w = kw_by_minute(minute) * 1000.0
        meters.set_value(charger, t, w)
        for _ in range(6):
            meters.han_sample(t, [base[i] + w / 3 for i in range(3)])
            t += 10
    return t


def test_phase_shares_are_learned_and_subtracted():
    m = Meters()
    m.add("sensor.wallbox_power", "Acme Car")
    # charging power steps up and down every few minutes
    _charge(m, "sensor.wallbox_power", 0, 30, lambda i: [0, 6, 6, 3, 3, 9, 9, 0][i % 8])
    shares = m.meters["sensor.wallbox_power"].shares()
    assert shares is not None
    assert all(abs(s - 1 / 3) < 0.05 for s in shares)
    m.meters["sensor.wallbox_power"].watts = 6000
    res = m.residual([2300.0, 2300.0, 2300.0])
    assert all(abs(v - 300) < 100 for v in res)       # only the rest of the house is left


def test_unlearned_device_is_not_subtracted_but_names_a_matching_step():
    m = Meters()
    m.add("sensor.plug_power", "Garagevärme")
    m.set_value("sensor.plug_power", 100.0, 0.0)
    m.set_value("sensor.plug_power", 110.0, 1180.0)
    assert m.residual([1500.0, 100.0, 100.0]) == [1500.0, 100.0, 100.0]
    assert m.match(105.0, 1200.0) == "Garagevärme"
    assert m.match(105.0, 2500.0) is None            # different size
    assert m.match(400.0, 1200.0) is None            # too far in time


def test_temperature_trend_gives_onset():
    tr = TrendTracker()
    hits = [tr.add("sensor.bastu_temp", t, v) for t, v in
            [(0, 22.0), (60, 22.1), (120, 23.0), (180, 24.5), (240, 26.0), (300, 28.0)]]
    found = [h for h in hits if h]
    assert found == [(60, "heating")] or found[0][1] == "heating"
    assert found[0][0] <= 60


# --- engine: learned hints -------------------------------------------------------

def _cycle_with_hint(eng, store, t, entity, p1=1200.0):
    store.add_context(t, entity, "on")
    return eng._close(Cycle(t, t + 300, [p1, 0, 0], [0, 0, 0], 2.0))


def test_discovered_hint_needs_repetition_then_names_automatically(tmp_path):
    store = Store(tmp_path / "h.db")
    eng = NilmEngine(store)
    eng.library.sigs = []                                # no starter guesses in the way
    eng.hint_name = lambda e: "Garagevärme"
    first = _cycle_with_hint(eng, store, 1000.0, "switch.garage")
    assert first.label is None                           # once could be chance
    second = _cycle_with_hint(eng, store, 5000.0, "switch.garage")
    assert second.label == "Garagevärme" and second.status == "new"     # suggestion
    for i in range(3):
        last = _cycle_with_hint(eng, store, 9000.0 + i * 4000, "switch.garage")
    assert last.label == "Garagevärme" and last.status == "auto"        # names itself


def test_device_the_meter_never_answers_is_not_suggested(tmp_path):
    """1.12.1: a device in another building changes all the time without the meter reacting."""
    store = Store(tmp_path / "u.db")
    eng = NilmEngine(store)
    eng.library.sigs = []
    eng.hint_name = lambda e: e
    for i in range(60):                                  # 60 changes, no power event near any of them
        store.add_context(100000.0 + i * 600, "sensor.rosebo_lv", "heating")
    for i in range(8):                                   # a lamp that does match the meter
        t = 200000.0 + i * 4000
        store.add_context(t, "switch.garage", "on")
        store.add_cycle(Cycle(t + 2, t + 300, [1200.0, 0, 0], [0, 0, 0], 2.0))
    assert eng.update_reliability(0.0) == {"sensor.rosebo_lv"}
    store.add_context(500000.0, "sensor.rosebo_lv", "heating")
    store.add_context(500000.0, "switch.garage", "on")
    eng._close(Cycle(500000.0, 500300.0, [1200.0, 0, 0], [0, 0, 0], 2.0))
    t2 = 510000.0
    store.add_context(t2, "sensor.rosebo_lv", "heating")
    store.add_context(t2, "switch.garage", "on")
    got = eng._close(Cycle(t2, t2 + 300, [1200.0, 0, 0], [0, 0, 0], 2.0))
    assert got.label == "switch.garage"                  # never the one the meter does not answer
    eng.trusted_hints = {"sensor.rosebo_lv"}             # unless the user listed it themselves
    t3 = 520000.0
    store.add_context(t3, "sensor.rosebo_lv", "heating")
    assert eng._close(Cycle(t3, t3 + 300, [1200.0, 0, 0], [0, 0, 0], 2.0)).label == "sensor.rosebo_lv"


def test_late_temperature_hint_suggests_earlier_cycle(tmp_path):
    store = Store(tmp_path / "l.db")
    eng = NilmEngine(store)
    eng.library.sigs = []
    eng.hint_name = lambda e: "Bastun"
    ids = []
    for t in (1000.0, 9000.0):
        r = eng._close(Cycle(t, t + 20, [2300, 2300, 2300], [0, 0, 0], 2.0))
        ids.append(r.cycle_id)
        eng.late_hint("sensor.ruuvi_bastu", t + 60)
    assert store.get_cycle(ids[1])[1]["label"] == "Bastun"


# --- in Home Assistant --------------------------------------------------------------

async def test_metered_device_names_the_cycle(hass, mock_han, tmp_path):
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    plug = reg.async_get_or_create("sensor", "shelly", "plug-1", suggested_object_id="garage_heater_power",
                                   original_device_class="power", original_name="Garagevärme effekt")
    hass.states.async_set(plug.entity_id, "0", {"unit_of_measurement": "W", "device_class": "power",
                                                "friendly_name": "Garagevärme effekt"})
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True}, entry_id="meter_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    assert plug.entity_id in rt.meters.meters
    detected = async_capture_events(hass, EVENT_DETECTED)

    start = (int(time.time()) // 60 + 1000) * 60 + 5        # fixed position within the minute
    clock = count(start, 10)
    meter = lambda p1: {"pi": [p1 + 200, p1, 100, 100], "pe": [0, 0, 0, 0], "r": [0, 0, 0, 0]}  # noqa: E731
    with patch("custom_components.cozify_han.nilm_runtime._now", lambda: next(clock)):
        for _ in range(30):
            await rt.async_process({"realtime": meter(100)})
        hass.states.async_set(plug.entity_id, "1180", {"unit_of_measurement": "W", "device_class": "power"})
        await hass.async_block_till_done()
        for _ in range(30):
            await rt.async_process({"realtime": meter(1300)})
        hass.states.async_set(plug.entity_id, "0", {"unit_of_measurement": "W", "device_class": "power"})
        await hass.async_block_till_done()
        for _ in range(30):
            await rt.async_process({"realtime": meter(100)})
    await hass.async_block_till_done()
    assert detected and detected[-1].data["label"] == "Garagevärme"
    row = rt.store.db.execute("SELECT label, label_src, status FROM cycles").fetchone()
    assert tuple(row) == ("Garagevärme", "metered", "auto")


async def test_excluded_area_is_not_followed(hass, mock_han, tmp_path):
    from homeassistant.helpers import area_registry as ar

    mock_han()
    hass.config.config_dir = str(tmp_path)
    cottage = ar.async_get(hass).async_create("Stugan")
    reg = er.async_get(hass)
    far = reg.async_get_or_create("sensor", "shelly", "plug-2", suggested_object_id="cottage_power",
                                  original_device_class="power")
    reg.async_update_entity(far.entity_id, area_id=cottage.id)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True, "appliance_exclude_areas": [cottage.id]},
                            entry_id="area_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    assert far.entity_id not in rt.meters.meters


async def test_learning_status_sensor(hass, mock_han, tmp_path):
    """1.7.0: the learning status sensor shows followed and metered devices."""
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    plug = reg.async_get_or_create("sensor", "shelly", "plug-9", suggested_object_id="dryer_power",
                                   original_device_class="power", original_name="Torktumlare effekt")
    hass.states.async_set(plug.entity_id, "1200", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True}, entry_id="status_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get("sensor.cozify_han_appliance_learning_status")
    assert state is not None
    assert int(state.state) >= 1
    assert state.attributes["followed"]["power"] >= 1
    m = [x for x in state.attributes["metered"] if x["entity"] == plug.entity_id][0]
    assert m["watts"] == 1200 and m["subtracted"] is False
    assert "new" in state.attributes["cycles"]


def test_a_copy_of_the_meter_is_never_subtracted():
    """Another integration showing this same HAN must not be subtracted from it (1.8.1)."""
    meters = Meters()
    meters.add("sensor.other_han_power", "Cozify HAN (SN-A01-0000)")
    meters.add("sensor.other_han_phase_2_power", "Cozify HAN (SN-A01-0000)")
    meters.add("sensor.heater", "Heater")
    t = 1_000_000.0
    for minute in range(12):
        l2 = 300.0 + (1500.0 if minute % 2 else 0.0)        # something switching on L2
        heater = 800.0 if minute % 4 < 2 else 0.0           # a real load on L1
        p = [200.0 + heater, l2, 150.0]
        meters.set_value("sensor.other_han_power", t, sum(p))
        meters.set_value("sensor.other_han_phase_2_power", t, l2)
        meters.set_value("sensor.heater", t, heater)
        for _ in range(6):
            meters.han_sample(t, p)
            t += 10
    assert meters.meters["sensor.other_han_power"].mirror
    assert meters.meters["sensor.other_han_phase_2_power"].mirror
    assert not meters.meters["sensor.heater"].mirror
    assert {m.entity_id for m in meters.subtracted()} <= {"sensor.heater"}
    p = [1000.0, 300.0, 150.0]
    assert meters.residual(p)[1] == 300.0                   # L2 untouched by the copies


async def test_other_han_integrations_and_offered_power_are_not_followed(hass, mock_han, tmp_path):
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    other = MockConfigEntry(domain="other_integration")
    other.add_to_hass(hass)
    from homeassistant.helpers import device_registry as dr
    dev = dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, identifiers={("other_integration", "han")}, name="Cozify HAN (SN-A01-0000)")
    copy = reg.async_get_or_create("sensor", "other_integration", "han_power", device_id=dev.id,
                                   original_device_class="power", config_entry=other)
    offered = reg.async_get_or_create("sensor", "ocpp", "left_power_offered", suggested_object_id="left_power_offered",
                                      original_device_class="power")
    cpu = reg.async_get_or_create("sensor", "systemmonitor", "cpu_temp", original_device_class="temperature")
    kettle = reg.async_get_or_create("sensor", "shelly", "kettle", original_device_class="power")
    for e in (copy, offered, kettle):
        hass.states.async_set(e.entity_id, "0", {"unit_of_measurement": "W", "device_class": "power"})
    hass.states.async_set(cpu.entity_id, "45", {"unit_of_measurement": "°C", "device_class": "temperature"})
    mock_han()
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={"appliance_learning": True}, entry_id="mirror")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    followed = set(rt.meters.meters)
    assert kettle.entity_id in followed
    assert copy.entity_id not in followed and offered.entity_id not in followed
    assert cpu.entity_id not in rt._kind


# --- 1.13.0: measured devices are appliances; today's consumption split ---------------------

def test_twins_are_counted_once_and_energy_is_measured():
    m = Meters()
    m.add("sensor.car_charging_power", "Acme Car")
    m.add("sensor.wallbox_charging_power", "Wallbox Left")
    t = 0.0
    for minute in range(30):                               # both report the same charging
        w = [0, 6, 6, 3, 3, 9, 9, 0][minute % 8] * 1000.0
        m.set_value("sensor.car_charging_power", t, w)
        m.set_value("sensor.wallbox_charging_power", t, w * 0.98)
        for _ in range(6):
            m.han_sample(t, [300 + w / 3] * 3)
            t += 10
    assert [x.name for x in m.subtracted()] == ["Wallbox Left"]    # not subtracted twice; the more descriptive name
    assert abs(sum(m.meters["sensor.car_charging_power"].shares()) - 1.0) < 1e-6
    left = m.residual([300 + 3000.0] * 3)                          # 9 kW charging at this moment?
    m.set_value("sensor.car_charging_power", t, 9000.0)
    assert all(abs(v - 300) < 200 for v in m.residual([300 + 3000.0] * 3)), left
    wh = m.meters["sensor.car_charging_power"].wh
    assert 2000 < wh < 2600                                        # 30 min at 4.5 kW on average
    m.reset_energy()
    assert m.meters["sensor.car_charging_power"].wh == 0


async def test_measured_device_is_an_appliance_with_todays_energy(hass, mock_han, tmp_path):
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    car = reg.async_get_or_create("sensor", "polestar", "car-1", suggested_object_id="car_charging_power",
                                  original_device_class="power", original_name="Elbilen")
    hass.states.async_set(car.entity_id, "0", {"unit_of_measurement": "W", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True}, entry_id="car_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    name = rt.meters.meters[car.entity_id].name
    assert name not in rt.appliances()                     # not until the meter is seen to follow it

    start = (int(time.time()) // 60 + 1000) * 60 + 5
    clock = count(start, 10)
    with patch("custom_components.cozify_han.nilm_runtime._now", lambda: next(clock)):
        for minute in range(30):
            kw = [0, 6, 6, 3, 3, 9, 9, 0][minute % 8]
            hass.states.async_set(car.entity_id, str(kw * 1000), {"unit_of_measurement": "W", "device_class": "power"})
            await hass.async_block_till_done()
            for _ in range(6):
                p = 300 + kw * 1000 / 3
                await rt.async_process({"realtime": {"pi": [3 * p, p, p, p], "pe": [0] * 4, "r": [0] * 4}})
        hass.states.async_set(car.entity_id, "9000", {"unit_of_measurement": "W", "device_class": "power"})
        await hass.async_block_till_done()
        await rt.async_process({"realtime": {"pi": [9900, 3300, 3300, 3300], "pe": [0] * 4, "r": [0] * 4}})
    await hass.async_block_till_done()

    assert rt.appliances()[name] == "ev"                   # "charging" in the entity id
    assert rt.running(name) and rt.source(name) == "measured" and rt.power_now(name) == 9000
    rt.total_today = lambda: 10.0
    today = rt.today()
    assert today["appliances"][0]["name"] == name and today["appliances"][0]["kwh"] > 1.0   # the patched clock runs fast; the exact sum is tested above
    assert today["total_kwh"] == 10.0 and abs(today["unknown_kwh"] + today["base_kwh"] - (10.0 - today["known_kwh"])) < 0.02
    slug = name.lower().replace(" ", "_")
    state = hass.states.get(f"binary_sensor.cozify_han_{slug}")
    assert state is not None and state.attributes["source"] == "measured"
    assert hass.states.get("sensor.cozify_han_consumption_today") is not None
    rt.save_daily()
    assert car.entity_id in rt.store.load_daily(__import__("homeassistant.util.dt", fromlist=["x"]).now().date().isoformat())
    # 1.19.0: a measured device takes your name, and its old on/off entity goes away
    rt._ready = True
    await rt.async_rename(name, "Min bil")
    await hass.async_block_till_done()
    assert "Min bil" in rt.appliances() and name not in rt.appliances() and rt.source("Min bil") == "measured"
    assert rt.store.meter_names() == {car.entity_id: "Min bil"}
    assert hass.states.get(f"binary_sensor.cozify_han_{slug}") is None
    assert hass.states.get("binary_sensor.cozify_han_min_bil") is not None


def test_charger_stands_for_the_car_and_two_chargers_learn_apart():
    """1.13.1: the charger is the appliance, not the car; two cars charging at once do not mix."""
    m = Meters()
    m.add("sensor.car", "Acme Car", role="vehicle")
    m.add("sensor.left", "Wallbox Left", role="charger")
    m.add("sensor.right", "Wallbox Right", role="charger")
    t = 0.0
    def run(minutes, left_kw, right_kw):
        nonlocal t
        for minute in range(minutes):
            l, r = left_kw(minute) * 1000.0, right_kw(minute) * 1000.0
            m.set_value("sensor.car", t, l * 0.9)          # the car reports a little less
            m.set_value("sensor.left", t, l)
            m.set_value("sensor.right", t, r)
            for _ in range(6):
                m.han_sample(t, [300 + l / 3, 300 + l / 3 + r / 2, 300 + l / 3 + r / 2])
                t += 10
    steps = lambda i: [0, 6, 6, 3, 3, 9, 9, 0][i % 8]      # noqa: E731
    run(40, steps, lambda i: 0)                              # left alone (with its car)
    run(40, lambda i: 0, steps)                              # right alone, two phases
    run(16, steps, lambda i: steps(i + 3))                   # both at once: not learned from
    names = [x.name for x in m.subtracted()]
    assert sorted(names) == ["Wallbox Left", "Wallbox Right"]   # the car is not counted a second time
    assert sorted(x.name for x in m.shown()) == ["Wallbox Left", "Wallbox Right"]
    left = m.meters["sensor.left"].shares()
    right = m.meters["sensor.right"].shares()
    assert all(abs(v - 1 / 3) < 0.05 for v in left)
    assert right[0] < 0.05 and abs(right[1] - 0.5) < 0.05
    assert not m.present(m.meters["sensor.car"]) and m.present(m.meters["sensor.left"])


def test_charger_is_shown_at_once_but_a_car_only_when_followed():
    """1.13.2: a charger already charging at start-up is an appliance right away."""
    m = Meters()
    m.add("sensor.car", "Acme Car", role="vehicle")
    m.add("sensor.left", "Wallbox Left", role="charger")
    m.add("sensor.plug", "TV", role="")
    m.set_value("sensor.left", 0, 6000.0)
    m.set_value("sensor.car", 0, 5600.0)
    m.set_value("sensor.plug", 0, 40.0)
    assert [x.name for x in m.shown()] == ["Wallbox Left"]          # the car needs proof, the plug more power


def test_standby_is_not_running_and_a_charger_start_is_not_another_appliance():
    """1.13.3: a plug idling at 54 W is off; an on-step a charger explains is not shown as the sauna."""
    m = Meters()
    m.add("sensor.tv", "TV-skåpet")
    m.set_value("sensor.tv", 0, 250.0)
    assert m.running(m.meters["sensor.tv"])
    m.set_value("sensor.tv", 60, 54.0)
    assert not m.running(m.meters["sensor.tv"])
    m2 = Meters()                                            # after a restart: no peak known yet
    m2.add("sensor.tv", "TV-skåpet")
    m2.set_value("sensor.tv", 0, 0.0)                        # unavailable at first, then its real level
    m2.set_value("sensor.tv", 40, 54.0)
    m2.han_sample(4000.0, [100, 100, 100])
    assert not m2.running(m2.meters["sensor.tv"])            # steady and small: standby
    m2.set_value("sensor.tv", 4010.0, 95.0)
    m2.han_sample(4020.0, [100, 100, 100])
    assert m2.running(m2.meters["sensor.tv"])                # it changed: something was switched on
    m.add("sensor.right", "Wallbox Right", role="charger")
    m.set_value("sensor.right", 1090, 4800.0)              # reported 90 s after the meter saw the step
    assert m.match(1000.0, 4898.0) is None                   # too late for naming the finished cycle
    assert m.match(1000.0, 4898.0, 150.0) == "Wallbox Right"
    m.mark("sensor.right", 2000.0)                           # the charger went unavailable
    assert m.charger_busy(2030.0) and not m.charger_busy(3000.0)


# --- 1.21.6: indoor units of one heat pump report the outdoor unit's power ---------------------

def _split(m, levels, names=("sensor.a_current_power", "sensor.b_current_power", "sensor.c_current_power"), other=None):
    t = 0.0
    for i, w in enumerate(levels):
        for eid in names:
            m.set_value(eid, t, float(w))
        if other:
            m.set_value(other, t, [40.0, 95.0, 60.0, 130.0][i % 4])
        for _ in range(6):
            m.han_sample(t, [300 + w / 3] * 3)
            t += 10
    return t


def test_indoor_units_of_one_heat_pump_are_one_load():
    """Three rooms each showed the same 1.5 kWh: it is one compressor, to be counted once."""
    m = Meters()
    found = []
    m.on_twin = lambda a, b: found.append({a, b})
    for eid, name in (("sensor.a_current_power", "Issis rum"), ("sensor.b_current_power", "Kontoret"),
                      ("sensor.c_current_power", "Sovrummet")):
        m.add(eid, name)
    m.add("sensor.plug_power", "Lampa")
    _split(m, [120, 180, 150, 220, 140, 260, 170, 230], other="sensor.plug_power")
    assert len([x for x in m.shown() if x.name != "Lampa"]) == 1          # one appliance, not three
    assert not m.is_twin("sensor.a_current_power", "sensor.plug_power")   # a plug that moves too is its own
    assert len(found) == 3
    # ... and it is remembered: after a restart they are one load from the first minute
    again = Meters()
    again.known_twins = {frozenset(p) for p in found}
    for eid in ("sensor.a_current_power", "sensor.b_current_power", "sensor.c_current_power"):
        again.add(eid, eid)
    assert again.is_twin("sensor.a_current_power", "sensor.c_current_power")


def test_twins_are_kept_in_the_store():
    from custom_components.cozify_han.nilm import Store
    s = Store(":memory:")
    s.save_twin("sensor.b", "sensor.a")
    s.save_twin("sensor.a", "sensor.b")
    assert s.load_twins() == {frozenset(("sensor.a", "sensor.b"))}


def test_counters_that_move_together_are_one_load_even_without_power():
    """The indoor units reported no power at all, only the same energy today: 0.033, 0.034, 0.034 kWh."""
    m = Meters()
    for eid in ("sensor.a_current_power", "sensor.b_current_power", "sensor.c_current_power", "sensor.plug_power"):
        m.add(eid, eid)
    for i in range(5):
        k = 0.030 + 0.004 * i
        m.counters_read({"sensor.a_current_power": k, "sensor.b_current_power": k + 0.001,
                         "sensor.c_current_power": k, "sensor.plug_power": 0.4 + 0.1 * i})
    assert m.is_twin("sensor.a_current_power", "sensor.b_current_power")
    assert m.is_twin("sensor.b_current_power", "sensor.c_current_power")
    assert not m.is_twin("sensor.a_current_power", "sensor.plug_power")


# --- 1.21.6: a heat pump's own figure is an estimate; the meter gives the real level ------------

def _cooling(m, eid, real_per_reported, minutes=40):
    t = 0.0
    for minute in range(minutes):
        w = [0, 600, 600, 1100, 1100, 400, 400, 0][minute % 8] * 1.0
        m.set_value(eid, t, w)
        for _ in range(6):
            m.han_sample(t, [250.0, 250.0 + w * real_per_reported, 250.0])
            t += 10
    return t


def test_a_heat_pump_estimate_is_corrected_to_the_meter():
    m = Meters()
    m.add("sensor.ac_current_power", "Panasonic AC Multisplitter", role="climate")
    t = _cooling(m, "sensor.ac_current_power", 1.3)          # it draws 30 % more than it says
    ac = m.meters["sensor.ac_current_power"]
    assert abs(ac.scale() - 1.3) < 0.05
    assert [round(x, 1) for x in ac.shares()] == [0.0, 1.0, 0.0]
    m.set_value("sensor.ac_current_power", t, 1000.0)
    left = m.residual([250.0, 250.0 + 1300.0, 250.0])
    assert all(abs(v - 250) < 80 for v in left), left         # the real 1.3 kW is taken out, not the reported 1.0
    wh_reported = sum([0, 600, 600, 1100, 1100, 400, 400, 0]) * 5 / 60.0
    assert ac.wh > wh_reported * 1.1                           # the energy follows once the level is known


def test_a_plug_is_never_rescaled_and_a_wild_estimate_is_left_alone():
    m = Meters()
    m.add("sensor.plug_power", "Plug")
    _cooling(m, "sensor.plug_power", 1.2)
    assert m.meters["sensor.plug_power"].scale() == 1.0       # a plug measures: trust it
    far = Meters()
    far.add("sensor.ac_current_power", "AC", role="climate")
    _cooling(far, "sensor.ac_current_power", 4.0)             # something else moved with it
    assert far.meters["sensor.ac_current_power"].scale() == 1.0


def test_a_car_and_its_charger_are_found_from_the_energy_of_the_day():
    """1.23.4: after a restart the charging was over, and car and charger were both counted: 23.2 + 23.6 kWh."""
    m = Meters()
    m.add("sensor.left_power", "Wallbox Left", role="charger")
    m.add("sensor.right_power", "Wallbox Right", role="charger")
    m.add("sensor.car_power", "Acme Car SUV", role="vehicle")
    day = {"sensor.left_power": 23.6, "sensor.right_power": 0.0, "sensor.car_power": 23.2}
    m.energy_read(day)
    m.energy_read(day)
    assert not m.is_twin("sensor.car_power", "sensor.left_power")       # twice is not enough
    m.energy_read(day)
    assert m.is_twin("sensor.car_power", "sensor.left_power")
    assert not m.is_twin("sensor.car_power", "sensor.right_power")
    # two chargers that fit equally well: not decided
    n = Meters()
    for eid, role in (("sensor.l", "charger"), ("sensor.r", "charger"), ("sensor.car", "vehicle")):
        n.add(eid, eid, role=role)
    for _ in range(4):
        n.energy_read({"sensor.l": 20.0, "sensor.r": 20.3, "sensor.car": 19.6})
    assert not n.is_twin("sensor.car", "sensor.l") and not n.is_twin("sensor.car", "sensor.r")


def test_idle_indoor_units_are_found_too():
    """1.23.4: in winter the counters crept 0.001 kWh in a quarter of an hour and were never compared."""
    m = Meters()
    for eid in ("sensor.a_current_power", "sensor.b_current_power", "sensor.plug_power"):
        m.add(eid, eid)
    for i in range(40):                                   # a reading every ten minutes, 0.0004 kWh apart
        k = 0.030 + 0.0004 * i
        m.counters_read({"sensor.a_current_power": k, "sensor.b_current_power": k + 0.0005,
                         "sensor.plug_power": 0.030 + 0.004 * i})
    assert m.is_twin("sensor.a_current_power", "sensor.b_current_power")
    assert not m.is_twin("sensor.a_current_power", "sensor.plug_power")
