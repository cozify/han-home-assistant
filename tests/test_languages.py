"""English by default, Swedish and Finnish from Home Assistant's language; and the note about support."""
import json
import re
from pathlib import Path

from homeassistant.helpers import entity_registry as er

from custom_components.cozify_han import names
from custom_components.cozify_han.const import DOMAIN

from .test_appliance_learning import _setup

BASE = Path(__file__).parent.parent / "custom_components" / "cozify_han"
SUPPORT = {"en": "Cozify supports this integration on a best-effort basis", "sv": "Cozify stöder den här integrationen i mån av möjlighet",
           "fi": "Cozify tukee tätä integraatiota mahdollisuuksien mukaan"}


def _flat(d, prefix=""):
    out = {}
    for k, v in d.items():
        out.update(_flat(v, f"{prefix}{k}.") if isinstance(v, dict) else {f"{prefix}{k}": v})
    return out


def test_every_text_exists_in_all_three_languages():
    base = _flat(json.loads((BASE / "strings.json").read_text(encoding="utf-8")))
    for lang in ("en", "sv", "fi"):
        got = _flat(json.loads((BASE / "translations" / f"{lang}.json").read_text(encoding="utf-8")))
        assert set(got) == set(base), lang
        assert not [k for k, v in got.items() if not str(v).strip()], lang
    js = (BASE / "frontend" / "cozify-han-strategy.js").read_text(encoding="utf-8")
    keys = {}
    for lang in ("en", "sv", "fi"):
        start = js.index(f"\n  {lang}: {{")
        keys[lang] = set(re.findall(r"(?:^|[\s,{])([a-z_0-9]+): [\"`]", js[start:js.index("\n  },", start)]))
    assert keys["en"] == keys["sv"] == keys["fi"] and len(keys["en"]) > 200


def test_the_note_about_support_is_shown_where_people_look():
    for lang, words in SUPPORT.items():
        d = json.loads((BASE / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
        for text in (d["config"]["step"]["user"]["description"], d["options"]["step"]["init"]["description"],
                     d["options"]["step"]["report"]["description"]):
            assert words in text and "'" not in text, lang
    js = (BASE / "frontend" / "cozify-han-strategy.js").read_text(encoding="utf-8")
    assert all(words in js for words in SUPPORT.values()) and 'T(l, "disclaimer")' in js
    readme = (BASE.parent.parent / "README.md").read_text(encoding="utf-8")
    assert SUPPORT["en"] in readme and "open to the community" in readme


async def test_entity_names_follow_the_language_and_the_ids_do_not(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True, "entity_names": "language"}, tmp_path)
    reg = er.async_get(hass)
    english = {e.unique_id: (e.entity_id, e.original_name) for e in reg.entities.values() if e.platform == DOMAIN}
    for unique, (entity_id, name) in english.items():
        short = name.removeprefix(names.PREFIX)
        for lang in ("sv", "fi"):
            assert names.load()[lang].get(short), f"{short} has no {lang} name"
    assert await hass.config_entries.async_unload(entry.entry_id)
    for e in list(reg.entities.values()):
        if e.platform == DOMAIN:
            reg.async_remove(e.entity_id)
    hass.config.language = "fi"
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    finnish = {e.unique_id: (e.entity_id, e.original_name) for e in reg.entities.values() if e.platform == DOMAIN}
    assert {u: v[0] for u, v in finnish.items()} == {u: v[0] for u, v in english.items()}      # the same ids
    power = finnish[f"{entry.entry_id}_pi_0"]
    assert power[1].endswith("Tuontiteho yhteensä")
    assert hass.states.get(power[0]).attributes["friendly_name"].endswith("Tuontiteho yhteensä")
    assert names.local("Cozify HAN Voltage L2", "sv-FI") == "Cozify HAN Spänning L2"
    assert names.local("Cozify HAN Voltage L2", "de") == "Cozify HAN Voltage L2"       # English is the default
    assert names.local("Diskmaskin", "fi") == "Diskmaskin"                                     # the user's own names are left alone
