"""Which temperature follows which appliance, from whole series instead of single events.

A fridge compressor runs dozens of times a day and the fridge gets colder every time it does.
One such event proves nothing, but if the temperature turns down after most of the starts of
one kind of power step, and does not at other times, that step is the fridge. The same holds
for a freezer, a water heater, floor heating or a heat pump against the room temperature.

Pure Python without Home Assistant imports.
"""
from __future__ import annotations

from bisect import bisect_right

LAG_S = 300.0          # a temperature answers a few minutes after the power
MIN_ON_S = 300.0       # shorter runs do not move a temperature measurably
MAX_GAP_S = 1200.0     # a reading older than this is not used
EFFECT_C = 0.2         # the temperature must turn by at least this much (°C) to count
MIN_CYCLES = 10        # runs needed before a series is judged
MIN_SHARE = 0.7        # share of the runs where the temperature turned the same way
MIN_MARGIN = 0.3       # ... and how much more often than at other times
SHIFTS_S = (2700.0, 5400.0, 9000.0)   # "other times": the same runs moved in time


def temp_at(series: list[tuple[float, float]], ts: float) -> float | None:
    """The latest reading at or before ts (series sorted by time)."""
    i = bisect_right(series, (ts, float("inf"))) - 1
    if i < 0 or ts - series[i][0] > MAX_GAP_S:
        return None
    return series[i][1]


def effect(series: list[tuple[float, float]], start: float, end: float) -> float | None:
    """How much more the temperature changed while the appliance ran than in the same time before."""
    on = end - start
    if on < MIN_ON_S:
        return None
    before, at_start, at_end = (temp_at(series, t) for t in (start + LAG_S - on, start + LAG_S, end + LAG_S))
    if before is None or at_start is None or at_end is None:
        return None
    return (at_end - at_start) - (at_start - before)


def _shares(series, runs) -> tuple[int, float, float, float]:
    effects = [e for e in (effect(series, s, e) for s, e in runs) if e is not None]
    if not effects:
        return 0, 0.0, 0.0, 0.0
    n = len(effects)
    return (n, sum(1 for e in effects if e <= -EFFECT_C) / n, sum(1 for e in effects if e >= EFFECT_C) / n,
            sum(effects) / n)


def judge(series: list[tuple[float, float]], runs: list[tuple[float, float]]) -> dict | None:
    """Does this temperature follow these runs? Returns direction, share, margin and size, or None."""
    n, cool, heat, mean = _shares(series, runs)
    if n < MIN_CYCLES:
        return None
    direction, share = ("cooling", cool) if cool >= heat else ("heating", heat)
    chance = 0.0
    for shift in SHIFTS_S:
        _, c, h, _ = _shares(series, [(s + shift, e + shift) for s, e in runs])
        chance = max(chance, c if direction == "cooling" else h)
    if share < MIN_SHARE or share - chance < MIN_MARGIN:
        return None
    return {"direction": direction, "share": round(share, 2), "margin": round(share - chance, 2),
            "mean_c": round(mean, 2), "runs": n}


def best_matches(temps: dict[str, list[tuple[float, float]]],
                 groups: dict[str, list[tuple[float, float]]]) -> dict[str, tuple[str, dict]]:
    """group -> (sensor, verdict): each kind of run with the temperature that follows it best.

    A sensor is given to one group only (the one it follows most clearly).
    """
    found: list[tuple[float, str, str, dict]] = []
    for group, runs in groups.items():
        if len(runs) < MIN_CYCLES:
            continue
        for sensor, series in temps.items():
            verdict = judge(series, runs)
            if verdict:
                found.append((verdict["margin"] + verdict["share"], group, sensor, verdict))
    out: dict[str, tuple[str, dict]] = {}
    used: set[str] = set()
    for _score, group, sensor, verdict in sorted(found, key=lambda x: -x[0]):
        if group in out or sensor in used:
            continue
        out[group] = (sensor, verdict)
        used.add(sensor)
    return out


# --- appliances seen in their own temperature (a fridge, a freezer) -------------------------
# A compressor of about 100 W is hard to see among the steps of a whole house, but the
# temperature inside shows exactly when it runs: it falls while the compressor is on.

