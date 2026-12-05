#!/usr/bin/env python3
"""Export the cycles from the integration's local database to CSV for training.

    python3 tools/export_cycles.py /config/.storage/cozify_han_appliances.db > cycles.csv

Copy the .db file first (for example with the Samba or SSH add-on); this reads it
read-only. The CSV contains power steps and durations only, no entity names.
"""
import csv
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components" / "cozify_han"))
from nilm.features import signature_id  # noqa: E402

COLS = ["start", "end", "dp1", "dp2", "dp3", "dq1", "dq2", "dq3", "rise", "label_id", "label_src"]


def main(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    w = csv.writer(sys.stdout)
    w.writerow(COLS)
    for r in db.execute("SELECT * FROM cycles WHERE end IS NOT NULL AND label IS NOT NULL AND label_src='user'"):
        w.writerow([r["start"], r["end"], r["dp1"], r["dp2"], r["dp3"], r["dq1"], r["dq2"], r["dq3"],
                    r["rise"], signature_id(r["label"]), r["label_src"]])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
