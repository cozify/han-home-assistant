"""The HAN's identity is the uuid of its own /han answer: new entries, discovery, and moving older entries.

Entries made before the uuid had the serial number (or the MAC address) as their unique id and a device
identified by the MAC address. Moving them must keep the same device (its id, area and name, the entities
and automations that use it) and every entity id.
"""
import json
import logging
from datetime import timedelta
from ipaddress import ip_address
from pathlib import Path
from unittest.mock import patch

import aiohttp
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.util import dt as dt_util

from custom_components.cozify_han import coordinator as coordinator_mod
from custom_components.cozify_han import identity
from custom_components.cozify_han.const import DOMAIN
from custom_components.cozify_han.entity import CozifyBaseEntity
from custom_components.cozify_han.report import scrub

from .common import MockConfigEntry, async_fire_time_changed
from .conftest import CONFIG, HAN_INFO, HOST, METER, PRICES

UUID = HAN_INFO["uuid"]
MAC = HAN_INFO["mac"]
SERIAL = HAN_INFO["serial"]
OLD_HOST = "192.0.2.20"
MAC_CONNECTION = (dr.CONNECTION_NETWORK_MAC, MAC)
MANIFEST = Path(__file__).resolve().parent.parent / "custom_components" / DOMAIN / "manifest.json"


def _mock(aioclient_mock, han=HAN_INFO, han_status=200, host=HOST):
    aioclient_mock.clear_requests()
    if han_status is None:
        aioclient_mock.get(f"http://{host}/han", exc=aiohttp.ClientError("no route"))
    else:
        aioclient_mock.get(f"http://{host}/han", json=han, status=han_status)
    aioclient_mock.get(f"http://{host}/meter", json=METER)
    aioclient_mock.get(f"http://{host}/configuration", json=CONFIG)
    aioclient_mock.get(f"http://{host}/meter/id", json={})
    aioclient_mock.get(f"http://{host}/prices", json=PRICES)
    aioclient_mock.get(f"http://{host}/sse", status=404)


def _cozify_zeroconf(host=HOST, txt_uuid="00000000-0000-0000-0000-0000000000ff"):
    """What the firmware announces on _cozify._tcp (Discovery.cpp). Home Assistant lowercases the values."""
    name = "Cozify-HAN-A01-0000"
    return ZeroconfServiceInfo(
        ip_address=ip_address(host), ip_addresses=[ip_address(host)], port=80,
        hostname=f"{name}.local.", type="_cozify._tcp.local.", name=f"{name}._cozify._tcp.local.",
        properties={"vendor": "cozify", "model": "han", "uuid": txt_uuid, "serial": "sn-a01-0000"})


