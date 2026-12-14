"""Ties detector, pairing, matching and store together."""
from __future__ import annotations

import logging
from itertools import combinations
from dataclasses import dataclass

from .detector import Event, StepDetector
from .model import Model
from .signatures import Cycle, Library, Signature, name_fits
from .meters import cycle_bucket
from .store import Store, signature_id

_LOGGER = logging.getLogger(__name__)

MODEL_CONFIDENT = 0.6   # the trained model must be at least this sure to override the rules
CLOSE = 0.1             # starter guesses this close in score are not told apart by power
BIG_W = 3000.0          # from here on a load is a sauna, a charger or a water heater: the evidence decides
CONFIDENT = 0.55        # at or above: auto-labelled
SHORT_S = 15.0          # an on/off blip this short is easy to mix up (a kettle, a coffee machine, a toaster)
SHORT_EXAMPLES = 3      # so it is named automatically only from a signature the user has named this often
ONE_EXAMPLE_SCORE = 0.65    # a signature from one single example needs a clearer fit than a borderline one
UNRELIABLE_MIN = 30      # a device that changed this often ...
UNRELIABLE_SHARE = 0.08  # ... with a power event next to fewer than this share of changes is not on this meter
AUTO_HINT_N = 5         # a discovered hint names cycles itself after this many co-occurrences
AUTO_HINT_SHARE = 0.8   # ... and when it accounts for at least this share of them
MAX_OPEN_S = 12 * 3600  # an unmatched on-step older than this is dropped
STAGGER_S = 60          # on-steps this close together may belong to one 3-phase load
PARTIAL_S = 1200        # a heater that ended a cycle this recently is still running (between thermostat pulses)
PARTIAL_TOL = 0.15      # one element's power, per phase
OFF_STAGGER_S = 30      # off-steps this close together may be the phases of one load
PAIR_TOL = 0.2          # relative tolerance for pairing on and off steps


@dataclass
class Result:
    cycle_id: int
    cycle: Cycle
    sig: Signature | None
    score: float
    label: str | None
    alternatives: list[tuple[Signature, float]]
    status: str = "new"            # new / auto / masked
    source: str | None = None      # where the label came from (auto:seed, auto:personal, auto:model, context)


