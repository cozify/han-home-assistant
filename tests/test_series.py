"""1.16.0: a temperature that follows one kind of run names it (fridge, freezer, water heater)."""
import random

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm import series
from custom_components.cozify_han.nilm.signatures import Cycle

from .test_appliance_learning import _setup


def _fridge(days=2, seed=1):
    """A fridge: the compressor runs 12 of every ~40 minutes; the air warms 1 °C between and cools while it runs."""
    rnd = random.Random(seed)
    runs, temps, t, temp = [], [], 0.0, 5.0
    end = days * 86400.0
    while t < end:
        off = rnd.uniform(1500, 2100)
        for _ in range(int(off // 300)):
            temp += 1.0 / (off / 300) + rnd.uniform(-0.03, 0.03)
            temps.append((t, temp)); t += 300
        on = rnd.uniform(600, 900)
        runs.append((t, t + on))
        for _ in range(int(on // 300) + 1):
            temp -= 1.0 / (on / 300 + 1) + rnd.uniform(-0.03, 0.03)
            temps.append((t + 300, temp)); t += 300      # the air answers five minutes later
    return runs, sorted(temps)


def test_fridge_temperature_follows_its_compressor():
    runs, temps = _fridge()
    verdict = series.judge(temps, runs)
    assert verdict and verdict["direction"] == "cooling" and verdict["share"] >= 0.8 and verdict["runs"] > 40
    rnd = random.Random(7)                               # something else of the same power, at random times
    other = sorted((s, s + 700) for s in (rnd.uniform(0, 170000) for _ in range(60)))
    assert series.judge(temps, other) is None
    room = [(t, 21.0 + 0.2 * random.Random(int(t)).random()) for t, _ in temps]   # a room that does not care
    assert series.judge(room, runs) is None
    best = series.best_matches({"sensor.fridge": temps, "sensor.room": room}, {"1:27": runs, "1:30": other})
    assert list(best) == ["1:27"] and best["1:27"][0] == "sensor.fridge"


async def test_matched_series_names_the_runs_and_new_ones(hass, mock_han, tmp_path):
    import time
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    runs, temps = _fridge()
    shift = time.time() - 2 * 86400 - 600
    for s, e in runs:
        rt.store.add_cycle(Cycle(s + shift, e + shift, [0, 120.0, 0], [0, 40.0, 0], 1.0))
    rt._names["sensor.kitchen_fridge_temperature"] = "Kylskåpet"
    rules = await rt.async_match_series(temps={"sensor.kitchen_fridge_temperature": [(t + shift, v) for t, v in temps]})
    assert [r["name"] for r in rules.values()] == ["Kylskåpet"]
    assert rt.store.count("auto") == len(runs) and rt.store.count("new") == 0
    await hass.async_add_executor_job(rt.refresh_stats)
    assert "Kylskåpet" in rt.appliances() and rt.source("Kylskåpet") == "recognised"
    assert rt._namer(Cycle(time.time(), None, [0, 118.0, 0], [0, 40.0, 0], 1.0)) == "Kylskåpet"   # the next run too
    assert rt.store.load_series()


def test_fridge_is_found_in_its_own_temperature_and_power():
    """1.16.1: the compressor's 100 W step drowns in the house, but the temperature shows the runs."""
    runs, temps = _fridge(days=1)
    found = series.cooling_runs(temps)
    assert abs(len(found) - len(runs)) <= 2
    rnd = random.Random(3)
    on = lambda t: any(s <= t < e for s, e in runs)        # noqa: E731
    power = [(t, 400 + rnd.uniform(-60, 60) + (110 if on(t) else 0) + (2000 if rnd.random() < 0.03 else 0))
             for t in range(0, 86400, 300)]
    watts = series.run_power(power, found)
    assert watts is not None and 70 < watts < 150
    flat = [(t, 400 + rnd.uniform(-60, 60)) for t in range(0, 86400, 300)]   # a sensor in another building
    assert series.run_power(flat, found) is None


def test_usage_pattern_describes_a_fridge_and_a_sauna():
    """1.16.4: the details describe how an appliance is used, which is what a person recognises it by."""
    runs, _ = _fridge(days=2)
    hour = lambda ts: int(ts // 3600) % 24                  # noqa: E731
    fridge = series.usage_pattern(runs, hour, [110.0] * len(runs))
    assert fridge["per_day"] > 25 and 35 <= fridge["every_min"] <= 50 and 10 <= fridge["minutes"] <= 15
    assert fridge["part"] is None and fridge["power_w"] == 110 and len(fridge["last"]) == 3
    sauna = series.usage_pattern([(d * 86400 + 19 * 3600, d * 86400 + 20.5 * 3600) for d in range(0, 14, 3)], hour)
    assert sauna["part"] == "evening" and sauna["every_min"] is None and sauna["minutes"] == 90 and sauna["per_day"] < 1
    assert series.usage_pattern([(0, 600)], hour) is None


async def test_fridge_from_temperature_is_derived_and_keeps_its_name(hass, mock_han, tmp_path):
    """1.17.1: it is not measured by a device, and its name is the sensor's, so there is nothing to rename."""
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    rt.thermal = {"Kylskåpet": {"entity": "sensor.f", "power_w": 40, "kwh": 0.2, "cost": None, "pattern": None,
                                "running": False, "runs_today": 3}}
    assert rt.source("Kylskåpet") == "derived"
    rt.async_edit(name="Kylskåpet")
    await hass.async_block_till_done()
    assert hass.states.get("text.cozify_han_new_appliance_name").state == "unavailable"
    rt.async_edit(name=None)
    await hass.async_block_till_done()
    assert hass.states.get("text.cozify_han_new_appliance_name").state != "unavailable"
