"""Entities for what the electricity really costs (see pricing.py).

  sensor  Total Electricity Price          HAN price + margin + transfer + tax (c/kWh)
  sensor  Total Electricity Price Per kWh  the same in EUR/kWh, for the Energy dashboard
  sensor  Current Tariff                   day / night / winter day / other time (not for a flat transfer price)
  sensor  Electricity Cost Today / This Month
  sensor  Cheapest Period Start            start of the cheapest run of N hours still to come
  binary  Cheap Electricity Now            on during the N cheapest hours of the day
"""
from __future__ import annotations

import re

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

import logging

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
from .pricing import FLAT, TARIFF_STATES, CostMeter, Pricing, RollingMeter, cheap_now, cheapest_period, price_at
from .entity import CozifyBaseEntity
from .sensor import MINOR_UNITS


class PriceRuntime:
    """The price right now and the cost so far, for one meter."""

    def __init__(self, coordinator, pricing: Pricing) -> None:
        self.coordinator = coordinator
        self.pricing = pricing
        self.day = CostMeter("day")
        self.month = CostMeter("month")
        self.year = CostMeter("year")
        self.rolling = RollingMeter()
        self._slots_src = None
        self._slots: list[list] = []

    # --- what the HAN reports ---------------------------------------------
    @property
    def _han(self) -> dict:
        prices = (self.coordinator.data or {}).get("prices")
        return prices if isinstance(prices, dict) else {}

    @property
    def spot(self) -> bool:
        return ((self.coordinator.data or {}).get("config") or {}).get("s") is True

    @property
    def currency(self) -> str:
        cur = self._han.get("currency")
        # it ends up in dashboard HTML and templates: only a plain code (EUR, SEK, NOK, DKK ...)
        return cur if isinstance(cur, str) and re.fullmatch(r"[A-Z]{3}", cur) else "EUR"

    @property
    def minor_unit(self) -> str:
        return f"{MINOR_UNITS.get(self.currency, f'{self.currency}/100')}/kWh"

    def energy_price(self) -> float | None:
        price = self._han.get("price")
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            return None
        return float(price)

    # --- with margin, transfer and tax ---------------------------------------
    def parts(self) -> dict | None:
        price = self.energy_price()
        if price is None:
            return None
        return self.pricing.parts(price, dt_util.now(), self.spot)

    def total(self) -> float | None:
        parts = self.parts()
        return parts["total"] if parts else None

    def slots(self) -> list[list]:
        """All known price slots as total prices; recalculated only when the HAN's list changes."""
        raw = self._han.get("prices") or []
        src = (tuple(tuple(item) if isinstance(item, (list, tuple)) else item for item in raw), self.spot)
        if src != self._slots_src:
            self._slots = self.pricing.total_slots(raw, dt_util.get_default_time_zone(), self.spot)
            self._slots_src = src
        return self._slots

    def price_at(self, timestamp: float) -> float | None:
        """Total price (c/kWh) at a time today; the price now when that slot is not known."""
        found = price_at(self.slots(), timestamp * 1000)
        return found if found is not None else self.total()

    # --- cost ---------------------------------------------------------------
    @callback
    def update(self) -> None:
        realtime = (self.coordinator.data or {}).get("realtime") or {}
        try:
            meter = float(realtime["ic"])
        except (KeyError, TypeError, ValueError):
            meter = None
        now, price = dt_util.now(), self.total()
        self.day.update(now, meter, price)
        self.month.update(now, meter, price)
        self.year.update(now, meter, price)
        # The year is at least this month: a year sum that began today takes over what the month has.
        if self.year.key and self.month.key and self.month.key.startswith(self.year.key) and self.year.energy < self.month.energy:
            self.year.energy, self.year.cost = self.month.energy, self.month.cost
            self.year.since = self.month.since or self.month.start(now).date().isoformat()
        self.rolling.update(now, meter, price)


def runtime_for(hass, entry, coordinator) -> PriceRuntime:
    data = hass.data.setdefault(DOMAIN, {})
    key = f"price_{entry.entry_id}"
    if key not in data or data[key].coordinator is not coordinator:
        data[key] = PriceRuntime(coordinator, Pricing.from_options(entry.options))
    return data[key]


