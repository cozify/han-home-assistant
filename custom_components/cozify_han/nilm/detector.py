"""Step detection on the per-phase power stream from the HAN."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from statistics import median


@dataclass
class Event:
    """A settled change in power: one appliance switching a state."""

    ts: float                       # epoch seconds of the onset
    dp: list[float]                 # change in active power per phase (W)
    dq: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    rise_s: float = 0.0             # time from onset to settled value

    @property
    def total(self) -> float:
        return sum(self.dp)

    @property
    def is_on(self) -> bool:
        return self.total > 0


PULSE_EDGE = 0.6        # a sample below this share of the pulse's top was read across its edge
PULSE_SINGLE = 3.0      # a pulse seen in one sample only must be this many thresholds high (noise is not)


class _PhaseTracker:
    """Detects settled steps on one phase."""

    def __init__(self, thr: float, settle: float, max_samples: int = 8):
        self.thr = thr
        self.settle = settle
        self.max_samples = max_samples
        self.base: float | None = None
        self.hist: deque[float] = deque(maxlen=3)
        self.trans: list[tuple[float, float]] | None = None
        self.pre = 0.0

    def feed(self, ts: float, x: float):
        """Return (onset_ts, delta, rise_s) when a step has settled, a list of two (on and off)
        when a short pulse has come and gone, else None."""
        if self.base is None:
            self.base = x
            self.hist.append(x)
            return None
        if self.trans is None:
            if abs(x - self.base) < self.thr / 2:
                self.hist.append(x)
                self.base = median(self.hist)
                return None
            self.pre = self.base
            self.trans = [(ts, x)]
            return None
        # Left the level and came straight back: a pulse (a coffee machine's heater, a thermostat).
        # It never settles for three samples, so it is closed here, on its return.
        if abs(x - self.pre) < self.thr / 2:
            away = [(t, v - self.pre) for t, v in self.trans]
            top = max(away, key=lambda a: abs(a[1]))[1]
            # a reading taken across an edge lies between the two levels: not a level of its own
            high = [(t, d) for t, d in away if abs(d) >= self.thr and d * top > 0 and abs(d) >= PULSE_EDGE * abs(top)]
            if high and (len(high) >= 2 or abs(top) >= PULSE_SINGLE * self.thr):
                delta = median(d for _, d in high)
                onset = high[0][0]
                self.trans = None
                self.hist.clear()
                self.hist.extend([self.pre, self.pre, x])
                self.base = median(self.hist)
                # it ended at the first reading after its last high one, even if the level took a moment to calm
                after = [t for t, _ in away if t > high[-1][0]]
                return [(onset, delta, 0.0), (after[0] if after else ts, -delta, 0.0)]
            if not [1 for _, d in away if abs(d) >= self.thr]:
                self.trans = None           # it only wandered a little and came back: nothing happened
                self.hist.append(x)
                return None
        self.trans.append((ts, x))
        n = len(self.trans)
        if n >= 3 and all(abs(v - self.pre) < self.thr for _, v in self.trans):
            # the level drifted a little (less than a step) and stayed: follow it, so the
            # next real step or pulse is measured from where the level is now
            self.hist.clear()
            self.hist.extend(v for _, v in self.trans[-3:])
            self.base = median(self.hist)
            self.trans = None
            return None
        settled = n >= 3 and abs(self.trans[-1][1] - self.trans[-2][1]) < self.settle \
            and abs(self.trans[-2][1] - self.trans[-3][1]) < self.settle
        if not settled and n < self.max_samples:
            return None
        post = median(v for _, v in self.trans[-2:])
        onset = self.trans[0][0]
        rise = self.trans[-1][0] - onset
        delta = post - self.pre
        self.trans = None
        self.base = post
        self.hist.clear()
        self.hist.extend([post, post, post])
        if abs(delta) >= self.thr:
            return onset, delta, rise
        return None


class StepDetector:
    """Feed it samples; it returns merged multi-phase events."""

    def __init__(self, threshold_w: float = 80.0, merge_s: float = 4.0, phases: int = 3):
        self.phases = phases
        self.merge_s = merge_s
        self._trk = [_PhaseTracker(threshold_w, threshold_w / 4) for _ in range(phases)]
        self._pending: list[tuple[int, float, float, float]] = []
        self._q_last: list[float] | None = None
        self._q_at: dict[float, list[float]] = {}

    def feed(self, ts: float, p: list[float], q: list[float] | None = None) -> list[Event]:
        out: list[Event] = []
        for i in range(self.phases):
            r = self._trk[i].feed(ts, p[i])
            for step in (r if isinstance(r, list) else [r] if r else []):
                self._pending.append((i, *step))
        if q is not None:
            self._q_at[ts] = list(q)
            if len(self._q_at) > 60:
                for k in sorted(self._q_at)[:-60]:
                    del self._q_at[k]
        # Flush a group once no phase has a step in progress and it is old enough
        in_progress = any(t.trans is not None for t in self._trk)
        while self._pending and not in_progress and ts - min(e[1] for e in self._pending) >= self.merge_s:
            out.append(self._flush())
        return out

    def _flush(self) -> Event:
        pend, self._pending = self._pending, []
        pend.sort(key=lambda e: e[1])
        first = pend[0][1]
        group = [e for e in pend if e[1] - first <= self.merge_s]
        rest = [e for e in pend if e[1] - first > self.merge_s]
        self._pending = rest
        dp = [0.0] * self.phases
        rise = 0.0
        for i, ts, d, r in group:
            dp[i] += d
            rise = max(rise, r)
        dq = [0.0, 0.0, 0.0]
        if self._q_at:
            ks = sorted(self._q_at)
            before = [k for k in ks if k < first]
            after = [k for k in ks if k >= first + rise]
            if before and after:
                b, a = self._q_at[before[-1]], self._q_at[after[min(2, len(after) - 1)]]
                dq = [a[i] - b[i] for i in range(min(3, len(a)))]
        return Event(ts=first, dp=dp, dq=dq, rise_s=rise)
