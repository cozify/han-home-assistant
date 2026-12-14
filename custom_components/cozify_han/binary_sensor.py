"""One entity per appliance: named by the user, measured by a device or recognised often (opt-in).

binary_sensor.cozify_han_<name> is on while the appliance runs. Loads that
pulse (a sauna or a heater switching every minute) stay on between pulses for
HOLD_S. Attributes: power of the latest cycle, its start and end, energy today.
"""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import DOMAIN
from .entity import CozifyBaseEntity

# The coordinator fetches the data, so updates need no limit
PARALLEL_UPDATES = 0

ICONS = {
    "heating": "mdi:fire",
    "sauna": "mdi:fire",
    "kitchen": "mdi:stove",
    "laundry": "mdi:washing-machine",
    "cooling": "mdi:fridge",
    "water": "mdi:water-boiler",
    "ev": "mdi:car-electric",
}


async def async_setup_entry(hass, entry, async_add_entities):
    han = entry.runtime_data
    rt, coordinator, device_info = han.nilm, han.coordinator, han.device_info
    from .price_entities import CheapNowBinarySensor, runtime_for
    async_add_entities([CheapNowBinarySensor(coordinator, entry, runtime_for(hass, entry, coordinator), device_info)])
    from .alarm_entities import alarm_entities, async_alarm_runtime
    async_add_entities(alarm_entities(coordinator, entry, device_info, await async_alarm_runtime(hass, entry, coordinator)))
    if rt is None:
        return
    added: set[str] = set()

    def add_new() -> None:
        new = [n for n in rt.appliances() if n not in added]
        if not new:
            return
        added.update(new)
        async_add_entities(CozifyApplianceSensor(coordinator, entry, rt, name, device_info) for name in new)

    rt.on_new_appliance = add_new
    add_new()


class CozifyApplianceSensor(CozifyBaseEntity, BinarySensorEntity):
    """A named appliance: on while it runs."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    # these change with every reading; keep them out of the recorder
    _unrecorded_attributes = frozenset({"power_w", "last_power_w", "energy_today_kwh", "energy_week_kwh",
                                        "energy_month_kwh", "cost_today", "runs_today", "last_run_kwh"})

    def __init__(self, coordinator, entry, runtime, name: str, device_info_data):
        super().__init__(coordinator, entry, device_info_data)
        self._rt = runtime
        self._name = name
        slug = slugify(name)
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_appliance_{slug}"
        self.entity_id = f"binary_sensor.{DOMAIN}_{slug}"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._rt.listeners.append(self)

    async def async_will_remove_from_hass(self) -> None:
        if self in self._rt.listeners:
            self._rt.listeners.remove(self)
        await super().async_will_remove_from_hass()

    @property
    def icon(self) -> str:
        category = (self._rt.appliances().get(self._name) or "").lower()
        return ICONS.get(category, "mdi:power-plug")

    @property
    def available(self) -> bool:
        return super().available and self._name in self._rt.appliances()

    @property
    def is_on(self) -> bool:
        return self._rt.running(self._name)

    @property
    def extra_state_attributes(self):
        last = self._rt.seen.get(self._name) or {}
        ts = lambda v: dt_util.utc_from_timestamp(v).isoformat() if v else None  # noqa: E731
        return {
            "category": self._rt.appliances().get(self._name),
            "last_power_w": last.get("power_w"),
            "last_start": ts(last.get("start")),
            "last_end": ts(last.get("end")),
            "energy_today_kwh": self._rt.energy_kwh(self._name),
            "energy_week_kwh": self._rt.period_kwh("week", self._name),
            "energy_month_kwh": self._rt.period_kwh("month", self._name),
            "cost_today": self._rt.cost_of(self._name),
            "appliance": self._name,
            "source": self._rt.source(self._name),
            "runs_today": (self._rt.runs.get(self._name) or {}).get("count", 0),
            "last_run_start": ts((self._rt.runs.get(self._name) or {}).get("start")),
            "last_run_end": ts((self._rt.runs.get(self._name) or {}).get("end")),
            "last_run_kwh": round((self._rt.runs.get(self._name) or {}).get("wh", 0.0) / 1000.0, 2),
            "power_w": self._rt.power_now(self._name),
            "currency": self._rt.currency() if self._rt.currency else None,
        }
