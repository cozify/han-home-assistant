"""Devices that measure their own power (EV chargers, smart plugs), and temperature trends.

Pure Python without Home Assistant imports.

Metered devices are used two ways:
- Naming: a HAN cycle that starts when a metered device changes by about the same
  power gets that device's name directly.
- Subtraction: once it is known how a device's power is spread over the HAN phases
  (learned from minute averages, so slow cloud sensors work too), its power is
  subtracted from the HAN readings. The rest of the house stays visible while, for
  example, both cars charge.
"""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

MIN_CHANGE_W = 150.0        # device changes smaller than this are not used
SHARE_MIN_CHANGE_W = 300.0  # minute-to-minute change needed to learn phase shares
CAL_MIN_OBS = 12            # observations before an estimating device (a heat pump) is corrected to the meter
CAL_RANGE = (0.4, 2.5)      # ... and how far off its own figure may be
SHARE_MIN_OBS = 6           # minute observations (about three on/off changes) before a device is subtracted
MATCH_WINDOW_S = 45.0       # a device change this close to a cycle start names it
CHANGING_WINDOW_S = 60.0    # cycles starting this close to a subtracted device's change are masked
MIRROR_MIN_W = 150.0        # a sensor matching the meter itself above this ...
MIRROR_TOL = (25.0, 0.03)   # ... within max(25 W, 3 %) ...
MIRROR_HITS = 3             # ... for this many minutes (and mostly so) is the meter itself
TWIN_MIN_W = 300.0          # two devices both above this ...
TWIN_TOL = 0.15             # ... within 15 % of each other ...
TWIN_HITS = 3               # ... for this many minutes measure the same load (a car and its charger)
SAME_MIN_W = 20.0           # two devices that move in the same minute ...
SAME_MOVE_W = 5.0           # ... by at least this much ...
ENERGY_TWIN_MIN_KWH = 2.0   # a car and a charger with at least this much energy today ...
ENERGY_TWIN_TOL = 0.08      # ... the car at most this much below the charger: the same charging
COUNTER_MIN_KWH = 0.02      # two energy counters above this that both moved ...
COUNTER_MOVE_KWH = 0.001    # ... by at least this since the last reading ...
COUNTER_TOL = (0.002, 0.02) # ... and read the same (max(0.002 kWh, 2 %)) are one load too
SAME_TOL = (2.0, 0.02)      # ... to the same value (max(2 W, 2 %)) show one load: indoor units of one outdoor unit
RUNNING_W = 30.0            # a metered device counts as running above this ...
SETTLE_S = 300.0            # readings this soon after start-up are the starting level, not changes
STANDBY_STEP_W = 25.0       # a standby level wanders a little; less than this (or 30 %) is not a change
STANDBY_MAX_W = 100.0       # below this, a level that stays the same ...
STANDBY_AFTER_S = 1800.0    # ... this long is standby
RUNNING_SHARE = 0.3         # ... and above this share of its highest power (standby does not count)
LATE_WINDOW_S = 150.0       # a cloud sensor may report a change this long after the meter saw it
BASE_MINUTES = 10           # the always-on level is the lowest average over this many minutes
SHOWN_MIN_W = 100.0         # a measured device is shown once it has drawn this much ...
SHOWN_MIN_WH = 20.0         # ... or used this much energy today
PULSE_S = 60.0              # a rise and a fall this close together is a pulse
PULSED_N = 2                # this many pulses: the device is a pulsing load
PULSE_HOLD_S = 180.0        # a pulsing device stays "running" this long after its last pulse
MAX_GAP_S = 120.0           # longer gaps between readings are not counted as energy
ONE_LOAD_ROLES = {"charger", "vehicle", "climate"}   # twins of these roles measure one load, not two


