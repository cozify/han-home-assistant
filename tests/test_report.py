"""1.22.0: report a problem. A finished mail with the data needed, sent by the user's own mail app."""
import json

import pytest
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from homeassistant.data_entry_flow import FlowResultType

from custom_components.cozify_han import report
from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm.signatures import Cycle

from .conftest import CONFIG, HAN_INFO, HOST
from .test_appliance_learning import _setup

ROOT = Path(__file__).resolve().parents[1]
# the feature is off in a build that must not offer it; its parts are still tested where it is on
on = pytest.mark.skipif(not report.PROBLEM_REPORT, reason="problem report is turned off in this build")


def _private():
    """Everything in the fake meter that says who or where the user is."""
    found = {HOST, "nilm_entry"}
    for src in (HAN_INFO, CONFIG):
        for key, value in src.items():
            if any(w in key.lower() for w in ("mac", "ssid", "host")) and isinstance(value, str) and len(value) > 3:
                found.add(value)
    return found


async def _learning_home(hass, mock_han, tmp_path, n=5):
    from homeassistant.setup import async_setup_component
    assert await async_setup_component(hass, "http", {})
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True, "house_name": "Villa Hemlig",
                                "appliance_context_entities": ["switch.garage_heater"]}, tmp_path)
    rt = entry.runtime_data.nilm
    import time
    now = time.time()
    for i in range(n):
        cid = rt.store.add_cycle(Cycle(now - 3000 + i * 300, now - 2400 + i * 300, [1950.0, 0.0, 0.0], [0.0] * 3, 1.0))
        rt.engine.label(cid, "Diskmaskin", "kitchen")
    rt.engine.refresh_personal()
    await rt.async_appliances_changed()
    return entry, rt


@on
async def test_the_report_has_what_is_needed_and_nothing_private(hass, hass_client, mock_han, tmp_path):
    entry, rt = await _learning_home(hass, mock_han, tmp_path)
    made = await report.async_build(hass, entry, "appliances", "day",
                                    "Diskmaskinen kallas tvättmaskin. Skriv till mig på kalle@example.com", True)
    assert made["subject"].startswith("Cozify HAN HomeAssistant: appliance recognition (")
    assert made["fits"] and len(made["mailto"]) <= report.MAILTO_MAX
    q = parse_qs(urlparse(made["mailto"]).query)
    assert made["mailto"].startswith("mailto:support@cozify.fi?") and q["subject"] == [made["subject"]]
    body = q["body"][0]
    assert "What happened:\nDiskmaskinen kallas tvättmaskin" in body        # the user's words, in clear text on top
    assert report.BEGIN not in body and "eNr" not in body              # 1.23.1: nothing packed, all of it readable
    assert "Latest events (" in body and "Diskmaskin (user, labelled)" in body
    got = made["report"]
    assert got["schema"] == 1 and got["product"] == "han" and got["kind"] == "problem"
    assert got["integration"]["domain"] == DOMAIN and got["report"]["area"] == "appliances"
    learning = got["data"]["learning"]
    assert "Diskmaskin" in [a["name"] for a in learning["appliances"]]
    assert learning["events"] and learning["event_columns"][:3] == ["id", "start", "end"]
    assert got["data"]["meter"] and got["data"]["options"]["appliance_learning"] is True
    whole = json.dumps(made["report"], ensure_ascii=False) + body
    for secret in (*_private(), "Villa Hemlig", "switch.garage_heater", entry.entry_id):
        assert secret not in whole, secret
    # what the user writes is theirs and stays readable on top; in the data block it is scrubbed like the rest
    assert "kalle@example.com" not in json.dumps(made["report"], ensure_ascii=False)
    assert got["data"]["options"]["house_name"] == len("Villa Hemlig")      # that it is set, not what it is


@on
async def test_names_can_be_left_out(hass, mock_han, tmp_path):
    entry, rt = await _learning_home(hass, mock_han, tmp_path)
    # recognised cycles carry signature ids made from the name
    with rt.store._lock:
        rt.store.db.execute("UPDATE cycles SET sig_id = CASE WHEN id % 2 THEN 'p_diskmaskin' ELSE 'desc:diskmaskin' END")
        rt.store.db.commit()
    made = await report.async_build(hass, entry, "appliances", "day", "x", False)
    whole = json.dumps(made["report"], ensure_ascii=False)
    assert "diskmaskin" not in whole.lower() and "appliance 1" in whole
    assert "signature 1" in whole and "signature 2" in whole


