"""Signatures, cycles and matching."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

LIB_DIR = Path(__file__).parent / "library"


@dataclass
class Cycle:
    """An on-step paired with its off-step (or still open)."""

    start: float
    end: float | None
    dp: list[float]                 # per phase, on-step
    dq: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    rise_s: float = 0.0

    @property
    def duration(self) -> float | None:
        return None if self.end is None else self.end - self.start

    @property
    def total_w(self) -> float:
        return sum(abs(x) for x in self.dp)

    @property
    def n_phases(self) -> int:
        m = max((abs(x) for x in self.dp), default=0)
        return sum(1 for x in self.dp if m and abs(x) >= 0.25 * m)


@dataclass
class Signature:
    id: str
    name: str
    category: str
    phases: int                      # 1 or 3 (active phases)
    power_w: float                   # total on-step
    power_tol: float                 # relative tolerance, e.g. 0.25
    dur_min_s: float = 0.0
    dur_max_s: float = 1e9
    source: str = "seed"             # seed | personal | community
    confidence: float = 0.5          # prior for this entry
    mask: bool = False               # known and handled elsewhere (e.g. EV)
    n: int = 0


def _gauss(rel_err: float, tol: float) -> float:
    return math.exp(-0.5 * (rel_err / max(tol, 1e-6)) ** 2)


def score(sig: Signature, cyc: Cycle) -> float:
    """0..1, how well a cycle fits a signature. Explainable on purpose."""
    if sig.phases != cyc.n_phases and not (sig.phases == 3 and cyc.n_phases >= 2):
        return 0.0
    rel = abs(cyc.total_w - sig.power_w) / max(sig.power_w, 1.0)
    s = _gauss(rel, sig.power_tol)
    d = cyc.duration
    if d is not None:
        if d < sig.dur_min_s:
            s *= max(0.0, d / max(sig.dur_min_s, 1.0)) ** 2
        elif d > sig.dur_max_s:
            s *= max(0.0, sig.dur_max_s / d) ** 2
    return s * (0.5 + 0.5 * sig.confidence)


class Library:
    def __init__(self, sigs: list[Signature] | None = None):
        self.sigs: list[Signature] = sigs or []

    @classmethod
    def load_seed(cls) -> "Library":
        data = json.loads((LIB_DIR / "seed.json").read_text(encoding="utf-8"))
        fields = set(Signature.__dataclass_fields__)
        # "src" and other documentation keys are not part of a signature
        return cls([Signature(**{k: v for k, v in s.items() if k in fields}) for s in data["signatures"]])

    def add(self, sig: Signature) -> None:
        self.sigs = [s for s in self.sigs if s.id != sig.id] + [sig]

    def match(self, cyc: Cycle, top: int = 3) -> list[tuple[Signature, float]]:
        r = [(s, score(s, cyc)) for s in self.sigs]
        r = [(s, v * (1.25 if s.source == "personal" else 1.0)) for s, v in r if v > 0.05]
        r.sort(key=lambda x: -x[1])
        return [(s, min(v, 1.0)) for s, v in r[:top]]
