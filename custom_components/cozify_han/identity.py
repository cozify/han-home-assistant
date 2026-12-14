"""The HAN's identity: the uuid in its own /han answer.

The uuid identifies the HAN everywhere: the config entry's unique id and the device's identifier. The MAC
address is a connection of the device, never its identity. Entries and devices made by earlier versions
were identified by the serial number or the MAC address; `async_reconcile` moves them to the uuid and
keeps the same device, so its id, area, name, entities and automations stay as they were.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Minor version 3: the entry's unique id and its device's identifier are the HAN's uuid.
UUID_MINOR_VERSION = 3

class AnotherHan(Exception):
    """A different HAN answers at the entry's address than the one the entry is bound to."""


_logged: set[tuple[str, str]] = set()     # (entry id, what): each of these is logged once per entry


def _log_once(entry: ConfigEntry, what: str, level: int, message: str, *args: Any) -> None:
    if (entry.entry_id, what) not in _logged:
        _logged.add((entry.entry_id, what))
        _LOGGER.log(level, message, *args)


def uuid_from_info(info: dict[str, Any] | None) -> str | None:
    """The uuid of a /han answer (firmware 0.0.1.35 and later), or None."""
    uuid = str((info or {}).get("uuid") or "").strip().lower()
    return uuid or None


def unique_id_from_info(info: dict[str, Any] | None) -> str | None:
    """The config entry's unique id: the uuid; firmware without one falls back to the serial, then the MAC."""
    info = info or {}
    if uuid := uuid_from_info(info):
        return uuid
    if serial := info.get("serial"):
        return str(serial)
    mac = info.get("mac")
    return str(mac).lower() if mac else None


def _legacy_unique_ids(info: dict[str, Any]) -> set[str]:
    """What earlier versions used as the unique id of this HAN."""
    ids = set()
    if serial := info.get("serial"):
        ids.add(str(serial))
    if mac := info.get("mac"):
        ids.update({str(mac), str(mac).lower()})
    return ids


@callback
def async_find_legacy_entry(hass: HomeAssistant, info: dict[str, Any], host: str,
                            include_ignore: bool = False) -> ConfigEntry | None:
    """An entry for this HAN made by an earlier version: by its serial or MAC as the unique id, or with no
    unique id at all (before 1.4.0) by its device's MAC identifier or its address. An entry in use comes
    before an ignored one, which counts only when asked to."""
    legacy = _legacy_unique_ids(info)
    mac = str(info.get("mac") or "").lower()
    entries = hass.config_entries.async_entries(DOMAIN)
    for entry in entries:
        if entry.source == SOURCE_IGNORE:
            continue
        if entry.unique_id in legacy:
            return entry
        if entry.unique_id is None and entry.data.get(CONF_HOST) == host:
            return entry
        # no unique id (before 1.4.0) or one from a host name: the MAC its device was known by
        if (entry.unique_id is None or not _UUID_FORM.match(entry.unique_id)) and mac and \
                dr.format_mac(mac) in _known_macs(hass, entry):
            return entry
    if include_ignore:
        for entry in entries:
            if entry.source == SOURCE_IGNORE and entry.unique_id in legacy:
                return entry
    return None


_UUID_FORM = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


@callback
def is_another_han(hass: HomeAssistant, entry: ConfigEntry, info: dict[str, Any] | None) -> bool:
    """Whether a /han answer comes from a different HAN than the one the entry and its device belong to.

    A uuid the answer reports decides: the entry's own uuid is its HAN, another uuid is not. An entry of an
    earlier version is its HAN when the answer reports its serial or MAC unique id, or the MAC its device was
    known by (unique ids from a host name). The MAC is compared only when no uuid can decide. An answer that
    reports no identity proves nothing either way.
    """
    info = info or {}
    uuid = uuid_from_info(info)
    uid = entry.unique_id
    if uuid and uid == uuid:
        return False
    if uid and uuid and _UUID_FORM.match(uid):
        return True                                     # bound to another uuid
    mac = dr.format_mac(str(info["mac"])) if info.get("mac") else None
    known = _known_macs(hass, entry)
    if mac and known:
        return mac not in known                         # the MAC the device was known by
    if uid and not _UUID_FORM.match(uid):
        legacy = _legacy_unique_ids(info)
        return bool(legacy) and uid not in legacy       # a serial or MAC the answer does not report
    return False


