"""Turn recorded Home Assistant history into input for the engine.

Pure Python without Home Assistant imports, so it can be tested on its own.
The recorder only stores a value when it changes, while the engine expects a
steady stream of readings like the live integration gives it. These helpers
resample the recorded changes onto a fixed time grid.
"""
from __future__ import annotations

from collections.abc import Iterator, Sequence

Series = list[tuple[float, float | None]]   # (epoch seconds, value); None = unavailable/unknown

CONTEXT_ON_W = 10.0     # a numeric context entity (power sensor) counts as "on" at or above this


def to_float(state: str | None) -> float | None:
    """Recorded state string to a number; None for unknown/unavailable/text."""
    if state is None:
        return None
    try:
        return float(state)
    except (TypeError, ValueError):
        return None


def resample(power: Sequence[Series], start: float, end: float, step: float,
             export: Sequence[Series] | None = None,
             reactive: Sequence[Series] | None = None,
             ) -> Iterator[tuple[float, list[float], list[float] | None]]:
    """Yield (ts, net power per phase, reactive per phase or None) every `step` seconds.

    Each series is forward-filled from its last recorded change. Grid points where a
    phase is unavailable are skipped, so the engine sees a gap just like it does live.
    """
    all_series = list(power) + list(export or []) + list(reactive or [])
    pos = [0] * len(all_series)
    cur: list[float | None] = [None] * len(all_series)
    n_p, n_e = len(power), len(export or [])
    t = start
    while t < end:
        for k, series in enumerate(all_series):
            i = pos[k]
            while i < len(series) and series[i][0] <= t:
                cur[k] = series[i][1]
                i += 1
            pos[k] = i
        p = cur[:n_p]
        if all(v is not None for v in p):
            e = [v if v is not None else 0.0 for v in cur[n_p:n_p + n_e]] or [0.0] * n_p
            net = [p[j] - e[j] for j in range(n_p)]
            q = cur[n_p + n_e:]
            yield t, net, (list(q) if q and all(v is not None for v in q) else None)
        t += step


def on_spans(states: Sequence[tuple[float, str]], on_states: set[str], end: float,
             pad: float = 60.0) -> list[tuple[float, float]]:
    """Time spans where an entity was in one of `on_states` (e.g. an EV charger charging)."""
    spans: list[tuple[float, float]] = []
    since: float | None = None
    for ts, state in states:
        on = str(state).lower() in on_states
        if on and since is None:
            since = ts
        elif not on and since is not None:
            spans.append((since - pad, ts + pad))
            since = None
    if since is not None:
        spans.append((since - pad, end + pad))
    return spans


def context_state(state: str | None) -> str | None:
    """What counts as a change for a hint entity: on/off for power sensors, else the state."""
    if state is None or str(state).lower() in ("unknown", "unavailable"):
        return None
    value = to_float(state)
    if value is not None:
        return "on" if value >= CONTEXT_ON_W else "off"
    return str(state)


def context_changes(states: Sequence[tuple[float, str]]) -> list[tuple[float, str]]:
    """Only the moments a hint entity actually changed (power sensors as on/off)."""
    out: list[tuple[float, str]] = []
    prev: str | None = None
    for ts, state in states:
        s = context_state(state)
        if s is None:
            continue
        if prev is not None and s != prev:
            out.append((ts, s))
        prev = s
    return out
