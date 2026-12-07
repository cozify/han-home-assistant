"""1.18.0: the evidence decides before the score, and the household says what the home has."""
import time

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.cozify_han import household
from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm import Library, NilmEngine, Store
from custom_components.cozify_han.nilm.signatures import Cycle

from .test_appliance_learning import _setup


def _engine():
    eng = NilmEngine(Store(":memory:"), Library.load_seed("sv"))
    eng.refresh_personal()
    return eng


def _sauna(start, seconds=20.0, watts=6800.0):
    return Cycle(start, start + seconds, [watts / 3] * 3, [0.0, 0.0, 0.0], 1.0)


def test_your_own_sauna_wins_over_a_starter_name_whatever_the_duration():
    """The sauna was named from 20-second thermostat pulses; its first hour of heating is the sauna too."""
    eng = _engine()
    for i in range(3):
        cid = eng.store.add_cycle(_sauna(1000.0 + i * 100))
        eng.label(cid, "Bastun", "sauna")
    for seconds in (20.0, 240.0, 4500.0):
        r = eng._close(_sauna(50000.0 + seconds, seconds))
        assert (r.label, r.source) == ("Bastun", "auto:personal"), seconds
    # no starter name is left at this power: not "water heater", not "EV charging"
    assert not [n for n, in eng.store.db.execute("SELECT DISTINCT label FROM cycles") if n != "Bastun"]


def test_a_measured_charger_is_never_guessed_from_a_step_and_a_cold_sauna_is_not_the_sauna():
    eng = _engine()
    for i in range(3):
        eng.label(eng.store.add_cycle(_sauna(1000.0 + i * 100)), "Bastun", "sauna")
    verdicts = {"sauna": "new"}
    eng.judge = lambda sig, cyc: verdicts.get(household.kind_of(sig))
    r = eng._close(_sauna(60000.0))
    assert r.label is None and r.status == "new"            # the sauna is cold: left for the user
    verdicts["sauna"] = "masked"
    r = eng._close(_sauna(70000.0))
    assert r.status == "masked" and r.source == "mask"      # a charger changed power just then
    assert eng.reclassify() == 0                            # and it is not named afterwards either


def test_household_answers_remove_what_the_home_does_not_have():
    assert household.absent_seeds({}) == set()              # not answered: nothing is skipped
    gone = household.absent_seeds({household.HAVE: ["sauna", "ev"], household.HEATING: "district"})
    assert {"water_heater_3ph", "water_heater_1ph", "block_heater", "dryer"} <= gone
    assert not gone & {"sauna_heater", "ev_charger_3ph", "kettle", "oven"}
    assert "heatpump_compressor" not in household.absent_seeds({household.HAVE: [], household.HEATING: "heat_pump"})
    assert not household.room_heating({household.HEATING: "district"}) and household.room_heating({})
    lib = Library.load_seed("en")
    lib.skip = gone
    names = [s.name for s, _ in lib.match(Cycle(0.0, 3600.0, [1000.0, 1000.0, 1000.0]), top=10)]
    assert names and not any("ater heater" in n for n in names)


async def test_household_step_saves_and_reaches_the_learning(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "household"})
    assert flow["type"] is FlowResultType.FORM and flow["step_id"] == "household"
    more = await hass.config_entries.options.async_configure(
        flow["flow_id"], {household.HEATING: "district", household.HAVE: ["sauna", "ev"]})
    assert more["type"] is FlowResultType.FORM and more["step_id"] == "household_models"
    done = await hass.config_entries.options.async_configure(more["flow_id"], {"model_sauna": "harvia kivi pi70e"})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["appliance_learning"] is True and entry.options[household.HAVE] == ["sauna", "ev"]
    rt = entry.runtime_data.nilm
    assert "water_heater_3ph" in rt.engine.library.skip
    got = await hass.services.async_call(DOMAIN, "export_cycles", {}, blocking=True, return_response=True)
    assert got["household"] == {"heating": "district", "appliances": ["ev", "sauna"], "answered": True,
                                "models": {"sauna": "harvia kivi pi70e"}, "known_models": ["sauna"]}
    model = next(s for s in rt.engine.library.sigs if s.id == "model:harvia_kivi_pi70")
    assert (model.power_w, model.power_tol, model.elements, model.model) == (6900, 0.08, True, "Harvia Kivi PI70")


