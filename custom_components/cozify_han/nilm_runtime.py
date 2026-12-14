"""Home Assistant glue for the appliance learning engine (opt-in, local only)."""
from __future__ import annotations

import re

import logging
import os
import time
from collections import Counter
from datetime import datetime, timedelta
from functools import partial

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util, slugify

from .const import DOMAIN
from .nilm import Library, Model, NilmEngine, Store
from .nilm.categories import guess_category
from .naming import KIND_TYPE, TYPE_KIND, category_of_type, guess_type
from .nilm.engine import BIG_W
from . import describe, household
from .nilm.history import context_changes, context_state, on_spans, resample, to_float
from .nilm import series as series_mod
from .nilm.meters import LATE_WINDOW_S, MATCH_WINDOW_S, Meters, TrendTracker, cycle_bucket
from .nilm.signatures import name_fits
from .nilm.store import signature_id

_LOGGER = logging.getLogger(__name__)

EVENT_UNKNOWN = f"{DOMAIN}_unknown_appliance"
EVENT_DETECTED = f"{DOMAIN}_appliance_detected"
CHARGING_STATES = {"charging", "on", "true"}
PROGRAM_HOLD_S = 1200   # the steps of a wash or dish program this close together are one run
PROGRAM_WORDS = re.compile(r"disk|dish|astianpesu|tvätt|wash|pesukone|tork|dryer|kuivaus", re.I)
RHYTHM_S = 1800         # an appliance that ran this recently is believed sooner when it starts again
HOLD_S = 300   # a named appliance counts as running this long after its last cycle
# Sensors that are not real devices of their own (estimates, sums, this meter itself)
EXCLUDED_PLATFORMS = {
    "powercalc", "template", "integration", "utility_meter", "statistics", "min_max",
    "derivative", "filter", "group", "cozify_han", DOMAIN,
    # the computer's own sensors (a CPU warming up is not an appliance)
    "systemmonitor", "glances", "hassio", "netdata", "proxmoxve", "rpi_power",
}
# Other integrations showing a Cozify HAN (this one or another) are meters, not loads.
HAN_DEVICE = re.compile(r"cozify[\s_-]*han", re.IGNORECASE)
# Power a charger offers or a device exports is not what it draws.
PHASE_SENSOR = re.compile(r"(phase_?[abc123]|_l[123])(_|$)", re.I)
NOT_DRAWN = re.compile(r"_(offered|export|active_export)(_|$)")
HINT_DOMAINS = {"switch", "fan", "water_heater", "climate"}
MAX_AUTO_ENTITIES = 400
APPLIANCE_WORDS = re.compile(r"fridge|freezer|kyl|frys|jääkaappi|jaakaappi|pakastin|sauna|bastu|boiler|varmvatten", re.I)
_SENSOR_WORDS = re.compile(r"[\s_-]*(temperature|temperatur|lämpötila|ruuvi|sensor|anturi)$", re.I)


def _model(dev) -> str | None:
    """A device's model; a child device has none (and asking it is deprecated)."""
    return None if type(dev).__name__ == "ChildDeviceEntry" else getattr(dev, "model", None)


def _clean_sensor_name(name: str) -> str:
    """'Kitchen Fridge Ruuvi Temperature' -> 'Kitchen Fridge'."""
    prev = None
    while prev != name:
        prev, name = name, _SENSOR_WORDS.sub("", name).strip()
    return name or prev