@on
async def test_what_does_not_fit_in_the_mail_is_in_the_file(hass, hass_client, mock_han, tmp_path):
    entry, rt = await _learning_home(hass, mock_han, tmp_path, n=120)
    made = await report.async_build(hass, entry, "other", "day", "kort text", True)
    assert len(made["mailto"]) <= report.MAILTO_MAX and "More is in the report file" in made["body"]
    assert made["body"].count("Diskmaskin (") < 120          # the latest events only; the file has them all
    long = await report.async_build(hass, entry, "other", "day", "lång text " * 900, True)
    assert "lång text lång text" in long["body"] and len(long["mailto"]) > report.MAILTO_MAX   # the user's words are never cut
    client = await hass_client()
    resp = await client.get(made["file_url"])
    assert resp.status == 200 and "attachment" in resp.headers["Content-Disposition"]
    text = await resp.text()
    assert text.startswith("Subject: Cozify HAN HomeAssistant: other (") and report.decode(text)["report"]["area"] == "other"
    assert text.count("Diskmaskin (user, labelled)") >= 100 and '"schema": 1' in text and "eNr" not in text
    assert (await client.get(f"/api/{DOMAIN}/report/nope")).status == 404


@on
async def test_the_guide_in_the_options_reloads_nothing(hass, mock_han, tmp_path):
    entry, rt = await _learning_home(hass, mock_han, tmp_path)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert "report" in flow["menu_options"]
    step = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "report"})
    assert step["type"] is FlowResultType.FORM and step["step_id"] == "report"
    step = await hass.config_entries.options.async_configure(step["flow_id"], {
        "report_area": "values", "report_when": "hour", "report_text": "Effekten visar noll", "report_names": True})
    assert step["step_id"] == "report_fits"
    ph = step["description_placeholders"]
    assert ph["mailto"].startswith("mailto:support@cozify.fi?subject=Cozify%20HAN%20HomeAssistant%3A%20wrong%20values")
    assert "authSig=" in ph["file"] and ph["address"] == "support@cozify.fi"
    before = dict(entry.options)
    done = await hass.config_entries.options.async_configure(step["flow_id"], {})
    await hass.async_block_till_done()
    assert done["type"] is FlowResultType.CREATE_ENTRY and dict(entry.options) == before
    assert entry.runtime_data.nilm is rt          # the same runtime: nothing was reloaded


def test_the_tool_reads_the_json_also_quoted_with_crlf_and_the_packed_block_of_1_22(tmp_path):
    import base64, zlib
    old = {"schema": 1, "product": "han", "report": {"area": "price"}, "data": {"x": [1, 2, 3]}}
    packed = base64.urlsafe_b64encode(zlib.compress(json.dumps(old).encode())).decode()
    assert report.decode(f"{report.BEGIN}\n{packed}\n{report.END}") == old      # a report made by 1.22.x
    block = report.encode({"schema": 1, "product": "han", "report": {"area": "price", "text": "hemligt"},
                           "integration": {"version": "1.22.0"}, "data": {"x": list(range(300))}})
    mail = "Hej,\r\n\r\n> What happened:\r\n> fel pris\r\n" + "".join(f"> {ln}\r\n" for ln in block.split("\n")) + "\r\nMvh\r\n"
    assert report.decode(mail)["data"]["x"][-1] == 299
    src = tmp_path / "mail.eml"
    src.write_text(mail, encoding="utf-8", newline="")
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "decode_report.py"), str(src)],
                         capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["report"]["area"] == "price"
    fixture = tmp_path / "fixture.json"
    subprocess.run([sys.executable, str(ROOT / "tools" / "decode_report.py"), str(src), "--fixture", str(fixture)], check=True)
    assert json.loads(fixture.read_text(encoding="utf-8"))["report"]["text"] == ""