async def test_a_meter_seen_through_another_integration_is_not_a_load(hass, mock_han, tmp_path):
    """A device with three phases and nothing to control is a meter; a charger's phases are not counted twice."""
    from .common import MockConfigEntry
    other = MockConfigEntry(domain="other_hub")
    other.add_to_hass(hass)
    devs, ents = dr.async_get(hass), er.async_get(hass)

    def device(name, ident, maker, control):
        dev = devs.async_get_or_create(config_entry_id=other.entry_id, identifiers={("other_hub", ident)},
                                       name=name, manufacturer=maker)
        ids = []
        for key, dc in [("power", "power"), *[(f"phase_{i}_power", "power") for i in (1, 2, 3)],
                        *[(f"phase_{i}_voltage", "voltage") for i in (1, 2, 3)]]:
            e = ents.async_get_or_create("sensor", "other_hub", f"{ident}_{key}", device_id=dev.id,
                                         original_device_class=dc, suggested_object_id=f"{ident}_{key}")
            hass.states.async_set(e.entity_id, "0", {"unit_of_measurement": "W" if dc == "power" else "V"})
            ids.append(e.entity_id)
        if control:
            ents.async_get_or_create("switch", "other_hub", f"{ident}_charging", device_id=dev.id,
                                     suggested_object_id=f"{ident}_charging")
        return ids

    meter = device("?", "han", "Cozify", False)
    box = device("Garage box", "box", "Acme", True)
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = entry.runtime_data.nilm
    followed = set(rt.meters.meters)
    assert not followed & set(meter)
    assert followed & set(box) == {"sensor.box_power"}


def test_upgrade_decides_big_automatic_names_again(tmp_path):
    """Old databases: "water heater" and "EV charging" at the sauna's power, and the meter as an appliance."""
    path = tmp_path / "a.db"
    store = Store(path)
    eng = NilmEngine(store, Library.load_seed("sv"))
    for i in range(3):
        eng.label(store.add_cycle(_sauna(1000.0 + i * 100)), "Bastun", "sauna")
    wrong = store.add_cycle(_sauna(5000.0), "water_heater_3ph", 0.6, "Varmvattenberedare (3-fas)", "auto:seed", "auto")
    small = store.add_cycle(Cycle(6000.0, 6100.0, [1800.0, 0.0, 0.0]), "kettle", 0.7, "Vattenkokare", "auto:seed", "auto")
    meter = store.add_cycle(Cycle(7000.0, 7030.0, [1439.0, 0.0, 0.0]), None, 1.0, "Cozify HAN (SN-A01-0000)", "metered", "auto")
    store.db.execute("PRAGMA user_version = 4")
    store.close()
    store = Store(path)
    assert store.rejudge
    eng = NilmEngine(store, Library.load_seed("sv"))
    eng.refresh_personal()
    assert store.reset_auto(3000.0, lambda label: "Cozify HAN" in label) == 2
    assert eng.reclassify() >= 1
    label = lambda cid: store.get_cycle(cid)[1]["label"]     # noqa: E731
    assert label(wrong) == "Bastun" and label(small) == "Vattenkokare" and label(meter) is None
    assert not Store(":memory:").rejudge                     # a new installation has nothing to decide again


async def test_export_groups_the_pulses_of_one_use_into_a_run(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = entry.runtime_data.nilm
    t0 = time.time() - 3600
    for start, seconds in ((0, 10), (40, 10), (60, 30), (100, 30), (2000, 50)):      # one coffee, then another
        rt.store.add_cycle(Cycle(t0 + start, t0 + start + seconds, [0.0, 1440.0, 0.0]), None, 1.0,
                           "Coffee machine", "user", "labelled")
    got = await hass.services.async_call(DOMAIN, "export_cycles", {}, blocking=True, return_response=True)
    assert got["run_columns"] == ["name", "start", "end", "pulses", "on_seconds", "wh"]
    first, second = got["runs"]
    assert first[0] == "Coffee machine" and first[3:] == [4, 80, 32.0] and round(first[2] - first[1]) == 130
    assert second[3:] == [1, 50, 20.0]


async def test_a_small_appliance_has_its_week_even_when_the_table_shows_ten(hass, mock_han, tmp_path):
    """1.19.1: the fridge was the eleventh biggest and its details showed no week or month."""
    from homeassistant.util import dt as dt_util
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = entry.runtime_data.nilm
    day = dt_util.now().date().isoformat()
    rt.store.add_usage([(day, f"Big {i}", 5.0 + i, None) for i in range(11)] + [(day, "Fridge", 0.6, 0.05)])
    got = rt.periods()
    # 1.21.5: the table shows what the home has now; a name that is gone is not a row (it would count twice)
    assert got["week"]["appliances"] == []
    assert rt.period_rows["week"]["Fridge"]["kwh"] == 0.6 and rt.period_rows["month"]["Fridge"]["cost"] == 0.05


async def test_reminder_until_answered_and_a_test_device_is_not_a_house(hass, mock_han, tmp_path):
    from homeassistant.helpers import issue_registry as ir
    from custom_components.cozify_han.dashboard import meters
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"household_{entry.entry_id}") is not None
    hass.config_entries.async_update_entry(entry, options={
        **entry.options, household.HEATING: "district", household.HAVE: ["sauna"], "test_device": True})
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, f"household_{entry.entry_id}") is None
    assert meters(hass)[0]["test"] is True
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "house"})
    assert "test_device" in [str(k) for k in flow["data_schema"].schema]


