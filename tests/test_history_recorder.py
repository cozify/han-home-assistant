"""Learning from recorded history with Home Assistant's real recorder (1.2.0)."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm_runtime import EVENT_DETECTED, EVENT_UNKNOWN

from .conftest import HOST


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder must be set up before hass in these tests."""
    yield


@pytest.fixture
def no_learning_setup_poll():
    """Keep the live poll from feeding the engine while the test controls history."""
    with patch("custom_components.cozify_han.nilm_runtime.NilmRuntime.async_process",
               autospec=True, return_value=None):
        yield


async def test_learn_from_history_finds_past_cycle(
        recorder_mock, hass, mock_han, tmp_path, no_learning_setup_poll):
    mock_han()
    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True, "update_interval": 10},
                            entry_id="hist_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ents = er.async_get(hass)
    l1, l2, l3 = (ents.async_get_entity_id("sensor", DOMAIN, f"hist_entry_pi_{i}") for i in (1, 2, 3))
    assert l1 and l2 and l3

    # Write a past "kettle" on L1: 100 W -> 2100 W for 3 minutes -> 100 W.
    base = dt_util.utcnow() - timedelta(hours=2)
    points = [(0, 100), (300, 2100), (480, 100)]
    attrs = {"unit_of_measurement": "W", "device_class": "power"}
    for offset, value in points:
        ts = (base + timedelta(seconds=offset)).timestamp()
        hass.states.async_set(l1, str(value), attrs, timestamp=ts)
        hass.states.async_set(l2, str(100 + offset % 7), attrs, timestamp=ts)
        hass.states.async_set(l3, str(100 + offset % 5), attrs, timestamp=ts)
        await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    unknown = async_capture_events(hass, EVENT_UNKNOWN)
    detected = async_capture_events(hass, EVENT_DETECTED)
    status = ents.async_get_entity_id("sensor", DOMAIN, "hist_entry_nilm_status")
    progress = []

    def _seen(event):
        new = event.data.get("new_state")
        if new and new.attributes.get("history_running"):
            progress.append(dict(new.attributes["history_running"]))

    hass.bus.async_listen("state_changed", _seen)
    result = await hass.services.async_call(
        DOMAIN, "learn_from_history", {"days": 1}, blocking=True, return_response=True)
    await hass.async_block_till_done()
    assert result["cycles_found"] == 1
    # The status sensor shows the run while it is going, and clears it afterwards.
    assert [p["days_done"] for p in progress] == [0, 1]
    assert progress[-1]["cycles_found"] == 1 and progress[0]["days"] == 1
    after = hass.states.get(status).attributes
    assert after["history_running"] is None
    assert after["last_history"]["cycles_found"] == 1
    assert result["already_known"] == 0
    assert unknown == [] and detected == []                 # no notifications for old cycles

    again = await hass.services.async_call(
        DOMAIN, "learn_from_history", {"days": 1}, blocking=True, return_response=True)
    assert again["cycles_found"] == 0
    assert again["already_known"] == 1


async def test_todays_charging_is_read_from_history(
        recorder_mock, hass, mock_han, tmp_path, no_learning_setup_poll):
    """1.13.2: after a restart, today's energy of a charger comes from the recorder."""
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    charger = reg.async_get_or_create("sensor", "wallbox", "left", suggested_object_id="left_charging_power",
                                      original_device_class="power", original_name="Wallbox Left")
    attrs = {"unit_of_measurement": "kW", "device_class": "power"}
    now = dt_util.utcnow()
    start = max(dt_util.start_of_local_day(), now - timedelta(hours=3))
    # charging at 6 kW for one hour, then off
    for offset, value in [(0, "6"), (3600, "0")]:
        hass.states.async_set(charger.entity_id, value, attrs,
                              timestamp=(start + timedelta(seconds=offset + 60)).timestamp())
        await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    if (now - start).total_seconds() < 3700:
        pytest.skip("too close to midnight for a whole hour today")

    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True}, entry_id="fill_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    await rt.async_backfill_today()
    m = rt.meters.meters[charger.entity_id]
    assert m.role == "charger" and 5900 < m.wh < 6100 and m.peak == 6000
    assert rt.energy_kwh("Wallbox Left") == pytest.approx(6.0, abs=0.1)


async def test_past_days_are_filled_from_history(recorder_mock, hass, mock_han, tmp_path, no_learning_setup_poll):
    """1.15.6: the week and month views do not start empty."""
    import time as _t
    from custom_components.cozify_han.nilm.signatures import Cycle
    mock_han()
    hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options={"appliance_learning": True},
                            entry_id="past_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    await rt._async_history_usage()                       # nothing recorded yet: must not fail
    assert rt.store.usage_days() <= {dt_util.now().date().isoformat()}
    rt.store.add_usage([("2026-01-01", "__total__", 30.0, None), ("2026-01-01", "Bastun", 6.0, 0.5)])
    rt.store.add_usage([("2026-01-01", "Bastun", 99.0, None)])            # stored days are left alone
    assert rt.store.usage_since("2026-01-01")["Bastun"] == (6.0, 0.5)
    rt.store.add_usage([("2026-01-02", "Bastun", 4.0, None)])             # a day without a known price
    assert rt.store.usage_since("2026-01-01")["Bastun"] == (10.0, None)    # part of the cost is not shown as all of it
