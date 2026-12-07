import logging
import re
from homeassistant.helpers.entity import EntityCategory
from homeassistant.util import dt as dt_util

from homeassistant.components.sensor import (
    SensorEntity,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfPower,
    UnitOfEnergy,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
)

from .const import DEFAULT_PREFER_SSE, DOMAIN
from .entity import CozifyBaseEntity
from .stream import HanStream

# The coordinator fetches the data, so updates need no limit
PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)

# Unit shown for the price sensor: the HAN reports prices in minor currency
# units per kWh (e.g. cents/kWh, öre/kWh).
MINOR_UNITS = {
    "EUR": "c",
    "SEK": "öre",
    "NOK": "øre",
    "DKK": "øre",
    "GBP": "p",
    "PLN": "gr",
    "CZK": "h",
    "HUF": "f",
    "RON": "bani",
    "BGN": "st",
    "CHF": "Rp.",
    "ISK": "aur",
}
DEFAULT_PRICE_UNIT = "c/kWh"


def listen_once_safe(hass, event_type, callback):
    """Like bus.async_listen_once, but the returned remover is safe after the event has fired.

    Home Assistant removes a one-time listener itself when it fires; removing it again when the
    entry is unloaded logged "Unable to remove unknown job listener".
    """
    state = {"unsub": None}

    async def _run(event):
        state["unsub"] = None
        await callback(event)

    state["unsub"] = hass.bus.async_listen_once(event_type, _run)

    def _remove():
        unsub, state["unsub"] = state["unsub"], None
        if unsub is not None:
            unsub()

    return _remove