async def test_a_plug_that_switches_with_a_named_appliance_is_asked_about_and_its_events_follow_a_rename(
        hass, mock_han, tmp_path):
    from homeassistant.helpers import issue_registry as ir
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = entry.runtime_data.nilm
    rt.engine.label(rt.store.add_cycle(Cycle(1000.0, 1050.0, [0.0, 1490.0, 0.0], [0.0, 0.0, 0.0], 0.0)),
                    "Coffee machine", "kitchen")
    rt.meters.add("sensor.plug_power", "Kaffemaskinen")
    plug = rt.meters.meters["sensor.plug_power"]
    plug.peak = 1450.0
    now = time.time()
    for i in range(2):
        t = now - 600 + i * 120
        rt.meters.set_value("sensor.plug_power", t - 5, 0.0)
        rt.meters.set_value("sensor.plug_power", t + 5, 1440.0)
        assert rt._namer(Cycle(t, t + 20, [0.0, 1440.0, 0.0], [0.0, 0.0, 0.0], 0.0)) == "Kaffemaskinen"
    await hass.async_block_till_done()
    key = f"same_{entry.entry_id}_kaffemaskinen"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, key)
    assert issue is not None and issue.translation_placeholders == {
        "device": "Kaffemaskinen", "appliance": "Coffee machine"}
    old = rt.store.add_cycle(Cycle(now - 60, now - 40, [0.0, 1465.0, 0.0]), None, 1.0, "Kaffemaskinen", "metered", "auto")
    rt.store.add_usage([("2026-12-05", "Kaffemaskinen", 0.2, 0.01), ("2026-12-05", "Coffee machine", 0.1, None)])
    await rt.async_rename("Kaffemaskinen", "Coffee machine")
    await hass.async_block_till_done()
    assert rt.store.get_cycle(old)[1]["label"] == "Coffee machine"
    assert round(rt.store.usage_since("2026-12-05")["Coffee machine"][0], 2) == 0.3
    assert ir.async_get(hass).async_get_issue(DOMAIN, key) is None


def test_knowledge_is_data_elements_of_a_running_heater_and_the_time_of_day():
    """1.20.0: what a sauna heater is like and when a dishwasher runs come from the data files."""
    from custom_components.cozify_han.nilm.signatures import find_model
    assert find_model("sauna", "Harvia PI70")["element_w"] == 2300 and find_model("sauna", "Tylö Sense") is None
    assert find_model("dishwasher", "PI70") is None                     # the kind must be right as well
    eng = _engine()
    for i in range(3):
        eng.label(eng.store.add_cycle(_sauna(1000.0 + i * 100)), "Bastun", "sauna")
    two = Cycle(50000.0, 50010.0, [2284.0, 0.0, 2288.0], [0.0, 0.0, 0.0], 0.0)
    assert eng._close(two).label is None                                # the sauna is not running: not the sauna
    assert eng._close(_sauna(60000.0)).label == "Bastun"
    r = eng._close(Cycle(60200.0, 60210.0, [2284.0, 0.0, 2288.0], [0.0, 0.0, 0.0], 0.0))
    assert (r.label, r.source) == ("Bastun", "auto:personal")           # two of its elements, a minute later
    kettle = eng._close(Cycle(60300.0, 60400.0, [0.0, 2100.0, 0.0], [0.0, 0.0, 0.0], 0.0))
    assert kettle.label != "Bastun"                                     # one phase that something else explains
    # a dishwasher on a timer runs at night, an oven does not (hours in seed.json)
    lib = Library.load_seed("en")
    step = Cycle(0.0, 900.0, [0.0, 2100.0, 0.0], [0.0, 0.0, 0.0], 0.0)
    day = {s.id: v for s, v in lib.match(step, top=20, hour=14)}
    night = {s.id: v for s, v in lib.match(step, top=20, hour=3)}
    assert night["dishwasher_heat"] > day["dishwasher_heat"] and night["oven"] < day["oven"]
    assert lib.match(step, top=1, hour=3)[0][0].id == "dishwasher_heat"


