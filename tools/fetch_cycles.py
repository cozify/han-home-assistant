#!/usr/bin/env python3
"""Fetch every stored appliance event from Home Assistant into a dated CSV.

    HA_URL=https://ha.example.org HA_TOKEN=... python3 tools/fetch_cycles.py [folder] [--days N]

Calls the service cozify_han.export_cycles over the REST API, in parts, and writes
cycles-YYYY-MM-DD.csv, runs-YYYY-MM-DD.csv (one row per use) (and household-YYYY-MM-DD.json: the heating, the appliances the home
has and the measured devices) to the folder (default: the current one). The token is a
long-lived access token from your Home Assistant profile. It is read from the environment
only: never write it into a file in this repository. Needs Python 3.9 or newer, nothing else.
"""
import csv
import datetime
import json
import os
import sys
import urllib.request
from pathlib import Path

DOMAIN = "cozify_han"
LIMIT = 2000


def call(url: str, token: str, data: dict) -> dict:
    req = urllib.request.Request(
        f"{url.rstrip('/')}/api/services/{DOMAIN}/export_cycles?return_response",
        data=json.dumps(data).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)["service_response"]


def main(argv: list[str]) -> None:
    url, token = os.environ.get("HA_URL"), os.environ.get("HA_TOKEN")
    if not url or not token:
        sys.exit(__doc__)
    days = int(argv[argv.index("--days") + 1]) if "--days" in argv else None
    rest = [a for i, a in enumerate(argv) if a != "--days" and (i == 0 or argv[i - 1] != "--days")]
    folder = Path(rest[0] if rest else ".")
    folder.mkdir(parents=True, exist_ok=True)
    rows, offset, first = [], 0, None
    while True:
        got = call(url, token, {"offset": offset, "limit": LIMIT, **({"days": days} if days else {})})
        first = first or got
        rows += got["rows"]
        offset += len(got["rows"])
        if not got["rows"] or offset >= got["total"]:
            break
    day = datetime.date.today().isoformat()
    with open(folder / f"cycles-{day}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(first["columns"])
        w.writerows(rows)
    if first.get("runs") is not None:        # one row per use of a named appliance (its pulses grouped)
        with open(folder / f"runs-{day}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(first["run_columns"])
            w.writerows(first["runs"])
    about = {k: first[k] for k in ("household", "measured") if k in first}
    (folder / f"household-{day}.json").write_text(json.dumps(about, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(rows)} cycles written to {folder / f'cycles-{day}.csv'}")


if __name__ == "__main__":
    main(sys.argv[1:])