def _known_macs(hass: HomeAssistant, entry: ConfigEntry) -> set[str]:
    """The MAC addresses the entry's HAN device is known by: its MAC identifier (before the uuid) and connection."""
    device = _han_device(hass, entry)
    if device is None:
        return set()
    known = {dr.format_mac(str(value)) for domain, value in device.identifiers
             if domain == DOMAIN and value != entry.entry_id and not _UUID_FORM.match(str(value).lower())}
    known |= {dr.format_mac(value) for kind, value in device.connections if kind == dr.CONNECTION_NETWORK_MAC}
    return known


def _han_device(hass: HomeAssistant, entry: ConfigEntry) -> dr.DeviceEntry | None:
    """The entry's own HAN device, whatever identified it (the uuid, the MAC, or the entry id)."""
    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        if any(domain == DOMAIN for domain, _ in device.identifiers):
            return device
    return None


def _uuid_taken(hass: HomeAssistant, entry: ConfigEntry, uuid: str) -> bool:
    return any(other.unique_id == uuid for other in hass.config_entries.async_entries(DOMAIN)
               if other.entry_id != entry.entry_id)


@callback
def async_reconcile(hass: HomeAssistant, entry: ConfigEntry,
                    info: dict[str, Any]) -> tuple[set[tuple[str, str]], set[tuple[str, str]], bool]:
    """Give the entry and its device the HAN's uuid, keeping the device that exists.

    Returns the identifiers and connections the entities' device info must use, and whether the entry is
    done (unique id and device on the uuid). When it is not, the device keeps what identified it before,
    so nothing creates a second device.
    """
    uuid = uuid_from_info(info)
    if is_another_han(hass, entry, info):
        # another device at the entry's address (a reused IP) is never taken over: nothing changes
        raise AnotherHan(f"A different Cozify HAN answers at {entry.data.get(CONF_HOST)}")
    device = _han_device(hass, entry)
    mac = info.get("mac")
    legacy_identifiers = set(device.identifiers) if device else {(DOMAIN, mac or entry.entry_id)}

    if uuid is None:
        if info:
            _log_once(entry, "no_uuid", logging.WARNING,
                      "The HAN at %s does not report a uuid (firmware older than 0.0.1.35); it is identified "
                      "by its serial number or MAC address until its firmware is updated", entry.data.get(CONF_HOST))
            # Entries made before 1.4.0 have no unique id: the serial lets discovery recognise this HAN
            uid = unique_id_from_info(info)
            if entry.unique_id is None and uid and not _uuid_taken(hass, entry, uid):
                hass.config_entries.async_update_entry(entry, unique_id=uid)
        return legacy_identifiers, set(), False

    if entry.unique_id != uuid and _uuid_taken(hass, entry, uuid):
        _log_once(entry, "uuid_taken", logging.WARNING,
                  "Another Cozify HAN entry already has this HAN's uuid; the entry %s is left as it is. "
                  "Remove the duplicate entry", entry.title)
        return legacy_identifiers, set(), False

    identifiers = {(DOMAIN, uuid)}
    connections = {(dr.CONNECTION_NETWORK_MAC, dr.format_mac(str(mac)))} if mac else set()
    registry = dr.async_get(hass)
    if device is not None:
        changes: dict[str, Any] = {}
        if {i for i in device.identifiers if i[0] == DOMAIN} != identifiers:
            # identifiers another integration gave the same device stay
            changes["new_identifiers"] = identifiers | {i for i in device.identifiers if i[0] != DOMAIN}
        if connections - set(device.connections):     # the full set: merge_* is deprecated (2026.12)
            changes["new_connections"] = set(device.connections) | connections
        try:
            try:
                if changes:
                    registry.async_update_device(device.id, **changes)
            except dr.DeviceConnectionCollisionError:
                # another device (another integration's) has the MAC: the uuid alone moves; tried again next start
                changes.pop("new_connections")
                if changes:
                    registry.async_update_device(device.id, **changes)
        except dr.DeviceCollisionError as err:
            _log_once(entry, "device_collision", logging.WARNING,
                      "Could not move the HAN device of %s to its uuid: %s", entry.title, err)
            return legacy_identifiers, set(), False
        if "new_identifiers" in changes:
            _LOGGER.info("The HAN device of %s is now identified by its uuid", entry.title)
    if device is not None:
        # entities name only the connections the device really has, so adding one never collides
        device = registry.async_get(device.id)
        connections &= set(device.connections) if device else set()

    updates: dict[str, Any] = {}
    if entry.unique_id != uuid:
        updates["unique_id"] = uuid
    if entry.minor_version < UUID_MINOR_VERSION:
        updates["minor_version"] = UUID_MINOR_VERSION
    if updates:
        hass.config_entries.async_update_entry(entry, **updates)
    return identifiers, connections, True