def test_texts_have_no_apostrophes_and_every_language_has_the_steps():
    base = ROOT / "custom_components" / "cozify_han"
    for name in ("strings.json", "translations/en.json", "translations/sv.json", "translations/fi.json"):
        d = json.loads((base / name).read_text(encoding="utf-8"))
        steps = d["options"]["step"]
        assert "report_file" not in steps                       # 1.23.1: one send page; the mail always fits
        for key in ("report", "report_fits"):
            assert "'" not in json.dumps(steps[key], ensure_ascii=False), (name, key)
        assert "report" in steps["init"]["menu_options"]        # the text stays; the menu item follows the switch
        assert set(d["selector"]["report_area"]["options"]) == set(report.AREAS)
        assert set(d["selector"]["report_when"]["options"]) == set(report.WHENS)


@on
async def test_rooms_and_other_devices_are_never_named(hass, mock_han, tmp_path):
    """1.22.1: a hint is a device in a room ("Kontor, Kalle"); it is not the appliance the report is about."""
    import time
    entry, rt = await _learning_home(hass, mock_han, tmp_path)
    rt._names["sensor.kontoret_inside_temperature"] = "Kontor, Kalle"
    cyc = Cycle(time.time() - 900, time.time() - 800, [0.0, 2100.0, 0.0], [0.0] * 3, 1.0)
    rt.store.add_assoc("1:42", {"sensor.kontoret_inside_temperature"})
    cid = rt.store.add_cycle(cyc)
    rt.store.set_suggestion(cid, "Kontor, Kalle")
    made = await report.async_build(hass, entry, "appliances", "day", "x", True)
    whole = json.dumps(made["report"], ensure_ascii=False)
    assert "Kalle" not in whole and "Kontor" not in whole
    learning = made["report"]["data"]["learning"]
    assert any(h["name"].startswith("device ") for h in learning["hints"])
    assert "Diskmaskin" in whole                                  # the user's appliances are still named


@on
async def test_no_address_of_any_spelling_among_the_meter_values(hass, mock_han, tmp_path):
    """1.22.3: the meter calls its wired address conf_ethIp; the first real report had it."""
    entry, rt = await _learning_home(hass, mock_han, tmp_path)
    made = await report.async_build(hass, entry, "connection", "day", "x", True)
    keys = [k.lower() for k in made["report"]["data"]["meter"]]
    assert keys and not [k for k in keys if k.endswith("ip") or "mac" in k or "ssid" in k]


@on
async def test_the_mail_is_plain_text_from_top_to_bottom(hass, mock_han, tmp_path):
    """1.22.3: the user sees what is sent, and support can read the ticket without a tool."""
    entry, rt = await _learning_home(hass, mock_han, tmp_path)
    made = await report.async_build(hass, entry, "appliances", "day", "Diskmaskinen kallas tvättmaskin", True)
    body = parse_qs(urlparse(made["mailto"]).query)["body"][0]
    top = body
    assert "Summary of the data:" in top and "Diskmaskin [named]" in top and "Events: " in top and "named by the user" in top
    assert top.index("What happened:") < top.index("Summary of the data:")
    assert made["fits"] and len(made["mailto"]) <= report.MAILTO_MAX
    for secret in (*_private(), "Villa Hemlig", entry.entry_id):
        assert secret not in top
    hidden = await report.async_build(hass, entry, "appliances", "day", "x", False)
    assert "Diskmaskin" not in hidden["body"] and "appliance 1 [named]" in hidden["body"]
    file_text = hass.data[DOMAIN]["reports"][list(hass.data[DOMAIN]["reports"])[-1]][1]
    assert "as JSON for the developer" in file_text and '"schema": 1' in file_text
    assert report.decode(file_text)["product"] == "han"          # the tool finds the JSON in the file


@on
async def test_the_serial_number_is_never_sent(hass, mock_han, tmp_path):
    """As 1.1.0 promised: no serial number in the mail or in the file (nor the MAC)."""
    entry, rt = await _learning_home(hass, mock_han, tmp_path)
    made = await report.async_build(hass, entry, "connection", "day", "x", True)
    assert "serial" not in made["report"]["data"]["meter"]
    file_text = hass.data[DOMAIN]["reports"][list(hass.data[DOMAIN]["reports"])[-1]][1]
    for text in (made["body"], json.dumps(made["report"]), file_text):
        assert HAN_INFO["serial"] not in text and HAN_INFO["mac"] not in text
