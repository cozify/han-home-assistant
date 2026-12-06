"""1.21.0: an appliance described in the user's own words."""
from homeassistant.data_entry_flow import FlowResultType

from custom_components.cozify_han import describe
from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm import Library
from custom_components.cozify_han.nilm.signatures import Cycle

from .test_appliance_learning import _setup


def test_plain_words_are_understood_in_three_languages():
    got = describe.understand("Torktumlaren", "En Bosch. Går oftast en timme på eftermiddagen efter tvätten.")
    assert got["base"] == "dryer" and got["hours"] == {"night": -0.12} and got["seconds"] == (3600, 3600)
    got = describe.understand("Tiskikone", "Käy ajastimella yöllä, noin 2 tuntia.")
    assert got["base"] == "dishwasher_heat" and got["hours"]["night"] > 0 and got["seconds"] == (7200.0, 7200.0)
    got = describe.understand("", "The sauna is a Harvia Kivi PI70, we use it for 1-2 hours in the evening")
    assert got["base"] == "sauna_heater" and got["model"]["id"] == "harvia_kivi_pi70"
    assert got["seconds"] == (3600.0, 7200.0)
    nothing = describe.understand("Grejen i källaren", "Den surrar ibland")
    assert nothing == {"base": None, "hours": {}, "seconds": None, "model": None}      # kept, not guessed


def test_a_described_dishwasher_is_guessed_under_your_name_at_night():
    lib = Library.load_seed("sv")
    described = [{"name": "Miele i köket", "text": "Diskmaskinen går på timer på natten när elen är billig."},
                 {"name": "Grejen", "text": "Surrar ibland"}]
    describe.apply(lib, described)
    mine = next(s for s in lib.sigs if s.name == "Miele i köket")
    assert mine.id == "desc:mieleiköket" and mine.hours["night"] > 0 and "dishwasher_heat" in lib.skip
    step = Cycle(0.0, 900.0, [0.0, 2100.0, 0.0], [0.0, 0.0, 0.0], 0.0)
    assert lib.match(step, top=1, hour=3)[0][0].name == "Miele i köket"
    assert not [s for s in lib.sigs if s.name == "Grejen"]                             # nothing understood: no guess
    told = describe.summary(described)
    assert told[0]["understood_as"] == "dishwasher_heat" and told[0]["hours"] == ["night"]
    assert told[1]["understood_as"] is None and told[1]["text"] == "Surrar ibland"     # follows the export as written


async def test_describe_step_adds_changes_and_removes(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)

    async def tell(name, text):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "describe"})
        assert flow["type"] is FlowResultType.FORM and flow["step_id"] == "describe"
        done = await hass.config_entries.options.async_configure(
            flow["flow_id"], {"appliance_name": name, "appliance_text": text})
        assert done["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        return flow

    await tell("Torktumlaren", "Bosch, en timme på eftermiddagen")
    assert entry.options["described"] == [{"name": "Torktumlaren", "text": "Bosch, en timme på eftermiddagen"}]
    assert entry.options["appliance_learning"] is True
    rt = hass.data[DOMAIN][f"nilm_{entry.entry_id}"]
    assert any(s.name == "Torktumlaren" and s.id.startswith("desc:") for s in rt.engine.library.sigs)
    got = await hass.services.async_call(DOMAIN, "export_cycles", {}, blocking=True, return_response=True)
    assert got["described"][0]["understood_as"] == "dryer"
    flow = await tell("torktumlaren", "Går två timmar på kvällen")                     # the same name: changed
    assert "Bosch" in flow["description_placeholders"]["list"]
    assert [d["text"] for d in entry.options["described"]] == ["Går två timmar på kvällen"]
    await tell("Torktumlaren", "")                                                     # empty: removed
    assert entry.options["described"] == []