def _timestamp(value) -> float | None:
    """A time from the recorder: a datetime, an ISO string or seconds."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        value = dt_util.parse_datetime(value)
    return value.timestamp() if value is not None else None


AUTO_APPLIANCE_N = 5    # a name given automatically becomes an appliance after this many cycles in 30 days
# Integrations of fixed EV chargers, and of cars (whose own sensor also shows charging elsewhere).
CHARGER_PLATFORMS = {"wallbox", "ocpp", "easee", "zaptec", "go_echarger", "goecharger", "tesla_wall_connector",
                     "ohme", "myenergi", "evse_load_balancer", "openevse", "keba", "alfen_wallbox", "peblar",
                     "charge_amps", "chargeamps", "garo", "webasto_unite", "v2c", "elli", "nrgkick"}
VEHICLE_PLATFORMS = {"polestar", "polestar_api", "tesla_fleet", "teslemetry", "tessie", "tesla_custom",
                     "volkswagen_we_connect_id", "volkswagencarnet", "cupra_we_connect", "myskoda", "audiconnect",
                     "bmw_connected_drive", "mercedesme", "mbapi2020", "kia_uvo", "hyundai_kia_connect",
                     "renault", "nissan_leaf", "volvo", "volvooncall", "ford", "fordpass", "toyota", "jlrincontrol",
                     "smart", "byd", "mg_saic", "porsche", "zeekr"}
SAUNA_WORDS = re.compile(r"sauna|bastu|kiuas", re.I)
METER_SLOW_S = 60.0     # a plug reports within this time; shorter cycles it may miss
SAME_HITS = 2           # a plug and a named appliance switching together this often: ask if they are one
SAUNA_WARM_C = 40.0     # a sauna heater that pulses is in a warm sauna (a sensor low on the wall shows 50)
SAUNA_RISE_C = 1.5      # or in one getting warmer (in the last 15 minutes)
SINGLE = {"sauna", "ev"}   # a recognised guess of these is not shown next to your own appliance of the same kind
_SERIAL = re.compile(r",?\s*(SN|S/N|serial)\s*[:#]?\s*\w+$", re.I)
EDIT_OPEN_S = 300       # the details of a picked appliance close after this long
COOL_WORDS = re.compile(r"fridge|freezer|kylskåp|kyl/frys|\bkyl(en)?\b|\bfrys(en)?\b|frysbox|jääkaappi|jaakaappi|pakastin", re.I)
THERMAL_EVERY_S = 600   # how often the temperature series of fridges and freezers are read again
CHOICES = 3             # one-tap names offered for an unknown event
LIST_MIN_W = 300            # unknown events smaller than this are counted, not listed for naming
NAME_SUFFIXES = (" charging power", " power", " effekt", " teho", " current power")

def _now() -> float:
    return time.time()


SERVICE_LABEL = vol.Schema({
    vol.Required("cycle_id"): vol.Coerce(int),
    vol.Required("name"): str,
    vol.Optional("category", default="other"): str,
})
SERVICE_IGNORE = vol.Schema({vol.Required("cycle_id"): vol.Coerce(int)})
SERVICE_HISTORY = vol.Schema({
    vol.Optional("days", default=7): vol.All(vol.Coerce(int), vol.Range(min=1, max=30)),
    vol.Optional("entry_id"): cv.string,
    vol.Optional("phase_entities"): vol.All(cv.entity_ids, vol.Length(min=3, max=3)),
})


SERVICE_EXPORT = vol.Schema({
    vol.Optional("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=3650)),
    vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
    vol.Optional("limit", default=500): vol.All(vol.Coerce(int), vol.Range(min=1, max=2000)),
})


class NilmRuntime:
    """Owns the engine for one config entry."""

    def __init__(self, hass: HomeAssistant, entry, store: Store, model: Model | None = None):
        self.hass = hass
        self.entry = entry
        self.store = store
        self._mask_open: dict[str, float] = {}
        self._mask_spans: list[tuple[float, float]] = []
        library = Library.load_seed(hass.config.language)
        store.translate_labels(library.other_names)
        self.engine = NilmEngine(store, library=library, mask_pred=self._masked, model=model)
        self.patterns: dict[str, dict] = {}
        self.thermal_note = "not run yet"
        self.thermal: dict[str, dict] = {}          # appliances seen in their own temperature: name -> state
        self.series: dict[str, dict] = store.load_series()   # kind of run -> the temperature that follows it
        self._rejected: set[str] = set()
        self._apply_rejected()
        self.runs: dict[str, dict] = {}
        self.history: dict = {}
        self.editing: dict = self._blank_edit()
        self._edit_timer = None
        # Metered devices (EV chargers, plugs) and temperature trends (1.6.0)
        self.meters = Meters(on_learned=self._save_meter)
        self.meters.price_at = lambda ts: self.price_at(ts) if self.price_at else None
        self._device_name: dict[str, str] = {}
        self.meters.known_twins = store.load_twins()
        self.meters.on_twin = self._on_twin
        self._meter_sums = store.load_meters()
        self._daily = store.load_daily(dt_util.now().date().isoformat())   # metered energy so far today
        self._counters: dict[str, str] = {}         # power sensor -> the same device's energy counter
        self._counter_base: dict[str, float] = {}   # its reading (kWh) at midnight
        self._peaks = store.load_peaks()            # highest power each measured device has shown
        base = self._daily.pop("__base__", None)
        if base:
            self.meters.base_w = base[0]
        self._auto_names: dict[str, str] = {}      # automatically recognised appliances: name -> category
        self._alias: dict[str, str] = {}           # recognised name -> the user's own appliance of that kind
        self.total_today = None                    # set by the sensor platform: kWh imported today
        self.price_for = None                      # set by the sensor platform: total price from an energy price
        self.trends = TrendTracker()
        self._names: dict[str, str] = {}
        self._kind: dict[str, str] = {}
        self.engine.namer = self._namer
        self._meter_names: dict[str, str] = store.meter_names()
        self.period_rows: dict[str, dict] = {}
        self._same: dict[tuple[str, str], int] = {}
        self._ready = False
        self.engine.judge = self._judge
        self.engine.library.skip = household.absent_seeds(entry.options)
        self.engine.library.wrong = store.wrong_pairs()
        self.engine.library.add_models(entry.options.get(household.MODELS))     # models the household named
        describe.apply(self.engine.library, entry.options.get(describe.DESCRIBED))  # what the user described
        self.engine.local_hour = lambda ts: dt_util.as_local(dt_util.utc_from_timestamp(ts)).hour
        self.engine.hint_name = lambda e: self._names.get(e, e)
        self.engine.trusted_hints = set(entry.options.get("appliance_context_entities") or [])
        # name earlier unknown cycles that match the user's own signatures
        self.engine.reclassify()
        self.last: dict | None = None
        self.listeners: list = []     # sensors to refresh
        self._unsub: list = []
        self._replaying = False
        # Per named appliance: latest cycle and energy today (for the appliance entities)
        self.seen: dict[str, dict] = store.last_by_label()
        # Set by the sensor platform: total price (c/kWh) at a timestamp, and the currency
        self.price_at = None
        self.currency = None
        self.cost_today: dict[str, float] = {}
        self.energy_today: dict[str, float] = {}
        self._energy_day: str | None = None
        self.refresh_energy()
        self.on_new_appliance = None   # set by the binary_sensor platform
        self.last_history: dict | None = None
        self.history_running: dict | None = None
        # What the user is naming from the dashboard (select, text and button entities)
        self.naming: dict = {"cycle_id": None, "name": "", "category": "other"}
        self.flow_period = "today"                  # what the dashboard's flow chart shows (not kept over a restart)
        self.stats: dict = {}
        self._stats_at = 0.0
        self._reliability_at = 0.0
        self._unreliable_logged: set[str] = set()
        self._skipped: set[int] = set()   # events the user skipped for now

    # --- masking of loads we already know (e.g. EV chargers) --------------
    def _masked(self, ts: float) -> bool | str:
        if self._mask_open and min(self._mask_open.values()) <= ts:
            return True
        if any(a <= ts <= b for a, b in self._mask_spans[-200:]):
            return True
        # a subtracted device (e.g. an EV charger) changed power: its sensor may lag the HAN
        return self.meters.changing(ts) or False

    @staticmethod
    def _metered(meters: Meters, cyc) -> str | list[tuple[str, list[float]]] | None:
        """The measured device that made this step, or the two that switched together, each with its part."""
        parts = meters.explain(cyc.start, cyc.total_w, cyc.dp)
        if not parts:
            return None
        meters.claim(parts)
        if len(parts) == 1:
            return parts[0][0].name
        return [(m.name, dp) for (m, _, _), dp in zip(parts, Meters.split(parts, cyc.dp))]

    def _namer(self, cyc) -> str | list[tuple[str, list[float]]] | None:
        """A device that measures the same step, else the temperature series this kind of run belongs to."""
        name = self._metered(self.meters, cyc)
        if isinstance(name, list):
            return name
        if name:
            # A plug that switches together with an appliance you named is probably in front of it.
            mine = self.engine.library.same_load(cyc)
            if mine is not None and mine[0].name != name and name in self.metered_appliances() \
                    and not self.metered_appliances()[name].role:
                pair = (name, mine[0].name)
                self._same[pair] = self._same.get(pair, 0) + 1
                if self._same[pair] == SAME_HITS:
                    self.hass.loop.call_soon_threadsafe(self._ask_same, *pair)
            return name
        rule = self.series.get(cycle_bucket(cyc.n_phases, cyc.total_w))
        return rule["name"] if rule and rule["name"] not in self._rejected else None

    @callback
    def _ask_same(self, device: str, appliance: str) -> None:
        ir.async_create_issue(self.hass, DOMAIN, f"same_{self.entry.entry_id}_{slugify(device)}", is_fixable=False,
                              severity=ir.IssueSeverity.WARNING, translation_key="same_appliance",
                              translation_placeholders={"device": device, "appliance": appliance})

    def _sauna_hot(self, cyc) -> bool | None:
        """Whether the sauna is warm or warming as the cycle ends (None: no sauna temperature, or an old cycle)."""
        if cyc.end is None or _now() - cyc.end > 300:
            return None
        temps = []
        for eid, kind in self._kind.items():
            if kind == "temperature" and SAUNA_WORDS.search(f"{eid} {self._names.get(eid, '')}"):
                state = self.hass.states.get(eid)
                value = to_float(state.state) if state is not None else None
                if value is None:
                    continue
                past = [v for _t, v in list(self.trends._hist.get(eid, ()))]      # the last 15 minutes
                temps.append(value >= SAUNA_WARM_C or (bool(past) and value - min(past) >= SAUNA_RISE_C))
        return any(temps) if temps else None

    def _judge(self, sig, cyc) -> str | None:
        """The evidence before the score: a charger that is measured, a sauna that is warm.

        None lets the name stand. "masked": a measured charger changed power just then, the step
        is its own. "new": nothing supports the name, so the event is left for the user.
        """
        kind = household.kind_of(sig)
        busy = self.meters.charger_busy(cyc.start)
        if kind == "ev" and any(m.role == "charger" for m in self.meters.meters.values()):
            return "masked" if busy else "new"      # charging is measured: never guessed from a step
        if kind == "sauna":
            if busy and self._sauna_hot(cyc) is not True:
                return "masked"
            if self._sauna_hot(cyc) is False:
                return "new"
        # The appliance has its own meter (a plug in front of it) and the meter saw nothing: it was
        # something else at the same power (a toaster on the coffee machine's phase). Only for a
        # cycle long enough for a slow plug to have reported, and only for events happening now.
        names = {sig.name, *(a for a, own in self._alias.items() if own == sig.name)}
        own = [m for m in self.meters.meters.values() if m.name in names and not m.role]
        if own and cyc.end is not None and cyc.end - cyc.start >= METER_SLOW_S and _now() - cyc.end < 300:
            if not any(cyc.start - METER_SLOW_S <= m.last_on <= cyc.end + METER_SLOW_S for m in own):
                return "new"
        return None

    def _read_counters(self) -> None:
        """Executor: the measured devices' own energy today, to see which of them are one load."""
        got = {}
        for eid, counter in self._counters.items():
            base, now = self._counter_base.get(eid), self._counter_kwh(counter)
            if base is not None and now is not None and now >= base:
                got[eid] = now - base
        self.meters.counters_read(got)
        self.meters.energy_read({eid: self.meter_kwh(m) for eid, m in self.meters.meters.items()
                                 if m.role in ("charger", "vehicle")})

    def meter_kwh(self, m) -> float:
        """One measured device's energy today: its own counter when it has one, else what we added up."""
        base, counter = self._counter_base.get(m.entity_id), self._counters.get(m.entity_id)
        now = self._counter_kwh(counter) if counter else None
        if base is not None and now is not None and now >= base:
            return now - base
        return m.wh / 1000.0

    def _name_group(self, eid: str) -> None:
        """Indoor units of one heat pump are one appliance with a name of its own, not one room's name."""
        all_ = self.meters.meters
        group, todo = set(), [eid]
        while todo:
            x = todo.pop()
            if x in group or x not in all_ or not all_[x].estimates:
                continue
            group.add(x)
            todo.extend(o for o in all_ if o not in group and self.meters.is_twin(x, o))
        names = {all_[x].name for x in group}
        if len(names) < 2:
            return
        # a name the group already has (given by the user, or by an earlier pair) is kept
        rooms = {self._device_name.get(x) for x in group}
        own = sorted(n for n in names if n not in rooms)
        if own:
            target = own[0]
        else:
            label = {"sv": "Luftvärmepump", "fi": "Ilmalämpöpumppu"}.get(self.hass.config.language, "Heat pump")
            model = ((self.entry.options.get(household.MODELS) or {}).get("air_heat_pump") or "").strip()
            target = f"{label} ({model})" if model else label
        first = min(group, key=lambda x: self.meters._rank(all_[x]))
        old = all_[first].name
        for x in group:
            all_[x].name = target
            self._names[x] = target
        self.store.name_meters(sorted(group), target)
        if old != target:
            self.store.relabel(old, target)     # one unit's days follow it; the others showed the same days
        _LOGGER.info("%s devices are one heat pump, shown as %s", len(group), target)

    def _on_twin(self, a: str, b: str) -> None:
        """Two devices turned out to measure the same load: remembered, and shown as one from now on."""
        self.store.save_twin(a, b)
        _LOGGER.info("%s and %s measure the same load and are counted once", a, b)
        self._name_group(a)
        self.hass.loop.call_soon_threadsafe(lambda: self.hass.async_create_task(self.async_appliances_changed()))

    def _save_meter(self, m) -> None:
        self.store.save_meter(m.entity_id, m.sxx, m.sxy, m.n)

    @callback
    def _on_mask(self, event) -> None:
        eid = event.data["entity_id"]
        new = event.data.get("new_state")
        if new is not None and str(new.state).lower() in ("unavailable", "unknown"):
            return   # chargers drop off the network briefly: keep the current state
        on = new is not None and str(new.state).lower() in CHARGING_STATES
        now = _now()
        if on and eid not in self._mask_open:
            self._mask_open[eid] = now - 60
        elif not on and eid in self._mask_open:
            self._mask_spans.append((self._mask_open.pop(eid), now + 60))

    @callback
    def _on_context(self, event) -> None:
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        s_new = context_state(new.state if new is not None else None)
        s_old = context_state(old.state if old is not None else None)
        # power sensors count as on/off, so their constant small changes are not hints
        if s_new is None or s_new == s_old:
            return
        self.hass.async_add_executor_job(
            self.store.add_context, _now(), event.data["entity_id"], s_new)

    def _feed(self, ts: float, p: list[float], q):
        """Executor: learn phase shares, subtract metered devices, run the engine."""
        self.meters.han_sample(ts, p)
        return self.engine.feed(ts, self.meters.residual(p), q)

    # --- devices around the house (1.6.0) --------------------------------------
    def _discover(self) -> list[str]:
        """Entities to follow automatically: power sensors, switches, climate, temperatures."""
        opts = self.entry.options
        from .houses import excluded_areas
        exclude_areas = excluded_areas(self.hass, self.entry)
        exclude = set(opts.get("appliance_exclude_entities") or []) | set(opts.get("appliance_mask_entities") or [])
        ents, devs, areas = er.async_get(self.hass), dr.async_get(self.hass), ar.async_get(self.hass)
        picked: list[str] = []
        climate_devices = {x.device_id for x in ents.entities.values() if x.domain == "climate" and x.device_id}
        # A device's own energy counter is more exact than adding up its power readings.
        energy_of: dict[str, str] = {}
        for x in ents.entities.values():
            if x.domain != "sensor" or not x.device_id or x.disabled_by:
                continue
            if (x.device_class or x.original_device_class) != "energy":
                continue
            # from the registry: at start-up the other integrations have no states yet
            if (x.capabilities or {}).get("state_class") == "total_increasing":
                energy_of.setdefault(x.device_id, x.entity_id)
        # What each device has: a meter of a whole building shows three phases and nothing to control.
        shape: dict[str, dict] = {}
        for x in ents.entities.values():
            if not x.device_id or x.disabled_by:
                continue
            d = shape.setdefault(x.device_id, {"power": [], "phase": [], "voltage": 0, "control": False})
            dc = x.device_class or x.original_device_class
            if x.domain == "sensor" and dc == "power":
                (d["phase"] if PHASE_SENSOR.search(x.entity_id) else d["power"]).append(x.entity_id)
            elif x.domain == "sensor" and dc == "voltage":
                d["voltage"] += 1
            elif x.domain not in ("sensor", "binary_sensor", "update", "button"):
                d["control"] = True
        for e in list(ents.entities.values()):
            if len(picked) >= MAX_AUTO_ENTITIES:
                break
            if e.disabled_by or e.entity_id in exclude or e.platform in EXCLUDED_PLATFORMS:
                continue
            if e.config_entry_id == self.entry.entry_id:
                continue
            dev = devs.async_get(e.device_id) if e.device_id else None
            area_id = e.area_id or (dev.area_id if dev else None)
            if area_id in exclude_areas:
                continue
            if HAN_DEVICE.search(e.entity_id) or (dev and any(
                    HAN_DEVICE.search(x or "") for x in (dev.name, dev.name_by_user, _model(dev)))):
                continue
            domain = e.entity_id.split(".")[0]
            dc = e.device_class or e.original_device_class
            if domain == "sensor" and dc == "power":
                if NOT_DRAWN.search(e.entity_id):
                    continue
                d = shape.get(e.device_id) or {"power": [], "phase": [], "voltage": 0, "control": False}
                if d["power"] and e.entity_id in d["phase"]:
                    continue        # the device's total is followed; its phases would count it twice
                if (len(d["phase"]) >= 3 and d["voltage"] >= 3 and not d["control"]
                        and (area_id is None or (dev and (dev.manufacturer or "").lower() == "cozify"))):
                    continue        # a meter (maybe this HAN through another integration), not a load
                if dev is not None and not (dev.name_by_user or dev.name or "").strip("? "):
                    continue        # a device without a name cannot be shown
                kind = "power"
            elif domain == "sensor" and dc == "temperature":
                kind = "temperature"
            elif domain in HINT_DOMAINS:
                kind = "climate" if domain == "climate" else "switch"
            else:
                continue
            area = areas.async_get_area(area_id) if area_id else None
            state = self.hass.states.get(e.entity_id)
            friendly = (state.attributes.get("friendly_name") if state else None) or e.name or e.original_name or e.entity_id
            dev_name = (dev.name_by_user or dev.name) if dev else None
            if kind == "temperature" and APPLIANCE_WORDS.search(dev_name or friendly):
                name = _clean_sensor_name(dev_name or friendly)     # "Kitchen fridge", not "Köket"
            elif kind == "temperature" and area is not None:
                name = area.name
            elif kind == "power":
                name = dev_name or friendly
                for suffix in NAME_SUFFIXES:
                    if name.lower().endswith(suffix):
                        name = name[: -len(suffix)]
                name = _SERIAL.sub("", name).strip() or name
            else:
                name = friendly
            if kind == "power":
                self._device_name[e.entity_id] = name                # what Home Assistant calls it
                name = self._meter_names.get(e.entity_id, name)      # the name you gave this device
            self._names[e.entity_id] = name
            self._kind[e.entity_id] = kind
            picked.append(e.entity_id)
            if kind == "power":
                sums = self._meter_sums.get(e.entity_id)
                role = ("charger" if e.platform in CHARGER_PLATFORMS
                        else "vehicle" if e.platform in VEHICLE_PLATFORMS
                        else "climate" if e.device_id in climate_devices else "")
                m = self.meters.add(e.entity_id, name, *(sums or (0.0, None, 0)), role=role)
                if e.entity_id in self._daily:
                    m.wh, m.cost = self._daily.pop(e.entity_id)
                m.peak = max(m.peak, self._peaks.get(e.entity_id, 0.0))
                if state is not None and (self._watts(state) or 0.0) > 0:
                    m.ref = self._watts(state) or 0.0       # steady since before we started watching
                counter = energy_of.get(e.device_id) if e.device_id else None
                if counter:
                    self._counters[e.entity_id] = counter
                if state is not None:
                    m.watts = self._watts(state) or 0.0
                    m.peak = max(m.peak, m.watts)
        return picked

    @staticmethod
    def _watts(state) -> float | None:
        value = to_float(state.state)
        if value is None:
            return None
        unit = str(state.attributes.get("unit_of_measurement") or "W").lower()
        return value * 1000.0 if unit == "kw" else value

    @callback
    def _on_auto(self, event) -> None:
        eid = event.data["entity_id"]
        new, old = event.data.get("new_state"), event.data.get("old_state")
        if new is None:
            return
        kind, now = self._kind.get(eid), _now()
        if kind == "power":
            watts = self._watts(new)
            if watts is None:
                self.meters.mark(eid, now)
                return
            self.meters.set_value(eid, now, watts)
            s_new, s_old = context_state(str(watts)), context_state(str(self._watts(old))) if old else None
        elif kind == "temperature":
            value = to_float(new.state)
            hit = self.trends.add(eid, now, value) if value is not None else None
            if hit:
                onset, s = hit
                self.hass.async_add_executor_job(self._late_hint, eid, onset, s)
            return
        elif kind == "climate":
            s_new = context_state(new.attributes.get("hvac_action") or new.state)
            s_old = context_state((old.attributes.get("hvac_action") or old.state) if old else None)
        else:
            s_new, s_old = context_state(new.state), context_state(old.state if old else None)
        if s_new is None or s_new == s_old:
            return
        self.hass.async_add_executor_job(self.store.add_context, now, eid, s_new)

    def _late_hint(self, eid: str, onset: float, state: str) -> None:
        self.store.add_context(onset, eid, state)
        if state == "heating" or state == "cooling":
            self.engine.late_hint(eid, onset)

    def hint_rows(self) -> list[dict]:
        """What changed together with which kind of consumption, and how often (for fault finding)."""
        hints, shown = [], set()
        for bucket, entity, n in self.store.top_assoc(30):
            if (bucket, self._names.get(entity, entity)) in shown or len(hints) >= 10:
                continue                    # two sensors of one device are one row
            shown.add((bucket, self._names.get(entity, entity)))
            phases, _, b = bucket.partition(":")
            try:
                approx = round(1.2 ** int(b))
            except ValueError:
                approx = None
            hints.append({"name": self._names.get(entity, entity), "entity": entity,
                          "phases": int(phases) if phases.isdigit() else None, "power_w": approx, "count": n})
        return hints

    # --- what the learning is doing (for the Teknik view) ----------------------
    def refresh_reliability(self) -> None:
        """Executor: hints only from devices the meter answers (checked over the last 30 days)."""
        unreliable = self.engine.update_reliability(_now() - 30 * 86400)
        if unreliable != self._unreliable_logged:
            self._unreliable_logged = set(unreliable)
            _LOGGER.info("Appliance learning ignores %s devices the meter never reacts to", len(unreliable))

    def refresh_stats(self) -> None:
        """Executor: a compact summary for the learning status sensor."""
        if _now() - self._reliability_at > 600:
            self._reliability_at = _now()
            self.refresh_reliability()
            self.save_daily()
            self._read_counters()
        gone = self.store.rejected()
        auto = {n: c for n, c in self.store.auto_labels(_now() - 30 * 86400).items()
                if c >= AUTO_APPLIANCE_N and n not in gone}
        by_name = {sig.name: sig.category for sig in self.engine.library.sigs}
        names = {n: by_name.get(n) or guess_category(n) for n in auto}
        # A recognised sauna or EV charger is the same thing as the one you named: count it there.
        own = {}
        for sig in self.engine.library.sigs:
            if sig.source == "personal":
                for kind in {sig.category, guess_category(sig.name)} & SINGLE:
                    own.setdefault(kind, sig.name)
        self._alias = {n: own[k] for n, c in names.items()
                       for k in [guess_category(n) if guess_category(n) in SINGLE else c] if k in own and own[k] != n}
        self._auto_names = {n: c for n, c in names.items() if n not in self._alias}
        self.refresh_patterns()
        kinds: dict[str, int] = {}
        for k in self._kind.values():
            kinds[k] = kinds.get(k, 0) + 1
        metered = []
        for m in sorted(self.meters.meters.values(), key=lambda x: -x.watts):
            s = m.shares()
            metered.append({
                "name": m.name, "entity": m.entity_id, "watts": round(m.watts), "scale": round(m.scale(), 2),
                "shares": [round(v * 100) for v in s] if s else None,
                "observations": m.n, "subtracted": bool(s), "mirror": m.mirror,
            })
        hints = self.hint_rows()
        # The newest unknown events worth naming: small ones (fridges, standby) are many
        # and drown the rest, so they are only counted.
        recent = [
            {"id": r["id"], "start": r["start"], "end": r["end"],
             "power_w": round(abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])),
             "phases": sum(1 for k in ("dp1", "dp2", "dp3")
                           if abs(r[k]) > 0.25 * max(abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"]), 1)),
             "suggestion": r["label"] if r["label_src"] == "context" else None}
            for r in self.store.unknown(200)]
        # the biggest first: one answer about a 7 kW load is worth more than ten about 300 W
        unknown_events = sorted((e for e in recent if e["power_w"] >= LIST_MIN_W), key=lambda e: -e["power_w"])[:10]
        shown = self.appliances()                   # not the names hidden behind a measured device
        mine = [n for n in dict.fromkeys(sig.name for sig in self.engine.library.sigs if sig.source == "personal")
                if n in shown]
        for e in unknown_events:
            # how often the same kind of event has happened, and what it could be: one tap to name it
            e["similar"] = sum(1 for o in recent if o["phases"] == e["phases"]
                               and abs(o["power_w"] - e["power_w"]) <= 0.2 * e["power_w"])
            got = self.store.get_cycle(e["id"])
            guesses = [sig.name for sig, sc in (self.engine.library.match(got[0], top=6) if got else []) if sc >= 0.3][:2]
            names: list[str] = []
            for n in [e["suggestion"], *guesses, *mine]:
                n = self._alias.get(n, n) if n else n
                if n and n not in names:
                    names.append(n)
            e["choices"] = names[:CHOICES]
        self.stats = {
            "unknown_events": unknown_events,
            "unknown_small": sum(1 for e in recent if e["power_w"] < LIST_MIN_W),
            "cycles": {s: self.store.count(s) for s in ("new", "auto", "labelled", "masked", "ignored")},
            "followed": kinds,
            "metered": metered,
            "subtracted_w": round(sum(m.watts for m in self.meters.subtracted())),
            "hints": hints,
            "unreliable": sorted(self.engine.unreliable),
            "thermal_note": self.thermal_note,
            "thermal": [{"name": n, "power_w": v["power_w"], "runs_today": v["runs_today"]}
                        for n, v in self.thermal.items()],
            "series": [{"name": r["name"], "sensor": self._names.get(r["entity"], r["entity"]),
                        "direction": r["direction"], "share": r["share"], "runs": r["runs"]}
                       for r in self.series.values()],
            "named_appliances": sorted(self.appliances()),
            "household": household.summary(self.entry.options),
            "model_loaded": self.engine.model is not None,
            "last_history": self.last_history,
            "history_running": self.history_running,
        }
        self._stats_at = _now()

    # --- named appliances ------------------------------------------------------
    def metered_appliances(self) -> dict:
        """Devices that measure their own power and are confirmed to be on this meter: name -> meter."""
        out: dict = {}
        for m in self.meters.shown(self.engine.unreliable):
            out.setdefault(m.name, m)
        return out

    def appliances(self) -> dict[str, str]:
        """Appliances to show: named by the user, measured by a device, or recognised often: name -> category."""
        measured = {name: ("heating" if m.role == "climate" else "ev" if m.role or "charg" in m.entity_id
                           else guess_category(name))
                    for name, m in self.metered_appliances().items()}
        out: dict[str, str] = {}
        hidden: set[str] = set()
        for sig in self.engine.library.sigs:
            if sig.source != "personal":
                continue
            # an EV charger you named from its events is now measured by the charger itself
            if "ev" in (sig.category, guess_category(sig.name)) and "ev" in measured.values():
                hidden.add(sig.name)
                continue
            out.setdefault(sig.name, sig.category)
        for name, category in measured.items():
            out.setdefault(name, category)
        for name in self.thermal:
            out.setdefault(name, "cooling")
        for name, category in self._auto_names.items():
            if name in hidden or (category == "ev" and "ev" in measured.values()):
                continue
            if category == "cooling" and self.thermal:
                continue            # the guess from the library is the fridge we see in its temperature
            out.setdefault(name, category)
        return out

    def source(self, name: str) -> str:
        """named (by the user), measured (a device reports it), derived (seen in its own
        temperature) or recognised (automatic)."""
        if any(sig.source == "personal" and sig.name == name for sig in self.engine.library.sigs):
            return "named"
        if name in self.thermal:
            return "derived"
        return "measured" if name in self.metered_appliances() else "recognised"

    def power_now(self, name: str) -> float | None:
        if name in self.thermal:
            return self.thermal[name]["power_w"]
        m = self.metered_appliances().get(name)
        return round(m.watts * m.scale()) if m is not None else None

    def _hold(self, name: str) -> float:
        """How long an appliance stays on after a cycle: a wash or dish program pauses between its steps."""
        kind = self.appliances().get(name)
        if kind == "laundry" or PROGRAM_WORDS.search(name) or SAUNA_WORDS.search(name):
            return PROGRAM_HOLD_S       # a sauna evening is one run, not eighty thermostat pulses
        return HOLD_S

    def running(self, name: str, now: float | None = None) -> bool:
        """On while a matching on-step is open, and for a while after its last cycle.

        The hold keeps pulsing loads (a sauna or a heater switching every minute) on between
        pulses instead of flickering. A measured device is on while it draws power. The rhythm
        counts too: an on-step that has lasted longer than the appliance ever runs is not it,
        and one that follows the appliance's last cycle closely needs less proof.
        """
        if name in self.thermal:
            return bool(self.thermal[name]["running"])
        m = self.metered_appliances().get(name)
        if m is not None:
            return self.meters.running(m)
        now = now or _now()
        names = {name, *(a for a, own in self._alias.items() if own == name)}
        lasts = [last for last in map(self.seen.get, names) if last]
        if any(now - last["end"] < self._hold(name) for last in lasts):
            return True
        longest = max((sig.dur_max_s for sig in self.engine.library.sigs
                       if sig.source == "personal" and sig.name in names), default=None)
        recent = any(now - last["end"] < RHYTHM_S for last in lasts)
        for ev, sig, sc in self.active_estimates():
            if sig is None or sig.name not in names:
                continue
            if longest is not None and now - ev.ts > max(longest, 600.0):
                continue                      # it never runs this long: something else started
            if sig.source == "seed" and now - ev.ts > sig.dur_max_s:
                continue                      # nor does this kind of appliance (its off-step was missed)
            if sc >= (0.45 if recent else 0.55):
                return True
        return False

    def active_estimates(self) -> list:
        """Open on-steps, without those a measured device explains (a charger that just started)."""
        return [(ev, sig, sc) for ev, sig, sc in self.engine.active_estimates()
                if not self.meters.explain(ev.ts, abs(ev.total), ev.dp, LATE_WINDOW_S)
                and not (abs(ev.total) >= 1000 and self.meters.charger_busy(ev.ts))]

    def _counter_kwh(self, eid: str) -> float | None:
        state = self.hass.states.get(eid)
        value = to_float(state.state) if state is not None else None
        if value is None:
            return None
        unit = str(state.attributes.get("unit_of_measurement") or "kWh").lower()
        return value / 1000.0 if unit == "wh" else value * 1000.0 if unit == "mwh" else value

    def _thermal_today(self, name: str) -> bool:
        """Read today? Between midnight and the next reading the figures are still yesterday's."""
        return self.thermal[name].get("day") == dt_util.start_of_local_day().timestamp()

    def energy_kwh(self, name: str) -> float:
        """Energy today: the device's own counter, else its power added up, else its cycles."""
        if name in self.thermal:
            return round(self.thermal[name]["kwh"], 3) if self._thermal_today(name) else 0.0
        kwh = self.energy_today.get(name, 0.0)
        m = self.metered_appliances().get(name)
        if m is None:
            return kwh
        counter = self._counters.get(m.entity_id)
        base = self._counter_base.get(m.entity_id)
        now = self._counter_kwh(counter) if counter and base is not None else None
        if now is not None and now >= base:
            return round((now - base) * m.scale(), 3)     # a heat pump's own counter is an estimate too
        return round(max(kwh, m.wh / 1000.0), 3)

    def cost_of(self, name: str) -> float | None:
        if name in self.thermal:
            return self.thermal[name]["cost"] if self._thermal_today(name) else None
        cost = self.cost_today.get(name)
        m = self.metered_appliances().get(name)
        if m is not None and m.cost > (cost or 0.0):
            cost = round(m.cost, 3)
        return cost

    @staticmethod
    def _hour_of(ts: float) -> int:
        return dt_util.as_local(dt_util.utc_from_timestamp(ts)).hour

    def refresh_patterns(self) -> None:
        """Executor: how each appliance known from its cycles is used (the last 14 days)."""
        by: dict[str, list] = {}
        for r in self.store.named_cycles(_now() - 14 * 86400):
            by.setdefault(self._alias.get(r["label"], r["label"]), []).append(r)
        out: dict[str, dict] = {}
        for name, rows in by.items():
            runs: list[list[float]] = []
            hold = self._hold(name)
            for r in rows:                      # the steps of one program are one run
                if runs and r["start"] - runs[-1][1] <= hold:
                    runs[-1][1] = max(runs[-1][1], r["end"])
                else:
                    runs.append([r["start"], r["end"]])
            powers = [abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]) for r in rows]
            got = series_mod.usage_pattern([(a, b) for a, b in runs], self._hour_of, powers)
            if not got:
                continue
            top = [max(abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])) for r in rows]
            phases = [sum(1 for k in ("dp1", "dp2", "dp3") if t and abs(r[k]) >= 0.25 * t) for r, t in zip(rows, top)]
            rise = sorted(r["rise"] or 0.0 for r in rows)[len(rows) // 2]
            reactive = sorted((abs(r["dq1"] or 0) + abs(r["dq2"] or 0) + abs(r["dq3"] or 0)) / max(p, 1.0)
                              for r, p in zip(rows, powers))[len(rows) // 2]
            got.update(phases=max(set(phases), key=phases.count), instant=rise <= 10.0, resistive=reactive < 0.1)
            out[name] = got
        self.patterns = out

    def pattern_of(self, name: str) -> dict | None:
        if name in self.thermal:
            return self.thermal[name].get("pattern")
        return self.patterns.get(name)

    def base_today(self) -> tuple[float | None, float]:
        """(what is always on in W, its kWh so far today)."""
        w = self.meters.base_w
        if w is None:
            return None, 0.0
        hours = (dt_util.now() - dt_util.start_of_local_day()).total_seconds() / 3600.0
        return round(w), w * hours / 1000.0

    def today(self) -> dict:
        """Where today's electricity went: per appliance, always on, and the part not explained.

        Measured devices are exact. Appliances known from their cycles are estimates (power times
        time), so they are scaled down when they add up to more than the meter has left for them.
        """
        measured = {*self.metered_appliances(), *self.thermal}
        rows = [{"name": n, "kwh": self.energy_kwh(n), "cost": self.cost_of(n), "measured": n in measured}
                for n in self.appliances()]
        total = self.total_today() if self.total_today else None
        exact = sum(r["kwh"] for r in rows if r["measured"])
        rough = sum(r["kwh"] for r in rows if not r["measured"])
        if total is None:
            total = exact + rough
        total = max(total, exact)
        if rough > total - exact > 0 or (rough > 0 and total - exact <= 0):
            scale = max(0.0, total - exact) / rough
            for r in rows:
                if not r["measured"]:
                    r["kwh"] *= scale
                    if r["cost"] is not None:
                        r["cost"] = round(r["cost"] * scale, 3)
        for r in rows:
            r["kwh"] = round(r["kwh"], 2)
        rows = sorted((r for r in rows if r["kwh"] >= 0.01), key=lambda r: -r["kwh"])
        known = sum(r["kwh"] for r in rows)
        rest = max(0.0, total - known)
        base_w, base_kwh = self.base_today()
        base_kwh = min(base_kwh, rest)          # always-on is part of what no appliance explains
        return {"total_kwh": round(total, 2), "known_kwh": round(known, 2), "base_w": base_w,
                "base_kwh": round(base_kwh, 2), "unknown_kwh": round(rest - base_kwh, 2), "appliances": rows}

    def periods(self) -> dict:
        """The last 7 days and this month per appliance (kWh and cost), biggest first."""
        now = dt_util.now()
        out = {}
        for key, since in (("week", (now - timedelta(days=6)).date()), ("month", now.date().replace(day=1))):
            got = self.store.usage_since(since.isoformat())
            total = got.pop("__total__", (0.0, None))[0]
            base = got.pop("__base__", (0.0, None))[0]
            # Only what the home has now: a device that was renamed or left keeps its old days in
            # the store, and showing both names would count it twice.
            have = set(self.appliances())
            every = sorted(({"name": n, "kwh": round(k, 1), "cost": round(c, 2) if c else None}
                            for n, (k, c) in got.items() if k >= 0.05), key=lambda r: -r["kwh"])
            rows = [r for r in every if r["name"] in have]
            known = sum(r["kwh"] for r in rows)
            out[key] = {"total_kwh": round(max(total, known), 1), "base_kwh": round(base, 1), "appliances": rows[:20]}
            self.period_rows[key] = {r["name"]: r for r in every}     # every appliance, for its own details
        return out

    def period_kwh(self, key: str, name: str) -> float:
        """An appliance's energy over the last 7 days or this month (0 when it is not in the table)."""
        shown = {r["name"] for r in ((self.history or {}).get(key) or {}).get("appliances", [])}
        return (self.period_rows.get(key) or {}).get(name, {}).get("kwh", 0.0) if name in shown else 0.0

    def save_daily(self) -> None:
        """Executor: keep the measured devices' energy over a restart, and today's split for the week and month."""
        day = dt_util.now().date().isoformat()
        rows = [(m.entity_id, m.wh, m.cost) for m in self.meters.meters.values() if m.wh > 0]
        if self.meters.base_w is not None:
            rows.append(("__base__", self.meters.base_w, 0.0))
        if rows:
            self.store.save_daily(day, rows)
        self.store.save_peaks([(m.entity_id, m.peak) for m in self.meters.meters.values() if m.peak > 0])
        today = self.today()
        usage = [(r["name"], r["kwh"], r["cost"]) for r in today["appliances"]]
        usage += [("__total__", today["total_kwh"], None), ("__base__", today["base_kwh"], None)]
        self.store.save_usage(day, usage)
        self.history = self.periods()

    def refresh_energy(self) -> None:
        """Energy today per named appliance, and its runs (run in the executor)."""
        midnight = dt_util.start_of_local_day().timestamp()
        energy: dict[str, float] = {}
        cost: dict[str, float] = {}
        runs: dict[str, dict] = {}
        for label, start, end, wh in self.store.cycle_spans(midnight):
            label = self._alias.get(label, label)
            energy[label] = energy.get(label, 0.0) + wh
            price = self.price_at(start) if self.price_at else None
            if price is not None:       # each cycle at the price of the time it started
                cost[label] = cost.get(label, 0.0) + wh / 1000.0 * price / 100.0
            # the steps of one program (heating, pause, heating) are one run
            run = runs.get(label)
            if run is None or start - run["end"] > self._hold(label):
                run = runs[label] = {"count": (run["count"] if run else 0) + 1, "start": start, "end": end, "wh": 0.0}
            run["end"], run["wh"] = max(run["end"], end), run["wh"] + wh
        self.energy_today = {k: round(v / 1000.0, 3) for k, v in energy.items()}
        self.cost_today = {k: round(v, 3) for k, v in cost.items()}
        self.runs = runs
        today = dt_util.now().date().isoformat()
        if self._energy_day is not None and self._energy_day != today:
            self.meters.reset_energy()
            self._counter_base = {eid: v for eid, c in self._counters.items()
                                  if (v := self._counter_kwh(c)) is not None}
        self._energy_day = today

    # --- correcting what the dashboard shows --------------------------------
    async def async_rename(self, old: str, new: str) -> None:
        """Rename an appliance, or merge it into another one by giving it that name."""
        new = (new or "").strip()
        if old not in self.appliances():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if not new:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="enter_name")
        if old in self.thermal:
            # A fridge or freezer seen in its own temperature takes your name too; the temperature sensor
            # keeps its own.
            if new != old and new in self.appliances():
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="name_taken")
            eid = self.thermal[old]["entity"]
            self._meter_names[eid] = new
            await self.hass.async_add_executor_job(self.store.allow, new)
            self._apply_rejected()
            await self.hass.async_add_executor_job(self.store.name_meters, [eid], new)
            await self.hass.async_add_executor_job(self.store.rename_label, old, new)
            if old != new:
                self.thermal[new] = self.thermal.pop(old)      # at once; the next refresh keeps it
            await self.async_refresh_thermal()
            await self.async_appliances_changed()
            return
        if old in self.metered_appliances():
            # A measured device takes your name. Give it the name of an appliance you already
            # named (the plug in front of the coffee machine) and the two are one from now on.
            mine = [m for m in self.meters.meters.values() if m.name == old]
            for m in mine:
                m.name = new
                self._names[m.entity_id] = new
            await self.hass.async_add_executor_job(self.store.name_meters, [m.entity_id for m in mine], new)
            await self.hass.async_add_executor_job(self.store.relabel, old, new)
            ir.async_delete_issue(self.hass, DOMAIN, f"same_{self.entry.entry_id}_{slugify(old)}")
            await self.async_appliances_changed()
            return
        def work():
            if self.source(old) == "recognised":
                self.store.confirm_label(old)        # your name for it: it is yours from now on
            self.store.rename_label(old, new)
            self.store.rebuild_personal()
            self.engine.refresh_personal()
        await self.hass.async_add_executor_job(work)
        await self.async_appliances_changed()

    def _set_category(self, name: str, kind: str) -> None:
        self.store.set_category(name, kind)
        self.store.rebuild_personal()
        self.engine.refresh_personal()

    async def async_forget(self, name: str) -> None:
        """Remove an appliance; its events are asked about again and the name is not guessed any more."""
        if name not in self.appliances():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if name in self.metered_appliances() or name in self.thermal:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="measured_name")
        if self.source(name) == "recognised":
            # A wrong guess, not an appliance to forget: the events are asked about again and this
            # starter is not guessed for this kind of cycle; it may still be right for another kind.
            def wrong():
                self.store.wrong_guess(name)
                self.engine.library.wrong = self.store.wrong_pairs()
            await self.hass.async_add_executor_job(wrong)
            self.seen.pop(name, None)
            await self.async_appliances_changed()
            return
        def work():
            self.store.forget_label(name)
            self.store.rebuild_personal()
            self._apply_rejected()
            self.engine.refresh_personal()
        await self.hass.async_add_executor_job(work)
        self.seen.pop(name, None)
        await self.async_appliances_changed()

    async def async_confirm(self, name: str) -> None:
        """A recognised guess is right: make it one of your own appliances."""
        if name not in self.appliances():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if self.source(name) != "recognised":
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="nothing_to_confirm")
        category = self.appliances().get(name) or guess_category(name)
        def work():
            for cid in self.store.confirm_label(name):
                got = self.store.get_cycle(cid)
                if got:
                    self.store.learn(signature_id(name), name, category, got[0])
            self.engine.refresh_personal()
        await self.hass.async_add_executor_job(work)
        await self.async_appliances_changed()

    def _apply_rejected(self) -> None:
        gone = self._rejected = self.store.rejected()
        self.engine.library.sigs = [s for s in self.engine.library.sigs if s.source == "personal" or s.name not in gone]

    async def async_appliances_changed(self) -> None:
        """After labelling: refresh entities and add one for a new name."""
        self.seen = await self.hass.async_add_executor_job(self.store.last_by_label)
        await self.hass.async_add_executor_job(self.refresh_energy)
        await self.hass.async_add_executor_job(self.refresh_stats)
        self._drop_stale()
        if self.on_new_appliance:
            self.on_new_appliance()
        for ent in self.listeners:
            ent.async_write_ha_state()

    @callback
    def _drop_stale(self) -> None:
        """Remove the on/off entity of an appliance that no longer exists (renamed, merged, removed)."""
        if not self._ready:
            return          # not everything is known yet right after a start
        reg = er.async_get(self.hass)
        have = {slugify(n) for n in self.appliances()}
        mark = f"{self.entry.entry_id}_appliance_"
        for e in er.async_entries_for_config_entry(reg, self.entry.entry_id):
            if e.domain == "binary_sensor" and (e.unique_id or "").startswith(mark) \
                    and e.unique_id[len(mark):] not in have:
                reg.async_remove(e.entity_id)

    # --- naming from the dashboard -----------------------------------------
    def unknown_event(self, cycle_id) -> dict | None:
        for ev in self.stats.get("unknown_events") or []:
            if ev["id"] == cycle_id:
                return ev
        return None

    @callback
    def async_pick(self, cycle_id: int | None) -> None:
        """The user picked an unknown event to name; offer its suggestion as the name."""
        ev = self.unknown_event(cycle_id)
        self.naming = {"cycle_id": cycle_id if ev else None,
                       "name": (ev or {}).get("suggestion") or "",
                       "category": self.naming.get("category", "other"), "make": "", "model": "",
                       "type": guess_type((ev or {}).get("suggestion") or "")}
        self._write_naming()

    @callback
    def async_auto_pick(self) -> None:
        """Ask about one event at a time: the one with a suggestion first, else the newest."""
        if self.unknown_event(self.naming.get("cycle_id")) is not None:
            return
        left = [ev for ev in self.stats.get("unknown_events") or [] if ev["id"] not in self._skipped]
        if not left:
            if self.naming.get("cycle_id") is not None:
                self.async_pick(None)
            return
        best = next((ev for ev in left if ev.get("suggestion")), left[0])
        self.async_pick(best["id"])

    async def async_skip_picked(self) -> None:
        """Not now: move on to the next event; the skipped one comes back after a restart."""
        cid = self.naming.get("cycle_id")
        if cid is not None:
            self._skipped.add(cid)
        self.async_pick(None)
        self.async_auto_pick()

    @callback
    def async_set_naming(self, **changes) -> None:
        self.naming = {**self.naming, **changes}
        self._write_naming()

    @staticmethod
    def _blank_edit() -> dict:
        return {"name": None, "new": "", "make": "", "model": "", "type": "other"}

    def details_of(self, name: str) -> dict:
        """Make, model and type of any appliance (named, measured, recognised or seen in its own
        temperature): what the user typed in the fields, else what the catalogue knows from a
        description of the same kind of appliance or from the household answers. Empty when none."""
        from .nilm.signatures import find_model
        described = self.entry.options.get(describe.DESCRIBED) or []

        def read(item: dict) -> dict:
            make = (item.get("brand") or "").strip()
            model = (item.get("model") or "").strip()
            kind = (item.get("type") or "").strip() or None
            if make or kind:
                if make and model.lower().startswith(make.lower()):
                    model = model[len(make):].strip()
                return {"make": make, "model": model, "type": kind}
            known = describe.understand(item.get("name") or "", describe._all(item), item.get("ai"))["model"]
            if known:
                return {"make": known["brand"], "model": known["model"], "type": KIND_TYPE.get(known.get("kind"))}
            return {"make": "", "model": "", "type": None}

        for item in described:                      # under this very name
            if item.get("name") == name:
                got = read(item)
                if got["make"] or got["model"] or got["type"]:
                    return got
        want = guess_type(name)
        others = [a for a in self.appliances() if a != name]
        if want != "other" and not any(guess_type(a) == want for a in others):
            # described under another name, but the same kind of appliance, and the only one of its kind
            # (with two fridges nothing is borrowed: it would be a guess about the wrong one)
            for item in described:
                if item.get("name") in others:
                    continue
                got = read(item)
                if (got["type"] or guess_type(item.get("name") or "")) == want and (got["make"] or got["model"]):
                    return {**got, "type": got["type"] or want}
            kind = TYPE_KIND.get(want)
            typed = ((self.entry.options.get(household.MODELS) or {}).get(kind) or "").strip() if kind else ""
            if typed:
                known = find_model(kind, typed)
                if known:
                    return {"make": known["brand"], "model": known["model"], "type": want}
                return {"make": "", "model": typed, "type": want}
        return {"make": "", "model": "", "type": None}

    @callback
    def async_pick_edit(self, name: str | None) -> None:
        """Pick an appliance to change: its name, make, model and type are filled in."""
        if name and name in self.appliances():
            got = self.details_of(name)
            got["type"] = got["type"] or guess_type(name)
            self.async_edit(name=name, new=name, **got)
        else:
            self.async_edit(name=None, new="", make="", model="", type="other")

    async def async_save_details(self, name: str, make: str, model: str, old: str | None = None,
                                 kind: str | None = None) -> None:
        """Keep make and model of an appliance with the user's own descriptions. No reload: only
        what the learning reads is refreshed."""
        make, model = (make or "").strip(), (model or "").strip()
        kind = (kind or "").strip()
        kind = "" if kind == "other" else kind
        items = [dict(d) for d in self.entry.options.get(describe.DESCRIBED) or []]
        item = next((d for d in items if d.get("name") in (name, old or name)), None)
        if item is None:
            if not (make or model or kind):
                return
            item = {"name": name, "model": "", "text": ""}
            items.append(item)
        item["name"] = name
        item["brand"] = make
        item["model"] = f"{make} {model}".strip()
        item["type"] = kind
        if not (item["model"] or kind or (item.get("text") or "").strip()):
            items.remove(item)
        new = {**self.entry.options, describe.DESCRIBED: items}
        self.entry.runtime_data.options = dict(new)   # no reload
        self.hass.config_entries.async_update_entry(self.entry, options=new)
        await self.hass.async_add_executor_job(describe.apply, self.engine.library, items)

    @callback
    def async_edit(self, **changes) -> None:
        """The appliance picked for renaming or removing, and its new name."""
        self.editing.update(changes)
        if self.editing.get("name") not in self.appliances():
            self.editing["name"] = None
        if self._edit_timer:
            self._edit_timer()
            self._edit_timer = None
        if self.editing.get("name"):
            # the choice is shared by every phone and computer, so it closes by itself
            @callback       # in the event loop: it writes entity states
            def _close(_now) -> None:
                self._edit_timer = None
                self.editing = self._blank_edit()
                self._write_naming()
            self._edit_timer = async_call_later(self.hass, EDIT_OPEN_S, _close)
        self._write_naming()

    async def async_edit_apply(self, action: str) -> None:
        name = self.editing.get("name")
        if not name:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_appliance")
        if action == "rename":
            new = (self.editing.get("new") or "").strip() or name
            kind, make, model = self.editing.get("type"), self.editing.get("make"), self.editing.get("model")
            if new != name:
                await self.async_rename(name, new)
            await self.async_save_details(new, make, model, old=name, kind=kind)
            group = category_of_type(kind)
            if group != "other" and group != self.appliances().get(new) and self.source(new) == "named":
                await self.hass.async_add_executor_job(self._set_category, new, group)
                await self.async_appliances_changed()
        elif action == "forget":
            await self.async_forget(name)
        else:
            await self.async_confirm(name)
        self.editing = self._blank_edit()
        self._write_naming()

    @callback
    def _write_naming(self) -> None:
        for ent in self.listeners:
            if getattr(ent, "is_naming", False):
                ent.async_write_ha_state()

    async def async_label_picked(self) -> str:
        """Name the picked event with the name and category on the dashboard."""
        cid, name = self.naming.get("cycle_id"), (self.naming.get("name") or "").strip()
        if cid is None or self.unknown_event(cid) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        if not name:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="enter_name")
        kind = self.naming.get("type") or "other"
        category = category_of_type(kind)
        if category == "other":
            category = guess_category(name)
        make, model = self.naming.get("make") or "", self.naming.get("model") or ""
        await self.hass.async_add_executor_job(self.store.allow, name)
        await self.hass.async_add_executor_job(self.engine.label, cid, name, category)
        if make or model or kind != "other":
            await self.async_save_details(name, make, model, kind=kind)
        self.naming = {"cycle_id": None, "name": "", "category": "other", "make": "", "model": "", "type": "other"}
        await self.async_appliances_changed()
        self.async_auto_pick()
        return name

    async def async_choose(self, index: int) -> str:
        """One tap: name the picked event with one of the offered names."""
        ev = self.unknown_event(self.naming.get("cycle_id"))
        choices = (ev or {}).get("choices") or []
        if ev is None or index >= len(choices):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        self.naming["name"] = choices[index]
        if (self.naming.get("type") or "other") == "other":
            self.naming["type"] = guess_type(choices[index])
        known = self.appliances().get(choices[index])
        if known:
            self.naming["category"] = known
        return await self.async_label_picked()

    async def async_ignore_picked(self) -> None:
        cid = self.naming.get("cycle_id")
        if cid is None or self.unknown_event(cid) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="pick_event")
        await self.hass.async_add_executor_job(self.store.ignore, cid)
        self.naming = {"cycle_id": None, "name": "", "category": "other"}
        await self.hass.async_add_executor_job(self.refresh_stats)
        self.async_auto_pick()
        for ent in self.listeners:
            ent.async_write_ha_state()

    # --- data in ---------------------------------------------------------
    async def async_process(self, data: dict) -> None:
        rt = (data or {}).get("realtime") or {}
        try:
            pi, pe, r = rt.get("pi") or rt.get("p"), rt.get("pe") or [0, 0, 0, 0], rt.get("r")
            p = [float(pi[i]) - float(pe[i] if len(pe) > i else 0) for i in (1, 2, 3)]
            q = [float(r[i]) for i in (1, 2, 3)] if r and len(r) > 3 else None
        except (TypeError, ValueError, IndexError):
            return
        results = await self.hass.async_add_executor_job(self._feed, _now(), p, q)
        for res in results:
            payload = {
                "cycle_id": res.cycle_id,
                "power_w": round(res.cycle.total_w),
                "duration_s": round(res.cycle.duration or 0),
                "phases": res.cycle.n_phases,
                "label": res.label,
                "score": round(res.score, 2),
                "alternatives": [{"name": s.name, "score": round(v, 2)} for s, v in res.alternatives],
            }
            if res.status == "masked":
                continue
            if res.source == "context":
                payload["suggestion"] = res.label
            if res.label and res.status in ("auto", "labelled"):
                self.seen[res.label] = {"start": res.cycle.start, "end": res.cycle.end or _now(),
                                        "power_w": round(res.cycle.total_w)}
            self.last = payload
            known = res.status in ("auto", "labelled")
            self.hass.bus.async_fire(EVENT_DETECTED if known else EVENT_UNKNOWN, payload)
        if results or self._energy_day != dt_util.now().date().isoformat():
            await self.hass.async_add_executor_job(self.refresh_energy)
        if results or _now() - self._stats_at > 60:
            await self.hass.async_add_executor_job(self.refresh_stats)
            self.async_auto_pick()
            if self.on_new_appliance:
                self.on_new_appliance()      # measured and recognised appliances get their entity
            if not results:
                for ent in self.listeners:
                    if getattr(ent, "is_status", False):
                        ent.async_write_ha_state()
        if results:
            for ent in self.listeners:
                ent.async_write_ha_state()

    # --- learning from recorded history ------------------------------------
    def _own_entity(self, key: str, idx: int) -> str | None:
        return er.async_get(self.hass).async_get_entity_id(
            "sensor", DOMAIN, f"{self.entry.entry_id}_{key}_{idx}")

    async def _async_states(self, start: datetime, end: datetime, entity_ids: list[str]):
        from homeassistant.components.recorder import get_instance, history

        return await get_instance(self.hass).async_add_executor_job(partial(
            history.get_significant_states, self.hass, start, end, entity_ids,
            include_start_time_state=True, significant_changes_only=False,
            minimal_response=True, no_attributes=True))

    async def async_backfill_today(self) -> None:
        """Today's energy and cost of the measured devices from the recorder (after a restart or update)."""
        if self.store.rejudge:
            def again() -> tuple[int, int]:
                reset = self.store.reset_auto(BIG_W, lambda label: bool(HAN_DEVICE.search(label)))
                return reset, self.engine.reclassify()
            reset, named = await self.hass.async_add_executor_job(again)
            self.store.rejudge = False
            _LOGGER.info("Big automatic names decided again with the evidence: %s reset, %s named", reset, named)
        if "recorder" not in self.hass.config.components or not self.meters.meters:
            return
        start = dt_util.start_of_local_day()
        end = dt_util.utcnow()
        ids = [eid for eid, m in self.meters.meters.items() if not m.mirror]
        try:
            states = await self._async_states(start, end, ids)
        except Exception as err:  # noqa: BLE001 - the recorder may be busy or purged; live data still counts
            _LOGGER.debug("No history for today's appliance energy: %s", err)
            return
        now, done = end.timestamp(), 0
        for eid, rows in (states or {}).items():
            m = self.meters.meters.get(eid)
            if m is None:
                continue
            current = self.hass.states.get(eid)
            unit = str((current.attributes.get("unit_of_measurement") if current else None) or "W").lower()
            points = []
            for row in rows:
                state = row.get("state") if isinstance(row, dict) else getattr(row, "state", None)
                changed = (row.get("last_changed") or row.get("last_updated")) if isinstance(row, dict) \
                    else getattr(row, "last_changed", None)
                ts = _timestamp(changed)
                value = to_float(state)
                if ts is None:
                    continue
                # "unavailable" ends the interval before it: the power is not known from then on
                points.append((max(ts, start.timestamp()), 0.0 if value is None else
                               (value * 1000.0 if unit == "kw" else value)))
            wh = cost = peak = 0.0
            for (t0, w), (t1, _) in zip(points, [*points[1:], (now, 0.0)]):
                if w <= 0 or t1 <= t0:
                    continue
                part = w * (t1 - t0) / 3600.0
                wh += part
                peak = max(peak, w)
                price = self.price_at(t0) if self.price_at else None
                if price is not None:
                    cost += part / 1000.0 * price / 100.0
            if wh > m.wh:                      # the recorder saw the whole day; live counting only part of it
                m.wh, m.cost = wh, max(m.cost, cost)
            m.peak = max(m.peak, peak)
            done += 1
        _LOGGER.info("Today's energy of %s measured devices read from history", done)
        await self._async_peaks(ids)
        await self._async_counter_bases(start)
        try:
            await self.async_refresh_thermal()
            self._unsub.append(async_track_time_interval(
                self.hass, self.async_refresh_thermal, timedelta(seconds=THERMAL_EVERY_S)))
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Fridges and freezers could not be read from their temperatures: %s", err)
        try:
            await self.async_match_series()
        except Exception as err:  # noqa: BLE001 - a bonus; the rest works without it
            _LOGGER.warning("Temperature series could not be compared: %s", err)
        try:
            await self._async_history_usage()
        except Exception as err:  # noqa: BLE001 - past days are a bonus; today still counts live
            _LOGGER.warning("Past days could not be read from history: %s", err)
        await self.hass.async_add_executor_job(self.save_daily)
        def gone() -> None:
            if self.store.reset_gone_meters({m.name for m in self.meters.meters.values()}):
                self.engine.reclassify()
        await self.hass.async_add_executor_job(gone)
        try:
            await self._async_mask_charged()
        except Exception as err:  # noqa: BLE001 - a bonus
            _LOGGER.warning("Old charger events could not be checked: %s", err)
        self._ready = True
        self._drop_stale()
        if self.on_new_appliance:
            self.on_new_appliance()
        for ent in self.listeners:
            ent.async_write_ha_state()

    async def async_refresh_thermal(self, _now=None) -> None:
        """Fridges and freezers from their own temperature: when they run, and what they draw.

        The temperature falls while the compressor runs. The power is what the house draws more
        during those runs than just before them (the median over three days), so the appliance
        is found even when its 100 W step drowns among the other steps.
        """
        sensors = {eid: self._meter_names.get(eid) or self._names.get(eid, eid) for eid, kind in self._kind.items()
                   if kind == "temperature" and COOL_WORDS.search(self._names.get(eid, eid))}
        power_id = er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_pi_0")
        if not sensors or not power_id or "recorder" not in self.hass.config.components:
            self.thermal_note = f"sensors {len(sensors)}, power sensor {'found' if power_id else 'missing'}"
            return
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        since = dt_util.utcnow() - timedelta(days=3)
        try:
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, since, None, {power_id, *sensors}, "5minute", None,
                {"mean", "min"}))
        except Exception as err:  # noqa: BLE001
            self.thermal_note = f"no statistics: {err}"
            return
        rows = lambda eid, key="mean": [(float(r["start"]), float(r[key])) for r in (got or {}).get(eid, [])  # noqa: E731
                                        if r.get(key) is not None]
        state = self.hass.states.get(power_id)
        scale = 1000.0 if str((state.attributes.get("unit_of_measurement") if state else "W") or "W").lower() == "kw" else 1.0
        # the lowest reading of each five minutes: short spikes of other appliances do not disturb it
        power = [(t, v * scale) for t, v in rows(power_id, "min")]
        midnight, now = dt_util.start_of_local_day().timestamp(), dt_util.utcnow().timestamp()
        found: dict[str, dict] = {}
        past: dict[tuple[str, str], list[float]] = {}
        notes = [f"power readings {len(power)}"]
        for eid, name in sensors.items():
            name = self._meter_names.get(eid) or name       # renamed while the statistics were read
            temps = rows(eid)
            runs = series_mod.cooling_runs(temps)
            detail: dict = {}
            watts = series_mod.run_power(power, runs, detail)
            notes.append(f"{name}: {len(temps)} readings, {len(runs)} runs, {detail}")
            if watts is None or name in self._rejected or name in found:
                continue
            kwh = cost = 0.0
            for s, e in runs:
                if e <= midnight:               # an earlier day: kept for the week and month views
                    day = dt_util.as_local(dt_util.utc_from_timestamp(s)).date().isoformat()
                    past.setdefault((day, name), [0.0])[0] += watts * (e - s) / 3600.0 / 1000.0
                hours = max(0.0, min(e, now) - max(s, midnight)) / 3600.0
                price = self.price_at(max(s, midnight)) if self.price_at and hours else None
                kwh += watts * hours / 1000.0
                cost += watts * hours / 1000.0 * price / 100.0 if price is not None else 0.0
            last = temps[-1][0] if temps else 0.0
            found[name] = {"entity": eid, "power_w": round(watts), "kwh": kwh, "cost": round(cost, 3) if cost else None,
                           "pattern": series_mod.usage_pattern(runs, self._hour_of, [watts] * len(runs)),
                           "running": bool(runs) and runs[-1][1] >= last and now - last < 900,
                           "runs_today": sum(1 for s, e in runs if e > midnight), "day": midnight}
        self.thermal_note = "; ".join(notes)
        changed = set(found) != set(self.thermal)
        self.thermal = found
        # the first day read is not a whole day
        first = dt_util.as_local(dt_util.utc_from_timestamp(min((r[0] for r in power), default=now))).date().isoformat()
        rows = [(day, name, round(v[0], 2), None) for (day, name), v in past.items() if name in found and day != first]
        if rows:
            def keep():
                self.store.add_usage(rows)
                self.history = self.periods()
            await self.hass.async_add_executor_job(keep)
        if changed and self.on_new_appliance:
            self.on_new_appliance()
        for ent in self.listeners:
            ent.async_write_ha_state()

    def _series_name(self, entity: str, direction: str) -> str:
        """The appliance behind a temperature: the sensor's own name for a fridge or sauna, else the room and what it does."""
        name = self._names.get(entity, entity)
        if APPLIANCE_WORDS.search(name):
            return name
        words = {"sv": ("värme", "kyla"), "fi": ("lämmitys", "jäähdytys")}.get(
            (self.hass.config.language or "en")[:2], ("heating", "cooling"))
        return f"{name}: {words[0] if direction == 'heating' else words[1]}"

    async def async_match_series(self, days: int = 3, temps: dict | None = None) -> dict:
        """Compare every followed temperature with every kind of run over the last days, and
        name the runs a temperature clearly follows (a fridge, a freezer, a water heater)."""
        since = dt_util.utcnow() - timedelta(days=days)
        sensors = [eid for eid, kind in self._kind.items() if kind == "temperature"]
        if temps is None:
            if not sensors or "recorder" not in self.hass.config.components:
                return {}
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, since, None, set(sensors), "5minute", None, {"mean"}))
            temps = {eid: [(float(r["start"]), float(r["mean"])) for r in rows if r.get("mean") is not None]
                     for eid, rows in (got or {}).items()}
        temps = {eid: rows for eid, rows in temps.items() if len(rows) >= 50}

        def work() -> dict:
            groups: dict[str, list[tuple[float, float]]] = {}
            ids: dict[str, list[int]] = {}
            for r in self.store.runs_since(since.timestamp()):
                dp = [abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])]
                top = max(dp)
                bucket = cycle_bucket(sum(1 for v in dp if top and v >= 0.25 * top), sum(dp))
                groups.setdefault(bucket, []).append((r["start"], r["end"]))
                ids.setdefault(bucket, []).append(r["id"])
            found = series_mod.best_matches(temps, groups)
            rows, rules = [], {}
            for bucket, (entity, v) in found.items():
                name = self._series_name(entity, v["direction"])
                if name in self._rejected:
                    continue
                if (v["direction"] == "heating" and not household.room_heating(self.entry.options)
                        and not APPLIANCE_WORDS.search(self._names.get(entity, entity))):
                    continue        # district heating: a room getting warmer is not an electric heater
                rows.append((bucket, entity, name, v["direction"], v["share"], v["margin"], v["runs"]))
                rules[bucket] = {"bucket": bucket, "entity": entity, "name": name, **v}
                self.store.name_runs(ids[bucket], name, v["share"])
            self.store.save_series(rows)
            return rules

        self.series = await self.hass.async_add_executor_job(work)
        _LOGGER.info("Temperature series: %s kinds of runs matched (%s sensors compared)", len(self.series), len(temps))
        if self.series:
            await self.async_appliances_changed()
        return self.series

    async def _async_history_usage(self, days: int = 35) -> None:
        """Fill the week and month views, and today's always-on level, from what is already recorded.

        Total per day from the import counter's statistics, always-on from the lowest hourly mean
        of the total power, measured devices from their energy counters, and the appliances from
        the cycles in the learning database. Days that are already stored are left alone.
        """
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        reg = er.async_get(self.hass)
        own = lambda key: reg.async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_{key}")  # noqa: E731
        total_id, power_id = own("ic"), own("pi_0")
        today = dt_util.start_of_local_day()
        start = today - timedelta(days=days)
        stats = partial(statistics_during_period, self.hass, start, None)
        job = get_instance(self.hass).async_add_executor_job
        day_of = lambda row: dt_util.as_local(dt_util.utc_from_timestamp(row["start"])).date().isoformat()  # noqa: E731
        kwh = lambda eid, v: v / 1000.0 if str((self.hass.states.get(eid).attributes.get(  # noqa: E731
            "unit_of_measurement") if self.hass.states.get(eid) else "kWh") or "kWh").lower() == "wh" else v

        rows: list[tuple[str, str, float, float | None]] = []
        totals: dict[str, float] = {}
        if total_id:
            got = await job(partial(stats, {total_id}, "day", None, {"change"}))
            for r in (got or {}).get(total_id, []):
                if r.get("change") is not None:
                    totals[day_of(r)] = max(0.0, kwh(total_id, r["change"]))
        base: dict[str, float] = {}
        if power_id:
            got = await job(partial(stats, {power_id}, "hour", None, {"mean"}))
            unit = str((self.hass.states.get(power_id).attributes.get("unit_of_measurement")
                        if self.hass.states.get(power_id) else "W") or "W").lower()
            for r in (got or {}).get(power_id, []):
                if r.get("mean") is None:
                    continue
                w = r["mean"] * 1000.0 if unit == "kw" else r["mean"]
                day = day_of(r)
                base[day] = min(base.get(day, w), w)
        # the total price of each past hour: the HAN's recorded energy price plus margin, transfer and tax
        prices: dict[int, float] = {}
        price_id = own("price_current")
        if price_id and self.price_for:
            got = await job(partial(stats, {price_id}, "hour", None, {"mean"}))
            for r in (got or {}).get(price_id, []):
                if r.get("mean") is not None:
                    when = dt_util.as_local(dt_util.utc_from_timestamp(r["start"]))
                    prices[int(r["start"]) // 3600] = self.price_for(r["mean"], when)
        this_day = today.date().isoformat()
        if self.meters.base_w is None and this_day in base:
            self.meters.base_w = base[this_day]          # today's always-on level, without waiting
        measured: dict[str, dict[str, list[float]]] = {}       # day -> name -> [kWh, cost]
        counters = {c: m.name for eid, c in self._counters.items()
                    if (m := self.meters.meters.get(eid)) is not None and m.name in self.metered_appliances()}
        if counters:
            got = await job(partial(stats, set(counters), "hour", None, {"change"}))
            for cid, name in counters.items():
                for r in (got or {}).get(cid, []):
                    if r.get("change") is None:
                        continue
                    used = max(0.0, kwh(cid, r["change"]))
                    acc = measured.setdefault(day_of(r), {}).setdefault(name, [0.0, 0.0])
                    acc[0] += used
                    acc[1] += used * prices.get(int(r["start"]) // 3600, 0.0) / 100.0
        def cycles():
            out: dict[str, dict[str, list[float]]] = {}
            for label, begin, _end, wh in self.store.cycle_spans(start.timestamp()):
                label = self._alias.get(label, label)
                day = dt_util.as_local(dt_util.utc_from_timestamp(begin)).date().isoformat()
                price = prices.get(int(begin) // 3600)
                acc = out.setdefault(day, {}).setdefault(label, [0.0, 0.0])
                acc[0] += wh / 1000.0
                acc[1] += wh / 1000.0 * price / 100.0 if price is not None else 0.0
            return out
        estimated = await self.hass.async_add_executor_job(cycles)
        have = await self.hass.async_add_executor_job(self.store.usage_days)
        shown = self.appliances()
        for day, total in totals.items():
            if day == this_day:
                continue            # (stored days keep their kWh; only a missing cost is filled in)
            exact = measured.get(day, {})
            rough = {n: v for n, v in estimated.get(day, {}).items() if n in shown and n not in exact}
            room = max(0.0, total - sum(v[0] for v in exact.values()))
            est = sum(v[0] for v in rough.values())
            scale = min(1.0, room / est) if est else 1.0
            for n, (k, c) in exact.items():
                rows.append((day, n, round(k, 2), round(c, 3) if c else None))
            for n, (k, c) in rough.items():
                rows.append((day, n, round(k * scale, 2), round(c * scale, 3) if c else None))
            known = sum(v[0] for v in exact.values()) + est * scale
            rows.append((day, "__total__", round(total, 2), None))
            rows.append((day, "__base__", round(min(base.get(day, 0.0) * 24 / 1000.0, max(0.0, total - known)), 2), None))
        if rows:
            await self.hass.async_add_executor_job(self.store.add_usage, rows)
        _LOGGER.info("Week and month views filled from history: %s days", len({r[0] for r in rows}))

    async def _async_counter_bases(self, midnight: datetime) -> None:
        """What each device's energy counter showed at midnight (from the hourly statistics)."""
        counters = set(self._counters.values())
        if not counters:
            return
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, midnight - timedelta(hours=1), midnight + timedelta(hours=1),
                counters, "hour", None, {"state"}))
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("No statistics for the energy counters: %s", err)
            return
        for eid, counter in self._counters.items():
            rows = (got or {}).get(counter) or []
            state = self.hass.states.get(counter)
            if not rows or rows[0].get("state") is None or state is None:
                continue
            unit = str(state.attributes.get("unit_of_measurement") or "kWh").lower()
            value = float(rows[0]["state"])            # the hour that ended at midnight
            self._counter_base[eid] = value / 1000.0 if unit == "wh" else value * 1000.0 if unit == "mwh" else value

    def usage_runs(self, since: float, limit: int = 2000) -> list[list]:
        """Executor: one row per use of a named appliance: the pulses of one use grouped together.

        [name, start, end, pulses, on_seconds, wh]. The energy is the sum over the pulses
        (power times its own time), not the power times the whole span.
        """
        runs: dict[str, list] = {}
        out: list[list] = []
        for r in self.store.named_cycles(since):
            name = self._alias.get(r["label"], r["label"])
            on = r["end"] - r["start"]
            wh = (abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])) * on / 3600.0
            run = runs.get(name)
            if run is not None and r["start"] - run[2] <= self._hold(name):
                run[2], run[3], run[4], run[5] = max(run[2], r["end"]), run[3] + 1, run[4] + on, run[5] + wh
            else:
                run = runs[name] = [name, r["start"], r["end"], 1, on, wh]
                out.append(run)
        return [[n, round(a, 1), round(b, 1), k, round(on), round(wh, 1)] for n, a, b, k, on, wh in out[-limit:]]

    async def _async_mask_charged(self) -> None:
        """Old unknown events of 3 kW or more that happened while a measured charger was drawing
        about that much (from its recorded power) are the charger's: do not ask about them."""
        chargers = {eid: m for eid, m in self.meters.meters.items() if m.role == "charger"}
        if not chargers or "recorder" not in self.hass.config.components:
            return
        rows = await self.hass.async_add_executor_job(self.store.unknown, 500)
        big = [r for r in rows if abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]) >= BIG_W]
        if not big:
            return
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        first = dt_util.utc_from_timestamp(min(r["start"] for r in big) - 600)
        try:
            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, first, None, set(chargers), "5minute", None, {"mean", "max"}))
        except Exception as err:  # noqa: BLE001 - a bonus
            _LOGGER.debug("No statistics for the chargers: %s", err)
            return
        series: dict[str, list[tuple[float, float]]] = {}
        for eid, stats in (got or {}).items():
            state = self.hass.states.get(eid)
            kw = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower() == "kw"
            series[eid] = [(float(s["start"]), (s.get("max") or s.get("mean") or 0.0) * (1000.0 if kw else 1.0))
                           for s in stats]
        done = 0
        for r in big:
            watts = abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])
            for eid, points in series.items():
                near = [w for t, w in points if t - 300 <= r["start"] <= t + 600]      # this and the next reading
                if near and max(near) >= 0.6 * watts:
                    await self.hass.async_add_executor_job(self.store.mask, r["id"], chargers[eid].name)
                    done += 1
                    break
        if done:
            _LOGGER.info("%s old events were a measured charger's own", done)
            await self.hass.async_add_executor_job(self.refresh_stats)

    async def _async_peaks(self, ids: list[str]) -> None:
        """The highest power of each measured device in the last two weeks (from the statistics),
        so that standby is told from running right after a restart."""
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period

            got = await get_instance(self.hass).async_add_executor_job(partial(
                statistics_during_period, self.hass, dt_util.utcnow() - timedelta(days=14), None,
                set(ids), "day", None, {"max"}))
        except Exception as err:  # noqa: BLE001 - statistics are a bonus
            _LOGGER.debug("No statistics for the measured devices: %s", err)
            return
        for eid, rows in (got or {}).items():
            m = self.meters.meters.get(eid)
            state = self.hass.states.get(eid)
            if m is None or not rows:
                continue
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            top = max((r.get("max") or 0.0) for r in rows)
            m.peak = max(m.peak, top * 1000.0 if unit == "kw" else top)
        # Sensors without statistics (some plugs): their highest value in the last three days of history.
        missing = [eid for eid in ids if not (got or {}).get(eid) and 0 < self.meters.meters[eid].watts][:10]
        if not missing:
            return
        try:
            states = await self._async_states(dt_util.utcnow() - timedelta(days=3), dt_util.utcnow(), missing)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("No history for the measured devices: %s", err)
            return
        for eid, rows in (states or {}).items():
            m, state = self.meters.meters.get(eid), self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            values = [to_float(r.get("state") if isinstance(r, dict) else getattr(r, "state", None)) for r in rows]
            top = max((v for v in values if v is not None), default=0.0)
            if m is not None:
                m.peak = max(m.peak, top * 1000.0 if unit == "kw" else top)

    async def async_learn_from_history(self, days: int = 7,
                                       phase_entities: list[str] | None = None) -> dict:
        """Replay recorded history through the engine to find past appliance cycles.

        Runs in the background, stores what it finds like live detection does, and
        fires no events, so no notifications are sent for old cycles.
        """
        if self._replaying:
            raise HomeAssistantError("Learning from history is already running")
        if phase_entities:
            power, export, reactive = list(phase_entities), [], []
        else:
            power = [self._own_entity("pi", i) for i in (1, 2, 3)]
            export = [self._own_entity("pe", i) for i in (1, 2, 3)]
            reactive = [self._own_entity("r", i) for i in (1, 2, 3)]
            export = export if all(export) else []
            reactive = reactive if all(reactive) else []
        if not all(power):
            raise HomeAssistantError("Could not find the power sensors for L1-L3")
        mask = list(self.entry.options.get("appliance_mask_entities") or [])
        ctx = list(self.entry.options.get("appliance_context_entities") or [])
        step = float(self.entry.options.get("update_interval", 10))
        end = dt_util.utcnow()
        start = end - timedelta(days=days)
        self._replaying = True
        summary: Counter = Counter()
        self._history_progress(0, days, summary, start)
        try:
            # Small entities first: when the EV charged, and when hint devices changed.
            spans: list[tuple[float, float]] = []
            if mask or ctx:
                small = await self._async_states(start, end, mask + ctx)
                spans, hints = await self.hass.async_add_executor_job(
                    self._prepare_small, small, mask, ctx, end.timestamp())
                summary["hints"] = hints
            engine = await self.hass.async_add_executor_job(self._history_engine, spans)
            # Power one day at a time, to keep memory low on small machines.
            chunk_start = start
            while chunk_start < end:
                chunk_end = min(chunk_start + timedelta(days=1), end)
                # The measured devices' readings a matching window past the day, for steps at its end.
                states = await self._async_states(chunk_start, chunk_end + timedelta(seconds=MATCH_WINDOW_S),
                                                  power + export + reactive + self._history_meter_ids())
                await self.hass.async_add_executor_job(
                    self._replay_chunk, engine, states, power, export, reactive,
                    chunk_start.timestamp(), chunk_end.timestamp(), step, summary)
                chunk_start = chunk_end
                self._history_progress(
                    round((chunk_start - start) / timedelta(days=1)), days, summary, start)
        finally:
            self._replaying = False
            self.history_running = None
            self.stats = {**self.stats, "history_running": None}
        for ent in self.listeners:
            ent.async_write_ha_state()
        result = {
            "days": days,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "cycles_found": summary["cycles"],
            "unknown": summary["new"],
            "with_suggestion": summary["suggested"],
            "recognised": summary["auto"],
            "masked": summary["masked"],
            "already_known": summary["duplicates"],
            "hint_changes": summary["hints"],
        }
        _LOGGER.info("Learned from history: %s", result)
        self.last_history = {**result, "ran_at": dt_util.utcnow().isoformat()}
        await self.hass.async_add_executor_job(self.refresh_stats)
        for ent in self.listeners:
            ent.async_write_ha_state()
        return result

    @callback
    def _history_progress(self, done: int, days: int, summary: Counter, start: datetime) -> None:
        """Show how far learning from history has come, on the status sensor."""
        self.history_running = {
            "days_done": done, "days": days, "cycles_found": summary["cycles"],
            "started": dt_util.utcnow().isoformat() if done == 0
            else (self.history_running or {}).get("started"),
            "from": start.isoformat()}
        self.stats = {**self.stats, "history_running": self.history_running}
        for ent in self.listeners:
            if getattr(ent, "is_status", False):
                ent.async_write_ha_state()

    @staticmethod
    def _points(items) -> list[tuple[float, str]]:
        out = []
        for it in items or []:
            if isinstance(it, dict):
                state, lc = it.get("state"), it.get("last_changed")
                if isinstance(lc, (int, float)):
                    ts = float(lc)
                else:
                    parsed = dt_util.parse_datetime(str(lc)) if lc is not None else None
                    if parsed is None:
                        continue
                    ts = parsed.timestamp()
            else:
                state, ts = it.state, it.last_changed.timestamp()
            out.append((ts, state))
        return out

    def _prepare_small(self, states, mask, ctx, end_ts):
        spans: list[tuple[float, float]] = []
        for eid in mask:
            spans += on_spans(self._points(states.get(eid)), CHARGING_STATES, end_ts)
        rows = []
        for eid in ctx:
            rows += [(ts, eid, s) for ts, s in context_changes(self._points(states.get(eid)))]
        added = self.store.add_context_many(rows) if rows else 0
        return spans, added

    def _history_engine(self, spans):
        engine = NilmEngine(self.store, library=self.engine.library,
                            mask_pred=lambda ts: any(a <= ts <= b for a, b in spans),
                            model=self.engine.model)
        engine.skip_existing = True
        # The measured devices as they were then, from their own recorded power (see _replay_chunk).
        meters = self.meters.copy_known()
        engine.namer = lambda cyc: self._metered(meters, cyc)
        engine.history_meters = meters
        return engine

    def _history_meter_ids(self) -> list[str]:
        """Measured devices whose recorded power names past steps (not the copies of the meter itself)."""
        return [eid for eid, m in self.meters.meters.items() if not m.mirror]

    def _meter_points(self, states, ids: list[str]) -> dict[str, list[tuple[float, float | None]]]:
        """Recorded power of the measured devices in watts (the unit is the one the sensor has now)."""
        out = {}
        for eid in ids:
            state = self.hass.states.get(eid)
            unit = str((state.attributes.get("unit_of_measurement") if state else None) or "W").lower()
            k = 1000.0 if unit == "kw" else 1.0
            out[eid] = [(ts, None if (v := to_float(s)) is None else v * k) for ts, s in self._points(states.get(eid))]
        return out

    def _replay_chunk(self, engine, states, power, export, reactive, start, end, step, summary):
        def series(eid):
            return [(ts, to_float(s)) for ts, s in self._points(states.get(eid))]

        found = 0
        meters = getattr(engine, "history_meters", None)
        points = self._meter_points(states, list(meters.meters)) if meters is not None else {}
        pos = dict.fromkeys(points, 0)
        primed = getattr(engine, "history_primed", None)
        if primed is None:
            primed = engine.history_primed = set()
            engine.history_fed = {}
        fed = engine.history_fed                        # entity -> last reading fed (days overlap by the window)

        def meters_until(t: float) -> None:
            # A step is named when it ends, from the devices' changes around its start: feed them
            # up to the matching window ahead, as a live sensor would have reported them by then.
            for eid, rows in points.items():
                i = pos[eid]
                while i < len(rows) and rows[i][0] <= t:
                    at, watts = rows[i]
                    i += 1
                    if at <= fed.get(eid, float("-inf")):
                        continue                    # fed already from the day before
                    fed[eid] = at
                    if watts is None:
                        meters.mark(eid, at)
                        primed.discard(eid)                   # unknown meanwhile: the next reading is a level
                    elif eid not in primed:
                        meters.meters[eid].watts = watts      # the level it had when the replay began
                        primed.add(eid)
                    else:
                        meters.set_value(eid, at, watts)
                pos[eid] = i

        for ts, p, q in resample([series(e) for e in power], start, end, step,
                                 [series(e) for e in export] or None,
                                 [series(e) for e in reactive] or None):
            summary["samples"] += 1
            if points:
                meters_until(ts + MATCH_WINDOW_S)
            for res in engine.feed(ts, p, q):
                found += 1
                summary[res.status] += 1
                if res.source == "context":
                    summary["suggested"] += 1
        summary["cycles"] += found
        # cycles not stored again because live detection or an earlier run already has them
        summary["duplicates"] = engine.skipped

    # --- lifecycle -----------------------------------------------------
    def start(self) -> None:
        mask = list(self.entry.options.get("appliance_mask_entities") or [])
        ctx = list(self.entry.options.get("appliance_context_entities") or [])
        if mask:
            self._unsub.append(async_track_state_change_event(self.hass, mask, self._on_mask))
            for eid in mask:
                st = self.hass.states.get(eid)
                if st is not None and str(st.state).lower() in CHARGING_STATES:
                    self._mask_open[eid] = _now() - 60
        if ctx:
            for eid in ctx:
                st = self.hass.states.get(eid)
                self._names.setdefault(eid, (st.attributes.get("friendly_name") if st else None) or eid)
            self._unsub.append(async_track_state_change_event(self.hass, ctx, self._on_context))
        if self.entry.options.get("appliance_auto_hints", True):
            auto = [e for e in self._discover() if e not in ctx]
            if auto:
                self._unsub.append(async_track_state_change_event(self.hass, auto, self._on_auto))
            _LOGGER.info("Appliance learning follows %s devices automatically (%s metered)",
                         len(auto), len(self.meters.meters))

    def purge_stale_hints(self) -> None:
        """Executor: forget hints from devices no longer followed (excluded since they were learned)."""
        keep = set(self._kind) | set(self.entry.options.get("appliance_context_entities") or [])
        names = set(self._names.values()) | set(self.appliances())
        removed, cleared = self.store.purge_hints(keep, names)
        if removed or cleared:
            _LOGGER.info("Forgot %s hint counts and %s suggestions from devices no longer followed",
                         removed, cleared)
        # ... and hints that cannot be true (a fridge at 6 kW on three phases), from before 1.21.4
        sigs = self.engine.library.sigs
        removed, cleared = self.store.purge_impossible(
            lambda who, phases, watts, is_entity: name_fits(
                sigs, self._names.get(who, who) if is_entity else who, phases, watts))
        if removed or cleared:
            _LOGGER.info("Forgot %s hint counts and %s names from hints that cannot be true", removed, cleared)

    async def async_stop(self) -> None:
        for u in self._unsub:
            u()
        self._unsub.clear()
        if self._edit_timer:
            self._edit_timer()
            self._edit_timer = None
        await self.hass.async_add_executor_job(self.store.close)


