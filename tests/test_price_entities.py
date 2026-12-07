"""Price, tariff and cost entities and the Price and tariffs settings (1.11.0)."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.core import State
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry, mock_restore_cache

from custom_components.cozify_han.report import PROBLEM_REPORT
from custom_components.cozify_han.const import DOMAIN

from .conftest import HOST, PRICES

TZ = ZoneInfo("Europe/Helsinki")
TOTAL = "sensor.cozify_han_total_electricity_price"
PER_KWH = "sensor.cozify_han_total_electricity_price_per_kwh"
TARIFF = "sensor.cozify_han_current_tariff"
TODAY = "sensor.cozify_han_electricity_cost_today"
MONTH = "sensor.cozify_han_electricity_cost_this_month"
CHEAP = "binary_sensor.cozify_han_cheap_electricity_now"
PERIOD = "sensor.cozify_han_cheapest_period_start"
BILL = {"price_margin": 0.5, "transfer_price": 4.0, "electricity_tax": 2.8, "prefer_sse": False}


async def _setup(hass, options=None, entry_id="price_entry"):
    await hass.config.async_set_time_zone("Europe/Helsinki")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options=options or {"prefer_sse": False},
                            entry_id=entry_id)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _meter(hass, entry, kwh):
    coordinator = hass.data[DOMAIN][f"coordinator_{entry.entry_id}"][0]
    data = dict(coordinator.data)
    data["realtime"] = {**data["realtime"], "ic": kwh}
    coordinator.async_set_updated_data(data)


async def test_without_settings_the_total_is_the_han_price(hass, mock_han):
    mock_han()
    await _setup(hass)
    state = hass.states.get(TOTAL)
    assert float(state.state) == pytest.approx(8.1235, abs=1e-4)
    assert state.attributes["configured"] is False
    assert state.attributes["unit_of_measurement"] == "c/kWh"
    assert hass.states.get(TARIFF) is None                       # a flat transfer price has no tariff to show


async def test_total_price_and_its_parts(hass, mock_han):
    mock_han()
    await _setup(hass, BILL)
    state = hass.states.get(TOTAL)
    assert float(state.state) == pytest.approx(15.4235, abs=1e-4)
    a = state.attributes
    assert (a["energy"], a["margin"], a["transfer"], a["tax"]) == (pytest.approx(8.1235, abs=1e-4), 0.5, 4.0, 2.8)
    assert a["prices"][1] == [PRICES["prices"][1][0], pytest.approx(16.5346, abs=1e-4)]
    assert (a["price_low"], a["price_high"], a["tariff"]) == (10.0, 20.0, "flat")
    per_kwh = hass.states.get(PER_KWH)
    assert float(per_kwh.state) == pytest.approx(0.154235, abs=1e-6)
    assert per_kwh.attributes["unit_of_measurement"] == "EUR/kWh"


async def test_night_tariff(hass, mock_han, freezer):
    freezer.move_to(datetime(2026, 12, 7, 23, 0, tzinfo=TZ))
    mock_han()
    await _setup(hass, {"transfer_type": "day_night", "transfer_price": 5.0, "transfer_price_other": 3.0,
                        "prefer_sse": False})
    assert hass.states.get(TARIFF).state == "night"
    assert float(hass.states.get(TOTAL).state) == pytest.approx(11.1235, abs=1e-4)
    assert hass.states.get(TOTAL).attributes["tariff"] == "night"


async def test_cost_follows_the_meter(hass, mock_han, freezer):
    freezer.move_to(datetime(2026, 12, 7, 12, 0, tzinfo=TZ))
    mock_han()
    entry = await _setup(hass, {**BILL, "fee_energy_month": 3.1, "fee_transfer_month": 12.4})
    assert float(hass.states.get(TODAY).state) == 0.0
    _meter(hass, entry, 1002.5)                                  # 2 kWh at 15.4235 c
    await hass.async_block_till_done()
    today = hass.states.get(TODAY)
    assert float(today.state) == pytest.approx(0.3085, abs=1e-4)
    assert (today.attributes["energy_kwh"], today.attributes["period"]) == (2.0, "2026-12-07")
    assert today.attributes["unit_of_measurement"] == "EUR"
    month = hass.states.get(MONTH)
    assert month.attributes["fixed_fees"] == 3.5                 # 15.50 a month, day 7 of 31
    assert float(month.state) == pytest.approx(0.3085 + 3.5, abs=1e-4)


async def test_cost_survives_a_restart(hass, mock_han, freezer):
    freezer.move_to(datetime(2026, 12, 7, 12, 0, tzinfo=TZ))
    mock_restore_cache(hass, [
        State(TODAY, "1.0", {"period": "2026-12-07", "energy_cost": 1.0, "energy_kwh": 9.0, "meter_kwh": 999.5}),
        State(MONTH, "9.0", {"period": "2026-11", "energy_cost": 9.0, "energy_kwh": 90.0, "meter_kwh": 999.5}),
    ])
    mock_han()
    await _setup(hass, BILL)
    today = hass.states.get(TODAY)                               # 1 kWh was used while Home Assistant was down
    assert float(today.state) == pytest.approx(1.0 + 0.1542, abs=1e-4)
    assert today.attributes["energy_kwh"] == 10.0
    month = hass.states.get(MONTH)                               # last month's sum is not carried over
    assert month.attributes["period"] == "2026-12"
    assert float(month.state) == pytest.approx(0.1542, abs=1e-4)


async def test_cheap_hours(hass, mock_han, freezer):
    day = datetime(2026, 12, 7, tzinfo=TZ)
    hours = [9, 8, 2, 1, 3, 7, 9, 12, 14, 13, 11, 10, 9, 8, 8, 9, 12, 15, 16, 14, 11, 9, 6, 5]
    slots = [[int(day.replace(hour=h).timestamp() * 1000), p] for h, p in enumerate(hours)]
    freezer.move_to(day.replace(hour=3, minute=30))
    mock_han({**PRICES, "price": 1.0, "prices": slots})
    await _setup(hass, {"cheap_hours": 3, "prefer_sse": False})
    assert hass.states.get(CHEAP).state == "on"
    period = hass.states.get(PERIOD)
    assert datetime.fromisoformat(period.state) == day.replace(hour=3)     # 02 has passed: the best run left
    assert (period.attributes["hours"], period.attributes["average_price"]) == (3, 3.6667)


async def _to_tariff_menu(hass, entry, basics=None):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "pricing"})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "pricing"
    basics = basics or {"price_margin": "0,45", "fee_energy_month": "3,90", "electricity_tax": "2,79372",
                        "fee_transfer_month": "11"}
    return await hass.config_entries.options.async_configure(result["flow_id"], basics)


async def test_settings_menu_and_seasonal_steps(hass, mock_han):
    mock_han()
    entry = await _setup(hass, {"prefer_sse": False, "update_interval": 10})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU and result["menu_options"] == [
        "guide", "describe", "house", "household", "general", "pricing", *(["report"] if PROBLEM_REPORT else [])]
    result = await _to_tariff_menu(hass, entry)
    assert result["type"] is FlowResultType.MENU and result["step_id"] == "tariff"
    assert result["menu_options"] == ["tariff_flat", "tariff_day_night", "tariff_season"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "tariff_season"})
    assert result["step_id"] == "tariff_season"
    form = {"transfer_price": "6,2", "transfer_price_other": "3,4", "transfer_day_start": 7, "transfer_day_end": 22,
            "transfer_winter_start": "first of November", "transfer_winter_end": "31.3"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], form)
    assert result["errors"] == {"transfer_winter_start": "invalid_date"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**form, "transfer_winter_start": "1.11"})
    assert result["step_id"] == "limits"
    limits = {"cheap_hours": 4, "price_low": "30", "price_high": "25"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], limits)
    assert result["errors"] == {"price_high": "low_not_below_high"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**limits, "price_low": "12,5"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["update_interval"] == 10               # the other settings are kept
    assert entry.options["transfer_type"] == "season" and entry.options["price_margin"] == 0.45
    assert entry.options["transfer_price"] == 6.2 and entry.options["price_low"] == 12.5
    assert hass.states.get(TARIFF) is not None                   # reloaded with the seasonal tariff


async def test_flat_tariff_asks_only_for_one_price(hass, mock_han):
    mock_han()
    entry = await _setup(hass, {"prefer_sse": False, "transfer_price_other": 9.0})
    result = await _to_tariff_menu(hass, entry)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "tariff_flat"})
    assert [str(k) for k in result["data_schema"].schema] == ["transfer_price"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"transfer_price": "4.2"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"cheap_hours": 6, "price_low": "10", "price_high": "20,5"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["transfer_type"] == "flat" and entry.options["transfer_price"] == 4.2
    assert entry.options["transfer_price_other"] == 0 and entry.options["price_high"] == 20.5


async def test_price_step_rejects_text_as_number(hass, mock_han):
    mock_han()
    entry = await _setup(hass, {"prefer_sse": False})
    result = await _to_tariff_menu(hass, entry, {"price_margin": "abc", "fee_energy_month": "0",
                                                 "electricity_tax": "0", "fee_transfer_month": "0"})
    assert result["step_id"] == "pricing" and result["errors"] == {"price_margin": "invalid_number"}


async def test_general_step_keeps_the_prices(hass, mock_han):
    mock_han()
    entry = await _setup(hass, BILL)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "general"})
    assert result["step_id"] == "general"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"update_interval": 15, "prefer_sse": False, "appliance_learning": False})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["update_interval"] == 15 and entry.options["transfer_price"] == 4.0


async def test_dashboard_gets_the_price_settings(hass, mock_han, hass_ws_client):
    mock_han()
    await _setup(hass, {**BILL, "price_low": 12, "price_high": 25})
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/dashboard"})
    meter = (await client.receive_json())["result"]["meters"][0]
    assert meter["pricing"] == {"configured": True, "tariffs": False, "low": 12.0, "high": 25.0, "cheap_hours": 6}
    for key in ("price_total", "price_total_main", "cost_today", "cost_month", "cheap_now", "cheapest_period_start"):
        assert key in meter["entities"], key


# --- 1.23.0: the cost tab: a period picker and cost and energy for five periods ------------------

def test_rolling_sums_follow_the_clock_and_say_when_they_are_not_whole():
    from datetime import datetime, timedelta, timezone
    from custom_components.cozify_han.pricing import RollingMeter
    roll = RollingMeter()
    t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    kwh = 1000.0
    for hour in range(0, 30):                               # 1 kWh every hour at 10 c/kWh
        roll.update(t0 + timedelta(hours=hour), kwh, 10.0)
        kwh += 1.0
    now = t0 + timedelta(hours=29, minutes=30)
    day_kwh, day_cost, partial = roll.window(now, 24)
    assert 23.0 <= day_kwh <= 24.5 and abs(day_cost - day_kwh * 0.10) < 1e-6 and partial is False
    week_kwh, _, week_partial = roll.window(now, 168)
    assert abs(week_kwh - 29.0) < 1e-6 and week_partial is True          # only 30 hours of history so far
    again = RollingMeter()
    again.restore(roll.dump(), roll.last_kwh, roll.began)                # kept over a restart
    assert again.window(now, 24)[0] == day_kwh
    for hour in range(30, 30 + 200):
        roll.update(t0 + timedelta(hours=hour), kwh, 10.0)
        kwh += 1.0
    assert len(roll.hours) <= RollingMeter.KEEP_H + 1                    # old hours are dropped


def test_a_year_that_began_in_december_is_not_a_whole_year():
    from datetime import datetime, timezone
    from custom_components.cozify_han.pricing import CostMeter
    year = CostMeter("year")
    year.update(datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc), 100.0, 10.0)
    year.update(datetime(2026, 12, 7, 7, 0, tzinfo=timezone.utc), 102.0, 10.0)
    assert year.key == "2026" and year.since == "2026-12-07" and abs(year.cost - 0.20) < 1e-9
    year.update(datetime(2027, 1, 1, 0, 5, tzinfo=timezone.utc), 110.0, 10.0)
    assert year.key == "2027" and year.since == "2027-01-01" and year.energy == 8.0   # the new year starts from zero


async def test_cost_period_and_the_five_periods_exist_without_appliance_learning(hass, mock_han):
    from homeassistant.helpers import entity_registry as er
    from .test_appliance_learning import _setup
    mock_han()
    entry = await _setup(hass, {})
    reg = er.async_get(hass)
    sel = reg.async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_cost_period")
    assert hass.states.get(sel).state == "Idag"
    assert hass.states.get(sel).attributes["options"] == ["Idag", "24 h", "7 d", "Månad", "År"]   # the same in every language
    await hass.services.async_call("select", "select_option", {"entity_id": sel, "option": "7 d"}, blocking=True)
    assert hass.states.get(sel).state == "7 d"
    for key in ("cost_today", "cost_24h", "cost_7d", "cost_month", "cost_year",
                "kwh_today", "kwh_24h", "kwh_7d", "kwh_month", "kwh_year"):
        assert reg.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}"), key
    week = hass.states.get(reg.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_cost_7d"))
    assert week.attributes["partial"] is True and "hours" in week.attributes
    assert reg.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_cost_24h").endswith("electricity_cost_24h")


def test_the_last_days_are_filled_from_recorded_history():
    """1.23.2: 24 h and 7 d showed 0.00 after the update; the recorder already knew those hours."""
    from datetime import datetime, timedelta, timezone
    from custom_components.cozify_han.pricing import RollingMeter
    roll = RollingMeter()
    now = datetime(2026, 12, 7, 7, 30, tzinfo=timezone.utc)
    roll.update(now - timedelta(minutes=20), 500.0, 10.0)        # we began counting 20 minutes ago
    roll.update(now, 501.0, 10.0)
    hour0 = (now - timedelta(days=7, hours=1)).replace(minute=0)
    rows = [((hour0 + timedelta(hours=h)).timestamp(), 2.0, 5.0) for h in range(0, 170)]
    rows.append((hour0.timestamp() + 3600 * 3, 999.0, 5.0))     # an hour already filled is not replaced
    added = roll.seed(rows)
    assert 160 <= added <= 169                                   # not the hour we counted ourselves
    kwh, cost, partial = roll.window(now, 24)
    assert 45.0 <= kwh <= 49.5 and partial is False
    week_kwh, week_cost, week_partial = roll.window(now, 168)
    assert 330.0 <= week_kwh <= 338.0 and abs(week_cost - ((week_kwh - 1.0) * 0.05 + 0.10)) < 0.2 and week_partial is False
    assert roll.seed(rows) == 0                                  # asking again adds nothing


def test_recorded_energy_is_filled_in_even_without_recorded_prices():
    """An upgrade from 1.0.14 has a week of kWh but no history for the total-price sensor yet."""
    from datetime import datetime, timedelta, timezone
    from custom_components.cozify_han.pricing import RollingMeter
    roll = RollingMeter()
    now = datetime(2026, 12, 7, 7, 30, tzinfo=timezone.utc)
    hour0 = (now - timedelta(hours=23)).replace(minute=0)     # whole hours inside the last 24
    assert roll.seed([((hour0 + timedelta(hours=h)).timestamp(), 2.0, None) for h in range(0, 20)]) == 20
    kwh, cost, partial = roll.window(now, 24)
    assert kwh == 40.0 and cost == 0.0 and partial is False
    assert roll.cost_known(now, 24) is False                    # the cost is not complete: shown as partial
    again = RollingMeter()
    again.restore(roll.dump(), roll.last_kwh, roll.began)      # kept across a restart
    assert again.cost_known(now, 24) is False and again.window(now, 24)[0] == 40.0


def test_the_year_is_at_least_this_month():
    from datetime import datetime, timezone
    from custom_components.cozify_han.price_entities import PriceRuntime
    from custom_components.cozify_han.pricing import Pricing

    class Coord:
        data = {"realtime": {"ic": 1000.0}}
    rt = PriceRuntime(Coord(), Pricing.from_options({}))
    rt.month.restore("2026-12", 1.77, 72.0, 1000.0)              # counted since before the update
    rt.total = lambda: 10.0
    import custom_components.cozify_han.price_entities as pe
    real, pe.dt_util.now = pe.dt_util.now, lambda: datetime(2026, 12, 7, 7, 0, tzinfo=timezone.utc)
    try:
        rt.update()
    finally:
        pe.dt_util.now = real
    assert rt.year.energy == 72.0 and rt.year.cost == 1.77 and rt.year.since == "2026-12-01"