class NilmEngine:
    def __init__(self, store: Store, library: Library | None = None, threshold_w: float = 80.0,
                 mask_pred=None, model: Model | None = None):
        self.store = store
        self.library = library or Library.load_seed()
        self.detector = StepDetector(threshold_w=threshold_w)
        self.open: list[Event] = []
        self.offs: list[Event] = []         # recent off-steps that undid nothing by themselves
        self.model = model
        self.mask_pred = mask_pred          # callable(ts) -> bool, true while a known load runs (EV)
        self.local_hour = None              # callable(timestamp) -> hour of the day where the home is
        self.last_end: dict[str, float] = {}    # when each named appliance last ended a cycle
        self.judge = None                   # callable(signature, cycle) -> None (fine), "new" or "masked"
        self.namer = None                   # callable(cycle) -> name of a metered device, [(name, dp)] for several, or None
        self.hint_name = lambda e: e        # entity id -> name to show for a hint
        self.trusted_hints: set[str] = set()  # hint devices the user listed in the options
        self.unreliable: set[str] = set()     # devices whose changes the meter never answers
        self.skip_existing = False          # history replay: do not store a cycle twice
        self.skipped = 0                    # cycles not stored because they already were
        self.refresh_personal()

    def refresh_personal(self) -> None:
        personal = self.store.personal_signatures()
        self.library.sigs = [s for s in self.library.sigs if s.source != "personal"] + personal

    # ------------------------------------------------------------------
    def feed(self, ts: float, p: list[float], q: list[float] | None = None) -> list[Result]:
        results: list[Result] = []
        for ev in self.detector.feed(ts, p, q):
            r = self._handle(ev)
            if isinstance(r, list):
                results.extend(r)
            elif r:
                results.append(r)
        self.open = [e for e in self.open if ts - e.ts < MAX_OPEN_S]
        return results

    def _pairs(self, on: Event, off: Event) -> bool:
        for a, b in zip(on.dp, off.dp):
            if abs(a) < 1 and abs(b) < 1:
                continue
            if abs(a + b) > max(40.0, PAIR_TOL * max(abs(a), abs(b))):
                return False
        return True

    def _handle(self, ev: Event) -> Result | list[Result] | None:
        if ev.is_on:
            self.open.append(ev)
            return None
        # off-step: find the most recent open on-step that it undoes
        for i in range(len(self.open) - 1, -1, -1):
            if self._pairs(self.open[i], ev):
                on = self.open.pop(i)
                return self._close(Cycle(on.ts, ev.ts, on.dp, on.dq, on.rise_s))
        # Three-phase loads often start phase by phase a few seconds apart:
        # try to undo the off-step with 2-3 recent on-steps taken together.
        recent = [e for e in self.open if ev.ts - e.ts < MAX_OPEN_S][-6:]
        for k in (2, 3):
            for combo in combinations(recent, k):
                if max(e.ts for e in combo) - min(e.ts for e in combo) > STAGGER_S:
                    continue
                merged = Event(ts=min(e.ts for e in combo),
                               dp=[sum(e.dp[i] for e in combo) for i in range(3)],
                               dq=[sum(e.dq[i] for e in combo) for i in range(3)],
                               rise_s=max(e.rise_s for e in combo))
                if self._pairs(merged, ev):
                    for e in combo:
                        self.open.remove(e)
                    return self._close(Cycle(merged.ts, ev.ts, merged.dp, merged.dq, merged.rise_s))
        # The phases of one load may also fall a reading apart (one was read across its edge):
        # undo one recent on-step with two or three off-steps taken together.
        self.offs = [e for e in self.offs if ev.ts - e.ts <= OFF_STAGGER_S] + [ev]
        for k in (2, 3):
            for combo in combinations(self.offs, k):
                if ev not in combo:
                    continue
                merged = Event(ts=max(e.ts for e in combo),
                               dp=[sum(e.dp[i] for e in combo) for i in range(3)],
                               dq=[sum(e.dq[i] for e in combo) for i in range(3)])
                for i in range(len(self.open) - 1, -1, -1):
                    if self._pairs(self.open[i], merged):
                        on = self.open.pop(i)
                        self.offs = [e for e in self.offs if e not in combo]
                        return self._close(Cycle(on.ts, merged.ts, on.dp, on.dq, on.rise_s))
        return None   # off-step without a known start (e.g. before start-up)

    def _close(self, cyc: Cycle) -> Result | list[Result] | None:
        if self.skip_existing and self.store.has_cycle_near(cyc.start):
            self.skipped += 1
            return None
        masked = self.mask_pred(cyc.start) if self.mask_pred else None
        if masked:
            # EV charging or a metered device changing: handled elsewhere
            name = masked if isinstance(masked, str) else "masked"
            cid = self.store.add_cycle(cyc, label=name, label_src="mask", status="masked")
            return Result(cid, cyc, None, 0.0, name, [], "masked", "mask")
        if self.namer is not None:
            # a device that measures its own power rose by the same amount: exact
            named = self.namer(cyc)
            if isinstance(named, str):
                cid = self.store.add_cycle(cyc, None, 1.0, named, "metered", "auto")
                return Result(cid, cyc, None, 1.0, named, [], "auto", "metered")
            if named:
                # Two measured devices switched together: an event for each, with its own share of the step.
                out = []
                total = cyc.total_w
                for name, dp in named:
                    share = sum(abs(x) for x in dp) / total if total else 0.0
                    part = Cycle(cyc.start, cyc.end, list(dp), [x * share for x in cyc.dq], cyc.rise_s)
                    cid = self.store.add_cycle(part, None, 1.0, name, "metered", "auto")
                    out.append(Result(cid, part, None, 1.0, name, [], "auto", "metered"))
                return out
        ctx = self.store.context_near(cyc.start)
        top = self.library.match(cyc, hour=self.local_hour(cyc.start) if self.local_hour else None)
        sig, sc = (top[0] if top else (None, 0.0))
        unsure = False
        part = self._partial(cyc, sure=sig is not None and sc >= CONFIDENT)
        if part is not None:                    # one or two elements of a heater that is running
            cid = self.store.add_cycle(cyc, part.id, CONFIDENT, part.name, "auto:" + part.source, "auto")
            self.last_end[part.name] = cyc.end or cyc.start
            return Result(cid, cyc, part, CONFIDENT, part.name, top, "auto", "auto:" + part.source)
        if sig is not None and sig.source == "seed":
            mine = self.library.same_load(cyc)
            if mine is not None:                # the user's own appliance at this power: never a starter name
                sig, sc = mine[0], max(mine[1], CONFIDENT)
            else:                               # two different kinds fit about as well: power cannot tell
                unsure = cyc.total_w >= BIG_W and any(
                    o.category != sig.category and v >= sc - CLOSE for o, v in top[1:])
                # Two appliances this home is known to have (a named model, a description) that fit
                # about as well: a dishwasher and a washing machine both heat at 2 kW. Ask, do not pick.
                known = lambda x: x.source == "seed" and x.id.startswith(("model:", "desc:"))  # noqa: E731
                if known(sig) and any(known(o) and o.name != sig.name and v >= sc - CLOSE for o, v in top[1:]):
                    unsure = True
        label, src, status = None, None, "new"
        if self.model is not None:
            cls, pm = self.model.predict(cyc)
            msig = next((x for x in self.library.sigs if x.id == cls), None)
            personal_sure = sig is not None and sig.source == "personal" and sc >= CONFIDENT
            if msig is not None and pm >= MODEL_CONFIDENT and not personal_sure:
                sig, sc = msig, pm
                label, src = msig.name, "auto:model"
                status = "masked" if msig.mask else "auto"
        if label is not None:
            pass
        elif sig and sc >= CONFIDENT and not unsure:
            verdict = self.judge(sig, cyc) if self.judge else None
            if verdict == "masked":             # a measured device explains it (a charger changing power)
                label, src, status = "masked", "mask", "masked"
            elif verdict is None:
                label, src, status = sig.name, "auto:" + sig.source, "masked" if sig.mask else "auto"
        elif ctx:
            label, src, status = self._hint(cyc, {r["entity"] for r in ctx})
        if label and status == "auto":
            self.last_end[label] = cyc.end or cyc.start
        cid = self.store.add_cycle(cyc, sig.id if sig else None, sc, label, src, status)
        return Result(cid, cyc, sig, sc, label, top, status, src)

    def _partial(self, cyc: Cycle, sure: bool) -> Signature | None:
        """A heater with an element per phase (`elements` in the data) that is running now, and a
        pulse of one element's power on one or two phases: the same heater.

        Two phases at once is taken even over another match (little else does that); one phase
        only when nothing else fits, since a kettle on that phase looks the same.
        """
        if cyc.n_phases not in (1, 2) or (sure and cyc.n_phases == 1):
            return None
        top = max(abs(x) for x in cyc.dp)
        active = [abs(x) for x in cyc.dp if abs(x) >= 0.25 * top]
        for s in sorted(self.library.sigs, key=lambda x: x.source != "personal"):
            if not s.elements or s.phases != 3 or (s.source == "seed" and s.id in self.library.skip):
                continue
            last = self.last_end.get(s.name)
            if last is None or not (0 <= cyc.start - last <= PARTIAL_S):
                continue
            per = s.power_w / 3.0
            if all(abs(a - per) <= PARTIAL_TOL * per for a in active) \
                    and (self.judge is None or self.judge(s, cyc) is None):
                return s
        return None

    def _hint(self, cyc: Cycle, entities: set[str]) -> tuple[str | None, str | None, str]:
        """Devices that changed when the cycle started.

        Each co-occurrence is counted per kind of cycle (power and phases). A device the
        user listed as a hint is suggested at once; a discovered one only after it has
        shown up with this kind of cycle before, and it names the cycle automatically
        once it has done so at least AUTO_HINT_N times and in AUTO_HINT_SHARE of cases.
        """
        entities = {e for e in entities if (e not in self.unreliable or e in self.trusted_hints)
                    and self.fits(e, cyc)}
        bucket = cycle_bucket(cyc.n_phases, cyc.total_w)
        if entities:
            self.store.add_assoc(bucket, entities)
        best = self.store.best_assoc(bucket)
        if best is None or best[0] not in entities:
            trusted = sorted(entities & self.trusted_hints)
            if trusted:
                return self.hint_name(trusted[0]), "context", "new"
            return None, None, "new"
        entity, count, total = best
        if count >= AUTO_HINT_N and count / total >= AUTO_HINT_SHARE:
            return self.hint_name(entity), "auto:hint", "auto"
        if count >= 2 or entity in self.trusted_hints:
            return self.hint_name(entity), "context", "new"
        return None, None, "new"

    def fits(self, entity: str, cyc: Cycle) -> bool:
        """A hint must be possible: a device called Fridge does not explain 6 kW on three phases."""
        return name_fits(self.library.sigs, self.hint_name(entity), cyc.n_phases, cyc.total_w)

    def late_hint(self, entity: str, ts: float, window: float = 180.0) -> int:
        """A hint that is only known after the fact (a temperature that began to rise at ts).

        Counts it for the cycles that started around ts and suggests it for the ones nobody
        has named. Returns how many cycles got the suggestion.
        """
        n = 0
        if entity in self.unreliable and entity not in self.trusted_hints:
            return 0
        for cid, cyc, row in self.store.cycles_near(ts, window):
            if row["status"] not in ("new", "auto") or not self.fits(entity, cyc):
                continue
            bucket = cycle_bucket(cyc.n_phases, cyc.total_w)
            self.store.add_assoc(bucket, {entity})
            if row["status"] == "new" and (row["label"] is None or row["label_src"] == "context"):
                best = self.store.best_assoc(bucket)
                if best and best[0] == entity and (best[1] >= 2 or entity in self.trusted_hints):
                    self.store.set_suggestion(cid, self.hint_name(entity))
                    n += 1
        return n

    # ------------------------------------------------------------------
    def update_reliability(self, since: float) -> set[str]:
        """Which followed devices the meter never reacts to (another building, or no load behind them)."""
        got = self.store.reliability(since)
        self.unreliable = {e for e, (total, hits) in got.items()
                           if total >= UNRELIABLE_MIN and hits / total < UNRELIABLE_SHARE}
        return self.unreliable

    def active_estimates(self) -> list[tuple[Event, Signature | None, float]]:
        """Currently open on-steps with the best guess from power alone."""
        out = []
        for ev in self.open:
            c = Cycle(ev.ts, None, ev.dp, ev.dq, ev.rise_s)
            top = self.library.match(c, 1)
            out.append((ev, top[0][0] if top else None, top[0][1] if top else 0.0))
        return out

    def label(self, cycle_id: int, name: str, category: str = "other") -> None:
        """User labels a cycle: this also teaches a personal signature."""
        got = self.store.get_cycle(cycle_id)
        if not got:
            return
        cyc, _ = got
        self.store.set_label(cycle_id, name, "user")
        self.store.learn(signature_id(name), name, category, cyc)
        self.refresh_personal()
        self.reclassify()

    @staticmethod
    def too_weak(sig, score: float, cyc) -> bool:
        """A guess from a thin personal signature is not enough to name an event by itself."""
        n = getattr(sig, "n", 0) or 0
        if cyc.duration is not None and cyc.duration < SHORT_S and n < SHORT_EXAMPLES:
            return True
        return n <= 1 and score < ONE_EXAMPLE_SCORE

    def reclassify(self) -> int:
        """Name earlier unknown cycles that now match one of the user's own signatures.

        Only personal signatures are used, so naming one sauna cycle names the
        sauna's earlier cycles too, but the generic starter library never
        overwrites unknown cycles after the fact. Returns how many were named.
        """
        named = 0
        for cid, cyc in self.store.unlabelled_cycles():
            personal = [(s, v) for s, v in self.library.match(cyc) if s.source == "personal"]
            if not personal or personal[0][1] < CONFIDENT:
                mine = self.library.same_load(cyc) if cyc.total_w >= BIG_W else None
                personal = [(mine[0], max(mine[1], CONFIDENT))] if mine else []
            if personal and personal[0][1] >= CONFIDENT:
                sig, sc = personal[0]
                if self.too_weak(sig, sc, cyc):
                    continue            # left for the user to name: a wrong guess would teach itself
                if self.judge and self.judge(sig, cyc) is not None:
                    continue
                self.store.set_auto_label(cid, sig.id, sc, sig.name, "auto:personal")
                named += 1
        return named