MODEL_FILE = f"{DOMAIN}_appliance_model.json"


def _load_model(path: str) -> Model | None:
    """Load the trained model if the user has put one in the config folder."""
    try:
        m = Model.load(path)
    except FileNotFoundError:
        return None
    except Exception as err:  # bad file must never break the integration
        _LOGGER.warning("Ignoring appliance model %s: %s", path, err)
        return None
    _LOGGER.info("Loaded appliance model (%s classes)", len(m.classes))
    return m


OWNER = "learning_owner"     # the entry whose runtime is running now (cleared when it stops)
LEGACY_DB = f"{DOMAIN}_appliances.db"   # before 1.1.0: one database for every HAN


def db_path(hass: HomeAssistant, entry_id: str) -> str:
    """Each HAN has its own learning database, so one HAN can never clean up another's appliances."""
    return hass.config.path(f".storage/{DOMAIN}_appliances_{entry_id}.db")


def _claim_legacy_db(legacy: str, own: str) -> None:
    """The shared database of the development builds becomes the first learning HAN's own."""
    if not os.path.exists(legacy) or os.path.exists(own):
        return
    # the database last: until it has moved, an interrupted move is simply done again
    for suffix in ("-journal", "-wal", "-shm", ""):
        if os.path.exists(legacy + suffix):
            os.replace(legacy + suffix, own + suffix)