def price_sensors(coordinator, entry, price: PriceRuntime, info) -> list:
    sensors = [
        TotalPriceSensor(coordinator, entry, price, info),
        PricePerKwhSensor(coordinator, entry, price, info),
        CostSensor(coordinator, entry, price, info, price.day, "cost_today", "Electricity Cost Today"),
        CostSensor(coordinator, entry, price, info, price.month, "cost_month", "Electricity Cost This Month"),
        CostSensor(coordinator, entry, price, info, price.year, "cost_year", "Electricity Cost This Year"),
        RollingSensor(coordinator, entry, price, info, 24, True, "cost_24h", "Electricity Cost 24h"),
        RollingSensor(coordinator, entry, price, info, 168, True, "cost_7d", "Electricity Cost 7d"),
        EnergySensor(coordinator, entry, price, info, price.day, "kwh_today", "Electricity Used Today"),
        RollingSensor(coordinator, entry, price, info, 24, False, "kwh_24h", "Consumption 24h"),
        RollingSensor(coordinator, entry, price, info, 168, False, "kwh_7d", "Consumption 7d"),
        EnergySensor(coordinator, entry, price, info, price.month, "kwh_month", "Consumption This Month"),
        EnergySensor(coordinator, entry, price, info, price.year, "kwh_year", "Consumption This Year"),
        CheapestPeriodSensor(coordinator, entry, price, info),
    ]
    if price.pricing.transfer_type != FLAT:
        sensors.append(CurrentTariffSensor(coordinator, entry, price, info))
    return sensors


class _PriceEntity(CozifyBaseEntity):
    def __init__(self, coordinator, entry, price: PriceRuntime, info, key: str, name: str, icon: str) -> None:
        super().__init__(coordinator, entry, info)
        self._price = price
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_icon = icon


class TotalPriceSensor(_PriceEntity, SensorEntity):
    """What a kWh costs right now, everything included."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = frozenset({"prices"})

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "price_total", "Total Electricity Price", "mdi:cash-multiple")

    @property
    def native_unit_of_measurement(self) -> str:
        return self._price.minor_unit

    @property
    def native_value(self):
        return self._price.total()

    @property
    def extra_state_attributes(self):
        p = self._price.pricing
        parts = self._price.parts() or {}
        return {
            "energy": parts.get("energy"), "margin": parts.get("margin"),
            "transfer": parts.get("transfer"), "tax": parts.get("tax"),
            "tariff": p.tariff(dt_util.now()), "spot_pricing": self._price.spot,
            "currency": self._price.currency, "configured": p.configured,
            "price_low": p.price_low, "price_high": p.price_high,
            "prices": self._price.slots(),
        }


class PricePerKwhSensor(_PriceEntity, SensorEntity):
    """The total price in the main currency unit: pick this as the price in the Energy dashboard."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 4

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "price_total_main", "Total Electricity Price Per kWh",
                         "mdi:cash")

    @property
    def native_unit_of_measurement(self) -> str:
        return f"{self._price.currency}/kWh"

    @property
    def native_value(self):
        total = self._price.total()
        return None if total is None else round(total / 100.0, 6)


class CurrentTariffSensor(_PriceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = TARIFF_STATES
    _attr_translation_key = "tariff"

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "tariff", "Current Tariff", "mdi:clock-time-eight-outline")

    @property
    def native_value(self) -> str:
        return self._price.pricing.tariff(dt_util.now())

    @property
    def extra_state_attributes(self):
        return {"transfer_price": self._price.pricing.transfer(dt_util.now())}


