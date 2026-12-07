"""Small local SQLite store. Stays on the Home Assistant machine."""
from __future__ import annotations

import functools
import math
import sqlite3
import threading
import time
from pathlib import Path

from .categories import guess_category
from .signatures import Cycle

SCHEMA = """
CREATE TABLE IF NOT EXISTS cycles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  start REAL NOT NULL, end REAL,
  dp1 REAL, dp2 REAL, dp3 REAL, dq1 REAL, dq2 REAL, dq3 REAL, rise REAL,
  sig_id TEXT, score REAL, label TEXT, label_src TEXT, status TEXT DEFAULT 'new'
);
CREATE INDEX IF NOT EXISTS ix_cycles_start ON cycles(start);
CREATE TABLE IF NOT EXISTS personal (
  id TEXT PRIMARY KEY, name TEXT, category TEXT, phases INTEGER,
  power_w REAL, power_var REAL, dur_min REAL, dur_max REAL, n INTEGER
);
CREATE TABLE IF NOT EXISTS context (
  ts REAL, entity TEXT, state TEXT
);
CREATE INDEX IF NOT EXISTS ix_context_ts ON context(ts);
CREATE TABLE IF NOT EXISTS assoc (
  bucket TEXT, entity TEXT, n INTEGER, PRIMARY KEY (bucket, entity)
);
CREATE TABLE IF NOT EXISTS daily (
  day TEXT, entity TEXT, wh REAL, cost REAL, PRIMARY KEY (day, entity)
);
CREATE TABLE IF NOT EXISTS usage (
  day TEXT, name TEXT, kwh REAL, cost REAL, PRIMARY KEY (day, name)
);
CREATE TABLE IF NOT EXISTS rejected (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS series (
  bucket TEXT PRIMARY KEY, entity TEXT, name TEXT, direction TEXT, share REAL, margin REAL, runs INTEGER
);
CREATE TABLE IF NOT EXISTS peaks (entity TEXT PRIMARY KEY, peak REAL);
CREATE TABLE IF NOT EXISTS meter_names (entity TEXT PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS wrong (sig_id TEXT, bucket TEXT, PRIMARY KEY (sig_id, bucket));
CREATE TABLE IF NOT EXISTS twins (a TEXT, b TEXT, PRIMARY KEY (a, b));
CREATE TABLE IF NOT EXISTS meters (
  entity TEXT PRIMARY KEY, sxx REAL, sxy1 REAL, sxy2 REAL, sxy3 REAL, n INTEGER
);
"""

SCHEMA_VERSION = 5          # 2: one personal signature per power level of a named appliance
                            # 3: phase shares relearned from one load at a time
                            # 4: personal signatures remember the shape of the on-step
SAME_MODE_TOL = 0.3         # labelled cycles within this relative power share a signature


def signature_id(name: str) -> str:
    return "p_" + "".join(ch for ch in name.lower() if ch.isalnum())[:32]


def _locked(fn):
    @functools.wraps(fn)
    def wrap(self, *a, **k):
        with self._lock:
            return fn(self, *a, **k)
    return wrap