@dataclass
class Meter:
    entity_id: str
    name: str
    watts: float = 0.0
    changes: deque = field(default_factory=lambda: deque(maxlen=50))   # (ts, delta_w)
    # regression through the origin, per phase: share_i = sxy_i / sxx
    sxx: float = 0.0
    sxy: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    n: int = 0
    # Another integration showing this same meter (its total or one of its phases).
    # Subtracting it would subtract the house from itself.
    mirror_hits: int = 0
    mirror_misses: int = 0
    # Another device that measures the same load: entity id -> minutes seen equal.
    twins: dict = field(default_factory=dict)
    peak: float = 0.0           # highest power seen
    ref: float = 0.0            # the level the power has stayed at ...
    ref_ts: float = 0.0         # ... since this time (0: since before we started watching)
    seen: bool = False          # a reading has arrived
    role: str = ""              # "charger" (fixed EV charger), "vehicle" (a car's own sensor) or ""
    last_on: float = 0.0        # when it last drew real power (a pulsing load reads 5 W between pulses)
    up_ts: float = 0.0          # its last rise ...
    short: int = 0              # ... and how many times it fell back within a minute of one
    wh: float = 0.0             # energy today
    cost: float = 0.0           # cost today (main currency unit)

    @property
    def mirror(self) -> bool:
        return self.mirror_hits >= MIRROR_HITS and self.mirror_hits > 4 * self.mirror_misses

    @property
    def pulsed(self) -> bool:
        """Switches faster than it reports: its readings lag the meter, so it is never subtracted."""
        return self.role == "" and self.short >= PULSED_N

    @property
    def estimates(self) -> bool:
        """A heat pump works its power out; a plug or a charger measures it."""
        return self.role == "climate"

    def scale(self) -> float:
        """What the meter sees per watt the device reports: 1 for a device that measures.

        A heat pump's own figure is an estimate. The meter moves when the compressor does, so the
        same comparison that finds its phase also tells how much the estimate is off.
        """
        if not self.estimates or self.pulsed or self.mirror or self.n < CAL_MIN_OBS or self.sxx <= 0:
            return 1.0
        total = sum(max(0.0, v / self.sxx) for v in self.sxy)
        return total if CAL_RANGE[0] <= total <= CAL_RANGE[1] else 1.0

    def shares(self) -> list[float] | None:
        if self.pulsed or self.mirror or self.n < SHARE_MIN_OBS or self.sxx <= 0:
            return None
        s = [min(1.0, max(0.0, v / self.sxx)) for v in self.sxy]
        total = sum(s)
        if self.estimates:
            s = [max(0.0, v / self.sxx) for v in self.sxy]
            total = sum(s)
            if not CAL_RANGE[0] <= total <= CAL_RANGE[1]:
                return None
        elif not 0.6 <= total <= 1.4:
            return None
        # All of the device's power passes this meter; a slow sensor only blurs the estimate.
        return [v / total for v in s]


