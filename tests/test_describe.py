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
    assert entry.options["described"] == [
        {"name": "Torktumlaren", "model": "", "text": "Bosch, en timme på eftermiddagen"}]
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
    # 1.21.2: brand and model have a field of their own
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "describe"})
    assert [str(k) for k in flow["data_schema"].schema] == ["appliance_name", "appliance_model", "appliance_text"]
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {"appliance_name": "Mikron", "appliance_model": "Siemens BF634RGS1"})
    await hass.async_block_till_done()
    assert entry.options["described"] == [{"name": "Mikron", "model": "Siemens BF634RGS1", "text": ""}]
    got = await hass.services.async_call(DOMAIN, "export_cycles", {}, blocking=True, return_response=True)
    assert got["described"][0]["brand_model"] == "Siemens BF634RGS1"
    assert got["described"][0]["model"] == "Siemens BF634RGS1" and got["described"][0]["understood_as"] == "microwave"


def test_models_checked_against_the_manufacturer_1_21_1():
    """A heat-pump dryer has no 2 kW heater: its generic starter must not be guessed."""
    from custom_components.cozify_han.nilm.signatures import find_model
    assert find_model("dryer", "Miele TWE720 WP Eco FIN")["skip_base"] is True
    assert find_model("dishwasher", "Miele G 6995 SCVi XXL teraes NER")["power_w"] == 1950     # as measured
    assert find_model("fridge", "Miele K 28202 D edt/cs EU1")["confirmed"] == "exact"
    assert find_model("washer", "Miele WMH121WPS PWash2.0 & TDos FIN")["power_w"] == 2100
    assert find_model("freezer", "Miele FN 28262 edt/cs EU1")["confirmed"] == "exact"
    assert find_model("washer", "Miele W 1 Classic") is None                            # not known: not invented
    assert find_model("microwave", "Siemens BF634RGS1/03")["power_w"] == 1220
    assert "power_w" not in find_model("hob", "Siemens EX677LYC1E/01")                  # induction: no single step
    got = describe.understand("Mikron", "Siemens BF634RGS1, används mest på morgonen")
    assert got["base"] == "microwave" and got["model"]["id"] == "siemens_bf634rgs1"
    lib = Library.load_seed("sv")
    found = lib.add_models({"dryer": "Miele TWE720 WP Eco FIN", "dishwasher": "Miele G 6995 SCVi XXL",
                            "fridge": "Miele K 28202 D", "washer": "Miele WMH121WPS"})
    assert sorted(found) == ["dishwasher", "dryer", "fridge", "washer"] and "dryer" in lib.skip
    assert sorted(s.id for s in lib.sigs if s.id.startswith("model:")) == [
        "model:miele_g6995scvixxl", "model:miele_wmh121wps"]
    heater = Cycle(0.0, 3600.0, [0.0, 2300.0, 0.0], [0.0, 0.0, 0.0], 0.0)
    assert "dryer" not in [s.id for s, _ in lib.match(heater, top=20)]
    got = describe.understand("Kaffemaskinen", "Jura E8, några koppar på morgonen")
    assert got["model"]["id"] == "jura_e8" and got["base"] is None
    other = Library.load_seed("sv")
    describe.apply(other, [{"name": "Tumlaren", "text": "Torktumlare Miele TWE720 WP, går en timme"}])
    assert not [s for s in other.sigs if s.name == "Tumlaren"] and "dryer" in other.skip


def test_a_dishwasher_and_a_washing_machine_at_the_same_power_are_asked_about():
    """Seen live 2026-12-06: the dishwasher's three heating steps were named after the washing machine."""
    from custom_components.cozify_han.nilm import NilmEngine, Store

    def close(watts):
        lib = Library.load_seed("en")
        lib.add_models({"dishwasher": "Miele G 6995 SCVi XXL", "washer": "Miele WMH 121 WPS"})
        return NilmEngine(Store(":memory:"), lib)._close(
            Cycle(1000.0, 1620.0, [watts, 0.0, 0.0], [0.0, 0.0, 0.0], 25.0))

    # with the dishwasher's measured power in the catalogue, its own steps are its own again
    assert [close(w).label for w in (1819.0, 1881.0)] == ["Dishwasher (heating)"] * 2
    between = close(2030.0)                         # as close to the one as to the other: asked, not picked
    assert between.label is None and between.status == "new"
    assert {"Dishwasher (heating)", "Washing machine (heating)"} <= {s.name for s, _ in between.alternatives}
