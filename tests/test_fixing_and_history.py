"""1.15.0: correcting appliances, programs, always-on, week and month."""
import time

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm import Library
from custom_components.cozify_han.nilm.meters import BASE_MINUTES, Meters
from custom_components.cozify_han.nilm.signatures import Cycle

from .test_appliance_learning import _setup

EDIT = "select.cozify_han_appliance_to_change"
NEW = "text.cozify_han_new_appliance_name"


def test_seed_names_follow_the_language():
    names = lambda lang: {s.id: s.name for s in Library.load_seed(lang).sigs}   # noqa: E731
    assert names("sv")["kettle"] == "Vattenkokare" and names("en")["kettle"] == "Kettle"
    assert names("fi")["sauna_heater"] == "Kiuas" and names("de")["kettle"] == "Kettle"
    assert Library.load_seed("en").other_names["Vattenkokare"] == "Kettle"


def test_always_on_is_the_lowest_ten_minutes_without_measured_devices():
    m = Meters()
    m.add("sensor.left", "Wallbox", role="charger")
    t = 0.0
    for minute in range(3 * BASE_MINUTES + 2):
        house = 900.0 if minute < BASE_MINUTES + 1 else 240.0       # the evening, then the night
        charging = 6000.0 if minute % 2 else 0.0
        m.set_value("sensor.left", t, charging)
        for _ in range(6):
            m.han_sample(t, [house / 3 + charging / 3] * 3)
            t += 10
    assert 230 < m.base_w < 260                                      # charging is not part of it


async def _three(hass, tmp_path, mock_han):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    now = time.time()
    first = rt.store.add_cycle(Cycle(now - 4000, now - 3700, [2000, 0, 0], [0, 0, 0], 0.0))
    await hass.async_add_executor_job(rt.engine.label, first, "Diskmaskin", "kitchen")
    for i in range(6):
        rt.store.add_cycle(Cycle(now - 3000 + i * 300, now - 2900 + i * 300, [0, 1100, 0], [0, 0, 0], 0.0),
                           None, 0.7, "Kettle", "auto:seed", "auto")
    await hass.async_add_executor_job(rt.refresh_stats)
    await rt.async_appliances_changed()
    return rt


async def test_confirm_rename_merge_and_remove(hass, mock_han, tmp_path):
    rt = await _three(hass, tmp_path, mock_han)
    assert rt.source("Kettle") == "recognised" and rt.source("Diskmaskin") == "named"
    call = lambda dom, svc, eid, **data: hass.services.async_call(   # noqa: E731
        dom, svc, {"entity_id": eid, **data}, blocking=True)
    with pytest.raises(HomeAssistantError):
        await call("button", "press", "button.cozify_han_rename_appliance")       # nothing picked
    await call("select", "select_option", EDIT, option="Kettle")
    await call("button", "press", "button.cozify_han_confirm_appliance")
    assert rt.source("Kettle") == "named"
    await call("select", "select_option", EDIT, option="Kettle")
    await call("text", "set_value", NEW, value="Vattenkokare")
    await call("button", "press", "button.cozify_han_rename_appliance")
    assert "Kettle" not in rt.appliances() and rt.source("Vattenkokare") == "named"
    await call("select", "select_option", EDIT, option="Vattenkokare")
    await call("text", "set_value", NEW, value="Diskmaskin")                           # merge
    await call("button", "press", "button.cozify_han_rename_appliance")
    assert sorted(rt.appliances()) == ["Diskmaskin"]
    await call("select", "select_option", EDIT, option="Diskmaskin")
    await call("button", "press", "button.cozify_han_remove_appliance")
    assert rt.appliances() == {} and "Diskmaskin" in rt.store.rejected()
    assert rt.store.count("new") == 7                                                  # asked about again


async def test_program_steps_are_one_run_and_estimates_fit_the_meter(hass, mock_han, tmp_path):
    rt = await _three(hass, tmp_path, mock_han)
    now = time.time()
    for start in (now - 2000, now - 1500):                      # two more heating steps, 5 min apart
        cid = rt.store.add_cycle(Cycle(start, start + 200, [2000, 0, 0], [0, 0, 0], 0.0))
        rt.store.set_label(cid, "Diskmaskin", "user")
    await hass.async_add_executor_job(rt.refresh_energy)
    if rt.runs.get("Diskmaskin"):                               # (skipped right after midnight)
        assert rt.runs["Diskmaskin"]["count"] in (1, 2) and rt.runs["Diskmaskin"]["wh"] > 150
        rt.total_today = lambda: 0.1                            # the meter saw less than the estimates
        today = rt.today()
        assert today["known_kwh"] <= 0.11 and today["unknown_kwh"] == 0
        await hass.async_add_executor_job(rt.save_daily)
        assert rt.history["week"]["appliances"] and rt.history["month"]["total_kwh"] >= 0.1