class Meters:
    def __init__(self, on_learned: Callable[[Meter], None] | None = None) -> None:
        self.meters: dict[str, Meter] = {}
        self._on_learned = on_learned
        self.known_twins: set[frozenset] = set()        # pairs found earlier (kept over a restart)
        self.on_twin: Callable[[str, str], None] | None = None
        self._twin_miss: dict[frozenset, int] = {}
        self._minute: int | None = None
        self._acc_han = [0.0, 0.0, 0.0]
        self._acc_dev: dict[str, float] = {}
        self._acc_n = 0
        self._prev_han: list[float] | None = None
        self._prev_dev: dict[str, float] = {}
        self._last_ts: float | None = None
        self._born: float | None = None
        self._quiet: deque = deque(maxlen=BASE_MINUTES)   # the house without measured devices, per minute
        self.base_w: float | None = None                  # lowest ten-minute level today: what is always on
        self.price_at: Callable[[float], float | None] | None = None   # c/kWh at a time
        self._claimed: set[tuple[str, float]] = set()     # (entity id, change ts) already used to name a step
        self._load_claims: deque = deque(maxlen=20)       # (group, entity id, ts, W) of a car's, charger's or heat pump's

    def copy_known(self) -> Meters:
        """The same devices with what has been learned of them (phases, twins, copies of the meter),
        without their readings: for replaying recorded history."""
        out = Meters()
        for eid, m in self.meters.items():
            c = out.add(eid, m.name, m.sxx, m.sxy, m.n, role=m.role)
            c.mirror_hits, c.mirror_misses, c.short, c.twins = m.mirror_hits, m.mirror_misses, m.short, dict(m.twins)
        out.known_twins = set(self.known_twins)
        out._twin_miss = dict(self._twin_miss)
        return out

    # --- inputs -------------------------------------------------------------
    def add(self, entity_id: str, name: str, sxx=0.0, sxy=None, n=0, role: str = "") -> Meter:
        m = self.meters.get(entity_id) or Meter(entity_id, name)
        m.name, m.role = name, role
        if n:
            m.sxx, m.sxy, m.n = sxx, list(sxy or [0.0, 0.0, 0.0]), n
        self.meters[entity_id] = m
        return m

    def set_value(self, entity_id: str, ts: float, watts: float) -> None:
        m = self.meters.get(entity_id)
        if m is None:
            return
        delta = watts - m.watts
        if abs(delta) >= MIN_CHANGE_W:
            m.changes.append((ts, delta))
            if delta > 0:
                m.up_ts = ts
            elif m.up_ts and ts - m.up_ts <= PULSE_S:
                m.short += 1
        m.watts = watts
        if watts >= max(RUNNING_W, RUNNING_SHARE * m.peak):
            m.last_on = ts
        m.peak = max(m.peak, watts)
        if self._born is None:
            self._born = ts
        if not m.seen or ts - self._born < SETTLE_S:
            # the level it had when we started watching (devices report one by one after a restart)
            m.seen, m.ref = True, watts
        elif abs(watts - m.ref) > max(STANDBY_STEP_W, 0.3 * m.ref):
            m.ref, m.ref_ts = watts, ts

    def han_sample(self, ts: float, p: list[float]) -> None:
        """Feed every HAN reading; learns phase shares from minute averages."""
        if self._last_ts is not None and 0 < ts - self._last_ts <= MAX_GAP_S:
            hours = (ts - self._last_ts) / 3600.0
            price = self.price_at(ts) if self.price_at else None
            for m in self.meters.values():
                if m.watts > 0:
                    real = m.watts * m.scale()
                    m.wh += real * hours
                    if price is not None:
                        m.cost += real * hours / 1000.0 * price / 100.0
        self._last_ts = ts
        minute = int(ts // 60)
        if self._minute is not None and minute != self._minute and self._acc_n:
            self._close_minute()
        if minute != self._minute:
            self._minute = minute
            self._acc_han, self._acc_dev, self._acc_n = [0.0, 0.0, 0.0], {}, 0
        for i in range(3):
            self._acc_han[i] += p[i]
        for eid, m in list(self.meters.items()):
            self._acc_dev[eid] = self._acc_dev.get(eid, 0.0) + m.watts
        self._acc_n += 1

    def _close_minute(self) -> None:
        n = self._acc_n
        han = [v / n for v in self._acc_han]
        dev = {k: v / n for k, v in self._acc_dev.items()}
        self._check_mirrors(han, dev)
        self._check_twins(dev)
        shown = sum(dev.get(m.entity_id, 0.0) for m in self.shown())
        self._quiet.append(max(0.0, sum(han) - shown))
        if len(self._quiet) == BASE_MINUTES:
            level = sum(self._quiet) / BASE_MINUTES
            self.base_w = level if self.base_w is None else min(self.base_w, level)
        if self._prev_han is not None:
            dhan = [han[i] - self._prev_han[i] for i in range(3)]
            moved = {eid: value - self._prev_dev[eid] for eid, value in dev.items()
                     if eid in self._prev_dev and abs(value - self._prev_dev[eid]) >= SHARE_MIN_CHANGE_W}
            # Learn only when one load changed: a device alone, or a device together with its twin
            # (a car and its charger). With two loads changing at once the split cannot be told.
            loads = {self.group_of(eid) for eid in moved}
            if len(loads) == 1:
                for eid, d in moved.items():
                    m = self.meters[eid]
                    m.sxx += d * d
                    for i in range(3):
                        m.sxy[i] += dhan[i] * d
                    m.n += 1
                    if self._on_learned:
                        self._on_learned(m)
        self._prev_han, self._prev_dev = han, dev

    def _check_mirrors(self, han: list[float], dev: dict[str, float]) -> None:
        """Spot sensors that are this same meter seen through another integration."""
        targets = [sum(han), *han]
        if max(targets) < MIRROR_MIN_W:
            return
        for eid, value in dev.items():
            m = self.meters.get(eid)
            if m is None or value < MIRROR_MIN_W:
                continue
            same = any(t >= MIRROR_MIN_W and abs(value - t) <= max(MIRROR_TOL[0], MIRROR_TOL[1] * t)
                       for t in targets)
            if same:
                m.mirror_hits += 1
            else:
                m.mirror_misses += 1

    def _check_twins(self, dev: dict[str, float]) -> None:
        """A car and its charger both report the same charging: count it once."""
        hit = self._twin_hit
        big = [(eid, v) for eid, v in dev.items() if v >= TWIN_MIN_W and eid in self.meters]
        for i, (a, va) in enumerate(big):
            for b, vb in big[i + 1:]:
                if abs(va - vb) <= TWIN_TOL * max(va, vb):
                    hit(a, b)
        # Several indoor units of one heat pump each report the outdoor unit's power: the same
        # value, changing in the same minute. Counted once, whatever the power.
        moved = [(eid, v) for eid, v in dev.items() if eid in self.meters and eid in self._prev_dev
                 and abs(v - self._prev_dev[eid]) >= SAME_MOVE_W and max(v, self._prev_dev[eid]) >= SAME_MIN_W]
        for i, (a, va) in enumerate(moved):
            for b, vb in moved[i + 1:]:
                top = max(va, vb)
                if abs(va - vb) <= max(SAME_TOL[0], SAME_TOL[1] * top):
                    if top < TWIN_MIN_W:        # above it the rule before has counted this minute
                        hit(a, b)
                elif abs(va - vb) > TWIN_TOL * top:
                    pair = frozenset((a, b))
                    self._twin_miss[pair] = self._twin_miss.get(pair, 0) + 1

    def _twin_hit(self, a: str, b: str) -> None:
        self.meters[b].twins[a] = self.meters[b].twins.get(a, 0) + 1
        self.meters[a].twins[b] = self.meters[a].twins.get(b, 0) + 1
        pair = frozenset((a, b))
        if pair not in self.known_twins and self.is_twin(a, b):
            self.known_twins.add(pair)
            if self.on_twin:
                self.on_twin(a, b)

    def counters_read(self, kwh: dict[str, float]) -> None:
        """Energy counters of the measured devices, read now and then (entity id of the meter -> kWh).

        Two counters that have both moved since they were last compared and show the same value are
        one load, also when the devices report no power at all (indoor units of one heat pump). The
        movement is counted from the last comparison, not from the last reading: an idle heat pump
        adds a watt-hour in a quarter of an hour, less than one reading shows.
        """
        ref = getattr(self, "_ref_kwh", None)
        if ref is None:
            ref = self._ref_kwh = {}
        seen = [(e, v) for e, v in kwh.items() if e in self.meters and v >= COUNTER_MIN_KWH]
        for i, (a, va) in enumerate(seen):
            for b, vb in seen[i + 1:]:
                pair = frozenset((a, b))
                was = ref.get(pair)
                if was is None or va < was[a] or vb < was[b]:           # first sight, or a new day
                    ref[pair] = {a: va, b: vb}
                    continue
                if va - was[a] < COUNTER_MOVE_KWH or vb - was[b] < COUNTER_MOVE_KWH:
                    continue
                ref[pair] = {a: va, b: vb}
                top = max(va, vb)
                if abs(va - vb) <= max(COUNTER_TOL[0], COUNTER_TOL[1] * top):
                    self._twin_hit(a, b)
                elif abs(va - vb) > TWIN_TOL * top:
                    self._twin_miss[pair] = self._twin_miss.get(pair, 0) + 1

    def energy_read(self, kwh: dict[str, float]) -> None:
        """Today's energy of chargers and cars (entity id of the meter -> kWh), read now and then.

        A car and the charger it stood at show the same energy, the car a little less (losses).
        Seen three readings in a row, with no other charger as close, they are one load. This finds
        the pair after a restart too, when the charging is already over.
        """
        cars = [(e, v) for e, v in kwh.items() if e in self.meters and self.meters[e].role == "vehicle" and v >= ENERGY_TWIN_MIN_KWH]
        chargers = [(e, v) for e, v in kwh.items() if e in self.meters and self.meters[e].role == "charger" and v >= ENERGY_TWIN_MIN_KWH]
        seen = getattr(self, "_energy_seen", {})
        now: dict[frozenset, int] = {}
        for car, car_kwh in cars:
            close = [c for c, v in chargers if -0.02 * v <= v - car_kwh <= ENERGY_TWIN_TOL * v]
            if len(close) != 1 or self.is_twin(car, close[0]):
                continue
            pair = frozenset((car, close[0]))
            now[pair] = seen.get(pair, 0) + 1
            if now[pair] >= TWIN_HITS:
                for _ in range(TWIN_HITS):
                    self._twin_hit(car, close[0])
        self._energy_seen = now

    # --- outputs ------------------------------------------------------------
    def residual(self, p: list[float]) -> list[float]:
        """HAN per phase minus the devices whose phase shares are known."""
        out = list(p)
        for m in self.subtracted():
            if m.watts > 0:
                s, k = m.shares(), m.scale()
                for i in range(3):
                    out[i] -= m.watts * k * s[i]
        return out

    def is_twin(self, a: str, b: str) -> bool:
        ma = self.meters.get(a)
        if ma is None or b not in self.meters:
            return False
        pair = frozenset((a, b))
        if pair in self.known_twins:
            return True
        hits = ma.twins.get(b, 0)
        return hits >= TWIN_HITS and hits > 4 * self._twin_miss.get(pair, 0)

    def group_of(self, eid: str) -> str:
        """The device that stands for a load measured by several devices (the charger before the car)."""
        group = [eid, *(o for o in self.meters if o != eid and self.is_twin(eid, o))]
        return min(group, key=lambda e: self._rank(self.meters[e]))

    @staticmethod
    def _rank(m: Meter):
        """Charger before plug before car; then the more descriptive name."""
        return ({"charger": 0, "": 1, "vehicle": 2}.get(m.role, 1), -len(m.name), m.entity_id)

    def subtracted(self) -> list[Meter]:
        """Devices with known phase shares, each load once: the charger rather than the car."""
        out: list[Meter] = []
        for m in sorted(self.meters.values(), key=self._rank):
            if m.shares() and not any(self.is_twin(m.entity_id, o.entity_id) for o in out):
                out.append(m)
        return out

    def shown(self, unreliable: set[str] = frozenset()) -> list[Meter]:
        """Devices to show as appliances right away, each load once.

        A charger or a plug sits in the house's own wiring, so it is shown as soon as it has drawn
        power (unless it is in an excluded area or the meter never answers it). A car's own sensor
        also shows charging elsewhere, so it is shown only once the meter is seen to follow it.
        """
        out: list[Meter] = []
        for m in sorted(self.meters.values(), key=self._rank):
            if m.mirror:
                continue
            if m.peak < SHOWN_MIN_W and m.wh < SHOWN_MIN_WH:
                continue
            if m.role == "vehicle" and not m.shares():
                continue
            if any(self.is_twin(m.entity_id, o.entity_id) for o in out):
                continue
            out.append(m)
        return out

    def present(self, m: Meter) -> bool:
        """A car's own sensor counts only through its charger, or when no charger measures it."""
        return self.group_of(m.entity_id) == m.entity_id

    def reset_energy(self) -> None:
        self.base_w = None
        for m in self.meters.values():
            m.wh, m.cost = 0.0, 0.0

    def changing(self, ts: float, window: float = CHANGING_WINDOW_S) -> str | None:
        """Name of a subtracted device that changed power close to ts (its sensor may lag)."""
        for m in self.subtracted():
            if any(abs(ts - t) <= window for t, _ in list(m.changes)):
                return m.name
        return None

    def mark(self, entity_id: str, ts: float) -> None:
        """The device stopped reporting (unavailable): its power is unknown from now on."""
        m = self.meters.get(entity_id)
        if m is not None:
            m.changes.append((ts, 0.0))

    def charger_busy(self, ts: float, window: float = LATE_WINDOW_S) -> bool:
        """A charger changed its power, or stopped reporting, close to ts: steps then are its own."""
        return any(m.role == "charger" and any(abs(ts - t) <= window for t, _ in list(m.changes))
                   for m in self.meters.values())

    def running(self, m: Meter) -> bool:
        """Drawing real power, not only standby (a TV cabinet idling at 50 W is off)."""
        if m.watts < max(RUNNING_W, RUNNING_SHARE * m.peak):
            # between the pulses of one use (a coffee machine heating) it is still running
            return m.pulsed and m.last_on > 0 and (self._last_ts or 0.0) - m.last_on < PULSE_HOLD_S
        # a small load that has not changed for half an hour is standby, not something running
        steady = (self._last_ts or 0.0) - m.ref_ts
        return not (m.watts < STANDBY_MAX_W and steady > STANDBY_AFTER_S)

    def match(self, ts: float, total_w: float, window: float = MATCH_WINDOW_S) -> str | None:
        """Name of a device whose own power rose by about this much when the cycle started."""
        parts = self.explain(ts, total_w, window=window, pairs=False)
        return parts[0][0].name if parts else None

    def explain(self, ts: float, step_w: float, dp: list[float] | None = None,
                window: float = MATCH_WINDOW_S, pairs: bool = True) -> list[tuple[Meter, float, float]]:
        """The measured devices whose own power changed by this step: [(meter, change ts, change W)].

        A rise (step_w > 0) is matched with rises, a fall with falls. One device that changed by about
        the step is the answer. Two devices switching together (two heaters on their thermostats) are
        tried only when no single device fits, and only when exactly one pair fits: the step is left
        unexplained ([]) rather than named after the wrong devices. A single device that fits only
        loosely while a pair fits too is not trusted either. With the step's phases given, a device
        whose phases are known must have changed those phases. A change already used for another step
        is not used again.
        """
        tol = max(MIN_CHANGE_W, 0.2 * abs(step_w))
        cands = [(m, t, d) for m in self.meters.values() if not m.mirror
                 for t, d in list(m.changes)
                 if abs(t - ts) <= window and d * step_w > 0 and (m.entity_id, t) not in self._claimed
                 and not self._copy_used(m, t, d)]
        seen = {(m.entity_id, t): d * m.scale() for m, t, d in cands}      # as the meter sees it (a heat pump)
        singles = sorted(((abs(seen[m.entity_id, t] - step_w), m, t, d) for m, t, d in cands
                          if abs(seen[m.entity_id, t] - step_w) <= tol
                          and (dp is None or self._phases_fit([(m, d)], dp, tol))), key=lambda s: s[0])
        single = [singles[0][1:]] if singles else []
        if not pairs or (singles and singles[0][0] <= tol / 2):
            return single
        found: dict[frozenset, tuple[tuple, list]] = {}
        for i, (ma, ta, da) in enumerate(cands):
            for mb, tb, db in cands[i + 1:]:
                if ma is mb or (self._one_load(ma) and self.group_of(ma.entity_id) == self.group_of(mb.entity_id)):
                    # One device twice, a car and its charger, or indoor units of one heat pump (one load).
                    # Two plugs that only look
                    # alike (two equal heaters running in the same minutes) are still two loads: a step
                    # of both their changes together says so.
                    continue
                err = abs(seen[ma.entity_id, ta] + seen[mb.entity_id, tb] - step_w)
                if err > tol or (dp is not None and not self._phases_fit([(ma, da), (mb, db)], dp, tol)):
                    continue
                # a car and its charger (or indoor units of one heat pump) are one load: with a third
                # device they are one explanation, named after the one that stands for the load
                key = frozenset(self._load_of(x) for x in (ma, mb))
                own = all(self._load_of(x) == x.entity_id for x in (ma, mb))
                rank = (not own, err)
                if key not in found or rank < found[key][0]:
                    found[key] = (rank, [(ma, ta, da), (mb, tb, db)])
        if single:
            return [] if found else single      # a loose single and a pair both fit: cannot tell
        if len(found) != 1:
            return []                           # no pair, or two different pairs fit about as well
        return next(iter(found.values()))[1]

    def _one_load(self, m: Meter) -> bool:
        """This device and its twins measure one load: a car and its charger, or a heat pump's units and
        the plug that feeds them. Twins that are only plugs are separate loads that look alike."""
        group = [m, *(o for o in self.meters.values() if o is not m and self.is_twin(m.entity_id, o.entity_id))]
        return len(group) > 1 and any(x.role in ONE_LOAD_ROLES for x in group)

    def _load_of(self, m: Meter) -> str:
        """The device that stands for this one's load when it is one load with its twins."""
        return self.group_of(m.entity_id) if self._one_load(m) else m.entity_id

    @staticmethod
    def _phases_fit(parts: list[tuple[Meter, float]], dp: list[float], tol: float) -> bool:
        """Devices whose phases are known must have changed the phases the step is on."""
        known = [(m.shares(), d * m.scale()) for m, d in parts if m.shares()]
        if not known:
            return True
        expected = [sum(s[i] * d for s, d in known) for i in range(3)]
        if len(known) == len(parts):
            return all(abs(expected[i] - dp[i]) <= tol for i in range(3))
        # only some are known: they moved each phase in its direction, and not more than the step did
        return all(min(0.0, dp[i]) - tol <= expected[i] <= max(0.0, dp[i]) + tol for i in range(3))

    def claim(self, parts: list[tuple[Meter, float, float]]) -> None:
        """These changes explained a step: they do not explain another one."""
        self._claimed = {(eid, t) for eid, t in self._claimed
                         if eid in self.meters and any(c == t for c, _ in list(self.meters[eid].changes))}
        self._claimed.update((m.entity_id, t) for m, t, _ in parts)
        # A car and its charger report one load: the twin's copy of this change (now or when it arrives)
        # is used up too, but not a change of its own of another size. Sizes are compared as corrected.
        self._load_claims.extend((self.group_of(m.entity_id), m.entity_id, t, d * m.scale()) for m, t, d in parts
                                 if self._one_load(m))

    def _copy_used(self, m: Meter, t: float, d: float) -> bool:
        """This change is a twin's copy of a change that already named a step."""
        if not self._load_claims or not self._one_load(m):
            return False
        group, seen = self.group_of(m.entity_id), d * m.scale()
        return any(g == group and eid != m.entity_id and abs(c - t) <= 2 * MATCH_WINDOW_S and x * seen > 0
                   and abs(x - seen) <= max(MIN_CHANGE_W, 0.2 * abs(x)) for g, eid, c, x in self._load_claims)

    @staticmethod
    def split(parts: list[tuple[Meter, float, float]], dp: list[float]) -> list[list[float]]:
        """The step's power per phase divided between the devices that made it.

        By the devices' known phases (one known device takes its part first, the other the rest); else,
        when each phase the step is on fits one device's change (two one-phase heaters on different
        phases), phase by phase; else in proportion to their changes.
        """
        if len(parts) == 1:
            return [list(dp)]
        changes = [abs(d) * m.scale() for m, _, d in parts]     # a heat pump's estimate as the meter sees it
        total = sum(changes)
        shares = [m.shares() for m, _, _ in parts]
        if all(shares):
            expect = [[d * s[i] for i in range(3)] for d, s in zip(changes, shares)]
            out = [[0.0] * 3 for _ in parts]
            for i in range(3):
                tot = sum(e[i] for e in expect)
                for k, e in enumerate(expect):
                    out[k][i] = dp[i] * (e[i] / tot if tot else changes[k] / total)
            return out
        if len(parts) == 2 and any(shares):
            k = 0 if shares[0] else 1
            own = [max(min(0.0, dp[i]), min(max(0.0, dp[i]), changes[k] * shares[k][i] * (1 if dp[i] >= 0 else -1)))
                   for i in range(3)]                   # its known part, never more than the phase moved
            rest = [dp[i] - own[i] for i in range(3)]
            return [own, rest] if k == 0 else [rest, own]
        top = max(abs(x) for x in dp)
        active = [i for i in range(3) if top and abs(dp[i]) >= 0.25 * top]
        best = None
        if len(parts) == 2:
            for mask in range(1, 2 ** len(active) - 1):     # every way to give each active phase to one of the two
                groups = [[i for k, i in enumerate(active) if mask >> k & 1],
                          [i for k, i in enumerate(active) if not mask >> k & 1]]
                errs = [abs(abs(sum(dp[i] for i in g)) - d) for g, d in zip(groups, changes)]
                if all(e <= max(MIN_CHANGE_W, 0.2 * d) for e, d in zip(errs, changes)) \
                        and (best is None or sum(errs) < best[0]):
                    best = (sum(errs), groups)
        if best is not None:
            return [[dp[i] if i in g else 0.0 if i in active else dp[i] * d / total for i in range(3)]
                    for g, d in zip(best[1], changes)]
        return [[x * d / total for x in dp] for d in changes]


class TrendTracker:
    """Turns temperature readings into "heating" / "cooling" hints with their onset time.

    A sauna warming up or a fridge compressor cooling shows in the temperature a few
    minutes after the power step, so the hint carries the time the trend began.
    """

    def __init__(self, rise_c: float = 2.0, fall_c: float = 1.0, window_s: float = 900.0) -> None:
        self.rise_c, self.fall_c, self.window_s = rise_c, fall_c, window_s
        self._hist: dict[str, deque] = {}
        self._state: dict[str, str] = {}

    def add(self, entity_id: str, ts: float, value: float) -> tuple[float, str] | None:
        h = self._hist.setdefault(entity_id, deque())
        h.append((ts, value))
        while h and ts - h[0][0] > self.window_s:
            h.popleft()
        lo_t, lo = min(h, key=lambda x: x[1])
        hi_t, hi = max(h, key=lambda x: x[1])
        state = self._state.get(entity_id)
        if value - lo >= self.rise_c and lo_t < ts and state != "heating":
            self._state[entity_id] = "heating"
            return lo_t, "heating"
        if hi - value >= self.fall_c and hi_t < ts and state != "cooling":
            self._state[entity_id] = "cooling"
            return hi_t, "cooling"
        return None


def cycle_bucket(phases: int, total_w: float) -> str:
    """Cycles of about the same power and phase count share a bucket (20 % wide)."""
    return f"{phases}:{round(math.log(max(total_w, 50.0)) / math.log(1.2))}"
