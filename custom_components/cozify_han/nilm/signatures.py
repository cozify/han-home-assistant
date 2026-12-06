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
    def split(self) -> list[float]:
        total = self.total_w
        return [abs(x) / total for x in self.dp] if total else [0.0, 0.0, 0.0]

    @property
    def q_ratio(self) -> float:
        total = self.total_w
        return sum(abs(x) for x in self.dq) / total if total else 0.0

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
    # The shape of the on-step, learned from the cycles the user named (None: not known).
    split: list[float] | None = None   # share of the power on each phase (L1, L2, L3)
    rise_s: float | None = None        # how long the power took to rise (a heater: at once; a charger: ramps)
    q_ratio: float | None = None       # reactive power relative to active (a heater: none; a motor: clear)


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
    s *= shape(sig, cyc)
    return s * (0.5 + 0.5 * sig.confidence)


SPLIT_TOL = 0.2      # half the summed difference of the phase shares
Q_TOL = 0.1          # difference of reactive/active
SHAPE_FLOOR = 0.3    # one odd reading never rules an appliance out completely


def shape(sig: Signature, cyc: Cycle) -> float:
    """0.03..1: how well the shape of the on-step fits (phase split, rise time, reactive power)."""
    f = 1.0
    if sig.split is not None:
        dist = sum(abs(a - b) for a, b in zip(sig.split, cyc.split)) / 2.0
        f *= max(SHAPE_FLOOR, _gauss(dist, SPLIT_TOL))
    if sig.rise_s is not None:
        f *= max(SHAPE_FLOOR, _gauss(abs(cyc.rise_s - sig.rise_s), max(6.0, sig.rise_s)))
    if sig.q_ratio is not None:
        f *= max(SHAPE_FLOOR, _gauss(abs(cyc.q_ratio - sig.q_ratio), Q_TOL))
    return f


class Library:
    def __init__(self, sigs: list[Signature] | None = None):
        self.sigs: list[Signature] = sigs or []
        self.other_names: dict[str, str] = {}
        self.skip: set[str] = set()     # starter signatures of appliances the home does not have

    @classmethod
    def load_seed(cls, language: str | None = None) -> "Library":
        """The starter library, with the appliance names in the given language (sv, fi, en)."""
        data = json.loads((LIB_DIR / "seed.json").read_text(encoding="utf-8"))
        fields = set(Signature.__dataclass_fields__)
        lib = cls()
        lib.other_names = {}        # a name in another language -> the name in this one
        for s in data["signatures"]:
            names = s.get("names") or {}
            name = names.get((language or "sv")[:2]) or names.get("en") or s["name"]
            for other in names.values():
                if other != name:
                    lib.other_names[other] = name
            # "src" and other documentation keys are not part of a signature
            lib.sigs.append(Signature(**{**{k: v for k, v in s.items() if k in fields}, "name": name}))
        return lib

    def same_load(self, cyc: Cycle) -> tuple[Signature, float] | None:
        """The user's own appliance at this power and on these phases, when its shape is not far off.

        A starter guess never wins over it: the sauna you named is not also a "water heater".
        """
        best = None
        for s in self.sigs:
            if s.source != "personal" or (s.phases != cyc.n_phases and not (s.phases == 3 and cyc.n_phases >= 2)):
                continue
            rel = abs(cyc.total_w - s.power_w) / max(s.power_w, 1.0)
            if rel <= max(1.5 * s.power_tol, 0.12) and score(s, cyc) >= 0.3 and (best is None or rel < best[1]):
                best = (s, rel)
        return (best[0], score(best[0], cyc)) if best else None

    def add(self, sig: Signature) -> None:
        self.sigs = [s for s in self.sigs if s.id != sig.id] + [sig]

    def match(self, cyc: Cycle, top: int = 3) -> list[tuple[Signature, float]]:
        r = [(s, score(s, cyc)) for s in self.sigs if not (s.source == "seed" and s.id in self.skip)]
        r = [(s, v * (1.25 if s.source == "personal" else 1.0)) for s, v in r if v > 0.05]
        r.sort(key=lambda x: -x[1])
        return [(s, min(v, 1.0)) for s, v in r[:top]]
