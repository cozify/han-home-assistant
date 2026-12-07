"""Alarms from the meter: the main fuse and the effect tariff (the highest average of consecutive quarter hours of the month).

`Alarms` is plain logic (testable without Home Assistant): it is fed the readings and keeps the levels.
The entities at the end show them; every change of level also fires the event `cozify_han_alarm`, so
that anyone can send a notification with an automation of their own.

Levels: ok, warning (from the set percent of the limit), alarm (the limit). Fuse: the current of a phase
against the main fuse size for HOLD_S seconds. Effect tariff: the average power of the last N quarter hours
(N = 4 by the Energy Authority's regulation, from 2029 at the latest), projected to the end of the running
quarter, against a limit (8 kW, the national threshold, unless the user sets another; 0 = this month's
highest window so far). Grid companies that start earlier may weight night hours or count the third highest
peak; the limit and the number of quarters can be set to match.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

HOLD_S = 10.0                 # a current must stay over the line this long
EFFECT_HOLD_S = 60.0          # the projection of the hour must stay over the line this long
WARN_PCT = 90.0               # default start of the warning, % of the limit
MIN_ELAPSED_S = 300.0         # the effect projection is only trusted after five minutes of readings
QUARTER_S = 900.0
MAX_PERIODS = 8
MIN_QUARTER_S = 60.0          # a quarter with less than this read is ignored for the projection
FULL_QUARTER_S = 0.8 * QUARTER_S    # a quarter counts for the month's peak only when 80 % of it was read
DEFAULT_PERIODS = 4           # the Energy Authority: four adjacent 15-minute periods, the average of the highest counts
DEFAULT_LIMIT_W = 8000.0      # the national threshold for small customers: the fee is for the part above 8 kW
MIN_PEAK_W = 500.0            # a month peak below this is not worth an alarm
HYSTERESIS = 0.95             # a level is left again below 95 % of its line
EVENT = "cozify_han_alarm"
RANK = {"ok": 0, "warning": 1, "alarm": 2}


def _level(ratio: float, warn: float, current: str = "ok") -> str:
    """ok / warning / alarm from the share of the limit, with a little hysteresis when going down."""
    line = HYSTERESIS if current != "ok" else 1.0
    if ratio >= 1.0 * (HYSTERESIS if current == "alarm" else 1.0):
        return "alarm"
    if ratio >= (warn / 100.0) * line:
        return "warning"
    return "ok"


@dataclass
class Alarms:
    warn_pct: float = WARN_PCT
    effect_limit_w: float = DEFAULT_LIMIT_W   # 0: use this month's highest window so far
    periods: float = DEFAULT_PERIODS        # consecutive quarter hours in the window
    fuse_level: str = "ok"
    effect_level: str = "ok"
    fuse_a: float | None = None
    phase_a: float = 0.0
    fuse_ratio: float = 0.0
    month: str = ""
    peak_w: float = 0.0                      # highest window average of the month
    quarter: int = -1
    quarters: dict = field(default_factory=dict)  # quarter number -> [Wh, seconds read]
    window_avg_w: float = 0.0
    projected_w: float = 0.0
    last_ts: float | None = None
    pending: dict = field(default_factory=dict)   # alarm -> (level wanted, since when)
    last_reading: Any = None
    changes: list = field(default_factory=list)   # (alarm, level, data) since the last call to pop_changes

    # --- persistence -------------------------------------------------------------
    def dump(self) -> dict:
        return {"month": self.month, "peak_w": round(self.peak_w, 1), "warn_pct": self.warn_pct,
                "effect_limit_w": self.effect_limit_w, "periods": self.periods}

    def load(self, data: dict[str, Any] | None) -> None:
        data = data or {}
        self.month, self.peak_w = str(data.get("month") or ""), float(data.get("peak_w") or 0.0)
        self.warn_pct = float(data.get("warn_pct") or WARN_PCT)
        self.effect_limit_w = float(data["effect_limit_w"]) if data.get("effect_limit_w") is not None else DEFAULT_LIMIT_W
        self.periods = float(data.get("periods") or DEFAULT_PERIODS)

    def pop_changes(self) -> list:
        out, self.changes = self.changes, []
        return out

    def _set(self, alarm: str, attr: str, level: str, data: dict) -> None:
        if getattr(self, attr) != level:
            setattr(self, attr, level)
            self.changes.append((alarm, level, data))

    # --- readings ----------------------------------------------------------------
    def update(self, ts: float, local_month: str, local_hour: int, local_minute: float,
               phase_currents: list[float], fuse_a: float | None, import_w: float | None) -> None:
        """One reading. `local_*` describe the moment in the home's own time."""
        self._fuse(ts, phase_currents, fuse_a)
        self._effect(ts, local_month, local_hour, local_minute, import_w)
        self.last_ts = ts

    def _hold(self, alarm: str, attr: str, want: str, ts: float, rise_s: float, fall_s: float) -> str:
        """The level to show: a change only counts once it has lasted (rise_s going up, fall_s going down).
        The clock restarts whenever the wanted level changes, so flapping near a line makes no noise."""
        current = getattr(self, attr)
        if want == current:
            self.pending.pop(alarm, None)
            return current
        wanted, since = self.pending.get(alarm, (None, ts))
        if wanted != want:
            wanted, since = want, ts
        self.pending[alarm] = (wanted, since)
        need = rise_s if RANK[want] > RANK[current] else fall_s
        if ts - since >= need:
            self.pending.pop(alarm, None)
            return want
        return current

    def _fuse(self, ts: float, currents: list[float], fuse_a: float | None) -> None:
        self.fuse_a = float(fuse_a) if fuse_a else None
        self.phase_a = max([float(c) for c in currents if c is not None] or [0.0])
        if not self.fuse_a:
            self.fuse_ratio = 0.0
            self.pending.pop("fuse", None)
            self._set("fuse", "fuse_level", "ok", {})
            return
        self.fuse_ratio = self.phase_a / self.fuse_a
        want = _level(self.fuse_ratio, self.warn_pct, self.fuse_level)
        level = self._hold("fuse", "fuse_level", want, ts, HOLD_S, 0.0 if want == "ok" else HOLD_S)
        self._set("fuse", "fuse_level", level,
                  {"phase_a": round(self.phase_a, 1), "fuse_a": self.fuse_a, "percent": round(self.fuse_ratio * 100)})

    def _effect(self, ts: float, month: str, hour: int, minute: float, import_w: float | None) -> None:
        """The effect tariff as Finnish grid companies meter it: the average power of N consecutive quarter
        hours (four by the Energy Authority's regulation, so 60 minutes), the highest of the month counts.
        Quarters are by the clock, so the window slides one quarter at a time."""
        q = int(ts // QUARTER_S)                                # the quarter by the clock, also when 03:xx comes twice
        n = max(1, min(int(self.periods), MAX_PERIODS))
        if month != self.month:
            self.month, self.peak_w = month, 0.0
            self.quarters.clear()                               # not counted in the new month
        if q != self.quarter:                                   # a quarter closed: its window may be the month's peak
            if self.quarter >= 0:
                self._close(self.quarter, n)
            self.quarter = q
            self.quarters.setdefault(q, [0.0, 0.0])
            for old in [k for k in self.quarters if k < q - MAX_PERIODS - 1]:
                del self.quarters[old]
        if import_w is None or self.last_ts is None:
            return
        dt = min(max(ts - self.last_ts, 0.0), 60.0)
        watts = max(float(import_w), 0.0)
        cur = self.quarters.setdefault(q, [0.0, 0.0])
        cur[0] += watts * dt / 3600.0
        cur[1] += dt
        elapsed = min(max(ts % QUARTER_S, 1.0), QUARTER_S)      # seconds into the quarter by the clock
        # a quarter is the average of what was read (a restart or a gap leaves a part unread: taken to be like the rest)
        cur_avg = cur[0] * 3600.0 / max(cur[1], 1.0)
        cur_proj = (cur_avg * elapsed + watts * (QUARTER_S - elapsed)) / QUARTER_S
        done = [self._avg(q - k) for k in range(1, n)]          # the n-1 quarters before this one
        have = [w for w in done if w is not None]
        covered = cur[1] + sum(self.quarters[q - k][1] for k in range(1, n) if (q - k) in self.quarters)
        rest = sum(have) / len(have) if have else cur_proj      # a missing quarter is taken to be like the others
        window = lambda cur_w: (sum(have) + (n - 1 - len(have)) * rest + cur_w) / n    # noqa: E731
        self.window_avg_w = window(cur_avg)                     # what the window holds so far
        self.projected_w = window(cur_proj)                     # and where it ends if this quarter continues as it is now
        limit = self.limit_w
        if covered < MIN_ELAPSED_S or cur[1] < MIN_QUARTER_S or limit <= 0:
            self._set("effect", "effect_level", "ok", {})
            self.pending.pop("effect", None)
            return
        want = _level(self.projected_w / limit, self.warn_pct, self.effect_level)
        level = self._hold("effect", "effect_level", want, ts, EFFECT_HOLD_S, EFFECT_HOLD_S)
        self._set("effect", "effect_level", level,
                  {"projected_w": round(self.projected_w), "limit_w": round(limit),
                   "window_average_w": round(self.window_avg_w), "periods": n})

    def _avg(self, quarter: int) -> float | None:
        """Average power of a finished quarter, None when too little of it was read."""
        wh, covered = self.quarters.get(quarter, (0.0, 0.0))
        return wh * 3600.0 / covered if covered >= MIN_QUARTER_S else None

    def _close(self, quarter: int, n: int) -> None:
        """The window of the n quarters ending with `quarter`: counts for the month's peak if they were really read."""
        parts = [self.quarters.get(quarter - k, (0.0, 0.0)) for k in range(n)]
        if all(c >= FULL_QUARTER_S for _, c in parts):
            avg = sum(wh for wh, _ in parts) / (n * QUARTER_S / 3600.0)
            if avg > self.peak_w:
                self.peak_w = avg

    @property
    def limit_w(self) -> float:
        """The line for the effect tariff: the user's own limit, else this month's highest window so far."""
        if self.effect_limit_w > 0:
            return self.effect_limit_w
        return self.peak_w if self.peak_w >= MIN_PEAK_W else 0.0


def now_ts() -> float:
    return time.time()
