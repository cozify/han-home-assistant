"""The fuse and effect tariff alarms as entities: two problem sensors and two settings, plus the event
`cozify_han_alarm` on every change of level. The logic is in alarms.py."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .alarms import EVENT, Alarms
from .const import DOMAIN
from .entity import CozifyBaseEntity


class AlarmRuntime:
    """One per HAN: reads every update of the meter, keeps the levels, fires the events, saves the month's peak."""

    def __init__(self, hass, entry, coordinator) -> None:
        self.hass, self.entry, self.coordinator = hass, entry, coordinator
        self.alarms = Alarms()
        self._store = Store(hass, 1, f"{DOMAIN}_alarms_{entry.entry_id}")
        self.entities: list = []

    async def async_start(self) -> None:
        self.alarms.load(await self._store.async_load())
        self.entry.async_on_unload(self.coordinator.async_add_listener(self._on_update))
        self.entry.async_on_unload(self._save)

    def _save(self) -> None:
        self._store.async_delay_save(self.alarms.dump, 30)

    def _on_update(self) -> None:
        data = self.coordinator.data or {}
        rt = data.get("realtime") or {}
        stamp = rt.get("ts")
        if stamp is not None and stamp == self.alarms.last_reading:      # the same reading handed out again: not counted twice
            return
        try:
            now = dt_util.now()
            currents = [float(x) for x in (rt.get("i") or [])[:3] if x is not None]
            fuse = ((data.get("config") or {}).get("m") or {}).get("f")
            pi = rt.get("pi") or []
            import_w = float(pi[0]) if pi else None
            before = (self.alarms.peak_w, self.alarms.month)
            self.alarms.update(now.timestamp(), now.strftime("%Y-%m"), now.hour, now.minute + now.second / 60.0,
                               currents, float(fuse) if fuse else None, import_w)
        except (TypeError, ValueError):
            return
        self.alarms.last_reading = stamp
        for alarm, level, extra in self.alarms.pop_changes():
            self.hass.bus.async_fire(EVENT, {"entry_id": self.entry.entry_id, "alarm": alarm, "level": level, **extra})
        if (self.alarms.peak_w, self.alarms.month) != before:
            self._save()
        for entity in list(self.entities):
            entity.async_write_ha_state()

    def set_option(self, key: str, value: float) -> None:
        setattr(self.alarms, key, value)
        self._save()
        for entity in list(self.entities):
            entity.async_write_ha_state()


async def async_alarm_runtime(hass, entry, coordinator) -> AlarmRuntime:
    store = hass.data.setdefault(DOMAIN, {})
    runtime = store.get(f"alarms_{entry.entry_id}")
    if runtime is None:
        runtime = store[f"alarms_{entry.entry_id}"] = AlarmRuntime(hass, entry, coordinator)
        await runtime.async_start()
    return runtime


class _Base(CozifyBaseEntity):
    _attr_should_poll = False

    def __init__(self, coordinator, entry, info, runtime: AlarmRuntime, key: str, name: str, icon: str) -> None:
        super().__init__(coordinator, entry, info)
        self._rt = runtime
        self._attr_name = f"Cozify HAN {name}"
        self._attr_unique_id = f"{entry.entry_id}_alarm_{key}"
        self._attr_icon = icon

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._rt.entities.append(self)

    async def async_will_remove_from_hass(self) -> None:
        if self in self._rt.entities:
            self._rt.entities.remove(self)
        await super().async_will_remove_from_hass()

    def _handle_coordinator_update(self) -> None:
        """The runtime writes the state after it has read the update."""


class FuseAlarm(_Base, BinarySensorEntity):
    """On from the warning level: a phase carries more than the set share of the main fuse."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, entry, info, runtime) -> None:
        super().__init__(coordinator, entry, info, runtime, "fuse", "Fuse Overload", "mdi:fuse-alert")

    @property
    def is_on(self) -> bool:
        return self._rt.alarms.fuse_level != "ok"

    @property
    def extra_state_attributes(self) -> dict:
        a = self._rt.alarms
        return {"level": a.fuse_level, "phase_a": round(a.phase_a, 1), "fuse_a": a.fuse_a,
                "percent": round(a.fuse_ratio * 100), "warning_at_percent": a.warn_pct}


class EffectAlarm(_Base, BinarySensorEntity):
    """On from the warning level: the average power of the last quarter hours in a row is heading for the limit."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, entry, info, runtime) -> None:
        super().__init__(coordinator, entry, info, runtime, "effect", "Effect Tariff Alarm", "mdi:chart-bell-curve-cumulative")

    @property
    def is_on(self) -> bool:
        return self._rt.alarms.effect_level != "ok"

    @property
    def extra_state_attributes(self) -> dict:
        a = self._rt.alarms
        return {"level": a.effect_level, "window_average_w": round(a.window_avg_w), "periods": int(a.periods), "projected_w": round(a.projected_w),
                "limit_w": round(a.limit_w), "month_peak_w": round(a.peak_w), "own_limit": a.effect_limit_w > 0,
                "warning_at_percent": a.warn_pct}


class AlarmNumber(_Base, NumberEntity):
    """A setting of the alarms. Kept in the integration's own storage: changing it reloads nothing."""

    _attr_entity_registry_visible_default = False     # edited on the dashboard's Settings tab, not in the device view
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, entry, info, runtime, key, name, icon, low, high, step, unit, scale=1.0) -> None:
        super().__init__(coordinator, entry, info, runtime, f"set_{key}", name, icon)
        self._key, self._scale = key, scale
        self._attr_native_min_value, self._attr_native_max_value, self._attr_native_step = low, high, step
        self._attr_native_unit_of_measurement = unit
        self._attr_unique_id = f"{entry.entry_id}_setting_alarm_{key}"

    @property
    def native_value(self) -> float:
        return round(getattr(self._rt.alarms, self._key) / self._scale, 2)

    async def async_set_native_value(self, value: float) -> None:
        self._rt.set_option(self._key, float(value) * self._scale)


def alarm_entities(coordinator, entry, info, runtime):
    return [FuseAlarm(coordinator, entry, info, runtime), EffectAlarm(coordinator, entry, info, runtime)]


def alarm_numbers(coordinator, entry, info, runtime):
    return [AlarmNumber(coordinator, entry, info, runtime, "warn_pct", "Alarm Warning Level", "mdi:alert-outline", 50, 99, 1, "%"),
            AlarmNumber(coordinator, entry, info, runtime, "effect_limit_w", "Effect Tariff Limit", "mdi:gauge", 0, 50, 0.1, "kW", 1000.0),
            AlarmNumber(coordinator, entry, info, runtime, "periods", "Effect Tariff Periods", "mdi:timer-sand", 1, 8, 1, "x 15 min")]