async def test_the_setup_guide_is_offered_until_it_has_been_run(hass, mock_han, tmp_path):
    """The guide is offered on the dashboard; Repairs only asks for it when appliance learning is on."""
    from homeassistant.helpers import issue_registry as ir
    from custom_components.cozify_han.dashboard import meters
    mock_han()
    entry = await _setup(hass, {}, tmp_path)                 # as after an upgrade: no learning, nothing answered
    key = f"household_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, key) is None and meters(hass)[0]["setup"] is False
    from custom_components.cozify_han.houses import update_issue
    hass.config_entries.async_update_entry(entry, options={"appliance_learning": True, "_probe": 1})
    update_issue(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, key) is not None     # learning on, guide not run
    hass.config_entries.async_update_entry(entry, options={})
    await hass.async_block_till_done()
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "guide"})
    assert flow["step_id"] == "guide"
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"appliance_learning": True})
    assert flow["step_id"] == "household"
    flow = await hass.config_entries.options.async_configure(
        flow["flow_id"], {household.HEATING: "electric", household.HAVE: ["sauna"]})
    assert flow["step_id"] == "household_models"
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {})
    assert flow["type"] is FlowResultType.FORM and flow["step_id"] == "more"
    done = await hass.config_entries.options.async_configure(flow["flow_id"], {})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["setup_done"] is True and entry.options["appliance_learning"] is True
    assert entry.options[household.HAVE] == ["sauna"]
    assert ir.async_get(hass).async_get_issue(DOMAIN, key) is None and meters(hass)[0]["setup"] is True


async def test_a_wrong_guess_is_asked_about_again_and_not_guessed_for_that_kind_of_cycle(hass, mock_han, tmp_path):
    """1.21.2: "Wrong guess" on a "?" appliance: the same consumption may come back, as something else."""
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = entry.runtime_data.nilm
    now = time.time()
    step = lambda t, w, s: Cycle(t, t + s, [0.0, w, 0.0], [0.0, 0.0, 0.0], 0.0)     # noqa: E731
    first = rt.engine._close(step(now - 9000, 2100.0, 900.0))
    assert first.source == "auto:seed"
    guess = first.label
    for i in range(1, 6):
        assert rt.engine._close(step(now - 9000 + i * 1000, 2100.0, 900.0)).label == guess
    await hass.async_add_executor_job(rt.refresh_stats)
    assert rt.source(guess) == "recognised"
    await rt.async_forget(guess)
    await hass.async_block_till_done()
    assert guess not in rt.appliances() and guess not in rt.store.rejected()         # not forgotten as a name
    assert rt.store.db.execute("SELECT COUNT(*) FROM cycles WHERE status='new'").fetchone()[0] == 6
    again = rt.engine._close(step(now - 100, 2080.0, 900.0))
    assert again.label != guess                                                      # another guess, or a question
    other = rt.engine._close(Cycle(now - 50, now + 850, [0.0, 0.0, 1300.0], [0.0, 0.0, 0.0], 0.0))
    assert rt.store.wrong_pairs() and other is not None                              # other kinds are untouched