async def async_setup_entry(hass, entry, async_add_entities):
    han = entry.runtime_data
    coordinator, device_info_init, host, session = han.coordinator, han.device_info, han.host, han.session
    async_extras = han.extras

    sensors = [
        # --- ENERGY (kWh) ---
        CozifyEnergySensor(coordinator, entry, "ic", "Total Power Imported", device_info_init),
        CozifyEnergySensor(coordinator, entry, "ec", "Total Power Exported", device_info_init),

        # --- POWER (W) ---
        CozifyArraySensor(coordinator, entry, "p", 0, "DEPRECATED Power Total", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "p", 1, "DEPRECATED Power L1", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "p", 2, "DEPRECATED Power L2", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "p", 3, "DEPRECATED Power L3", UnitOfPower.WATT, device_info_init),
        
        CozifyArraySensor(coordinator, entry, "pi", 0, "Power Import Total", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "pi", 1, "Power Import L1", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "pi", 2, "Power Import L2", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "pi", 3, "Power Import L3", UnitOfPower.WATT, device_info_init),
        
        CozifyArraySensor(coordinator, entry, "pe", 0, "Power Export Total", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "pe", 1, "Power Export L1", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "pe", 2, "Power Export L2", UnitOfPower.WATT, device_info_init),
        CozifyArraySensor(coordinator, entry, "pe", 3, "Power Export L3", UnitOfPower.WATT, device_info_init),

        # --- CURRENT (V) ---
        CozifyArraySensor(coordinator, entry, "u", 0, "Voltage L1", UnitOfElectricPotential.VOLT, device_info_init),
        CozifyArraySensor(coordinator, entry, "u", 1, "Voltage L2", UnitOfElectricPotential.VOLT, device_info_init),
        CozifyArraySensor(coordinator, entry, "u", 2, "Voltage L3", UnitOfElectricPotential.VOLT, device_info_init),

        # --- AMP (A) ---
        CozifyArraySensor(coordinator, entry, "i", 0, "Current L1", UnitOfElectricCurrent.AMPERE, device_info_init),
        CozifyArraySensor(coordinator, entry, "i", 1, "Current L2", UnitOfElectricCurrent.AMPERE, device_info_init),
        CozifyArraySensor(coordinator, entry, "i", 2, "Current L3", UnitOfElectricCurrent.AMPERE, device_info_init),

        # --- REACTIVE (var) ---
        CozifyArraySensor(coordinator, entry, "r", 0, "Reactive Power Total", "var", device_info_init),
        CozifyArraySensor(coordinator, entry, "r", 1, "Reactive Power L1", "var", device_info_init),
        CozifyArraySensor(coordinator, entry, "r", 2, "Reactive Power L2", "var", device_info_init),
        CozifyArraySensor(coordinator, entry, "r", 3, "Reactive Power L3", "var", device_info_init),

        # --- PRICE ---
        CozifyPriceSensor(coordinator, entry, device_info_init),

        # --- CONFIGURATION AND DIAGNOSTICS ---
        CozifyHANConfigSensor(coordinator, entry, "v", "Firmware Version", None, "mdi:git", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "price", "Fixed Electricity Price", "c/kWh", "mdi:cash", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "timezone", "Timezone", None, "mdi:clock-outline", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "online", "Cloud Connection", None, "mdi:cloud-check", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "fuse", "Main Fuse Size", "A", "mdi:fuse", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "eth_active", "Ethernet Active", None, "mdi:lan", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "eth_mode", "Ethernet Mode", None, "mdi:lan-check", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "wifi_active", "WiFi Active", None, "mdi:wifi", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "wifi_ssid", "WiFi SSID", None, "mdi:wifi-settings", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "wifi_mode", "WiFi Mode", None, "mdi:wifi-cog", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "wifi_channel", "WiFi Channel", None, "mdi:wifi-star", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "wifi_beacon", "WiFi Beacon Active", None, "mdi:broadcast", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "channel", "Update Channel", None, "mdi:package-variant", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "wifiIp", "WiFi IP Address", None, "mdi:wifi", EntityCategory.DIAGNOSTIC, device_info_init),
        CozifyHANConfigSensor(coordinator, entry, "ethIp", "Ethernet IP Address", None, "mdi:lan", EntityCategory.DIAGNOSTIC, device_info_init),

        # --- CALCULATED MAXIMUMS ---
        CozifyMaxCurrentSensor(coordinator, entry, "Current Max L1", 0, device_info_init),
        CozifyMaxCurrentSensor(coordinator, entry, "Current Max L2", 1, device_info_init),
        CozifyMaxCurrentSensor(coordinator, entry, "Current Max L3", 2, device_info_init),
        CozifyPeakPowerSensor(coordinator, entry, device_info_init),
        CozifyPeakImportPowerSensor(coordinator, entry, device_info_init),
        CozifyPeakExportPowerSensor(coordinator, entry, device_info_init),

        # --- SYSTEM INFORMATION ---
        CozifyTimestampSensor(coordinator, entry, device_info_init),
        CozifyDiagnosticSensor(coordinator, entry, "MAC Address", device_info_init.get("mac"), device_info_init, "mac"),
        CozifyDiagnosticSensor(coordinator, entry, "Serial Number", device_info_init.get("serial"), device_info_init, "serial"),
        CozifyDiagnosticSensor(coordinator, entry, "IP Address", host, device_info_init),
    ]
    # --- Live stream (experimental, opt-in): SSE first, polling as fallback ---
    if entry.options.get("prefer_sse", DEFAULT_PREFER_SSE):
        stream = HanStream(session, host, coordinator, async_extras)
        entry.async_create_background_task(hass, stream.run(), f"{DOMAIN}_sse_{entry.entry_id}")
        entry.async_on_unload(stream.stop)
        sensors.append(CozifyDataSourceSensor(coordinator, entry, stream, device_info_init))

    # --- What the electricity costs: price with margin, transfer and tax; cost; cheap hours ---
    from .price_entities import price_sensors, runtime_for   # late: it builds on the classes below
    price = runtime_for(hass, entry, coordinator)
    sensors.extend(price_sensors(coordinator, entry, price, device_info_init))
    price.update()
    entry.async_on_unload(coordinator.async_add_listener(price.update))

    async_add_entities(sensors)

    # --- Appliance learning (only when enabled in the options) ---
    rt = han.nilm
    if rt is not None:
        rt.price_at = price.price_at     # cost per appliance
        rt.currency = lambda: price.currency
        rt.total_today = lambda: price.day.energy if price.day.key else None
        rt.price_for = lambda energy_price, when: price.pricing.total(energy_price, when, price.spot)
        async def _backfill(_event=None) -> None:
            await rt.async_backfill_today()

        if hass.is_running:
            entry.async_create_background_task(hass, _backfill(), "cozify_han_backfill_today")
        else:       # at start-up the recorder and the other integrations are not ready yet
            entry.async_on_unload(listen_once_safe(hass, "homeassistant_started", _backfill))
        await hass.async_add_executor_job(rt.refresh_energy)
        nilm_sensors = [
            NilmUnknownSensor(coordinator, entry, rt, device_info_init),
            NilmLastSensor(coordinator, entry, rt, device_info_init),
            NilmActiveSensor(coordinator, entry, rt, device_info_init),
            NilmTodaySensor(coordinator, entry, rt, device_info_init),
            NilmBaseSensor(coordinator, entry, rt, device_info_init),
            NilmStatusSensor(coordinator, entry, rt, device_info_init),
        ]
        rt.listeners.extend(nilm_sensors)
        async_add_entities(nilm_sensors)

        def _feed():
            hass.async_create_task(rt.async_process(coordinator.data))

        entry.async_on_unload(coordinator.async_add_listener(_feed))


class CozifyEnergySensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, key, name, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._key = key
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
        self._attr_device_class = SensorDeviceClass.ENERGY
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        try:
            value = float(self.coordinator.data.get("realtime", {}).get(self._key, 0))
        except Exception:
            return None
        # The stream and the polled reading round differently (31890.38 then 31890.378): a counter
        # that only grows must not step back by that, or Home Assistant warns and counts a reset.
        last = getattr(self, "_last_value", None)
        if last is not None and 0 < last - value < 0.05:
            return last
        self._last_value = value
        return value


class CozifyArraySensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, key, idx, name, unit, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._key, self._idx = key, idx
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}_{idx}"
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = SensorStateClass.MEASUREMENT
        if unit == UnitOfPower.WATT:
            self._attr_device_class = SensorDeviceClass.POWER
        elif unit == UnitOfElectricPotential.VOLT:
            self._attr_device_class = SensorDeviceClass.VOLTAGE
        elif unit == UnitOfElectricCurrent.AMPERE:
            self._attr_device_class = SensorDeviceClass.CURRENT

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        arr = self.coordinator.data.get("realtime", {}).get(self._key, [])
        try:
            return float(arr[self._idx]) if len(arr) > self._idx else 0.0
        except Exception:
            return 0.0


class CozifyPriceSensor(CozifyBaseEntity, SensorEntity):
    """Currently active electricity price reported by the HAN (/prices).

    With spot pricing enabled on the HAN this is the current spot price,
    otherwise it is the fixed price. The known price slots are exposed in the
    "prices" attribute as [[start_timestamp_ms, price], ...].
    """

    # Large list that changes with every update, keep it out of the recorder
    _unrecorded_attributes = frozenset({"prices"})

    def __init__(self, coordinator, entry, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._attr_name = "Cozify HAN Current Electricity Price"
        self._attr_unique_id = f"{entry.entry_id}_price_current"
        self._attr_icon = "mdi:cash-clock"
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_suggested_display_precision = 2

    @property
    def _prices(self):
        data = self.coordinator.data or {}
        prices = data.get("prices")
        return prices if isinstance(prices, dict) else {}

    @property
    def native_unit_of_measurement(self):
        currency = self._prices.get("currency")
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
            return DEFAULT_PRICE_UNIT       # only a plain code: the unit is shown in dashboard HTML
        return f"{MINOR_UNITS.get(currency, f'{currency}/100')}/kWh"

    @property
    def native_value(self):
        # price is null when spot pricing is active but no price is available
        price = self._prices.get("price")
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            return None
        return float(price)

    @property
    def extra_state_attributes(self):
        prices = self._prices
        if not prices:
            return None
        config = (self.coordinator.data or {}).get("config") or {}
        attrs = {
            "currency": prices.get("currency"),
            "prices": prices.get("prices") or [],
        }
        if "s" in config:
            attrs["spot_pricing"] = config.get("s") is True
        return attrs


class CozifyMaxCurrentSensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, name, idx, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._idx = idx
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_max_i_{idx}"
        self._attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
        self._attr_device_class = SensorDeviceClass.CURRENT
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._max_val, self._day = 0.0, dt_util.now().day

    @property
    def native_value(self):
        if not self.coordinator.data:
            return self._max_val
        now = dt_util.now()
        if now.day != self._day:
            self._max_val, self._day = 0.0, now.day
        try:
            val = float(self.coordinator.data.get("realtime", {}).get("i", [])[self._idx])
            if val > self._max_val:
                self._max_val = val
        except Exception:
            pass
        return self._max_val


class CozifyPeakPowerSensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._attr_name = "Cozify HAN DEPRECATED Power MAX"
        self._attr_unique_id = f"{entry.entry_id}_peak_p"
        self._attr_native_unit_of_measurement = UnitOfPower.WATT
        self._attr_device_class = SensorDeviceClass.POWER
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._max_p, self._day = 0.0, dt_util.now().day

    @property
    def native_value(self):
        if not self.coordinator.data:
            return self._max_p
        now = dt_util.now()
        if now.day != self._day:
            self._max_p, self._day = 0.0, now.day
        try:
            p_list = self.coordinator.data.get("realtime", {}).get("p", [])
            val = float(p_list[0]) if p_list else 0.0
            if val > self._max_p:
                self._max_p = val
        except Exception:
            pass
        return self._max_p

class CozifyPeakImportPowerSensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._attr_name = "Cozify HAN Power Import MAX"
        self._attr_unique_id = f"{entry.entry_id}_peak_pi"
        self._attr_native_unit_of_measurement = UnitOfPower.WATT
        self._attr_device_class = SensorDeviceClass.POWER
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._max_pi, self._day = 0.0, dt_util.now().day

    @property
    def native_value(self):
        if not self.coordinator.data:
            return self._max_pi
        now = dt_util.now()
        if now.day != self._day:
            self._max_pi, self._day = 0.0, now.day
        try:
            p_list = self.coordinator.data.get("realtime", {}).get("pi", [])
            val = float(p_list[0]) if p_list else 0.0
            if val > self._max_pi:
                self._max_pi = val
        except Exception:
            pass
        return self._max_pi

class CozifyPeakExportPowerSensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._attr_name = "Cozify HAN Power Export MAX"
        self._attr_unique_id = f"{entry.entry_id}_peak_pe"
        self._attr_native_unit_of_measurement = UnitOfPower.WATT
        self._attr_device_class = SensorDeviceClass.POWER
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._max_pe, self._day = 0.0, dt_util.now().day

    @property
    def native_value(self):
        if not self.coordinator.data:
            return self._max_pe
        now = dt_util.now()
        if now.day != self._day:
            self._max_pe, self._day = 0.0, now.day
        try:
            p_list = self.coordinator.data.get("realtime", {}).get("pe", [])
            val = float(p_list[0]) if p_list else 0.0
            if val > self._max_pe:
                self._max_pe = val
        except Exception:
            pass
        return self._max_pe

class CozifyHANConfigSensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, key, name, unit, icon, cat, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._key = key
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_conf_{key}"
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_entity_category = cat

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        status_data = self.coordinator.data.get("status", {})
        if self._key in ["online", "channel", "wifiIp", "ethIp"]:
            val = status_data.get(self._key)
            if self._key == "online":
                return "Online" if val is True else "Offline"
            return val
        c = self.coordinator.data.get("config", {})
        if self._key == "price":
            return float(c.get("p", 0))
        if self._key == "timezone":
            return c.get("t")
        if self._key == "fuse":
            return c.get("m", {}).get("f")
        if self._key == "eth_active":
            return c.get("e", {}).get("e") is True
        if self._key == "eth_mode":
            return c.get("e", {}).get("n", {}).get("m")
        if self._key == "wifi_active":
            return c.get("w", {}).get("e") is True
        if self._key == "wifi_ssid":
            return c.get("w", {}).get("s")
        if self._key == "wifi_mode":
            return c.get("w", {}).get("n", {}).get("m")
        if self._key == "wifi_channel":
            return c.get("w", {}).get("z")
        if self._key == "wifi_beacon":
            return c.get("w", {}).get("b")
        return c.get(self._key)


class CozifyTimestampSensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._attr_name = "Cozify HAN Last Update"
        self._attr_unique_id = f"{entry.entry_id}_ts"
        self._attr_device_class = SensorDeviceClass.TIMESTAMP
        self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        ts = self.coordinator.data.get("realtime", {}).get("ts") if self.coordinator.data else None
        try:
            if not ts:
                return None
            ts = float(ts)
            if ts > 1e11:          # the live stream reports milliseconds
                ts /= 1000.0
            return dt_util.utc_from_timestamp(ts)
        except Exception:
            return None


class CozifyDiagnosticSensor(CozifyBaseEntity, SensorEntity):
    def __init__(self, coordinator, entry, name, val, device_info_data, status_key=None):
        super().__init__(coordinator, entry, device_info_data)
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_{name.lower().replace(' ', '_')}"
        self._val = val
        self._status_key = status_key
        self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        if self._val:
            return self._val
        # read at startup failed: take it from the latest /han status instead
        if self._status_key:
            return ((self.coordinator.data or {}).get("status") or {}).get(self._status_key)
        return None


class _NilmBase(CozifyBaseEntity, SensorEntity):
    """Common base for the appliance learning sensors."""

    _attr_should_poll = False
    _unrecorded_attributes = frozenset({"events", "appliances", "alternatives"})

    def __init__(self, coordinator, entry, runtime, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._rt = runtime


class NilmUnknownSensor(_NilmBase):
    """Number of detected events nobody has named yet."""

    is_status = True   # refreshed with the background statistics

    def __init__(self, coordinator, entry, runtime, device_info_data):
        super().__init__(coordinator, entry, runtime, device_info_data)
        self._attr_name = "Cozify HAN Unknown Appliance Events"
        self._attr_unique_id = f"{entry.entry_id}_nilm_unknown"
        self._attr_icon = "mdi:help-circle-outline"
        self._attr_native_unit_of_measurement = "events"

    # Read from the runtime's cache, which is refreshed in the background: this
    # entity updates with every HAN reading and must not query the database then.
    @property
    def native_value(self):
        return (self._rt.stats.get("cycles") or {}).get("new")

    @property
    def extra_state_attributes(self):
        return {"events": self._rt.stats.get("unknown_events", [])}


class NilmLastSensor(_NilmBase):
    """The most recently completed appliance cycle."""

    def __init__(self, coordinator, entry, runtime, device_info_data):
        super().__init__(coordinator, entry, runtime, device_info_data)
        self._attr_name = "Cozify HAN Last Appliance Event"
        self._attr_unique_id = f"{entry.entry_id}_nilm_last"
        self._attr_icon = "mdi:washing-machine"

    @property
    def native_value(self):
        last = self._rt.last
        if not last:
            return None
        return last.get("label") or "unknown"

    @property
    def extra_state_attributes(self):
        return dict(self._rt.last or {})


class NilmActiveSensor(_NilmBase):
    """Estimated appliances running right now (from the on-step alone)."""

    def __init__(self, coordinator, entry, runtime, device_info_data):
        super().__init__(coordinator, entry, runtime, device_info_data)
        self._attr_name = "Cozify HAN Active Appliances"
        self._attr_unique_id = f"{entry.entry_id}_nilm_active"
        self._attr_icon = "mdi:flash"
        self._attr_native_unit_of_measurement = "appliances"

    def _est(self):
        return self._rt.active_estimates()

    @property
    def native_value(self):
        return len(self._est())

    @property
    def extra_state_attributes(self):
        return {"appliances": [
            {"name": (sig.name if sig and sc >= 0.4 else "unknown"), "power_w": round(abs(ev.total)),
             "since": ev.ts, "confidence": round(sc, 2)}
            for ev, sig, sc in self._est()]}


class NilmTodaySensor(_NilmBase):
    """Electricity used today, split into the appliances it went to and the rest."""

    _unrecorded_attributes = frozenset({"appliances", "week", "month"})

    def __init__(self, coordinator, entry, runtime, device_info_data):
        super().__init__(coordinator, entry, runtime, device_info_data)
        self._attr_name = "Cozify HAN Consumption Today"
        self._attr_unique_id = f"{entry.entry_id}_nilm_today"
        self._attr_icon = "mdi:chart-sankey"
        self._attr_native_unit_of_measurement = "kWh"
        self._attr_suggested_display_precision = 1

    @property
    def native_value(self):
        return self._rt.today()["total_kwh"]

    @property
    def extra_state_attributes(self):
        today = self._rt.today()
        return {"known_kwh": today["known_kwh"], "unknown_kwh": today["unknown_kwh"],
                "base_kwh": today["base_kwh"], "base_w": today["base_w"],
                "appliances": today["appliances"],
                "week": (self._rt.history or {}).get("week"), "month": (self._rt.history or {}).get("month"),
                "week_total_kwh": ((self._rt.history or {}).get("week") or {}).get("total_kwh"),
                "month_total_kwh": ((self._rt.history or {}).get("month") or {}).get("total_kwh"), "currency": self._rt.currency() if self._rt.currency else None}


class NilmBaseSensor(_NilmBase):
    """What is always on: the lowest ten-minute level of the house today, without measured devices."""

    def __init__(self, coordinator, entry, runtime, device_info_data):
        super().__init__(coordinator, entry, runtime, device_info_data)
        self._attr_name = "Cozify HAN Always On Power"
        self._attr_unique_id = f"{entry.entry_id}_nilm_base"
        self._attr_icon = "mdi:power-sleep"
        self._attr_native_unit_of_measurement = "W"
        self._attr_device_class = SensorDeviceClass.POWER

    @property
    def native_value(self):
        return self._rt.base_today()[0]

    @property
    def extra_state_attributes(self):
        hist = self._rt.history or {}
        return {"energy_today_kwh": self._rt.today()["base_kwh"],
                "energy_week_kwh": (hist.get("week") or {}).get("base_kwh"),
                "energy_month_kwh": (hist.get("month") or {}).get("base_kwh")}


class NilmStatusSensor(_NilmBase):
    """What appliance learning is doing: followed devices, metered devices, hints."""

    is_status = True
    _unrecorded_attributes = frozenset({"cycles", "followed", "metered", "subtracted_w", "hints",
                                        "named_appliances", "model_loaded", "last_history",
                                        "history_running"})

    def __init__(self, coordinator, entry, runtime, device_info_data):
        super().__init__(coordinator, entry, runtime, device_info_data)
        self._attr_name = "Cozify HAN Appliance Learning Status"
        self._attr_unique_id = f"{entry.entry_id}_nilm_status"
        self._attr_icon = "mdi:brain"
        self._attr_native_unit_of_measurement = "devices"
        self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self):
        return sum((self._rt.stats.get("followed") or {}).values())

    @property
    def extra_state_attributes(self):
        return {k: v for k, v in self._rt.stats.items() if k != "unknown_events"}


class CozifyDataSourceSensor(CozifyBaseEntity, SensorEntity):
    """Where the readings come from right now: the live stream (sse) or polling."""

    _attr_should_poll = False
    # these change with every stream message; keep them out of the recorder
    _unrecorded_attributes = frozenset({"stream_messages", "last_stream_message", "reconnects"})

    def __init__(self, coordinator, entry, stream, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._stream = stream
        self._attr_name = "Cozify HAN Data Source"
        self._attr_unique_id = f"{entry.entry_id}_data_source"
        self._attr_icon = "mdi:access-point-network"
        self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_device_class = SensorDeviceClass.ENUM
        self._attr_options = ["sse", "polling"]

    @property
    def native_value(self):
        return "sse" if self._stream.active else "polling"

    @property
    def extra_state_attributes(self):
        last = self._stream.last_message
        return {
            "stream_status": self._stream.status,
            "stream_messages": self._stream.messages,
            "last_stream_message": dt_util.utc_from_timestamp(last).isoformat() if last else None,
            "last_error": self._stream.last_error,
            "reconnects": self._stream.reconnects,
        }