def learning_owner(hass: HomeAssistant) -> str | None:
    """The one HAN whose appliance learning runs: the oldest entry that has it on and is enabled.

    The services and the dashboard address one runtime, so the choice must not move between HANs on
    its own: derived from the entries (kept in their order across restarts), never from which entry
    happened to start first. Each HAN keeps its own database (db_path), so a change of owner loses
    nothing.
    """
    for e in hass.config_entries.async_entries(DOMAIN):
        if e.options.get("appliance_learning") and e.disabled_by is None:
            return e.entry_id
    return None


def release_nilm(hass: HomeAssistant, entry_id: str) -> None:
    data = hass.data.get(DOMAIN, {})
    if data.get(OWNER) == entry_id:
        data.pop(OWNER, None)


async def async_setup_nilm(hass: HomeAssistant, entry) -> NilmRuntime | None:
    if not entry.options.get("appliance_learning", False):
        return None
    data = hass.data.setdefault(DOMAIN, {})
    owner = learning_owner(hass)
    if owner != entry.entry_id or data.get(OWNER) not in (None, entry.entry_id):
        _LOGGER.warning("Appliance learning is on for another Cozify HAN. It works for one HAN at a time "
                        "for now, so it stays off for %s", entry.title)
        return None
    data[OWNER] = entry.entry_id
    store = rt = None
    try:
        path = db_path(hass, entry.entry_id)
        await hass.async_add_executor_job(_claim_legacy_db, hass.config.path(f".storage/{LEGACY_DB}"), path)
        store = await hass.async_add_executor_job(Store, path)
        model = await hass.async_add_executor_job(_load_model, hass.config.path(MODEL_FILE))
        # Building the engine reads the seed library and the local database: keep it off the event loop.
        rt = await hass.async_add_executor_job(NilmRuntime, hass, entry, store, model)
        rt.start()
        await hass.async_add_executor_job(rt.purge_stale_hints)
        await hass.async_add_executor_job(rt.refresh_stats)
        rt.async_auto_pick()
    except Exception:  # learning must never take the meter sensors down with it
        _LOGGER.exception("Appliance learning could not start; the meter sensors work without it")
        try:
            if rt is not None:
                await rt.async_stop()
            elif store is not None:
                await hass.async_add_executor_job(store.close)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Cleaning up after the failed start failed too", exc_info=True)
        release_nilm(hass, entry.entry_id)
        return None
    entry.runtime_data.nilm = rt

    return rt

