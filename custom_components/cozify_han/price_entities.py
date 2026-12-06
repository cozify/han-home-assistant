"""Entities for what the electricity really costs (see pricing.py).

  sensor  Total Electricity Price          HAN price + margin + transfer + tax (c/kWh)
  sensor  Total Electricity Price Per kWh  the same in EUR/kWh, for the Energy dashboard
  sensor  Current Tariff                   day / night / winter day / other time (not for a flat transfer price)
  sensor  Electricity Cost Today / This Month
  sensor  Cheapest Period Start            start of the cheapest run of N hours still to come
  binary  Cheap Electricity Now            on during the N cheapest hours of the day
"""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .pricing import FLAT, TARIFF_STATES, CostMeter, Pricing, cheap_now, cheapest_period, price_at
from .sensor import MINOR_UNITS, CozifyBaseEntity


class PriceRuntime:
    """The price right now and the cost so far, for one meter."""

    def __init__(self, coordinator, pricing: Pricing) -> None:
        self.coordinator = coordinator
        self.pricing = pricing
        self.day = CostMeter("day")
        self.month = CostMeter("month")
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
        return self._han.get("currency") or "EUR"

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
        src = (len(raw), tuple(raw[0]) if raw else None, tuple(raw[-1]) if raw else None, self.spot)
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
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator, entry, price, info, meter: CostMeter, key: str, name: str) -> None:
        super().__init__(coordinator, entry, price, info, key, name, "mdi:cash-register")
        self._meter = meter

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:     # once per start: the sum so far, and the meter reading it was made at
            a = last.attributes
            self._meter.restore(a.get("period"), a.get("energy_cost"), a.get("energy_kwh"), a.get("meter_kwh"))
            self._price.update()

    @property
    def _fees(self) -> float:
        return self._price.pricing.fees_so_far(dt_util.now()) if self._meter.period == "month" else 0.0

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
                 "energy_cost": round(self._meter.cost, 4), "meter_kwh": self._meter.last_kwh}
        if self._meter.period == "month":
            attrs["fixed_fees"] = self._fees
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
