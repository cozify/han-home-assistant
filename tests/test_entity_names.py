"""1.1.1: entity names are English or follow Home Assistant's language, per the entity_names option.

English is the default for every entry, old and new; the option can switch the names to Home Assistant's
language. Entity ids are the same either way.
"""
from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from .common import MockConfigEntry

from custom_components.cozify_han.const import DOMAIN, ENTITY_NAMES, NAMES_ENGLISH, NAMES_LANGUAGE

from .conftest import HOST


def _power(hass, entry):
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_pi_0")
    return entity_id, hass.states.get(entity_id).attributes["friendly_name"]


async def _start(hass, entry):
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_an_entry_from_before_1_1_1_keeps_english_names(hass, mock_han):
    mock_han()
    hass.config.language = "fi"
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, entry_id="old", version=1, minor_version=1)
    await _start(hass, entry)
    assert entry.minor_version == 3 and entry.options[ENTITY_NAMES] == NAMES_ENGLISH     # 3: moved to the uuid
    entity_id, name = _power(hass, entry)
    assert name == "Cozify HAN Power Import Total" and entity_id.startswith("sensor.cozify_han_")


async def test_a_new_entry_is_english_and_the_option_switches_to_the_language(hass, mock_han):
    mock_han()
    hass.config.language = "fi"
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, entry_id="new", version=1, minor_version=2)
    await _start(hass, entry)
    entity_id, name = _power(hass, entry)
    assert name == "Cozify HAN Power Import Total"      # English although Home Assistant is Finnish

    hass.config_entries.async_update_entry(entry, options={**entry.options, ENTITY_NAMES: NAMES_LANGUAGE})
    await hass.async_block_till_done()
    assert _power(hass, entry)[1].endswith("Tuontiteho yhteensä")
    assert _power(hass, entry)[0] == entity_id             # same id

    hass.config_entries.async_update_entry(entry, options={**entry.options, ENTITY_NAMES: NAMES_ENGLISH})
    await hass.async_block_till_done()
    assert _power(hass, entry) == (entity_id, "Cozify HAN Power Import Total")


async def test_an_explicit_choice_survives_the_migration(hass, mock_han):
    mock_han()
    hass.config.language = "sv"
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, entry_id="chosen", version=1, minor_version=1,
                            options={ENTITY_NAMES: NAMES_LANGUAGE})
    await _start(hass, entry)
    assert entry.options[ENTITY_NAMES] == NAMES_LANGUAGE and entry.minor_version == 3
    assert not _power(hass, entry)[1].endswith("Total")
