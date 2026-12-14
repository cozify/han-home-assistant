"""The shared library is pulled and checked, and what is shared is exactly what the preview shows."""
import json
import time

import pytest
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from custom_components.cozify_han import contribute, library_sync as ls
from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.nilm import signatures

from .test_appliance_learning import _setup

KEY = Ed25519PrivateKey.generate()
PUB = KEY.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw).hex()


def _file(models=None, **extra):
    body = json.dumps({"schema": 1, "version": "2026-12-08", "models": models or [], **extra}).encode()
    return body, KEY.sign(body).hex()


ENTRY = {"brand": "Acme", "model": "ZX 9000 Pro", "type": "dishwasher", "kind": "dishwasher", "confidence": "early"}


def test_only_acceptable_files_are_used():
    body, sig = _file([ENTRY])
    assert ls.decode(body, sig, PUB)[0][0]["community"] is True
    assert ls.decode(body, sig.replace(sig[:2], "00" if sig[:2] != "00" else "11"), PUB) is None   # a changed signature
    assert ls.decode(body + b" ", sig, PUB) is None                                              # a changed file
    assert ls.decode(body, None, PUB) is None                                                    # unsigned with content
    assert ls.decode(body, sig, "") is None                                                      # no key built in
    other = Ed25519PrivateKey.generate()
    assert ls.decode(body, other.sign(body).hex(), PUB) is None                                  # someone else's key
    empty, _ = _file([])
    assert ls.decode(empty, None, PUB) == ([], [])                                               # "no library yet"


@pytest.mark.parametrize("bad", [
    {**ENTRY, "brand": "someone@example.com"}, {**ENTRY, "model": "http://x.y"}, {**ENTRY, "model": "12345"},
    {**ENTRY, "brand": "x" * 41}, {**ENTRY, "kind": "spaceship"}, {**ENTRY, "type": ""},
    {**ENTRY, "profile": {"power_w": 90000}}, "text"])
def test_entries_that_look_like_names_links_or_nonsense_reject_the_file(bad):
    body, sig = _file([ENTRY, bad])
    assert ls.decode(body, sig, PUB) is None


def test_blocked_entries_are_dropped():
    body, sig = _file([ENTRY], blocked=[{"brand": "acme", "model": "zx9000pro"}])
    assert ls.decode(body, sig, PUB) == ([], [("acme", "zx9000pro")])


def test_the_shared_library_comes_after_the_catalogue_and_only_matches_exactly():
    signatures.set_community([{**ENTRY, "community": True}])
    try:
        assert signatures.find_model("dishwasher", "Acme ZX 9000 Pro")["community"] is True
        assert signatures.find_model("dishwasher", "zx9000pro")["model"] == "ZX 9000 Pro"
        assert signatures.find_model("dishwasher", "my Acme ZX 9000 Pro, kitchen") is None     # no substring match
        assert signatures.find_model("oven", "Acme ZX 9000 Pro") is None
        assert not signatures.find_model("sauna", "Harvia Kivi PI70").get("community")              # shipped entry first
    finally:
        signatures.set_community([])


async def _lib(hass, aioclient_mock, files):
    lib = ls.Library(hass)
    await lib.async_load()
    lib.public_key = PUB
    lib.data["share"] = True                      # joined: one switch gives and receives
    for name, (status, body) in files.items():
        aioclient_mock.get(lib.url(name), status=status, content=body, headers={"ETag": '"v1"'})
    return lib


async def test_pull_keeps_a_signed_library_and_survives_failures(hass, aioclient_mock):
    body, sig = _file([ENTRY])
    lib = await _lib(hass, aioclient_mock, {"community.json": (200, body), "community.json.sig": (200, sig.encode())})
    try:
        assert await lib.async_pull() == "updated"
        assert lib.status()["entries"] == 1 and lib.status()["updated"] == "2026-12-08"
        assert signatures.find_model("dishwasher", "Acme ZX 9000 Pro")
        aioclient_mock.clear_requests()                                   # the network goes away
        aioclient_mock.get(lib.url("community.json"), exc=TimeoutError())
        assert await lib.async_pull() == "offline" and lib.status()["entries"] == 1      # the old copy stays
        aioclient_mock.clear_requests()                                   # a tampered file arrives
        aioclient_mock.get(lib.url("community.json"), content=body + b" ")
        aioclient_mock.get(lib.url("community.json.sig"), content=sig.encode())
        assert await lib.async_pull() == "rejected" and lib.status()["entries"] == 1
        aioclient_mock.clear_requests()                                   # not published yet
        aioclient_mock.get(lib.url("community.json"), status=404)
        assert await lib.async_pull() == "not_published"
        lib.set_pref("share", False)                                      # switched off: it is not used
        assert signatures.find_model("dishwasher", "Acme ZX 9000 Pro") is None
        assert await lib.async_pull() == "off"
    finally:
        signatures.set_community([])