def _old_entry(hass, entry_id="old", unique_id=SERIAL, minor_version=2, host=HOST, title="Cozify HAN"):
    """An entry and its device as 1.1.x left them: unique id = serial, device identified by the MAC."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: host}, entry_id=entry_id, unique_id=unique_id,
                            version=1, minor_version=minor_version, title=title, options={"prefer_sse": False})
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, MAC)}, name="Cozify HAN",
        manufacturer="Cozify", model="HAN Reader")
    return entry, device


async def _setup(hass, entry):
    result = await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return result


def _devices(hass, entry):
    return dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


# --- discovery and new entries ------------------------------------------------------------------

def test_the_manifest_discovers_the_han_by_vendor_and_model():
    zeroconf = json.loads(MANIFEST.read_text())["zeroconf"]
    assert {"type": "_cozify._tcp.local.", "properties": {"vendor": "cozify*", "model": "han*"}} in zeroconf


async def test_zeroconf_takes_the_identity_from_han_not_from_the_txt_record(hass, aioclient_mock):
    _mock(aioclient_mock)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "discovery_confirm"
    for answer in ({}, {}, {}):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], answer)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.unique_id == UUID and entry.minor_version == identity.UUID_MINOR_VERSION
    await hass.async_block_till_done()
    devices = _devices(hass, entry)
    assert len(devices) == 1
    assert devices[0].identifiers == {(DOMAIN, UUID)} and MAC_CONNECTION in devices[0].connections


async def test_zeroconf_for_a_known_uuid_follows_the_new_address(hass, aioclient_mock):
    _mock(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: OLD_HOST}, unique_id=UUID)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST and entry.unique_id == UUID


async def test_a_han_that_does_not_tell_its_identity_is_not_added(hass, aioclient_mock):
    _mock(aioclient_mock, han={"name": "Cozify HAN"})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "no_identity"


async def test_adding_by_address_a_han_that_an_older_version_added(hass, aioclient_mock):
    """The entry has the serial as its unique id and an old address: it gets the uuid and the address."""
    _mock(aioclient_mock)
    ignored = MockConfigEntry(domain=DOMAIN, data={}, source=config_entries.SOURCE_IGNORE, unique_id=SERIAL)
    ignored.add_to_hass(hass)       # added by hand, an ignored discovery does not count
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: OLD_HOST}, unique_id=SERIAL)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    # the uuid comes with the device at the entry's next setup, so a refused move leaves the entry as it was
    assert entry.unique_id == SERIAL and entry.data[CONF_HOST] == HOST
    assert ignored.unique_id == SERIAL
    assert len(hass.config_entries.async_entries(DOMAIN, include_ignore=False)) == 1


async def test_a_han_ignored_under_an_older_version_stays_ignored(hass, aioclient_mock):
    _mock(aioclient_mock)
    ignored = MockConfigEntry(domain=DOMAIN, data={}, source=config_entries.SOURCE_IGNORE, unique_id=SERIAL)
    ignored.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert ignored.unique_id == UUID and ignored.data == {}


async def test_discovery_retries_an_older_entry_that_is_waiting_for_the_han(hass, aioclient_mock):
    _mock(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, unique_id=SERIAL,
                            state=ConfigEntryState.SETUP_RETRY)
    entry.add_to_hass(hass)
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.unique_id == SERIAL        # moved to the uuid by the setup the reload starts
    reload.assert_called_once_with(entry.entry_id)


async def test_discovery_of_a_loaded_older_entry_reloads_it_on_the_new_address(hass, aioclient_mock):
    _mock(aioclient_mock, host=OLD_HOST)
    entry, _ = _old_entry(hass, host=OLD_HOST, unique_id=MAC)
    assert await _setup(hass, entry)
    hass.config_entries.async_update_entry(entry, unique_id=MAC)    # as if the move has not happened yet
    _mock(aioclient_mock)
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.unique_id == MAC and entry.data[CONF_HOST] == HOST
    reload.assert_called_once_with(entry.entry_id)


async def test_firmware_without_uuid_falls_back_to_the_serial(hass, aioclient_mock, caplog):
    han = {k: v for k, v in HAN_INFO.items() if k != "uuid"}
    _mock(aioclient_mock, han=han)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    for answer in ({CONF_HOST: HOST}, {}, {}):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], answer)
    entry = result["result"]
    assert entry.unique_id == SERIAL
    await hass.async_block_till_done()
    assert [d.identifiers for d in _devices(hass, entry)] == [{(DOMAIN, MAC)}]
    assert caplog.text.count("does not report a uuid") == 1


# --- moving an older entry to the uuid ----------------------------------------------------------

async def test_an_older_entry_and_its_device_move_to_the_uuid(hass, aioclient_mock):
    # 1.1.x: the device identified by the MAC, every entity registered on it (firmware answer without uuid
    # gives exactly that shape), and the user has named the device, put it in a room and renamed an entity
    _mock(aioclient_mock, han={k: v for k, v in HAN_INFO.items() if k != "uuid"})
    entry, device = _old_entry(hass)
    assert await _setup(hass, entry)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    from homeassistant.helpers import area_registry as ar
    area = ar.async_get(hass).async_get_or_create("Utility room")
    devices.async_update_device(device.id, name_by_user="Meter", area_id=area.id)
    entities.async_update_entity(entities.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_pi_0"),
                                 new_entity_id="sensor.my_power")
    before = {e.unique_id: (e.entity_id, e.device_id)
              for e in er.async_entries_for_config_entry(entities, entry.entry_id)}
    assert {device_id for _, device_id in before.values()} == {device.id}
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.minor_version == 2 and entry.unique_id == SERIAL

    # the HAN now tells its uuid: the same device and every entity id stay
    _mock(aioclient_mock)
    assert await _setup(hass, entry)
    assert _devices(hass, entry) == [devices.async_get(device.id)]
    moved = devices.async_get(device.id)
    assert moved.identifiers == {(DOMAIN, UUID)} and MAC_CONNECTION in moved.connections
    assert (moved.name_by_user, moved.area_id) == ("Meter", area.id)
    assert entry.unique_id == UUID and entry.minor_version == 3
    after = {e.unique_id: (e.entity_id, e.device_id)
             for e in er.async_entries_for_config_entry(entities, entry.entry_id)}
    assert after == before
    assert before[f"{entry.entry_id}_pi_0"][0] == "sensor.my_power"

    # the next start finds it done and changes nothing
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _devices(hass, entry) == [devices.async_get(device.id)]


async def test_the_move_waits_while_the_han_does_not_answer(hass, aioclient_mock):
    """No answer at start: the setup is retried as before, nothing moves, no second device."""
    _mock(aioclient_mock, han_status=None)
    entry, device = _old_entry(hass)
    with patch.object(coordinator_mod.asyncio, "sleep", return_value=None):
        assert not await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.unique_id == SERIAL and entry.minor_version == 2
    assert [d.identifiers for d in _devices(hass, entry)] == [{(DOMAIN, MAC)}]

    _mock(aioclient_mock)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert [(d.id, d.identifiers) for d in _devices(hass, entry)] == [(device.id, {(DOMAIN, UUID)})]
    assert entry.unique_id == UUID and entry.minor_version == 3


async def test_the_move_is_done_when_a_later_status_tells_the_uuid(hass, aioclient_mock):
    """The HAN first answers without a uuid (firmware updated while running): the move waits, then happens
    at a later status read, on the same device."""
    _mock(aioclient_mock, han={k: v for k, v in HAN_INFO.items() if k != "uuid"})
    entry, device = _old_entry(hass, minor_version=1)
    assert await _setup(hass, entry)
    assert [d.identifiers for d in _devices(hass, entry)] == [{(DOMAIN, MAC)}]
    assert entry.unique_id == SERIAL and entry.minor_version == 2

    _mock(aioclient_mock)
    with patch.object(coordinator_mod, "monotonic", return_value=10**9):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done()
    assert [(d.id, d.identifiers) for d in _devices(hass, entry)] == [(device.id, {(DOMAIN, UUID)})]
    assert entry.unique_id == UUID and entry.minor_version == 3
    assert entry.runtime_data.device_identifiers == {(DOMAIN, UUID)}

    # every entity is still on the same device, and one added now (an appliance, say) lands on it too
    reg = er.async_get(hass)
    han = entry.runtime_data
    entity = CozifyBaseEntity(han.coordinator, entry, han.device_info)
    added = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, **{
        k: v for k, v in entity.device_info.items() if k in ("identifiers", "connections")})
    assert added.id == device.id
    assert {e.device_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)} == {device.id}
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_a_uuid_another_entry_has_is_left_alone(hass, aioclient_mock, caplog):
    _mock(aioclient_mock)
    MockConfigEntry(domain=DOMAIN, data={CONF_HOST: OLD_HOST}, unique_id=UUID, entry_id="other").add_to_hass(hass)
    entry, device = _old_entry(hass)
    with caplog.at_level(logging.WARNING):
        assert await _setup(hass, entry)
    assert entry.unique_id == SERIAL and entry.minor_version == 2
    assert [(d.id, d.identifiers) for d in _devices(hass, entry)] == [(device.id, {(DOMAIN, MAC)})]
    assert "already has this HAN's uuid" in caplog.text


async def test_a_device_that_cannot_move_keeps_its_identity(hass, aioclient_mock, caplog):
    _mock(aioclient_mock)
    entry, device = _old_entry(hass)
    reg = dr.async_get(hass)
    with patch.object(type(reg), "async_update_device",
                      side_effect=dr.DeviceIdentifierCollisionError({(DOMAIN, UUID)}, device)):
        assert await _setup(hass, entry)
    assert entry.unique_id == SERIAL and entry.minor_version == 2
    assert [(d.id, d.identifiers) for d in _devices(hass, entry)] == [(device.id, {(DOMAIN, MAC)})]
    assert "Could not move the HAN device" in caplog.text


async def test_an_entry_without_a_device_yet_gets_one_on_the_uuid(hass, aioclient_mock):
    _mock(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, unique_id=SERIAL, minor_version=2,
                            options={"prefer_sse": False})
    entry.add_to_hass(hass)
    assert await _setup(hass, entry)
    assert [d.identifiers for d in _devices(hass, entry)] == [{(DOMAIN, UUID)}]
    assert entry.unique_id == UUID


# --- helpers ------------------------------------------------------------------------------------

def test_the_identity_helpers():
    assert identity.uuid_from_info({"uuid": " 00000000-0000-0000-0000-0000000000A1 "}) == UUID
    assert identity.uuid_from_info({"uuid": ""}) is None and identity.uuid_from_info(None) is None
    assert identity.unique_id_from_info({"mac": "AA:BB:CC:DD:EE:FF"}) == MAC
    assert identity.unique_id_from_info({}) is None


def test_the_problem_report_hides_the_uuid():
    assert UUID not in scrub(f"device {UUID} answered")


async def test_a_different_han_at_a_bound_entrys_address_is_not_taken_over(hass, aioclient_mock):
    """The entry is on its HAN's uuid; after a restart another HAN answers at the address (a reused IP)."""
    _mock(aioclient_mock)
    entry, device = _old_entry(hass, unique_id=UUID, minor_version=identity.UUID_MINOR_VERSION)
    dr.async_get(hass).async_update_device(device.id, new_identifiers={(DOMAIN, UUID)})
    other = {**HAN_INFO, "uuid": "00000000-0000-0000-0000-0000000000b2", "serial": "SN-OTHER",
             "mac": "aa:bb:cc:dd:ee:00"}
    _mock(aioclient_mock, han=other)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.unique_id == UUID
    assert dr.async_get(hass).async_get(device.id).identifiers == {(DOMAIN, UUID)}
    assert not er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_adding_by_address_a_device_without_identity_is_refused(hass, aioclient_mock):
    _mock(aioclient_mock, han={"name": "Cozify HAN"})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "no_identity"}


