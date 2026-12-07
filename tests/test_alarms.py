"""The fuse and effect tariff alarms, and the settings that live on the dashboard only."""
import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.cozify_han.alarms import HOLD_S, Alarms
from custom_components.cozify_han.const import DOMAIN

from .test_appliance_learning import _setup


def _feed(a, seconds, currents, fuse=25.0, import_w=1000.0, start=0.0, minute0=0.0, month="2026-12", hour=10):
    for i in range(int(seconds)):
        t = start + i
        a.update(t, month, hour, minute0 + i / 60.0, currents, fuse, import_w)
    return start + seconds


def test_fuse_warning_then_alarm_after_a_short_hold_and_back_with_hysteresis():
    a = Alarms()
    _feed(a, 5, [10, 10, 10])
    assert a.fuse_level == "ok"
    t = _feed(a, 5, [23.0, 10, 10], start=5)                        # 92 % but only 5 s: a spike, not a warning
    assert a.fuse_level == "ok"
    t = _feed(a, HOLD_S + 2, [23.0, 10, 10], start=t)               # held: warning
    assert a.fuse_level == "warning" and a.pop_changes()[-1][:2] == ("fuse", "warning")
    t = _feed(a, HOLD_S + 2, [26.0, 10, 10], start=t)               # over the fuse: alarm
    assert a.fuse_level == "alarm" and a.pop_changes()[-1][2]["fuse_a"] == 25.0
    _feed(a, 3, [10, 10, 10], start=t)
    assert a.fuse_level == "ok"                                     # going down to ok is at once


def test_a_current_swinging_around_a_line_makes_no_event_storm_and_a_jump_still_waits():
    a = Alarms()
    t = 0.0
    for i in range(100):                                            # 94 % and 102 % in turn, every second
        a.update(t, "2026-12", 10, 0.0, [23.5 if i % 2 else 25.5, 1, 1], 25.0, 1000.0)
        t += 1
    assert len(a.pop_changes()) <= 2
    b = Alarms()
    t = _feed(b, HOLD_S + 2, [23.0, 1, 1])                          # in warning for a while
    assert b.fuse_level == "warning"
    b.pop_changes()
    _feed(b, 3, [30.0, 1, 1], start=t)                              # a jump over the fuse: not at the first reading
    assert b.fuse_level == "warning"


def test_no_fuse_size_means_no_fuse_alarm():
    a = Alarms()
    _feed(a, 30, [60, 60, 60], fuse=None)
    assert a.fuse_level == "ok" and a.fuse_ratio == 0


def _run(a, start, seconds, watts, month="2026-12", step=5):
    """Feed constant power from `start` for `seconds`, one reading every `step` seconds."""
    t = start
    while t < start + seconds:
        a.update(t, month, 10, 0.0, [1, 1, 1], 25, watts)
        t += step
    return t


def test_effect_window_is_the_average_of_consecutive_quarters_and_the_peak_is_the_highest_window():
    a = Alarms()
    a.effect_limit_w = 0.0                                          # the month's highest window is the line
    t0 = 3600.0 * 1000                                              # on a full hour
    a.update(t0 - 5, "2026-12", 10, 0.0, [1, 1, 1], 25, 1000.0)
    t = t0
    for watts in (2000, 2000, 10000, 10000, 500, 500, 500, 500):    # eight quarters: the best four in a row are 2000+2000+10000+10000
        t = _run(a, t, 900, watts)
    a.update(t, "2026-12", 12, 0.0, [1, 1, 1], 25, 500.0)
    assert 5500 <= a.peak_w <= 6100                                 # (2+2+10+10)/4 = 6 kW, not the 10 kW of one quarter


def test_effect_alarm_projects_the_running_window_against_the_limit_and_needs_five_minutes():
    a = Alarms()                                                    # default: 4 quarters, limit 8 kW
    assert a.periods == 4 and a.effect_limit_w == 8000.0
    t0 = 3600.0 * 1000
    t = t0
    a.update(t - 5, "2026-12", 10, 0.0, [1, 1, 1], 25, 1000.0)
    for watts in (6000, 6000, 6000):
        t = _run(a, t, 900, watts)
    assert a.effect_level == "ok"                                   # 6 kW is under 8
    t = _run(a, t, 600, 16000)                                      # ten minutes into the fourth quarter at 14 kW: heading for (18+16)/4 = 8.5 kW
    assert a.effect_level == "alarm" and a.projected_w > 7900
    assert a.pop_changes()[-1][2]["periods"] == 4
    a.update(t + 900 * 5, "2027-01", 0, 0.0, [1, 1, 1], 25, 100.0)    # a new month starts from zero
    assert a.month == "2027-01" and a.peak_w == 0.0