class Store:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._lock = threading.RLock()
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        have = {r["name"] for r in self.db.execute("PRAGMA table_info(personal)")}
        for col in ("rise", "q_ratio", "s1", "s2", "s3"):
            if col not in have:
                self.db.execute(f"ALTER TABLE personal ADD COLUMN {col} REAL")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        self.rejudge = 0 < version < 5      # 1.18.0: big automatic names are decided again with the evidence
        if version < SCHEMA_VERSION:
            if version < 3:
                self.db.execute("DELETE FROM meters")
            self.rebuild_personal()        # also fills in the shape from the cycles already named
            self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self.db.commit()

    @_locked
    def close(self) -> None:
        self.db.commit()
        self.db.close()

    # --- cycles -------------------------------------------------------
    @_locked
    def add_cycle(self, c: Cycle, sig_id=None, score=None, label=None, label_src=None, status="new") -> int:
        cur = self.db.execute(
            "INSERT INTO cycles(start,end,dp1,dp2,dp3,dq1,dq2,dq3,rise,sig_id,score,label,label_src,status)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (c.start, c.end, *c.dp, *c.dq, c.rise_s, sig_id, score, label, label_src, status))
        self.db.commit()
        return cur.lastrowid

    @_locked
    def has_cycle_near(self, start: float, tol: float = 30.0) -> bool:
        """True if a cycle starting within `tol` seconds is already stored."""
        return self.db.execute("SELECT 1 FROM cycles WHERE start BETWEEN ? AND ? LIMIT 1",
                               (start - tol, start + tol)).fetchone() is not None

    @_locked
    def get_cycle(self, cid: int) -> tuple[Cycle, sqlite3.Row] | None:
        r = self.db.execute("SELECT * FROM cycles WHERE id=?", (cid,)).fetchone()
        if not r:
            return None
        return Cycle(r["start"], r["end"], [r["dp1"], r["dp2"], r["dp3"]],
                     [r["dq1"], r["dq2"], r["dq3"]], r["rise"] or 0.0), r

    EXPORT_COLS = ("id", "start", "end", "dp1", "dp2", "dp3", "dq1", "dq2", "dq3", "rise",
                   "sig_id", "score", "label", "label_src", "status")

    @_locked
    def export_cycles(self, since: float = 0.0, offset: int = 0, limit: int = 500) -> tuple[int, list[list]]:
        """(total, rows) of the finished cycles since a time, oldest first, for training outside the Pi."""
        total = self.db.execute("SELECT COUNT(*) FROM cycles WHERE end IS NOT NULL AND start>=?",
                                (since,)).fetchone()[0]
        rows = self.db.execute(
            f"SELECT {', '.join(self.EXPORT_COLS)} FROM cycles WHERE end IS NOT NULL AND start>=?"
            " ORDER BY start, id LIMIT ? OFFSET ?", (since, limit, offset)).fetchall()
        return total, [[round(v, 2) if isinstance(v, float) else v for v in r] for r in rows]

    @_locked
    def counts_by_source(self) -> dict[str, int]:
        """How many cycles each kind of name has ("auto:seed|auto": 12), for a problem report."""
        return {f"{r['src']}|{r['status']}": r["n"] for r in self.db.execute(
            "SELECT COALESCE(label_src, '-') AS src, status, COUNT(*) AS n FROM cycles GROUP BY 1, 2")}

    @_locked
    def reset_auto(self, min_w: float, not_meter=None) -> int:
        """Forget automatic names of big cycles (the starter library's and the user's signatures'), and
        names taken from a device that is a meter itself, so they can be decided again."""
        n = self.db.execute(
            "UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
            " WHERE status='auto' AND label_src IN ('auto:seed','auto:personal')"
            " AND abs(dp1)+abs(dp2)+abs(dp3) >= ?", (min_w,)).rowcount
        if not_meter is not None:
            for r in self.db.execute("SELECT id, label FROM cycles WHERE label_src='metered'").fetchall():
                if not_meter(r["label"] or ""):
                    self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, score=NULL, status='new'"
                                    " WHERE id=?", (r["id"],))
                    n += 1
        self.db.commit()
        return n

    @_locked
    def unknown(self, limit: int = 50) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM cycles WHERE status='new' AND end IS NOT NULL ORDER BY start DESC LIMIT ?",
            (limit,)).fetchall()

    @_locked
    def set_label(self, cid: int, label: str, src: str = "user") -> None:
        self.db.execute("UPDATE cycles SET label=?, label_src=?, status='labelled' WHERE id=?", (label, src, cid))
        self.db.commit()

    @_locked
    def mask(self, cid: int, name: str) -> None:
        """A measured device was drawing this: it is that device's, not an event to ask about."""
        self.db.execute("UPDATE cycles SET label=?, label_src='mask', status='masked' WHERE id=?", (name, cid))
        self.db.commit()

    @_locked
    def ignore(self, cid: int) -> None:
        self.db.execute("UPDATE cycles SET status='ignored' WHERE id=?", (cid,))
        self.db.commit()

    @_locked
    def count(self, status: str) -> int:
        return self.db.execute("SELECT COUNT(*) FROM cycles WHERE status=?", (status,)).fetchone()[0]

    @_locked
    def last_by_label(self) -> dict[str, dict]:
        """The latest finished cycle of each named appliance."""
        out: dict[str, dict] = {}
        for r in self.db.execute(
                "SELECT label, start, end, dp1, dp2, dp3 FROM cycles WHERE label IS NOT NULL"
                " AND status IN ('labelled','auto') AND end IS NOT NULL ORDER BY end"):
            out[r["label"]] = {"start": r["start"], "end": r["end"],
                               "power_w": round(abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"]))}
        return out

    @_locked
    def labelled_cycles(self, since: float) -> list[tuple[str, float, float]]:
        """(label, rough energy in Wh, start) of each labelled cycle: on-step power x duration."""
        out = []
        for r in self.db.execute(
                "SELECT label, dp1, dp2, dp3, start, end FROM cycles WHERE label IS NOT NULL"
                " AND end IS NOT NULL AND start>=?", (since,)):
            w = abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])
            out.append((r["label"], w * (r["end"] - r["start"]) / 3600.0, r["start"]))
        return out

    def energy_by_label(self, since: float) -> dict[str, float]:
        """Rough energy per label (Wh) since a time."""
        out: dict[str, float] = {}
        for label, wh, _ in self.labelled_cycles(since):
            out[label] = out.get(label, 0.0) + wh
        return out

    @_locked
    def auto_labels(self, since: float) -> dict[str, int]:
        """Names given automatically (library, hints) and how many cycles each has since a time."""
        return {r["label"]: r["n"] for r in self.db.execute(
            "SELECT label, COUNT(*) AS n FROM cycles WHERE status='auto' AND label IS NOT NULL"
            " AND start>=? GROUP BY label", (since,))}

    @_locked
    def save_daily(self, day: str, rows: list[tuple[str, float, float]]) -> None:
        self.db.executemany("INSERT INTO daily VALUES (?,?,?,?) ON CONFLICT(day, entity)"
                            " DO UPDATE SET wh=excluded.wh, cost=excluded.cost",
                            [(day, e, wh, cost) for e, wh, cost in rows])
        self.db.execute("DELETE FROM daily WHERE day<>?", (day,))
        self.db.commit()

    @_locked
    def save_peaks(self, rows: list[tuple[str, float]]) -> None:
        self.db.executemany("INSERT OR REPLACE INTO peaks VALUES (?,?)", rows)
        self.db.commit()

    @_locked
    def load_peaks(self) -> dict[str, float]:
        return {r["entity"]: r["peak"] for r in self.db.execute("SELECT entity, peak FROM peaks")}

    @_locked
    def load_daily(self, day: str) -> dict[str, tuple[float, float]]:
        return {r["entity"]: (r["wh"], r["cost"])
                for r in self.db.execute("SELECT entity, wh, cost FROM daily WHERE day=?", (day,))}

    # --- correcting names -----------------------------------------------
    @_locked
    def rename_label(self, old: str, new: str) -> int:
        """Rename an appliance; renaming to an existing name merges the two."""
        n = self.db.execute("UPDATE cycles SET label=? WHERE label=?", (new, old)).rowcount
        self.db.execute("UPDATE usage SET name=? WHERE name=? AND NOT EXISTS"
                        " (SELECT 1 FROM usage u WHERE u.day=usage.day AND u.name=?)", (new, old, new))
        self.db.execute("DELETE FROM usage WHERE name=?", (old,))
        self.db.commit()
        return n

    @_locked
    def translate_labels(self, names: dict[str, str]) -> None:
        """Automatic names follow the language of Home Assistant."""
        for old, new in names.items():
            self.db.execute("UPDATE cycles SET label=? WHERE label=? AND label_src LIKE 'auto:%'", (new, old))
        self.db.commit()

    @_locked
    def forget_label(self, name: str) -> int:
        """Remove an appliance: its events become unknown again and the name is not guessed any more."""
        n = self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
                            " WHERE label=? AND status IN ('auto','labelled')", (name,)).rowcount
        self.db.execute("INSERT OR IGNORE INTO rejected VALUES (?)", (name,))
        self.db.execute("DELETE FROM usage WHERE name=?", (name,))
        self.db.commit()
        return n

    @_locked
    def wrong_guess(self, name: str) -> int:
        """A guess was wrong: its events become unknown again, and that starter is not guessed for
        this kind of cycle (this power and these phases) any more. The same appliance may still be
        guessed for another kind of cycle, and the same kind of cycle may be named something else."""
        rows = self.db.execute("SELECT id, sig_id, dp1, dp2, dp3 FROM cycles WHERE label=? AND status='auto'"
                               " AND label_src LIKE 'auto:%'", (name,)).fetchall()
        for r in rows:
            dp = [abs(r["dp1"]), abs(r["dp2"]), abs(r["dp3"])]
            phases = sum(1 for x in dp if max(dp) and x >= 0.25 * max(dp))
            step = round(math.log(max(sum(dp), 50.0)) / math.log(1.2))
            for near in (step - 1, step, step + 1):       # a cycle near the edge of its kind counts too
                self.db.execute("INSERT OR IGNORE INTO wrong VALUES (?,?)", (r["sig_id"] or "", f"{phases}:{near}"))
        self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, sig_id=NULL, score=NULL, status='new'"
                        " WHERE label=? AND status='auto' AND label_src LIKE 'auto:%'", (name,))
        self.db.execute("DELETE FROM usage WHERE name=?", (name,))
        self.db.commit()
        return len(rows)

    @_locked
    def wrong_pairs(self) -> set[tuple[str, str]]:
        return {(r["sig_id"], r["bucket"]) for r in self.db.execute("SELECT sig_id, bucket FROM wrong")}

    @_locked
    def meter_names(self) -> dict[str, str]:
        """The user's own names for measured devices (a plug in front of the coffee machine)."""
        return {r["entity"]: r["name"] for r in self.db.execute("SELECT entity, name FROM meter_names")}

    @_locked
    def name_meters(self, entities: list[str], name: str) -> None:
        self.db.executemany("INSERT OR REPLACE INTO meter_names VALUES (?,?)", [(e, name) for e in entities])
        self.db.commit()

    @_locked
    def reset_gone_meters(self, names: set[str]) -> int:
        """Events named after a measured device that no longer exists under that name are decided again."""
        gone = [r["label"] for r in self.db.execute(
            "SELECT DISTINCT label FROM cycles WHERE label_src='metered'") if r["label"] not in names]
        for label in gone:
            self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, score=NULL, status='new'"
                            " WHERE label_src='metered' AND label=?", (label,))
        self.db.commit()
        return len(gone)

    @_locked
    def relabel(self, old: str, new: str) -> None:
        """A measured device got another name: its earlier events and days follow it."""
        self.db.execute("UPDATE cycles SET label=? WHERE label=?", (new, old))
        for r in self.db.execute("SELECT day, kwh, cost FROM usage WHERE name=?", (old,)).fetchall():
            self.db.execute("INSERT INTO usage VALUES (?,?,?,?) ON CONFLICT(day, name) DO UPDATE SET"
                            " kwh = kwh + excluded.kwh, cost = COALESCE(cost, 0) + COALESCE(excluded.cost, 0)",
                            (r["day"], new, r["kwh"], r["cost"]))
        self.db.execute("DELETE FROM usage WHERE name=?", (old,))
        self.db.commit()

    @_locked
    def rejected(self) -> set[str]:
        return {r["name"] for r in self.db.execute("SELECT name FROM rejected")}

    @_locked
    def allow(self, name: str) -> None:
        self.db.execute("DELETE FROM rejected WHERE name=?", (name,))
        self.db.commit()

    @_locked
    def confirm_label(self, name: str, limit: int = 5) -> list[int]:
        """A guess the user confirms: its best cycles count as named by the user."""
        ids = [r["id"] for r in self.db.execute(
            "SELECT id FROM cycles WHERE label=? AND status='auto' AND end IS NOT NULL"
            " ORDER BY score DESC, id DESC LIMIT ?", (name, limit))]
        for cid in ids:
            self.db.execute("UPDATE cycles SET label_src='user', status='labelled' WHERE id=?", (cid,))
        self.db.commit()
        return ids

    @_locked
    def cycle_spans(self, since: float) -> list[tuple[str, float, float, float]]:
        """(label, start, end, rough Wh) of the named cycles since a time, oldest first."""
        return [(r["label"], r["start"], r["end"],
                 (abs(r["dp1"]) + abs(r["dp2"]) + abs(r["dp3"])) * (r["end"] - r["start"]) / 3600.0)
                for r in self.db.execute(
                    "SELECT label, dp1, dp2, dp3, start, end FROM cycles WHERE label IS NOT NULL"
                    " AND status IN ('auto','labelled') AND end IS NOT NULL AND start>=? ORDER BY start", (since,))]

    # --- series: a temperature that follows one kind of run -----------------------
    @_locked
    def runs_since(self, since: float) -> list[sqlite3.Row]:
        """Finished cycles that are not named by the user, masked or ignored."""
        return self.db.execute(
            "SELECT id, start, end, dp1, dp2, dp3, status, label, label_src FROM cycles WHERE end IS NOT NULL"
            " AND start>=? AND status IN ('new','auto') AND COALESCE(label_src,'') NOT IN ('user','auto:personal','metered')"
            " ORDER BY start", (since,)).fetchall()

    @_locked
    def name_runs(self, ids: list[int], name: str, score: float) -> int:
        self.db.executemany("UPDATE cycles SET label=?, label_src='auto:series', score=?, status='auto' WHERE id=?",
                            [(name, score, cid) for cid in ids])
        self.db.commit()
        return len(ids)

    @_locked
    def save_series(self, rows: list[tuple]) -> None:
        self.db.execute("DELETE FROM series")
        self.db.executemany("INSERT INTO series VALUES (?,?,?,?,?,?,?)", rows)
        self.db.commit()

    @_locked
    def load_series(self) -> dict[str, dict]:
        return {r["bucket"]: dict(r) for r in self.db.execute("SELECT * FROM series")}

    @_locked
    def named_cycles(self, since: float) -> list[sqlite3.Row]:
        """The named cycles since a time with their shape, oldest first (for describing how an appliance is used)."""
        return self.db.execute(
            "SELECT label, start, end, dp1, dp2, dp3, dq1, dq2, dq3, rise FROM cycles WHERE label IS NOT NULL"
            " AND status IN ('auto','labelled') AND end IS NOT NULL AND start>=? ORDER BY start", (since,)).fetchall()

    # --- consumption per day (week and month views) ---------------------------
    @_locked
    def save_usage(self, day: str, rows: list[tuple[str, float, float | None]]) -> None:
        self.db.execute("DELETE FROM usage WHERE day=?", (day,))
        self.db.executemany("INSERT INTO usage VALUES (?,?,?,?)", [(day, n, k, c) for n, k, c in rows])
        self.db.execute("DELETE FROM usage WHERE day < date(?, '-400 days')", (day,))
        self.db.commit()

    @_locked
    def usage_days(self) -> set[str]:
        return {r["day"] for r in self.db.execute("SELECT DISTINCT day FROM usage")}

    @_locked
    def add_usage(self, rows: list[tuple[str, str, float, float | None]]) -> None:
        """(day, name, kWh, cost) for days read from history; never replaces what is already there."""
        self.db.executemany("INSERT OR IGNORE INTO usage VALUES (?,?,?,?)", rows)
        # a day stored without a cost gets one when the price of that day is known
        self.db.executemany("UPDATE usage SET cost=? WHERE day=? AND name=? AND cost IS NULL",
                            [(c, d, n) for d, n, _k, c in rows if c is not None])
        self.db.commit()

    @_locked
    def usage_since(self, day: str) -> dict[str, tuple[float, float | None]]:
        """name -> (kWh, cost) summed from a day (YYYY-MM-DD) on.

        The cost is None when it is not known for every day the appliance used energy
        (days read from history have no price), so a part of the cost is never shown as the whole.
        """
        return {r["name"]: (r["kwh"] or 0.0, None if r["missing"] else (r["cost"] or 0.0)) for r in self.db.execute(
            "SELECT name, SUM(kwh) AS kwh, SUM(cost) AS cost,"
            " SUM(CASE WHEN cost IS NULL AND kwh >= 0.05 THEN 1 ELSE 0 END) AS missing"
            " FROM usage WHERE day>=? GROUP BY name", (day,))}

    # --- personal signatures -------------------------------------------
    @_locked
    def learn(self, sid: str, name: str, category: str, c: Cycle) -> str:
        """Online update of a personal signature (running mean, min/max duration).

        One appliance can draw different power (a sauna with one, two or three
        elements on). Each power level gets its own signature with the same name,
        so they are not averaged into a level the appliance never has.
        Returns the id of the signature that was updated or created.
        """
        d = c.duration or 0.0
        best, best_rel = None, None
        for r in self.db.execute("SELECT * FROM personal WHERE name=?", (name,)):
            if r["phases"] != c.n_phases:
                continue
            rel = abs(c.total_w - r["power_w"]) / max(r["power_w"], 1.0)
            if rel <= SAME_MODE_TOL and (best_rel is None or rel < best_rel):
                best, best_rel = r, rel
        if best is None:
            new_id, k = sid, 2
            while self.db.execute("SELECT 1 FROM personal WHERE id=?", (new_id,)).fetchone():
                new_id, k = f"{sid}_{k}", k + 1
            self.db.execute(
                "INSERT INTO personal(id,name,category,phases,power_w,power_var,dur_min,dur_max,n,rise,q_ratio,s1,s2,s3)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (new_id, name, category, c.n_phases, c.total_w, abs(sum(c.dq)), d, d, 1,
                 c.rise_s, c.q_ratio, *c.split))
            self.db.commit()
            return new_id
        n = best["n"] + 1
        mean = lambda key, value: value if best[key] is None else best[key] + (value - best[key]) / n  # noqa: E731
        self.db.execute(
            "UPDATE personal SET power_w=?, power_var=?, dur_min=?, dur_max=?, n=?,"
            " rise=?, q_ratio=?, s1=?, s2=?, s3=? WHERE id=?",
            (best["power_w"] + (c.total_w - best["power_w"]) / n,
             best["power_var"] + (abs(sum(c.dq)) - best["power_var"]) / n,
             min(best["dur_min"], d), max(best["dur_max"], d), n,
             mean("rise", c.rise_s), mean("q_ratio", c.q_ratio),
             *(mean(k, v) for k, v in zip(("s1", "s2", "s3"), c.split)), best["id"]))
        self.db.commit()
        return best["id"]

    @_locked
    def rebuild_personal(self) -> int:
        """Re-learn all personal signatures from the cycles the user labelled.

        Used once when upgrading from 1.4.0 and earlier, where labels of different
        power levels with the same name were averaged into one signature.
        """
        categories = {r["name"]: r["category"] for r in self.db.execute("SELECT name, category FROM personal")}
        rows = self.db.execute(
            "SELECT id, label FROM cycles WHERE label_src='user' AND end IS NOT NULL ORDER BY id").fetchall()
        self.db.execute("DELETE FROM personal")
        for r in rows:
            got = self.get_cycle(r["id"])
            if got:
                self.learn(signature_id(r["label"]), r["label"], categories.get(r["label"], "other"), got[0])
        self.db.commit()
        return len(rows)

    @_locked
    def unlabelled_cycles(self) -> list[tuple[int, Cycle]]:
        """Finished cycles nobody has named yet (a hint device's suggestion does not count)."""
        out = []
        for r in self.db.execute(
                "SELECT id FROM cycles WHERE status='new' AND end IS NOT NULL"
                " AND (label IS NULL OR label_src='context')").fetchall():
            got = self.get_cycle(r["id"])
            if got:
                out.append((r["id"], got[0]))
        return out

    @_locked
    def set_auto_label(self, cid: int, sig_id: str, score: float, label: str, src: str) -> None:
        self.db.execute("UPDATE cycles SET sig_id=?, score=?, label=?, label_src=?, status='auto' WHERE id=?",
                        (sig_id, score, label, src, cid))
        self.db.commit()

    @_locked
    def personal_signatures(self):
        from .signatures import Signature
        out = []
        for r in self.db.execute("SELECT * FROM personal"):
            conf = min(0.95, 0.5 + 0.1 * r["n"])
            # A thermostat load (sauna, heater, water heater) runs for an hour when cold and in
            # 20-second pulses when warm: how long it ran says nothing about what it is.
            thermo = {r["category"], guess_category(r["name"])} & {"sauna", "heating", "water"}
            out.append(Signature(
                id=r["id"], name=r["name"], category=r["category"], phases=r["phases"],
                power_w=r["power_w"], power_tol=max(0.08, 0.3 / (r["n"] ** 0.5)),
                dur_min_s=0.0,      # any appliance with a thermostat also runs in short pulses
                dur_max_s=1e9 if thermo else max(r["dur_max"] * 1.5, r["dur_min"] + 60),
                source="personal", confidence=conf, n=r["n"],
                split=None if r["s1"] is None else [r["s1"], r["s2"], r["s3"]],
                rise_s=r["rise"], q_ratio=r["q_ratio"],
                # a three-phase heater has an element per phase; its thermostat may switch them one at a time
                elements=bool(thermo) and r["phases"] == 3))
        return out

    # --- context labels --------------------------------------------------
    @_locked
    def add_context(self, ts: float, entity: str, state: str) -> None:
        self.db.execute("INSERT INTO context VALUES (?,?,?)", (ts, entity, state))
        self.db.commit()

    @_locked
    def add_context_many(self, rows: list[tuple[float, str, str]]) -> int:
        """Add hint changes from history, skipping ones already stored. Returns how many were added."""
        added = 0
        for ts, entity, state in rows:
            if self.db.execute("SELECT 1 FROM context WHERE entity=? AND ts BETWEEN ? AND ? LIMIT 1",
                               (entity, ts - 1, ts + 1)).fetchone() is None:
                self.db.execute("INSERT INTO context VALUES (?,?,?)", (ts, entity, state))
                added += 1
        self.db.commit()
        return added

    @_locked
    def context_near(self, ts: float, window: float = 15.0) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM context WHERE ts BETWEEN ? AND ?",
                               (ts - window, ts + window)).fetchall()

    @_locked
    def reliability(self, since: float, window: float = 15.0) -> dict[str, tuple[int, int]]:
        """For each device: (changes seen, changes that had a power event within `window` seconds)."""
        rows = self.db.execute(
            "SELECT entity, COUNT(*) AS total, SUM(EXISTS(SELECT 1 FROM cycles c"
            " WHERE c.start BETWEEN context.ts - ? AND context.ts + ?)) AS hits"
            " FROM context WHERE ts >= ? GROUP BY entity", (window, window, since)).fetchall()
        return {r["entity"]: (r["total"], r["hits"] or 0) for r in rows}

    # --- what tends to happen together -----------------------------------
    @_locked
    def add_assoc(self, bucket: str, entities: set[str]) -> None:
        for e in entities:
            self.db.execute("INSERT INTO assoc VALUES (?,?,1) ON CONFLICT(bucket, entity)"
                            " DO UPDATE SET n = n + 1", (bucket, e))
        self.db.commit()

    @_locked
    def best_assoc(self, bucket: str) -> tuple[str, int, int] | None:
        """(entity, count, total) for the entity seen most often with this kind of cycle."""
        rows = self.db.execute("SELECT entity, n FROM assoc WHERE bucket=? ORDER BY n DESC", (bucket,)).fetchall()
        if not rows:
            return None
        return rows[0]["entity"], rows[0]["n"], sum(r["n"] for r in rows)

    @_locked
    def cycles_near(self, ts: float, window: float) -> list[tuple[int, Cycle, sqlite3.Row]]:
        out = []
        for r in self.db.execute("SELECT id FROM cycles WHERE start BETWEEN ? AND ? AND end IS NOT NULL",
                                 (ts - window, ts + window)).fetchall():
            got = self.get_cycle(r["id"])
            if got:
                out.append((r["id"], got[0], got[1]))
        return out

    @_locked
    def set_suggestion(self, cid: int, label: str) -> None:
        self.db.execute("UPDATE cycles SET label=?, label_src='context' WHERE id=? AND status='new'"
                        " AND (label IS NULL OR label_src='context')", (label, cid))
        self.db.commit()

    @_locked
    def purge_hints(self, keep: set[str], names: set[str]) -> tuple[int, int]:
        """Drop hint counts of entities not in keep, and suggestions not in names."""
        rows = [r["entity"] for r in self.db.execute("SELECT DISTINCT entity FROM assoc")]
        gone = [e for e in rows if e not in keep]
        removed = 0
        for e in gone:
            removed += self.db.execute("DELETE FROM assoc WHERE entity=?", (e,)).rowcount
        sugg = [r for r in self.db.execute(
            "SELECT id, label FROM cycles WHERE status='new' AND label_src='context'") if r["label"] not in names]
        for r in sugg:
            self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL WHERE id=?", (r["id"],))
        self.db.commit()
        return removed, len(sugg)

    @_locked
    def purge_impossible(self, fits) -> tuple[int, int]:
        """Drop hint counts and hint names that cannot be true; fits(entity or name, phases, watts, is_entity)."""
        removed = cleared = 0
        for r in self.db.execute("SELECT bucket, entity FROM assoc").fetchall():
            phases, _, b = r["bucket"].partition(":")
            try:
                ok = fits(r["entity"], int(phases), 1.2 ** int(b), True)
            except ValueError:
                continue
            if not ok:
                removed += self.db.execute("DELETE FROM assoc WHERE bucket=? AND entity=?",
                                           (r["bucket"], r["entity"])).rowcount
        for r in self.db.execute("SELECT id, label FROM cycles WHERE label IS NOT NULL"
                                 " AND label_src IN ('context', 'auto:hint')").fetchall():
            got = self.get_cycle(r["id"])
            if got and not fits(r["label"], got[0].n_phases, got[0].total_w, False):
                self.db.execute("UPDATE cycles SET label=NULL, label_src=NULL, status='new' WHERE id=?", (r["id"],))
                cleared += 1
        self.db.commit()
        return removed, cleared

    @_locked
    def top_assoc(self, limit: int = 10) -> list[tuple[str, str, int]]:
        return [(r["bucket"], r["entity"], r["n"]) for r in self.db.execute(
            "SELECT bucket, entity, n FROM assoc ORDER BY n DESC LIMIT ?", (limit,))]

    # --- metered devices ------------------------------------------------------
    @_locked
    def save_meter(self, entity: str, sxx: float, sxy: list[float], n: int) -> None:
        self.db.execute("INSERT OR REPLACE INTO meters VALUES (?,?,?,?,?,?)", (entity, sxx, *sxy, n))
        self.db.commit()

    @_locked
    def save_twin(self, a: str, b: str) -> None:
        """Two devices that measure the same load (a car and its charger, indoor units of one heat pump)."""
        self.db.execute("INSERT OR IGNORE INTO twins VALUES (?,?)", tuple(sorted((a, b))))
        self.db.commit()

    @_locked
    def load_twins(self) -> set[frozenset]:
        return {frozenset((r["a"], r["b"])) for r in self.db.execute("SELECT a, b FROM twins")}

    @_locked
    def load_meters(self) -> dict[str, tuple[float, list[float], int]]:
        return {r["entity"]: (r["sxx"], [r["sxy1"], r["sxy2"], r["sxy3"]], r["n"])
                for r in self.db.execute("SELECT * FROM meters")}

    @_locked
    def prune(self, days: int = 120) -> None:
        cutoff = time.time() - days * 86400
        self.db.execute("DELETE FROM cycles WHERE start<? AND status!='labelled'", (cutoff,))
        self.db.execute("DELETE FROM context WHERE ts<?", (cutoff,))
        self.db.commit()