class CostSensor(_PriceEntity, RestoreEntity, SensorEntity):
    """Cost since the start of the day or the month; survives restarts."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _unrecorded_attributes = frozenset({"energy_kwh", "energy_cost", "meter_kwh"})   # change with every reading
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator, entry, price, info, meter: CostMeter, key: str, name: str) -> None:
        super().__init__(coordinator, entry, price, info, key, name, "mdi:cash-register")
        self._meter = meter

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:     # once per start: the sum so far, and the meter reading it was made at
            a = last.attributes
            self._meter.restore(a.get("period"), a.get("energy_cost"), a.get("energy_kwh"), a.get("meter_kwh"),
                                a.get("since"))
            self._price.update()

    @property
    def _fees(self) -> float:
        now, pricing = dt_util.now(), self._price.pricing
        if self._meter.period == "month":
            return pricing.fees_so_far(now)
        if self._meter.period == "year":
            # whole months since the adding up began this year, and this month so far
            first = int((self._meter.since or now.date().isoformat())[5:7]) if (self._meter.since or "")[:4] == str(now.year) else now.month
            return round(pricing.fees_month * max(0, now.month - first) + pricing.fees_so_far(now), 4)
        return 0.0

    @property
    def native_unit_of_measurement(self) -> str:
        return self._price.currency

    @property
    def native_value(self):
        if self._meter.key is None:
            return None
        return round(self._meter.cost + self._fees, 4)

    @property
    def last_reset(self):
        return self._meter.start(dt_util.now())

    @property
    def extra_state_attributes(self):
        attrs = {"period": self._meter.key, "energy_kwh": round(self._meter.energy, 3),
                 "energy_cost": round(self._meter.cost, 4), "meter_kwh": self._meter.last_kwh,
                 "since": self._meter.since}
        if self._meter.period in ("month", "year"):
            attrs["fixed_fees"] = self._fees
        if self._meter.period == "year":
            attrs["partial"] = bool(self._meter.since and self._meter.since[5:] != "01-01")
        return attrs


class EnergySensor(_PriceEntity, SensorEntity):
    """Electricity used since the start of the day, the month or the year (the same sum the cost is made from)."""

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = "kWh"
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator, entry, price, info, meter: CostMeter, key: str, name: str) -> None:
        super().__init__(coordinator, entry, price, info, key, name, "mdi:lightning-bolt")
        self._meter = meter

    @property
    def native_value(self):
        return None if self._meter.key is None else round(self._meter.energy, 3)

    @property
    def last_reset(self):
        return self._meter.start(dt_util.now())

    @property
    def extra_state_attributes(self):
        attrs = {"since": self._meter.since}
        if self._meter.period == "year":
            attrs["partial"] = bool(self._meter.since and self._meter.since[5:] != "01-01")
        return attrs


class RollingSensor(_PriceEntity, RestoreEntity, SensorEntity):
    """Cost or energy over the last 24 hours or 7 days. `partial` is true until there is history for all of it."""

    _attr_state_class = SensorStateClass.TOTAL
    _unrecorded_attributes = frozenset({"hours", "meter_kwh", "began"})

    def __init__(self, coordinator, entry, price, info, hours: int, cost: bool, key: str, name: str) -> None:
        super().__init__(coordinator, entry, price, info, key, name, "mdi:cash-clock" if cost else "mdi:lightning-bolt")
        self._hours, self._cost = hours, cost
        self._attr_device_class = SensorDeviceClass.MONETARY if cost else SensorDeviceClass.ENERGY
        self._attr_suggested_display_precision = 2 if cost else 1
        self._keeps = key == "cost_7d"            # one sensor keeps the hours over a restart

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if not self._keeps:
            return
        last = await self.async_get_last_state()
        if last is not None and not self._price.rolling.hours:
            a = last.attributes
            self._price.rolling.restore(a.get("hours"), a.get("meter_kwh"), a.get("began"))
            self._price.update()
        self.hass.async_create_task(self._async_seed())

    async def _async_seed(self) -> None:
        """Fill the hours before we began from the recorder: energy per hour times the price of that hour."""
        from functools import partial
        from homeassistant.helpers import entity_registry as er
        roll, now = self._price.rolling, dt_util.utcnow()
        if "recorder" not in self.hass.config.components or (roll.began and roll.began <= now.timestamp() - 167 * 3600):
            return
        reg = er.async_get(self.hass)
        energy = reg.async_get_entity_id("sensor", DOMAIN, f"{self._entry.entry_id}_ic")
        price = reg.async_get_entity_id("sensor", DOMAIN, f"{self._entry.entry_id}_price_total")
        if not energy or not price:
            return
        try:
            from datetime import timedelta
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period
            since = now - timedelta(days=7, hours=1)
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, since, None, {energy, price}, "hour", None, {"change", "mean"}))
        except Exception as err:  # noqa: BLE001 - history is a bonus; the sums still count from now
            _LOGGER.debug("No history for the last days: %s", err)
            return
        prices = {float(r["start"]): float(r["mean"]) for r in (got or {}).get(price, []) if r.get("mean") is not None}
        rows = [(float(r["start"]), float(r["change"]), prices.get(float(r["start"])))
                for r in (got or {}).get(energy, []) if r.get("change") is not None]
        if roll.seed(rows):
            self.async_write_ha_state()

    @property
    def native_unit_of_measurement(self) -> str:
        return self._price.currency if self._cost else "kWh"

    @property
    def native_value(self):
        kwh, cost, _ = self._price.rolling.window(dt_util.now(), self._hours)
        return round(cost, 4) if self._cost else round(kwh, 3)

    @property
    def extra_state_attributes(self):
        roll = self._price.rolling
        now = dt_util.now()
        partial = roll.window(now, self._hours)[2]
        if self._cost and not roll.cost_known(now, self._hours):
            partial = True          # hours filled from history without a recorded price
        attrs = {"partial": partial}
        if self._keeps:
            attrs.update({"hours": roll.dump(), "meter_kwh": roll.last_kwh, "began": roll.began})
        return attrs


class CheapestPeriodSensor(_PriceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "cheapest_period_start", "Cheapest Period Start",
                         "mdi:clock-star-four-points-outline")

    def _best(self):
        return cheapest_period(self._price.slots(), dt_util.now(), self._price.pricing.cheap_hours)

    @property
    def native_value(self):
        best = self._best()
        return best[0] if best else None

    @property
    def extra_state_attributes(self):
        best = self._best()
        return {"hours": self._price.pricing.cheap_hours, "average_price": best[1] if best else None}


class CheapNowBinarySensor(_PriceEntity, BinarySensorEntity):
    """On during the cheapest hours of the day, by the total price."""

    def __init__(self, coordinator, entry, price, info) -> None:
        super().__init__(coordinator, entry, price, info, "cheap_now", "Cheap Electricity Now", "mdi:piggy-bank-outline")

    @property
    def is_on(self) -> bool | None:
        return cheap_now(self._price.slots(), dt_util.now(), self._price.pricing.cheap_hours)

    @property
    def extra_state_attributes(self):
        return {"hours": self._price.pricing.cheap_hours}
