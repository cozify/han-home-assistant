"""Several houses in one Home Assistant: each HAN has a name and its own rooms (1.15.0)."""
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar, entity_registry as er, issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.houses import excluded_areas, suggest_areas, unassigned_areas

from .conftest import HOST


def _areas(hass, *names):
    reg = ar.async_get(hass)
    return [reg.async_create(n).id for n in names]


async def test_rooms_named_after_the_house_are_suggested(hass):
    kitchen, cottage_kitchen, cottage_attic = _areas(hass, "Köket", "Stugan, köket", "Stugan, vinden")
    home = MockConfigEntry(domain=DOMAIN, title="Hemma", data={CONF_HOST: HOST}, entry_id="home")
    cottage = MockConfigEntry(domain=DOMAIN, title="Stugan", data={CONF_HOST: "10.0.0.9"}, entry_id="cottage")
    home.add_to_hass(hass)
    cottage.add_to_hass(hass)
    assert sorted(suggest_areas(hass, cottage)) == sorted([cottage_kitchen, cottage_attic])
    assert suggest_areas(hass, home) == [kitchen]              # the cottage's rooms are left for the cottage
    hass.config_entries.async_update_entry(cottage, options={"appliance_areas": [cottage_kitchen, cottage_attic]})
    assert excluded_areas(hass, home) == {cottage_kitchen, cottage_attic}   # a room belongs to one meter
    assert excluded_areas(hass, cottage) == {kitchen}


async def test_house_step_sets_name_and_rooms(hass, mock_han):
    mock_han()
    kitchen, far = _areas(hass, "Köket", "Rosebo, köket")
    entry = MockConfigEntry(domain=DOMAIN, title="Cozify HAN (1.2.3.4)", data={CONF_HOST: HOST},
                            options={"prefer_sse": False, "appliance_exclude_areas": [far]}, entry_id="h1")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "house"})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "house"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"house_name": "Exempelvägen", "appliance_areas": [kitchen]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.title == "Exempelvägen" and entry.options["appliance_areas"] == [kitchen]
    assert "appliance_exclude_areas" not in entry.options and entry.options["prefer_sse"] is False
    assert excluded_areas(hass, entry) == {far}


async def test_unassigned_room_with_devices_is_reported(hass, mock_han):
    mock_han()
    kitchen, cottage, garage = _areas(hass, "Köket", "Stugan", "Garaget")
    reg = er.async_get(hass)
    plug = reg.async_get_or_create("sensor", "shelly", "g1", original_device_class="power")
    reg.async_update_entity(plug.entity_id, area_id=garage)
    for eid, title, areas in (("a", "Hemma", [kitchen]), ("b", "Stugan", [cottage])):
        MockConfigEntry(domain=DOMAIN, title=title, data={CONF_HOST: HOST}, entry_id=eid,
                        options={"appliance_learning": True, "appliance_areas": areas}).add_to_hass(hass)
    assert unassigned_areas(hass) == ["Garaget"]
    from custom_components.cozify_han.houses import update_issue
    update_issue(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "unassigned_areas") is not None
    hass.config_entries.async_update_entry(hass.config_entries.async_get_entry("a"),
                                           options={"appliance_learning": True, "appliance_areas": [kitchen, garage]})
    update_issue(hass)
    assert ir.async_get(hass).async_get_issue(DOMAIN, "unassigned_areas") is None
