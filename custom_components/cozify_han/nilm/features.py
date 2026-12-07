"""Feature vector for a cycle. Used by both training (tools/train.py) and the runtime."""
from __future__ import annotations

import math

from .signatures import Cycle

FEATURES = [
    "total_w",       # sum of |on-step| over phases
    "log_total_w",
    "n_phases",
    "top_share",     # share of the strongest phase (1.0 = single phase)
    "q_ratio",       # |reactive| / active, 0 if the meter has no reactive power
    "rise_s",
    "log_dur_s",
]


def features(c: Cycle) -> list[float]:
    tot = c.total_w
    top = max((abs(x) for x in c.dp), default=0.0)
    dur = c.duration if c.duration is not None else 0.0
    q = abs(sum(c.dq))
    return [
        tot,
        math.log1p(tot),
        float(c.n_phases),
        top / tot if tot else 0.0,
        q / tot if tot else 0.0,
        float(c.rise_s or 0.0),
        math.log1p(max(dur, 0.0)),
    ]


def signature_id(name: str) -> str:
    """Stable id for a user-given appliance name (same rule as NilmEngine.label)."""
    return "p_" + "".join(ch for ch in name.lower() if ch.isalnum())[:32]
