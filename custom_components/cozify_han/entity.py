"""The base entity of every Cozify HAN entity."""
from __future__ import annotations

from homeassistant.const import CONF_HOST
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, ENTITY_NAMES, NAMES_ENGLISH, NAMES_LANGUAGE
from .coordinator import HanData
from .names import PREFIX as NAME_PREFIX, local as local_name


class CozifyBaseEntity(CoordinatorEntity):
    """Entities are named in the context of their device (has_entity_name): the device is "Cozify HAN",
    the entity "Power Import", Home Assistant shows "Cozify HAN Power Import". The English names keep
    the "Cozify HAN " prefix internally, because entity ids are made from them."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, device_info_data=None):
        super().__init__(coordinator)
        self._entry = entry
        self._device_info_data = device_info_data or {}

    @property
    def name(self):
        """The name after the device name: English, or Swedish or Finnish per the entity_names option."""
        english = getattr(self, "_attr_name", None)
        if english is None:
            return None
        if self.hass is not None and self._entry.options.get(ENTITY_NAMES, NAMES_LANGUAGE) != NAMES_ENGLISH:
            english = local_name(english, self.hass.config.language)
        return english[len(NAME_PREFIX):] if english.startswith(NAME_PREFIX) else english

    @property
    def suggested_object_id(self):
        """Entity ids come from the English name in every language, so documents and automations fit everyone."""
        english = getattr(self, "_attr_name", None)
        return english[len(NAME_PREFIX):] if english and english.startswith(NAME_PREFIX) else english

    @property
    def device_info(self):
        data = self.coordinator.data or {}
        conf = data.get("config") or {}
        meter_id = data.get("meter_id") or {}

        version = conf.get("v") or self._device_info_data.get("version")
        serial = self._device_info_data.get("serial")
        # The identity is decided once per setup (identity.async_reconcile): the HAN's uuid, or what
        # identified the device before when the HAN has not told its uuid yet. Never a second device.
        han = getattr(self._entry, "runtime_data", None)
        identifiers = han.device_identifiers if isinstance(han, HanData) else set()
        connections = han.device_connections if isinstance(han, HanData) else set()
        if not identifiers:
            identifiers = {(DOMAIN, self._device_info_data.get("mac", self._entry.entry_id))}

        manufacturer_id = meter_id.get("manufacturerId")
        device_type = meter_id.get("deviceType")
        fuse = (conf.get("m") or {}).get("f")

        # model: just HAN Reader
        model = "HAN Reader"

        # hw_version: manufacturer, type and fuse
        hw_parts = []
        if manufacturer_id:
            hw_parts.append(manufacturer_id)
        if device_type:
            hw_parts.append(f"type {device_type}")
        if fuse:
            hw_parts.append(f"fuse {fuse}A")
        hw_version = ", ".join(hw_parts) or None

        info = {
            "identifiers": set(identifiers),
            "name": f"{self._device_info_data.get('name', 'Cozify HAN')}",
            "manufacturer": "Cozify",
            "model": model,
            "sw_version": version,
            "hw_version": hw_version,
            "serial_number": serial,  # shows the serial number in the device list
            "configuration_url": f"http://{self._entry.data[CONF_HOST]}/ui",
        }
        if connections:
            info["connections"] = set(connections)     # the MAC address links the device, it is not its identity
        return info


