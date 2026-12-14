"""Learning from history names past steps after the measured devices' own recorded power (issue #27)."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.cozify_han.const import DOMAIN

from .common import MockConfigEntry, async_wait_recording_done
from .conftest import HOST
from .test_metered_pairs import W, _plug


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """The recorder must be set up before hass in these tests."""
    yield


async def test_learn_from_history_names_steps_after_plugs(recorder_mock, hass, mock_han, tmp_path):
    mock_han()
    hass.config.config_dir = str(tmp_path)
    reg = er.async_get(hass)
    a = _plug(reg, hass, "heater_a", "Heater A")
    b = _plug(reg, hass, "heater_b", "Heater B")
    k = reg.async_get_or_create("sensor", "shelly", "kettle", suggested_object_id="kettle_power",
                                original_device_class="power", original_name="Kettle").entity_id
    hass.states.async_set(k, "0", {"unit_of_measurement": "kW", "device_class": "power"})
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST},
                            options={"appliance_learning": True, "update_interval": 10},
                            entry_id="hist_pairs")
    entry.add_to_hass(hass)
    with patch("custom_components.cozify_han.nilm_runtime.NilmRuntime.async_process",
               autospec=True, return_value=None):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        rt = entry.runtime_data.nilm
        assert {a, b, k} <= set(rt.meters.meters)
        ents = er.async_get(hass)
        l1, l2, l3 = (ents.async_get_entity_id("sensor", DOMAIN, f"hist_pairs_pi_{i}") for i in (1, 2, 3))

        # Two hours ago: both heaters on together for five minutes (L1 + L3), then later a kettle on L2
        # whose plug reports in kW.
        base = dt_util.utcnow() - timedelta(hours=2)
        han = [(0, 100, 100, 100), (300, 930, 100, 955), (600, 100, 100, 100),
               (800, 1000, 100, 100), (900, 100, 100, 100),             # something else on L1
               (1200, 100, 2100, 100), (1380, 100, 100, 100)]
        plugs = [(0, a, "1"), (0, b, "1"), (0, k, "0.001"),             # their level before
                 (297, a, "834"), (302, b, "841"), (601, a, "0"), (603, b, "0"),
                 (700, a, "unavailable"), (800, a, "900"),              # back on while it was out:
                 (900, a, "0"),                                          # not a rise of its own
                 (1201, k, "2.0"), (1381, k, "0")]
        events = [(t, "han", v) for t, *v in han] + [(t, eid, v) for t, eid, v in plugs]
        for t, what, v in sorted(events, key=lambda e: e[0]):
            ts = (base + timedelta(seconds=t)).timestamp()
            if what == "han":
                for eid, value in zip((l1, l2, l3), v):
                    hass.states.async_set(eid, str(value), W, timestamp=ts)
            else:
                unit = "kW" if what == k else "W"
                hass.states.async_set(what, v, {"unit_of_measurement": unit, "device_class": "power"},
                                      timestamp=ts)
            await hass.async_block_till_done()
        await async_wait_recording_done(hass)

        result = await hass.services.async_call(
            DOMAIN, "learn_from_history", {"days": 1}, blocking=True, return_response=True)
        await hass.async_block_till_done()

    assert result["unknown"] == 1                                      # the step at the plug's return
    rows = rt.store.db.execute("SELECT label, label_src FROM cycles ORDER BY start, label").fetchall()
    assert [tuple(r) for r in rows] == [("Heater A", "metered"), ("Heater B", "metered"), (None, None),
                                        ("Kettle", "metered")]
    # the live devices' changes are not touched by the replay
    assert not rt.meters._claimed