async def test_indoor_units_become_one_heat_pump_with_its_own_name(hass, mock_han, tmp_path):
    """1.22.0: three rooms that show the same outdoor unit are one appliance, not called after one room."""
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True, household.MODELS: {"air_heat_pump": "Panasonic"}}, tmp_path)
    rt = entry.runtime_data.nilm
    rooms = {"sensor.a_current_power": "Issis rum", "sensor.b_current_power": "Kontoret", "sensor.c_current_power": "Sovrummet"}
    for eid, name in rooms.items():
        m = rt.meters.add(eid, name, role="climate")
        m.peak, m.wh = 500.0, 40.0
        rt._names[eid] = rt._device_name[eid] = name
    rt.meters.add("sensor.plug_power", "Lampa").peak = 500.0
    day = "2026-12-06"
    rt.store.add_usage([(day, n, 1.5, 0.1) for n in rooms.values()])
    for _ in range(3):                                  # the first two are seen to be the same load ...
        rt.meters._twin_hit("sensor.a_current_power", "sensor.b_current_power")
    assert {rt.meters.meters[e].name for e in ("sensor.a_current_power", "sensor.b_current_power")} == {"Heat pump (Panasonic)"}
    assert rt.meters.meters["sensor.c_current_power"].name == "Sovrummet"
    for _ in range(3):                                  # ... then the third
        rt.meters._twin_hit("sensor.b_current_power", "sensor.c_current_power")
    names = [n for n in rt.metered_appliances() if n != "Lampa"]
    assert names == ["Heat pump (Panasonic)"]
    assert rt.store.usage_since(day)["Heat pump (Panasonic)"][0] == 1.5      # one unit's days, not three times
    assert rt.store.meter_names()["sensor.c_current_power"] == "Heat pump (Panasonic)"   # kept over a restart
    # the name you give it is kept when one more unit joins later
    await rt.async_rename("Heat pump (Panasonic)", "Panasonic AC Multisplitter")
    rt.meters.add("sensor.d_current_power", "Gästrummet", role="climate")
    rt._names["sensor.d_current_power"] = rt._device_name["sensor.d_current_power"] = "Gästrummet"
    for _ in range(3):
        rt.meters._twin_hit("sensor.c_current_power", "sensor.d_current_power")
    assert rt.meters.meters["sensor.d_current_power"].name == "Panasonic AC Multisplitter"
    await hass.async_block_till_done()                  # the refresh each new pair asked for


async def test_the_flow_chart_can_show_today_a_week_or_the_month(hass, mock_han, tmp_path):
    """1.22.2: a period picker for where the electricity went; each appliance has its week and month."""
    from homeassistant.helpers import entity_registry as er
    from homeassistant.util import dt as dt_util
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = entry.runtime_data.nilm
    sel = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_nilm_period")
    assert hass.states.get(sel).state == "today"
    assert hass.states.get(sel).attributes["options"] == ["today", "week", "month"]
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "week"}, blocking=True)
    assert hass.states.get(sel).state == "week" and rt.flow_period == "week"
    day = dt_util.now().date().isoformat()
    rt.store.add_usage([(day, "Gone plug", 3.0, None)])
    rt.history = rt.periods()
    assert rt.period_kwh("week", "Gone plug") == 0.0            # not an appliance now: not a part of the chart
    assert rt.period_kwh("month", "Nothing") == 0.0


async def test_make_model_and_type_are_edited_in_one_card_without_reloading(hass, mock_han, tmp_path):
    from custom_components.cozify_han import describe
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = entry.runtime_data.nilm
    rt.engine.label(rt.store.add_cycle(Cycle(1000.0, 1050.0, [0.0, 1490.0, 0.0], [0.0, 0.0, 0.0], 0.0)),
                    "Washer", "other")
    await rt.async_appliances_changed()
    rt.async_pick_edit("Washer")                      # the fields come filled in
    assert rt.editing["new"] == "Washer" and rt.editing["make"] == "" and rt.editing["type"] == "washing_machine"
    rt.async_edit(make="Miele", model="WMH 121 WPS", type="washing_machine", new="Washing machine")
    reloaded = []
    hass.config_entries.async_reload = lambda *_a, **_k: reloaded.append(1)
    await rt.async_edit_apply("rename")
    await hass.async_block_till_done()
    item = next(d for d in entry.options[describe.DESCRIBED] if d["name"] == "Washing machine")
    assert item["brand"] == "Miele" and item["model"] == "Miele WMH 121 WPS"
    assert rt.appliances()["Washing machine"] == "laundry"
    assert not reloaded                               # saving never reloads the integration
    rt.async_pick_edit("Washing machine")             # and what was typed comes back
    assert (rt.editing["make"], rt.editing["model"], rt.editing["type"]) == ("Miele", "WMH 121 WPS", "washing_machine")


