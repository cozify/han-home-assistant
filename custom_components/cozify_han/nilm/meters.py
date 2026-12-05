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
SHARE_MIN_OBS = 6           # minute observations (about three on/off changes) before a device is subtracted
MATCH_WINDOW_S = 45.0       # a device change this close to a cycle start names it
CHANGING_WINDOW_S = 60.0    # cycles starting this close to a subtracted device's change are masked
MIRROR_MIN_W = 150.0        # a sensor matching the meter itself above this ...
MIRROR_TOL = (25.0, 0.03)   # ... within max(25 W, 3 %) ...
MIRROR_HITS = 3             # ... for this many minutes (and mostly so) is the meter itself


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

    @property
    def mirror(self) -> bool:
        return self.mirror_hits >= MIRROR_HITS and self.mirror_hits > 4 * self.mirror_misses

    def shares(self) -> list[float] | None:
        if self.mirror or self.n < SHARE_MIN_OBS or self.sxx <= 0:
            return None
        s = [min(1.0, max(0.0, v / self.sxx)) for v in self.sxy]
        return s if 0.6 <= sum(s) <= 1.4 else None


class Meters:
    def __init__(self, on_learned: Callable[[Meter], None] | None = None) -> None:
        self.meters: dict[str, Meter] = {}
        self._on_learned = on_learned
        self._minute: int | None = None
        self._acc_han = [0.0, 0.0, 0.0]
        self._acc_dev: dict[str, float] = {}
        self._acc_n = 0
        self._prev_han: list[float] | None = None
        self._prev_dev: dict[str, float] = {}

    # --- inputs -------------------------------------------------------------
    def add(self, entity_id: str, name: str, sxx=0.0, sxy=None, n=0) -> Meter:
        m = self.meters.get(entity_id) or Meter(entity_id, name)
        m.name = name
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
        m.watts = watts

    def han_sample(self, ts: float, p: list[float]) -> None:
        """Feed every HAN reading; learns phase shares from minute averages."""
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
        if self._prev_han is not None:
            dhan = [han[i] - self._prev_han[i] for i in range(3)]
            for eid, value in dev.items():
                if eid not in self._prev_dev:
                    continue
                d = value - self._prev_dev[eid]
                if abs(d) < SHARE_MIN_CHANGE_W:
                    continue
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

    # --- outputs ------------------------------------------------------------
    def residual(self, p: list[float]) -> list[float]:
        """HAN per phase minus the devices whose phase shares are known."""
        out = list(p)
        for m in list(self.meters.values()):
            s = m.shares()
            if s and m.watts > 0:
                for i in range(3):
                    out[i] -= m.watts * s[i]
        return out

    def subtracted(self) -> list[Meter]:
        return [m for m in self.meters.values() if m.shares()]

    def changing(self, ts: float, window: float = CHANGING_WINDOW_S) -> str | None:
        """Name of a subtracted device that changed power close to ts (its sensor may lag)."""
        for m in self.subtracted():
            if any(abs(ts - t) <= window for t, _ in list(m.changes)):
                return m.name
        return None

    def match(self, ts: float, total_w: float) -> str | None:
        """Name of a device whose own power rose by about this much when the cycle started."""
        best, best_err = None, None
        for m in self.meters.values():
            if m.mirror:
                continue
            for t, d in list(m.changes):
                if abs(t - ts) > MATCH_WINDOW_S or d <= 0:
                    continue
                err = abs(d - total_w)
                if err <= max(MIN_CHANGE_W, 0.2 * total_w) and (best_err is None or err < best_err):
                    best, best_err = m.name, err
        return best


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
