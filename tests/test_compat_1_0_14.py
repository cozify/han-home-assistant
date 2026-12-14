"""Upgrading from the official 1.0.14 must keep every entity as it was.

tests/data/entities_1_0_14.json was recorded from the official 1.0.14 with the same
mocked HAN: unique id -> entity id, name, device class, unit and state class, and the
device. After the production renames (tools/make_production.py) this version must
give the same values for all of them, so history and the Energy dashboard carry over.
"""
import importlib.util
import json
from pathlib import Path

from homeassistant.const import CONF_HOST
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from .common import MockConfigEntry

from custom_components.cozify_han.const import DOMAIN

from .conftest import HAN_INFO, HOST

ROOT = Path(__file__).resolve().parent.parent
_BUILD = ROOT / "tools" / "make_production.py"   # only in the dev copy
if _BUILD.exists():
    _spec = importlib.util.spec_from_file_location("make_production", _BUILD)
    make_production = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(make_production)
    rename = make_production.rename
else:   # the production repository already has the production names
    def rename(text):
        return text


async def test_every_1_0_14_entity_is_unchanged(hass, mock_han):
    mock_han()
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, entry_id="E1", options={"update_interval": 5})
    entry.add_to_hass(hass)
    old = json.loads((Path(__file__).parent / "data" / "entities_1_0_14.json").read_text())
    # the device as 1.0.14 left it: identified by the MAC address
    before = dr.async_get(hass).async_get_or_create(
        config_entry_id="E1", identifiers={tuple(i) for i in old["devices"][0]["identifiers"]},
        name="Cozify HAN", manufacturer="Cozify", model="HAN Reader")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ents = {e.unique_id: e for e in er.async_entries_for_config_entry(er.async_get(hass), "E1")}
    for uid, want in old["entities"].items():
        assert uid in ents, f"{uid} ({want['name']}) is missing"
        e = ents[uid]
        state = hass.states.get(e.entity_id)
        # the name users see: since 1.2 the entity is named after its device (has_entity_name), so the
        # registry keeps only the part after "Cozify HAN", and Home Assistant shows the two together
        shown = state.attributes.get("friendly_name") if state else f"Cozify HAN {e.original_name}"
        got = {"entity_id": rename(e.entity_id), "name": rename(shown), "dc": e.original_device_class,
               "unit": e.unit_of_measurement, "sc": state.attributes.get("state_class") if state else None}
        assert got == want, uid

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), "E1")
    assert len(devices) == 1
    dev = devices[0]
    want = old["devices"][0]
    # the same device (its id, area and automations stay); now it is identified by the HAN's uuid
    # and the MAC address it had is a connection
    assert dev.id == before.id
    assert dev.identifiers == {(DOMAIN, HAN_INFO["uuid"])}
    assert {(dr.CONNECTION_NETWORK_MAC, mac) for _, mac in want["identifiers"]} <= dev.connections
    assert (rename(dev.name), dev.model, dev.manufacturer) == (want["name"], want["model"], want["manufacturer"])