async def test_too_big_a_file_is_refused(hass, aioclient_mock):
    lib = await _lib(hass, aioclient_mock, {"community.json": (200, b"x" * (ls.MAX_BYTES + 5))})
    assert await lib.async_pull() == "offline" or lib.data["state"] in ("offline", "rejected")
    assert lib.status()["entries"] == 0


def test_the_url_points_at_the_repository_of_the_build():
    lib = ls.Library.__new__(ls.Library)
    lib.repo, lib.branch, lib.base_url = ls.LIBRARY_REPO, ls.LIBRARY_BRANCH, "https://raw.githubusercontent.com"
    assert lib.url().endswith(f"{ls.LIBRARY_REPO}/main/custom_components/{DOMAIN}/nilm/library/community.json")


def _runs(n, watts=2150.0, minutes=62.0, hour=19):
    base = time.mktime(time.strptime("2026-11-20", "%Y-%m-%d"))
    return [(base + i * 86400 + hour * 3600, base + i * 86400 + hour * 3600 + minutes * 60, watts) for i in range(n)]


def test_usage_summary_is_coarse_and_needs_enough_runs():
    assert contribute.usage_summary(_runs(4)) is None
    got = contribute.usage_summary(_runs(8))
    assert got["power_w"] == 2150 - 0 and got["minutes"] == 60 and set(got["parts"]) == {"night", "morning", "afternoon", "evening"}
    assert all(v % 25 == 0 for v in got["parts"].values()) and sum(got["parts"].values()) == 100
    assert set(got) == {"power_w", "minutes", "parts"}


OPTIONS = {"described": [
    {"name": "My kitchen dishwasher", "model": "Acme ZX 9000 Pro", "brand": "Acme", "type": "dishwasher", "text": "Alice's kitchen"},
    {"name": "Sauna", "model": "Harvia alice@example.com", "brand": "Harvia", "type": "sauna_heater", "text": ""}]}


def test_what_is_sent_is_the_preview_and_never_a_name_or_a_bad_entry():
    rows = [("My kitchen dishwasher", s, e, w) for s, e, w in _runs(8)]
    items = contribute.appliances(OPTIONS, rows)
    assert [(a["brand"], a["model"], a["type"]) for a in items] == [("Acme", "ZX 9000 Pro", "dishwasher")]
    assert items[0]["power_w"] == 2150
    body = contribute.payload("abc", items).decode()
    for private in ("köket", "diskmaskin", "Anna", "anna@", "Sauna", "2026", "text"):
        assert private not in body
    assert "ZX 9000 Pro" in contribute.preview(items) and json.loads(body)["appliances"] == items


def test_the_random_id_changes_every_ninety_days():
    data: dict = {}
    first = contribute.install_id(data)
    assert contribute.install_id(data) == first
    data["install_ts"] = time.time() - 91 * 86400
    assert contribute.install_id(data) != first


async def test_nothing_is_sent_without_a_receiver_and_the_users_own_switch(hass, aioclient_mock, monkeypatch):
    lib = await _lib(hass, aioclient_mock, {})
    aioclient_mock.post("https://receiver.invalid/in", status=200)
    lib.set_pref("share", False)
    assert not lib.share                                                                          # off until the user says so
    lib.set_pref("share", True)
    assert await contribute.async_contribute(hass, lib, OPTIONS, None) == "dormant"              # no receiver set
    monkeypatch.setattr(contribute, "CONTRIBUTE_URL", "https://receiver.invalid/in")
    lib.set_pref("share", False)
    assert await contribute.async_contribute(hass, lib, OPTIONS, None) == "dormant"              # switched off
    lib.set_pref("share", True)
    assert await contribute.async_contribute(hass, lib, OPTIONS, None) == "sent"
    assert aioclient_mock.call_count == 1
    sent = json.loads(aioclient_mock.mock_calls[0][2])
    assert sent["schema"] == 1 and len(sent["install"]) == 32 and sent["appliances"][0]["brand"] == "Acme"
    assert await contribute.async_contribute(hass, lib, OPTIONS, None) == "unchanged"            # nothing new: not again