async def test_make_and_model_given_earlier_in_words_fill_the_card_and_a_new_type_is_kept(hass, mock_han, tmp_path):
    from custom_components.cozify_han import describe
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True, describe.DESCRIBED: [
        {"name": "Ugn", "model": "", "text": "Siemens HM876GDS6S, ugn med mikrovagsfunktion."}]}, tmp_path)
    rt = entry.runtime_data.nilm
    got = rt.details_of("Ugn")                       # not typed in the fields, but known from the description
    assert (got["make"], got["model"], got["type"]) == ("Siemens", "HM876GDS6S", "oven")
    await rt.async_save_details("Ugn", "Siemens", "HM876GDS6S", kind="espresso bar")   # a type of its own
    assert rt.details_of("Ugn")["type"] == "espresso bar"
    from custom_components.cozify_han.shared import shared_appliances
    assert {"brand": "Siemens", "model": "HM876GDS6S", "type": "espresso bar"} in shared_appliances(dict(entry.options))["appliances"]


async def test_every_kind_of_appliance_gets_the_same_filled_in_card(hass, mock_han, tmp_path):
    """Named, metered and fridge/freezer (derived): name, make, model and type are there and filled in."""
    from custom_components.cozify_han import describe
    mock_han()
    described = [
        {"name": "Ugn", "model": "", "text": "Siemens HM876GDS6S, ugn."},
        {"name": "Kylskåp", "model": "Miele K 28202 D", "brand": "Miele", "type": "refrigerator", "text": ""},
        {"name": "Frys", "model": "Miele FN 28262", "brand": "Miele", "type": "freezer", "text": ""},
    ]
    entry = await _setup(hass, {"appliance_learning": True, describe.DESCRIBED: described}, tmp_path)
    rt = entry.runtime_data.nilm
    rt.engine.label(rt.store.add_cycle(Cycle(1000.0, 1050.0, [0.0, 1490.0, 0.0], [0.0, 0.0, 0.0], 0.0)),
                    "Ugn", "other")
    await rt.async_appliances_changed()
    rt.thermal = {"Kylskåpet": {"entity": "sensor.f", "power_w": 40, "kwh": 0.2, "cost": None, "pattern": None,
                                "running": False, "runs_today": 3},
                  "Frysen": {"entity": "sensor.z", "power_w": 40, "kwh": 0.2, "cost": None, "pattern": None,
                             "running": False, "runs_today": 3}}
    want = {"Ugn": ("Siemens", "HM876GDS6S", "oven"), "Kylskåpet": ("Miele", "K 28202 D", "refrigerator"),
            "Frysen": ("Miele", "FN 28262", "freezer")}
    for name, (make, model, kind) in want.items():
        assert name in rt.appliances(), name
        rt.async_pick_edit(name)
        await hass.async_block_till_done()
        assert hass.states.get("text.cozify_han_new_appliance_name").state == name
        assert hass.states.get("text.cozify_han_appliance_make").state == make, name
        assert hass.states.get("text.cozify_han_appliance_model").state == model, name
        assert rt.editing["type"] == kind, name
    rt.async_pick_edit("Kylskåpet")                  # a fridge can be renamed too
    rt.async_edit(new="Koksskåp")
    await rt.async_edit_apply("rename")
    await hass.async_block_till_done()
    assert "Koksskåp" in rt.appliances() and "Kylskåpet" not in rt.appliances()
    rt.async_pick_edit("Koksskåp")
    assert (rt.editing["make"], rt.editing["model"], rt.editing["type"]) == ("Miele", "K 28202 D", "refrigerator")


async def test_two_fridges_do_not_borrow_each_others_details_and_names_cannot_clash(hass, mock_han, tmp_path):
    from custom_components.cozify_han import describe
    import pytest
    from homeassistant.exceptions import HomeAssistantError
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True, describe.DESCRIBED: [
        {"name": "Kylskåp kök", "model": "Miele K 28202 D", "brand": "Miele", "type": "refrigerator", "text": ""}]}, tmp_path)
    rt = entry.runtime_data.nilm
    base = {"power_w": 40, "kwh": 0.2, "cost": None, "pattern": None, "running": False, "runs_today": 3}
    rt.thermal = {"Kylskåp kök": {"entity": "sensor.a", **base}, "Kylskåp garage": {"entity": "sensor.b", **base}}
    assert rt.details_of("Kylskåp kök")["make"] == "Miele"
    assert rt.details_of("Kylskåp garage")["make"] == ""          # not guessed from the other fridge
    with pytest.raises(HomeAssistantError):
        await rt.async_rename("Kylskåp garage", "Kylskåp kök")


async def test_household_without_big_appliances_skips_the_models(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "household"})
    done = await hass.config_entries.options.async_configure(
        flow["flow_id"], {household.HEATING: "district", household.HAVE: []})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[household.HAVE] == [] and entry.options[household.MODELS] == {}
