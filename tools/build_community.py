#!/usr/bin/env python3
"""Build community.json from the rows the receiver collected.

    python tools/build_community.py ROWS.jsonl [--existing PATH] [--out PATH] [--report PATH]

One JSON object per line: {"install", "day", "brand", "model", "type", "power_w"?, "minutes"?, "parts"?}.
Rules (docs/LIBRARY_SHARING.md): rows are checked with the integration's own filter; only the latest
90 days count; an id counts once and only from its second upload day; an entry is listed from 2 homes,
a usage profile is added when at least max(3, 5 %) of the homes of that type agree; entries under 10
homes are labelled "early". Nothing here is signed: the maintainer reads the pull request and signs
with tools/sign_community.py.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMP = next((ROOT / "custom_components").iterdir())
sys.path.insert(0, str(COMP))
import appliance_types  # noqa: E402
import library_core as core  # noqa: E402

WINDOW_DAYS = 90
MIN_HOMES = 2             # an entry is listed
PROFILE_FLOOR = 3         # and a profile needs at least this many homes ...
PROFILE_SHARE = 0.05      # ... or this share of the homes of the type, whichever is more
AGREE = 0.25              # contributors agree when their power is within 25 % of the median
BURST = 5                 # this many new ids for one model within 3 days are flagged for the reviewer


def build(rows: list[dict], today: date, blocked: list | None = None) -> tuple[dict, list[str]]:
    since = (today - timedelta(days=WINDOW_DAYS)).isoformat()
    good = []
    for r in rows:
        brand, model, typ = core.clean_text(r.get("brand")), core.clean_text(r.get("model")), core.clean_type(r.get("type"))
        day, ident = str(r.get("day") or ""), str(r.get("install") or "")
        if brand and model and typ and ident and day >= since:
            good.append({**r, "brand": brand, "model": model, "type": typ, "day": day, "install": ident})
    days: dict[str, set] = defaultdict(set)
    for r in good:
        days[r["install"]].add(r["day"])
    good = [r for r in good if len(days[r["install"]]) >= 2]          # an id counts from its second upload day
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in good:
        groups[(core._key(r["brand"]), core._key(r["model"]), r["type"])].append(r)
    homes_of_type: dict[str, set] = defaultdict(set)
    for (_b, _m, typ), items in groups.items():
        homes_of_type[typ].update(i["install"] for i in items)
    models, notes = [], []
    for (_b, _m, typ), items in sorted(groups.items()):
        homes = {i["install"] for i in items}
        if len(homes) < MIN_HOMES:
            continue
        first = items[0]
        entry = {"brand": first["brand"], "model": first["model"], "type": typ,
                 "kind": appliance_types.TYPE_KIND.get(typ, ""),
                 "confidence": "normal" if len(homes) >= core.EARLY_BELOW else "early",
                 "seen": 10 if len(homes) < 25 else 25 if len(homes) < 50 else 50}
        watts = {i["install"]: i["power_w"] for i in items if isinstance(i.get("power_w"), (int, float))}
        need = max(PROFILE_FLOOR, round(PROFILE_SHARE * len(homes_of_type[typ]) + 0.4999))
        if watts:
            mid = statistics.median(watts.values())
            agree = [w for w in watts.values() if abs(w - mid) <= AGREE * mid]
            if len(agree) >= need:
                entry["profile"] = {"power_w": float(round(statistics.median(agree) / 10) * 10)}
        models.append(entry)
        first_day: dict[str, str] = {}
        for i in items:
            first_day[i["install"]] = min(i["day"], first_day.get(i["install"], "9999"))
        recent = sorted(first_day.values())
        for k in range(len(recent) - BURST + 1):
            if (datetime.fromisoformat(recent[k + BURST - 1]) - datetime.fromisoformat(recent[k])).days <= 3:
                notes.append(f"{first['brand']} {first['model']}: {BURST}+ new ids within 3 days, check before merging")
                break
    data = {"schema": core.SCHEMA, "version": today.isoformat(), "models": models, "blocked": blocked or []}
    if core.validate(data) is None:
        raise SystemExit("the result does not pass the integration's own checks; nothing written")
    return data, notes


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rows")
    ap.add_argument("--existing", default=str(COMP / "nilm" / "library" / "community.json"))
    ap.add_argument("--out", default=str(COMP / "nilm" / "library" / "community.json"))
    ap.add_argument("--report", default="")
    args = ap.parse_args()
    rows = [json.loads(line) for line in Path(args.rows).read_text(encoding="utf-8").splitlines() if line.strip()]
    try:
        blocked = json.loads(Path(args.existing).read_text(encoding="utf-8")).get("blocked", [])
    except (OSError, ValueError):
        blocked = []
    data, notes = build(rows, date.today(), blocked)
    Path(args.out).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    text = f"{len(data['models'])} entries from {len(rows)} rows.\n" + "".join(f"- {n}\n" for n in notes)
    if args.report:
        Path(args.report).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
