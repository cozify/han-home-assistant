"""1.1.1: entity names are English or follow Home Assistant's language, per the entity_names option.

An entry made before 1.1.1 keeps English; one made from 1.1.1 on follows Home Assistant's language, and every
entry has the choice stored. Entity ids are the same either way.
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


async def test_an_entry_from_1_1_1_without_the_option_keeps_the_language(hass, mock_han):
    """Made on 1.1.1 (minor version 3, no option stored): its names follow Home Assistant's language, as they
    did on 1.1.1, and the choice is written into the entry so that no later default renames them."""
    mock_han()
    hass.config.language = "fi"
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, entry_id="new", version=1, minor_version=3)
    await _start(hass, entry)
    assert entry.options[ENTITY_NAMES] == NAMES_LANGUAGE
    entity_id, name = _power(hass, entry)
    assert name.endswith("Tuontiteho yhteensä")

    hass.config_entries.async_update_entry(entry, options={**entry.options, ENTITY_NAMES: NAMES_ENGLISH})
    await hass.async_block_till_done()
    assert _power(hass, entry) == (entity_id, "Cozify HAN Power Import Total")     # same id, English name

    hass.config_entries.async_update_entry(entry, options={**entry.options, ENTITY_NAMES: NAMES_LANGUAGE})
    await hass.async_block_till_done()
    assert _power(hass, entry)[1].endswith("Tuontiteho yhteensä")


async def test_a_new_entry_stores_the_choice(hass, mock_han):
    """Added from now on: the option is in the entry from the start."""
    from homeassistant import config_entries

    mock_han()
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    while result["type"] == "form":
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry", result
    assert result["result"].options[ENTITY_NAMES] == NAMES_LANGUAGE
    await hass.async_block_till_done()


async def test_an_explicit_choice_survives_the_migration(hass, mock_han):
    mock_han()
    hass.config.language = "sv"
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, entry_id="chosen", version=1, minor_version=1,
                            options={ENTITY_NAMES: NAMES_LANGUAGE})
    await _start(hass, entry)
    assert entry.options[ENTITY_NAMES] == NAMES_LANGUAGE and entry.minor_version == 3
    assert not _power(hass, entry)[1].endswith("Total")
