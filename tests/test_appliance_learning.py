"""Integration tests for the opt-in appliance learning."""
import time
from itertools import count
from unittest.mock import patch

from homeassistant.const import CONF_HOST
from .common import MockConfigEntry, async_capture_events

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm_runtime import EVENT_DETECTED, EVENT_UNKNOWN

from .conftest import HOST

UNKNOWN = "sensor.cozify_han_unknown_appliance_events"
LAST = "sensor.cozify_han_last_appliance_event"


async def _setup(hass, options, tmp_path=None):
    if tmp_path is not None:
        hass.config.config_dir = str(tmp_path)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, options=options, entry_id="nilm_entry")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _meter(p1, p2=100, p3=100):
    tot = p1 + p2 + p3
    return {"pi": [tot, p1, p2, p3], "pe": [0, 0, 0, 0], "r": [0, 0, 0, 0]}


async def _feed(hass, entry, segs):
    rt = entry.runtime_data.nilm
    clock = count(int(time.time()) + 1000 + _feed.calls * 100_000, 10)   # always after real samples
    _feed.calls += 1
    with patch("custom_components.cozify_han.nilm_runtime._now", lambda: next(clock)):
        for n, p in segs:
            for _ in range(n):
                await rt.async_process({"realtime": _meter(*p)})
    await hass.async_block_till_done()
    return rt


_feed.calls = 0


async def test_off_by_default_creates_no_learning_entities(hass, mock_han):
    mock_han()
    entry = await _setup(hass, {})
    assert hass.states.get(UNKNOWN) is None
    assert getattr(entry, "runtime_data", None) is None or entry.runtime_data.nilm is None


async def test_unknown_event_fires_and_can_be_labelled(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    assert hass.states.get(UNKNOWN).state == "0"
    unknown = async_capture_events(hass, EVENT_UNKNOWN)

    await _feed(hass, entry, [(30, (200, 100, 100)), (90, (200, 100, 740)), (30, (200, 100, 100))])
    assert len(unknown) == 1
    cid = unknown[0].data["cycle_id"]
    assert hass.states.get(UNKNOWN).state == "1"

    await hass.services.async_call(DOMAIN, "label_cycle",
                                   {"cycle_id": cid, "name": "Luftavfuktare"}, blocking=True)
    detected = async_capture_events(hass, EVENT_DETECTED)
    await _feed(hass, entry, [(30, (200, 100, 100)), (90, (200, 100, 740)), (30, (200, 100, 100))])
    assert len(detected) == 1 and detected[0].data["label"] == "Luftavfuktare"
    assert hass.states.get(LAST).state == "Luftavfuktare"


async def test_charging_entity_masks_the_event(hass, mock_han, tmp_path):
    mock_han()
    hass.states.async_set("sensor.charger_status", "charging")
    entry = await _setup(hass, {"appliance_learning": True,
                                "appliance_mask_entities": ["sensor.charger_status"]}, tmp_path)
    unknown = async_capture_events(hass, EVENT_UNKNOWN)
    await _feed(hass, entry, [(30, (200, 100, 100)), (90, (200, 100, 740)), (30, (200, 100, 100))])
    assert unknown == []



async def test_setup_does_not_block_the_event_loop(hass, mock_han, tmp_path):
    """Loading the seed library and the database must run in an executor (1.1.1)."""
    import asyncio

    from custom_components.cozify_han.nilm.signatures import Library

    mock_han()
    calls = []
    original = Library.load_seed.__func__

    def tracking(cls, language=None):
        try:
            asyncio.get_running_loop()
            calls.append("event loop")
        except RuntimeError:
            calls.append("executor")
        return original(cls, language)

    with patch.object(Library, "load_seed", classmethod(tracking)):
        await _setup(hass, {"appliance_learning": True}, tmp_path)
    assert calls == ["executor"]


async def test_services_still_work_after_reload(hass, mock_han, tmp_path):
    """Changing options reloads the entry; the services must use the new runtime (1.3.1)."""
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    # would raise "Cannot operate on a closed database" with the old runtime; with the new one the
    # database is read, and an event that does not exist is refused instead of ignored silently
    import pytest
    from homeassistant.exceptions import ServiceValidationError

    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "ignore_cycle", {"cycle_id": 1}, blocking=True)
    assert err.value.translation_key == "unknown_cycle"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "label_cycle", {"cycle_id": 1, "name": "Kettle", "category": "kitchen"}, blocking=True)


async def test_named_appliance_gets_its_own_entity(hass, mock_han, tmp_path):
    """1.5.0: labelling creates binary_sensor.cozify_han_<name>, on while it runs plus a hold."""
    from unittest.mock import patch

    from custom_components.cozify_han import nilm_runtime

    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    unknown = async_capture_events(hass, EVENT_UNKNOWN)
    await _feed(hass, entry, [(30, (200, 100, 100)), (90, (200, 100, 740)), (30, (200, 100, 100))])
    assert hass.states.get("binary_sensor.cozify_han_luftavfuktare") is None

    await hass.services.async_call(DOMAIN, "label_cycle", {
        "cycle_id": unknown[0].data["cycle_id"], "name": "Luftavfuktare", "category": "other"}, blocking=True)
    await hass.async_block_till_done()
    state = hass.states.get("binary_sensor.cozify_han_luftavfuktare")
    assert state is not None
    assert state.attributes["last_power_w"] == 640

    await _feed(hass, entry, [(30, (200, 100, 100)), (90, (200, 100, 740)), (30, (200, 100, 100))])
    assert hass.states.get("binary_sensor.cozify_han_luftavfuktare").state == "on"   # within the hold

    rt = entry.runtime_data.nilm
    last_end = rt.seen["Luftavfuktare"]["end"]
    assert rt.running("Luftavfuktare", now=last_end + 60) is True
    later = last_end + nilm_runtime.HOLD_S + 60
    assert rt.running("Luftavfuktare", now=later) is False
    with patch.object(nilm_runtime, "_now", return_value=later):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    # the entity comes back after a restart, from the stored signatures
    assert hass.states.get("binary_sensor.cozify_han_luftavfuktare") is not None


async def test_export_cycles_returns_events_for_training(hass, mock_han, tmp_path):
    """1.17.0: the stored events can be read through a service, so a model can be trained elsewhere."""
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    unknown = async_capture_events(hass, EVENT_UNKNOWN)
    await _feed(hass, entry, [(30, (200, 100, 100)), (90, (200, 100, 740)), (30, (200, 100, 100))])
    cid = unknown[0].data["cycle_id"]
    await hass.services.async_call(DOMAIN, "label_cycle",
                                   {"cycle_id": cid, "name": "Luftavfuktare"}, blocking=True)

    result = await hass.services.async_call(DOMAIN, "export_cycles", {}, blocking=True, return_response=True)
    assert result["total"] == 1 and result["offset"] == 0
    row = dict(zip(result["columns"], result["rows"][0]))
    assert row["id"] == cid and row["label"] == "Luftavfuktare" and row["label_src"] == "user"
    assert row["dp3"] > 500 and row["end"] > row["start"]

    # Paging past the end gives the total and no rows; exporting changes nothing.
    rest = await hass.services.async_call(DOMAIN, "export_cycles", {"offset": 1, "limit": 10},
                                          blocking=True, return_response=True)
    assert rest["total"] == 1 and rest["rows"] == []