async def test_discovery_prefers_the_entry_in_use_to_an_ignored_one(hass, aioclient_mock):
    _mock(aioclient_mock)
    ignored = MockConfigEntry(domain=DOMAIN, data={}, source=config_entries.SOURCE_IGNORE, unique_id=SERIAL)
    ignored.add_to_hass(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: OLD_HOST}, unique_id=MAC)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST and ignored.unique_id == SERIAL


async def test_an_entry_without_unique_id_is_found_by_its_device_mac_at_a_new_address(hass, aioclient_mock):
    """Made before 1.4.0 and never set up since; the HAN has moved to another address."""
    _mock(aioclient_mock)
    entry, _ = _old_entry(hass, unique_id=None, host=OLD_HOST)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


OTHER_HAN = {**HAN_INFO, "uuid": "00000000-0000-0000-0000-0000000000b2", "serial": "SN-OTHER",
             "mac": "aa:bb:cc:dd:ee:00"}


async def test_an_older_entry_is_not_moved_to_another_han_at_its_address(hass, aioclient_mock):
    """Before the upgrade the entry's address went to another HAN: its serial and MAC are not the entry's."""
    _mock(aioclient_mock, han=OTHER_HAN)
    entry, device = _old_entry(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.unique_id == SERIAL and entry.minor_version == 2
    assert dr.async_get(hass).async_get(device.id).identifiers == {(DOMAIN, MAC)}
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_an_entry_made_without_a_uuid_moves_when_the_firmware_gets_one(hass, aioclient_mock):
    """Added on firmware without a uuid (unique id = serial, minor version 3): the uuid is the same HAN's."""
    _mock(aioclient_mock)
    entry, device = _old_entry(hass, minor_version=identity.UUID_MINOR_VERSION)
    assert await _setup(hass, entry)
    assert entry.unique_id == UUID
    assert [(d.id, d.identifiers) for d in _devices(hass, entry)] == [(device.id, {(DOMAIN, UUID)})]
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_another_han_at_the_address_while_running_stops_the_readings(hass, aioclient_mock, caplog):
    """The IP is given to another HAN while Home Assistant runs: the entry reloads and waits for its own."""
    _mock(aioclient_mock)
    entry, device = _old_entry(hass)
    assert await _setup(hass, entry)
    assert entry.unique_id == UUID
    _mock(aioclient_mock, han=OTHER_HAN)
    with patch.object(coordinator_mod, "monotonic", return_value=10**9):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=10))
        await hass.async_block_till_done()
    assert "A different Cozify HAN answers" in caplog.text
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert dr.async_get(hass).async_get(device.id).identifiers == {(DOMAIN, UUID)}
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def test_an_answer_without_identity_proves_nothing(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: HOST}, unique_id=UUID)
    entry.add_to_hass(hass)
    assert not identity.is_another_han(hass, entry, {})
    assert not identity.is_another_han(hass, entry, {"serial": SERIAL, "mac": MAC})   # no uuid to compare
    assert identity.is_another_han(hass, entry, OTHER_HAN)