@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register the appliance learning actions once, when the integration loads.

    The runtime is replaced every time an entry reloads (e.g. after changing options), so the actions
    look it up at call time and refuse when learning is not on.
    """
    def _runtime() -> NilmRuntime:
        runtimes = [rt for e in hass.config_entries.async_loaded_entries(DOMAIN)
                    if isinstance(rt := getattr(getattr(e, "runtime_data", None), "nilm", None), NilmRuntime)]
        if not runtimes:
            raise ServiceValidationError("Appliance learning is not turned on")
        return runtimes[-1]

    async def _cycle(cur: NilmRuntime, cycle_id: int) -> None:
        """An action on an event that does not exist must fail, not do nothing."""
        if await hass.async_add_executor_job(cur.store.get_cycle, cycle_id) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_cycle",
                                         translation_placeholders={"cycle_id": str(cycle_id)})

    async def _label(call: ServiceCall) -> None:
        cur = _runtime()
        await _cycle(cur, call.data["cycle_id"])
        await hass.async_add_executor_job(
            cur.engine.label, call.data["cycle_id"], call.data["name"], call.data["category"])
        await cur.async_appliances_changed()

    async def _ignore(call: ServiceCall) -> None:
        cur = _runtime()
        await _cycle(cur, call.data["cycle_id"])
        await hass.async_add_executor_job(cur.store.ignore, call.data["cycle_id"])
        await hass.async_add_executor_job(cur.refresh_stats)
        for ent in cur.listeners:
            ent.async_write_ha_state()

    async def _history(call: ServiceCall) -> ServiceResponse:
        cur = _runtime()
        # a dashboard names its HAN: one generated before learning moved must not start it on another
        if call.data.get("entry_id") not in (None, cur.entry.entry_id):
            raise HomeAssistantError("Appliance learning runs for another Cozify HAN; reload the dashboard")
        return await cur.async_learn_from_history(
            call.data["days"], call.data.get("phase_entities"))

    async def _export(call: ServiceCall) -> ServiceResponse:
        cur = _runtime()
        days = call.data.get("days")
        since = _now() - days * 86400 if days else 0.0
        total, rows = await hass.async_add_executor_job(
            cur.store.export_cycles, since, call.data["offset"], call.data["limit"])
        return {"total": total, "offset": call.data["offset"], "columns": list(cur.store.EXPORT_COLS),
                "rows": rows, "household": household.summary(cur.entry.options),
                "described": describe.summary(cur.entry.options.get(describe.DESCRIBED)),
                "run_columns": ["name", "start", "end", "pulses", "on_seconds", "wh"],
                "runs": await hass.async_add_executor_job(cur.usage_runs, since),
                "measured": sorted(cur.metered_appliances()),
                "hints": await hass.async_add_executor_job(cur.hint_rows)}

    if not hass.services.has_service(DOMAIN, "label_cycle"):
        hass.services.async_register(DOMAIN, "label_cycle", _label, SERVICE_LABEL)
        hass.services.async_register(DOMAIN, "ignore_cycle", _ignore, SERVICE_IGNORE)
    if not hass.services.has_service(DOMAIN, "learn_from_history"):
        hass.services.async_register(DOMAIN, "learn_from_history", _history, SERVICE_HISTORY,
                                     supports_response=SupportsResponse.OPTIONAL)
    if not hass.services.has_service(DOMAIN, "export_cycles"):
        hass.services.async_register(DOMAIN, "export_cycles", _export, SERVICE_EXPORT,
                                     supports_response=SupportsResponse.ONLY)