STEP_C = 0.05          # a 5-minute change smaller than this is "no change"
MIN_DROP_C = 0.4       # a run cools at least this much ...
MIN_RUN_S = 600.0      # ... and lasts at least this long
MIN_PHASES = 6         # runs needed to trust the power found for them
POWER_RANGE_W = (20.0, 500.0)


def cooling_runs(series: list[tuple[float, float]], step_s: float = 300.0) -> list[tuple[float, float]]:
    """(start, end) of the periods when the temperature fell steadily."""
    runs: list[tuple[float, float]] = []
    first = top = None                      # the first falling reading of a run, and the level before it
    prev_t, prev_v = None, None

    def close() -> None:
        if first is not None and prev_t - first + step_s >= MIN_RUN_S and top - prev_v >= MIN_DROP_C:
            runs.append((first - step_s / 2, prev_t + step_s / 2))

    for t, v in series:
        falling = prev_v is not None and t - prev_t <= 2 * step_s and v - prev_v <= -STEP_C
        if falling and first is None:
            first, top = t, prev_v
        elif not falling and first is not None:
            close()
            first = None
        prev_t, prev_v = t, v
    close()
    return runs


def _mean(series: list[tuple[float, float]], a: float, b: float) -> float | None:
    values = [v for t, v in series[bisect_right(series, (a, float("-inf"))):] if t < b]
    return sum(values) / len(values) if values else None


def run_power(power: list[tuple[float, float]], runs: list[tuple[float, float]], detail: dict | None = None) -> float | None:
    """What the house draws more while the appliance runs than just before and after: the median over the runs."""
    diffs = []
    for s, e in runs:
        s, e = s - LAG_S, e - LAG_S          # the compressor starts before the air turns
        on = _mean(power, s, e)
        around = [v for v in (_mean(power, s - (e - s), s), _mean(power, e, e + (e - s))) if v is not None]
        if on is None or not around:
            continue
        diff = on - min(around)        # the quieter neighbour: the other may hold a charger or a kettle
        if abs(diff) < POWER_RANGE_W[1]:
            diffs.append(diff)
    diffs.sort()
    median = diffs[len(diffs) // 2] if diffs else None
    share = sum(1 for d in diffs if d > 0) / len(diffs) if diffs else 0.0
    if detail is not None:
        detail.update(valid=len(diffs), median=round(median) if median is not None else None, share=round(share, 2))
    if len(diffs) < MIN_PHASES or share < 0.6 or not POWER_RANGE_W[0] <= median <= POWER_RANGE_W[1]:
        return None
    return median


# --- how an appliance is used: the pattern a person recognises it by ------------------------

def _median(values: list[float]) -> float | None:
    values = sorted(values)
    return values[len(values) // 2] if values else None


def usage_pattern(runs: list[tuple[float, float]], hour_of, powers: list[float] | None = None) -> dict | None:
    """Runs (start, end) -> how often, how long, how regularly and when in the day the appliance runs.

    hour_of(ts) gives the local hour. Returns None for fewer than two runs.
    """
    if len(runs) < 2:
        return None
    runs = sorted(runs)
    days = max(1.0, (runs[-1][1] - runs[0][0]) / 86400.0)
    gaps = [b[0] - a[0] for a, b in zip(runs, runs[1:])]
    gap = _median(gaps)
    # regular when most gaps are close to the typical one (a thermostat or compressor)
    regular = len(gaps) >= 5 and sum(1 for g in gaps if 0.5 * gap <= g <= 1.6 * gap) / len(gaps) >= 0.6
    parts = {"night": 0, "morning": 0, "day": 0, "evening": 0}
    for s, _e in runs:
        h = hour_of(s)
        parts["night" if h < 6 else "morning" if h < 10 else "day" if h < 17 else "evening" if h < 23 else "night"] += 1
    part, count = max(parts.items(), key=lambda x: x[1])
    return {
        "runs": len(runs), "per_day": round(len(runs) / days, 1),
        "minutes": round((_median([e - s for s, e in runs]) or 0.0) / 60.0, 1),
        "power_w": round(_median(powers)) if powers else None,
        "every_min": round(gap / 60.0) if regular else None,
        "part": part if count / len(runs) >= 0.5 and not regular else None,
        "last": [round(s) for s, _e in runs[-3:]],
    }