async def test_a_matching_uuid_decides_even_when_the_mac_changed(hass, aioclient_mock):
    _mock(aioclient_mock, han={**HAN_INFO, "mac": "aa:bb:cc:dd:ee:01"})
    entry, device = _old_entry(hass, unique_id=UUID, minor_version=identity.UUID_MINOR_VERSION)
    dr.async_get(hass).async_update_device(device.id, new_identifiers={(DOMAIN, UUID)},
                                           new_connections={MAC_CONNECTION})
    assert await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_an_entry_with_a_host_name_unique_id_moves_by_its_device_mac(hass, aioclient_mock):
    """Discovery once stored the host name as the unique id; the device is known by the HAN's MAC."""
    _mock(aioclient_mock)
    entry, device = _old_entry(hass, unique_id="cozify-han-a01-0000", host=OLD_HOST)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_cozify_zeroconf())
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST and len(hass.config_entries.async_entries(DOMAIN)) == 1
    await hass.async_block_till_done()
    if entry.state is not ConfigEntryState.LOADED:
        assert await _setup(hass, entry)
    assert entry.unique_id == UUID
    assert [(d.id, d.identifiers) for d in _devices(hass, entry)] == [(device.id, {(DOMAIN, UUID)})]
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_identifiers_of_other_integrations_stay_on_the_moved_device(hass, aioclient_mock):
    _mock(aioclient_mock)
    entry, device = _old_entry(hass)
    registry = dr.async_get(hass)
    registry.async_update_device(device.id, new_identifiers={(DOMAIN, MAC), ("other", "x")})
    assert await _setup(hass, entry)
    assert registry.async_get(device.id).identifiers == {(DOMAIN, UUID), ("other", "x")}
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_a_mac_the_registry_refuses_does_not_stop_the_move(hass, aioclient_mock):
    """The registry refuses the MAC connection (another device has it): the uuid moves without it, and the
    entities name no connection the device does not have."""
    _mock(aioclient_mock)
    entry, device = _old_entry(hass)
    registry = dr.async_get(hass)
    update = registry.async_update_device

    def refuse_connections(device_id, **changes):
        if "new_connections" in changes:
            raise dr.DeviceConnectionCollisionError(changes["new_connections"], device)
        return update(device_id, **changes)

    with patch.object(registry, "async_update_device", side_effect=refuse_connections):
        assert await _setup(hass, entry)
    moved = registry.async_get(device.id)
    assert moved.identifiers == {(DOMAIN, UUID)} and MAC_CONNECTION not in moved.connections
    assert entry.runtime_data.device_connections == set() and entry.unique_id == UUID
    assert {e.device_id for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)} == {device.id}
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_a_missing_mac_connection_is_added_on_a_later_start(hass, aioclient_mock):
    """The device is on its uuid already, but without the MAC connection (refused earlier): it is added now."""
    _mock(aioclient_mock)
    entry, device = _old_entry(hass, unique_id=UUID, minor_version=identity.UUID_MINOR_VERSION)
    registry = dr.async_get(hass)
    registry.async_update_device(device.id, new_identifiers={(DOMAIN, UUID)})
    assert await _setup(hass, entry)
    assert registry.async_get(device.id).connections == {MAC_CONNECTION}
    assert entry.runtime_data.device_connections == {MAC_CONNECTION}
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
