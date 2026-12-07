"""The two switches of the dashboard's Settings tab change the options and nothing else."""
from homeassistant.helpers import entity_registry as er

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.dashboard import meters

from .conftest import CONFIG, HAN_INFO  # noqa: F401  (fixtures)
from .test_appliance_learning import _setup


def _switch(hass, entry, option):
    reg = er.async_get(hass)
    entity_id = reg.async_get_entity_id("switch", DOMAIN, f"{entry.entry_id}_setting_{option}")
    assert entity_id, option
    return entity_id


async def test_the_switches_start_off_and_follow_the_options(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {}, tmp_path)
    for option in ("appliance_learning", "dashboard_advanced"):
        assert hass.states.get(_switch(hass, entry, option)).state == "off"
    assert meters(hass)[0]["advanced"] is False and meters(hass)[0]["learning"] is False


async def test_turning_a_switch_on_changes_only_that_option(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"house_name": "Hem"}, tmp_path)
    await hass.services.async_call("switch", "turn_on", {"entity_id": _switch(hass, entry, "dashboard_advanced")},
                                   blocking=True)
    await hass.async_block_till_done()
    assert entry.options["dashboard_advanced"] is True
    assert entry.options["house_name"] == "Hem" and not entry.options.get("appliance_learning")
    assert meters(hass)[0]["advanced"] is True
    await hass.services.async_call("switch", "turn_off", {"entity_id": _switch(hass, entry, "dashboard_advanced")},
                                   blocking=True)
    await hass.async_block_till_done()
    assert entry.options["dashboard_advanced"] is False