def test_one_period_is_a_single_quarter_and_a_missing_quarter_does_not_make_a_fake_peak():
    a = Alarms()
    a.periods, a.effect_limit_w = 1.0, 0.0
    t0 = 3600.0 * 1000
    a.update(t0 - 5, "2026-12", 10, 0.0, [1, 1, 1], 25, 1000.0)
    t = _run(a, t0, 900, 3000)
    t = _run(a, t, 100, 9000)                                       # a quarter with only 100 s read (a restart): not a peak
    t = _run(a, t0 + 3 * 900, 900, 2000)
    a.update(t, "2026-12", 10, 0.0, [1, 1, 1], 25, 100.0)
    assert 2900 <= a.peak_w <= 3100


def test_dump_and_load_keep_the_peak_and_the_settings():
    a = Alarms()
    a.peak_w, a.month, a.warn_pct, a.effect_limit_w, a.periods = 4321.0, "2026-12", 85.0, 6000.0, 2.0
    b = Alarms()
    b.load(a.dump())
    assert (b.peak_w, b.month, b.warn_pct, b.effect_limit_w, b.periods) == (4321.0, "2026-12", 85.0, 6000.0, 2.0)
    c = Alarms()
    c.load({"month": "2026-12", "peak_w": 100.0})                   # an older save without the new settings: the national defaults
    assert (c.periods, c.effect_limit_w) == (4.0, 8000.0)


async def test_alarm_entities_exist_fire_events_and_the_settings_are_hidden_from_the_device_view(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    reg = er.async_get(hass)
    ids = {e.unique_id.removeprefix(entry.entry_id + "_"): e for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
    for key in ("alarm_fuse", "alarm_effect", "setting_alarm_warn_pct", "setting_alarm_effect_limit_w", "setting_alarm_periods"):
        assert key in ids, key
    assert hass.states.get(ids["alarm_fuse"].entity_id).state == "off"
    events = []
    hass.bus.async_listen("cozify_han_alarm", lambda ev: events.append(ev.data))
    rt = hass.data[DOMAIN][f"alarms_{entry.entry_id}"]
    rt.alarms._set("fuse", "fuse_level", "alarm", {"phase_a": 26.0, "fuse_a": 25.0, "percent": 104})
    rt.coordinator.data = {**(rt.coordinator.data or {}), "realtime": {"i": [26, 1, 1], "pi": [100]}, "config": {"m": {"f": 25}}}
    rt._on_update()
    await hass.async_block_till_done()
    assert hass.states.get(ids["alarm_fuse"].entity_id).state == "on"
    assert hass.states.get(ids["alarm_fuse"].entity_id).attributes["fuse_a"] == 25
    # the settings are edited on the dashboard only: hidden in the device view, still there for the dashboard and automations
    for key in ("setting_alarm_warn_pct", "setting_appliance_learning", "setting_price_margin", "setting_share"):
        assert ids[key].hidden_by is not None, key
        assert ids[key].disabled_by is None, key
    await hass.services.async_call("number", "set_value", {"entity_id": ids["setting_alarm_effect_limit_w"].entity_id, "value": 6.5}, blocking=True)
    assert rt.alarms.effect_limit_w == 6500.0


def test_a_restart_mid_hour_and_a_gap_do_not_hide_a_real_peak_and_a_repeated_hour_makes_no_fake_peak():
    a = Alarms()
    a.peak_w = 3000.0
    a.month = "2026-12"
    t0 = 40 * 60.0                                                  # started at :40, steady 2.9 kW
    for i in range(0, 600, 5):
        a.update(t0 + i, "2026-12", 10, 0.0, [1, 1, 1], 25, 2900.0)
    assert 2700 < a.projected_w < 3100 and a.window_avg_w > 2800  # not diluted by the unread part
    b = Alarms()
    t = 3 * 3600.0
    for i in range(0, 1800, 5):                                     # the clock hour 03:xx comes a second time (autumn)
        b.update(t + i, "2026-10", 3, i / 60.0, [1, 1, 1], 25, 2000.0)
    for i in range(0, 1800, 5):
        b.update(t + 1800 + i, "2026-10", 3, i / 60.0, [1, 1, 1], 25, 2000.0)
    b.update(t + 3600, "2026-10", 3, 0.0, [1, 1, 1], 25, 2000.0)
    assert 1900 <= b.peak_w <= 2100                                 # 2 kW, not 60 kW


async def test_the_alarm_limits_and_the_dashboard_hint_are_in_configure_and_reload_nothing(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    rt = hass.data[DOMAIN][f"alarms_{entry.entry_id}"]
    before = dict(entry.options)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "alarms"})
    assert result["step_id"] == "alarms"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"warn_pct": 85, "effect_limit": 7.5, "periods": 3})
    assert result["type"] == "create_entry"
    assert rt.alarms.warn_pct == 85 and rt.alarms.effect_limit_w == 7500.0 and rt.alarms.periods == 3
    assert dict(entry.options) == before                      # alarm limits are not integration options: no reload

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "dashboard"})
    assert result["step_id"] == "dashboard"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry" and dict(entry.options) == before
