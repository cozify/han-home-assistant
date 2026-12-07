"""Price, tariffs and cost (1.11.0): the arithmetic, without Home Assistant."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.cozify_han.pricing import (
    CostMeter, Pricing, RollingMeter, cheap_now, cheapest_period, parse_day_month, price_at, slot_minutes)

TZ = ZoneInfo("Europe/Helsinki")


def at(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=TZ)


def test_parse_day_month():
    assert parse_day_month("1.11") == (11, 1)
    assert parse_day_month("31.3.") == (3, 31)
    for bad in ("31.2", "1-11", "x", "0.5", "1.13"):
        with pytest.raises(ValueError):
            parse_day_month(bad)


def test_nothing_entered_is_the_han_price():
    p = Pricing.from_options({})
    assert not p.configured
    assert p.total(5.0, at(2026, 12, 5, 12), spot=True) == 5.0
    assert p.tariff(at(2026, 12, 5, 12)) == "flat"


def test_margin_is_on_spot_only():
    p = Pricing.from_options({"price_margin": 0.5, "electricity_tax": 2.8, "transfer_price": 4.0})
    assert p.parts(5.0, at(2026, 12, 5, 12), spot=True) == {
        "energy": 5.0, "margin": 0.5, "transfer": 4.0, "tax": 2.8, "total": 12.3}
    assert p.total(8.0, at(2026, 12, 5, 12), spot=False) == 14.8      # fixed price: no margin


def test_day_night_transfer():
    p = Pricing.from_options({"transfer_type": "day_night", "transfer_price": 5.0, "transfer_price_other": 3.0})
    assert (p.tariff(at(2026, 6, 1, 7)), p.transfer(at(2026, 6, 1, 7))) == ("day", 5.0)
    assert p.tariff(at(2026, 6, 1, 21, 59)) == "day"
    assert (p.tariff(at(2026, 6, 1, 22)), p.transfer(at(2026, 6, 1, 22))) == ("night", 3.0)
    assert p.tariff(at(2026, 6, 1, 6, 59)) == "night"
    assert p.tariff(at(2026, 6, 7, 12)) == "day"                       # Sunday is a day like any other


def test_seasonal_transfer():
    p = Pricing.from_options({"transfer_type": "season", "transfer_price": 6.0, "transfer_price_other": 3.5})
    assert (p.tariff(at(2026, 12, 5, 12)), p.transfer(at(2026, 12, 5, 12))) == ("winter_day", 6.0)   # Saturday
    assert p.tariff(at(2026, 12, 6, 12)) == "other_time"               # Sunday
    assert p.tariff(at(2026, 12, 7, 23)) == "other_time"               # Monday night
    assert p.tariff(at(2026, 11, 2, 7)) == "winter_day"                # the season has started
    assert p.tariff(at(2026, 10, 30, 12)) == "other_time"
    assert p.tariff(at(2027, 3, 31, 12)) == "winter_day"               # last day, a Wednesday
    assert (p.tariff(at(2027, 4, 1, 12)), p.transfer(at(2027, 4, 1, 12))) == ("other_time", 3.5)


def test_own_hours_and_season():
    p = Pricing.from_options({"transfer_type": "season", "transfer_day_start": 6, "transfer_day_end": 20,
                              "transfer_winter_start": "1.12", "transfer_winter_end": "28.2",
                              "transfer_price": 6.0, "transfer_price_other": 3.0})
    assert p.tariff(at(2026, 11, 16, 12)) == "other_time"
    assert p.tariff(at(2026, 12, 1, 6)) == "winter_day"
    assert p.tariff(at(2026, 12, 1, 20)) == "other_time"
    bad = Pricing.from_options({"transfer_winter_start": "nonsense"})  # falls back to the default season
    assert bad.winter_start == (11, 1)


def _slots(day, prices, minutes=60):
    start = datetime(day.year, day.month, day.day, tzinfo=TZ)
    return [[int((start + timedelta(minutes=i * minutes)).timestamp() * 1000), p] for i, p in enumerate(prices)]


def test_total_slots_follow_the_tariff():
    p = Pricing.from_options({"transfer_type": "day_night", "transfer_price": 5.0, "transfer_price_other": 3.0,
                              "price_margin": 0.5})
    slots = _slots(at(2026, 12, 7, 0), [2.0] * 24)
    total = p.total_slots(slots, TZ, spot=True)
    assert [t[1] for t in total[5:9]] == [5.5, 5.5, 7.5, 7.5]
    assert total[0][0] == slots[0][0]
    assert p.total_slots([["x", 1], [1, None]], TZ, True) == []


def test_cheap_now_and_cheapest_period():
    prices = [9, 8, 2, 1, 3, 7, 9, 12, 14, 13, 11, 10, 9, 8, 8, 9, 12, 15, 16, 14, 11, 9, 6, 5]
    slots = _slots(at(2026, 12, 7, 0), prices)
    assert slot_minutes(slots) == 60
    assert price_at(slots, at(2026, 12, 7, 3, 30).timestamp() * 1000) == 1
    assert price_at(slots, at(2026, 12, 8, 0, 30).timestamp() * 1000) is None
    assert cheap_now(slots, at(2026, 12, 7, 3, 30), 3) is True         # 02, 03 and 04 are the three cheapest
    assert cheap_now(slots, at(2026, 12, 7, 23, 10), 3) is False
    assert cheap_now(slots, at(2026, 12, 7, 23, 10), 4) is True
    assert cheap_now(slots, at(2026, 12, 9, 12), 3) is None            # no prices for that day
    start, avg = cheapest_period(slots, at(2026, 12, 7, 0, 5), 3)
    assert (start, avg) == (at(2026, 12, 7, 2), 2.0)
    start, avg = cheapest_period(slots, at(2026, 12, 7, 6), 2)         # the night has passed
    assert (start, avg) == (at(2026, 12, 7, 22), 5.5)
    assert cheapest_period(slots, at(2026, 12, 7, 23, 30), 3) is None  # not enough hours left


def test_quarter_hour_slots():
    slots = _slots(at(2026, 12, 7, 0), [5, 5, 5, 5, 1, 1, 1, 1, 9, 9, 9, 9], minutes=15)
    assert slot_minutes(slots) == 15
    assert cheap_now(slots, at(2026, 12, 7, 1, 20), 1) is True
    assert cheap_now(slots, at(2026, 12, 7, 0, 20), 1) is False
    assert cheapest_period(slots, at(2026, 12, 7, 0, 0), 1) == (at(2026, 12, 7, 1), 1.0)


def test_cost_meter_prices_each_kwh_when_it_is_used():
    m = CostMeter("day")
    m.update(at(2026, 12, 7, 10), 1000.0, 10.0)        # first reading: nothing to charge yet
    m.update(at(2026, 12, 7, 11), 1002.0, 10.0)        # 2 kWh at 10 c
    m.update(at(2026, 12, 7, 12), 1003.0, 20.0)        # 1 kWh at 20 c
    assert (round(m.cost, 4), m.energy) == (0.4, 3.0)
    m.update(at(2026, 12, 7, 13), 1003.0, None)        # no price: nothing added, nothing lost
    m.update(at(2026, 12, 7, 14), 999.9, 10.0)         # a glitch downwards is ignored
    m.update(at(2026, 12, 7, 15), 1004.0, 10.0)
    assert round(m.cost, 4) == 0.5
    m.update(at(2026, 12, 8, 0, 1), 1005.0, 10.0)      # a new day starts from zero, then this step
    assert (m.key, round(m.cost, 4)) == ("2026-12-08", 0.1)
    m.update(at(2026, 12, 8, 1), 5000.0, 10.0)         # a new meter: not consumption
    assert round(m.cost, 4) == 0.1


def test_energy_is_counted_when_the_price_is_missing():
    """A HAN without /prices, or a slot without a price, must not lose consumption."""
    m = CostMeter("day")
    m.update(at(2026, 12, 7, 10), 100.0, None)
    m.update(at(2026, 12, 7, 11), 101.0, None)         # 1 kWh, no price
    m.update(at(2026, 12, 7, 12), 102.0, 10.0)         # 1 kWh at 10 c
    assert (m.energy, round(m.cost, 4)) == (2.0, 0.1)
    r = RollingMeter()
    r.update(at(2026, 12, 7, 10), 100.0, None)
    r.update(at(2026, 12, 7, 10, 30), 101.0, None)
    r.update(at(2026, 12, 7, 10, 45), 102.0, 10.0)
    kwh, cost, _partial = r.window(at(2026, 12, 7, 11), 24)
    assert round(kwh, 4) == 2.0                         # the energy is all there
    assert not r.cost_known(at(2026, 12, 7, 11), 24)    # the cost of that hour is not: shown as partial


def test_cost_meter_month_and_restore():
    m = CostMeter("month")
    m.restore("2026-12", 12.5, 80.0, 1000.0)
    m.update(at(2026, 12, 31, 23), 1010.0, 10.0)
    assert (round(m.cost, 2), m.energy) == (13.5, 90.0)
    m.update(at(2027, 1, 1, 0, 5), 1011.0, 10.0)
    assert (m.key, round(m.cost, 2)) == ("2027-01", 0.1)
    assert m.start(at(2027, 1, 15, 12)) == at(2027, 1, 1, 0)
    m.restore("2027-01", "broken", None, None)
    assert (m.cost, m.last_kwh) == (0.0, None)


def test_monthly_fees_are_spread_over_the_month():
    p = Pricing.from_options({"fee_energy_month": 4.0, "fee_transfer_month": 11.5})
    assert p.fees_so_far(at(2026, 12, 1, 8)) == 0.5
    assert p.fees_so_far(at(2026, 12, 31, 8)) == 15.5


def test_amounts_that_are_not_numbers_are_refused():
    from custom_components.cozify_han.config_flow import parse_decimal

    assert parse_decimal("0,45") == 0.45 and parse_decimal(2) == 2.0
    for bad in ("nan", "inf", "-inf", "1e999", float("nan"), "abc"):
        assert parse_decimal(bad) is None, bad


def test_price_is_not_held_across_a_missing_slot():
    slots = _slots(at(2026, 12, 7, 0), [5, 6, 7, 8])
    del slots[2]                                            # 02:00 has no price
    assert slot_minutes(slots) == 60
    assert price_at(slots, at(2026, 12, 7, 1, 30).timestamp() * 1000) == 6
    assert price_at(slots, at(2026, 12, 7, 2, 30).timestamp() * 1000) is None
    assert price_at(slots, at(2026, 12, 7, 3, 30).timestamp() * 1000) == 8
    sparse = _slots(at(2026, 12, 7, 0), [5, 6, 7, 8, 9])[::2]      # only 00, 02 and 04 have a price
    assert slot_minutes(sparse) == 60 and price_at(sparse, at(2026, 12, 7, 1, 30).timestamp() * 1000) is None