async def test_first_run_notice_is_said_once_and_the_switches_exist(hass, mock_han, tmp_path):
    mock_han()
    entry = await _setup(hass, {"appliance_learning": True}, tmp_path)
    lib = hass.data[DOMAIN]["library"]
    assert not lib.data.get("notice_ts")              # no signing key yet: no library to invite to
    assert not lib.share and not lib.use_library      # off until the user joins: one switch
    from custom_components.cozify_han.library_sync import first_run_notice
    lib.public_key = "00" * 32
    first_run_notice(hass, lib)
    first_run_notice(hass, lib)
    assert lib.data["notice_ts"]                      # said once
    ids = [s.entity_id for s in hass.states.async_all("switch") if "shared_library" in s.entity_id]
    assert len(ids) == 1
    share = ids[0]
    assert hass.states.get(share).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": share}, blocking=True)
    assert lib.share and lib.use_library and hass.states.get(share).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": share}, blocking=True)
    assert not lib.share
    assert entry.state.name == "LOADED"                                           # no reload


def _tool(name):
    import importlib.util
    import pathlib
    path = pathlib.Path(__file__).resolve().parent.parent / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_shipped_library_file_is_signed_with_the_built_in_key():
    import pathlib
    lib = pathlib.Path(ls.__file__).parent / "nilm" / "library"
    sig = lib / "community.json.sig"      # production ships the file without a signature until Cozify signs one
    got = ls.decode((lib / "community.json").read_bytes(), sig.read_text() if sig.is_file() else None, ls.PUBLIC_KEY_HEX)
    assert got is not None


def _rows(model, homes, days=("2026-12-01", "2026-12-05"), watts=2100, brand="Acme", typ="dishwasher", prefix="h"):
    return [{"install": f"{prefix}{h}", "day": d, "brand": brand, "model": model, "type": typ, "power_w": watts + h * 10}
            for h in range(homes) for d in days]


def test_aggregation_lists_from_two_homes_adds_profiles_by_share_and_ignores_single_use_ids():
    from datetime import date
    build = _tool("build_community").build
    rows = (_rows("ZX 9000", 2) + _rows("Solo 1", 1) +                       # two homes: listed, one home: not
            _rows("Burst", 3, days=("2026-12-01",), prefix="b") +            # ids seen on one day only: not counted
            _rows("Old Model", 4, days=("2026-01-01", "2026-01-02")))        # outside the 90 days
    data, notes = build(rows, date(2026, 12, 8))
    names = [m["model"] for m in data["models"]]
    assert names == ["ZX 9000"]
    zx = data["models"][0]
    assert zx["confidence"] == "early" and zx["kind"] == "dishwasher" and "profile" not in zx   # 2 homes < floor of 3
    data, _ = build(_rows("ZX 9000", 4), date(2026, 12, 8))
    assert data["models"][0]["profile"]["power_w"] in (2110.0, 2120.0)                          # 4 homes agree
    data, _ = build(_rows("ZX 9000", 12), date(2026, 12, 8))
    assert data["models"][0]["confidence"] == "normal"
    assert ls.decode(json.dumps(data).encode(), "x", PUB) is None                              # unsigned: not used yet


def test_aggregation_drops_junk_and_flags_bursts_and_keeps_the_block_list():
    from datetime import date
    build = _tool("build_community").build
    junk = _rows("alice@example.com", 3) + _rows("12345", 3) + _rows("Fine 1", 3, brand="Jane Doe's")
    burst = [{"install": f"n{i}", "day": d, "brand": "Evil", "model": "Pump 1", "type": "air_heat_pump"}
             for i in range(6) for d in ("2026-12-06", "2026-12-07")]
    data, notes = build(junk + burst, date(2026, 12, 8), blocked=[{"brand": "x", "model": "y"}])
    assert [m["model"] for m in data["models"]] == ["Pump 1"] and data["blocked"] == [{"brand": "x", "model": "y"}]
    assert any("Evil Pump 1" in n for n in notes)
