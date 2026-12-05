#!/usr/bin/env python3
"""Train the appliance model on a Mac (or any computer) and export a small JSON file.

    pip install scikit-learn numpy
    python3 tools/train.py cycles.csv -o appliance_model.json

cycles.csv comes from tools/export_cycles.py (your own confirmed labels) and may be
combined with converted open datasets (same columns). Only rows with a human-confirmed
label are used, never the automatic guesses, so the model cannot learn its own mistakes.
"""
import argparse
import csv
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import classification_report

PKG = Path(__file__).resolve().parent.parent / "custom_components" / "cozify_han"
sys.path.insert(0, str(PKG))
from nilm.features import FEATURES, features  # noqa: E402
from nilm.signatures import Cycle  # noqa: E402


def load_rows(path, min_per_class):
    X, y = [], []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("label_src") not in ("user", "dataset"):
                continue
            c = Cycle(float(r["start"]), float(r["end"]),
                      [float(r["dp1"]), float(r["dp2"]), float(r["dp3"])],
                      [float(r.get("dq1") or 0), float(r.get("dq2") or 0), float(r.get("dq3") or 0)],
                      float(r.get("rise") or 0))
            X.append(features(c))
            y.append(r["label_id"])
    y = np.array(y)
    keep = np.isin(y, [c for c in set(y) if (y == c).sum() >= min_per_class])
    return np.array(X)[keep], y[keep]


def export(rf, classes, meta):
    trees = []
    for est in rf.estimators_:
        t = est.tree_
        v = t.value[:, 0, :]
        v = v / v.sum(axis=1, keepdims=True)
        leaf = t.children_left == -1
        trees.append({
            "f": [int(a) for a in t.feature],
            "t": [round(float(a), 4) for a in t.threshold],
            "l": [int(a) for a in t.children_left],
            "r": [int(a) for a in t.children_right],
            "v": [[round(float(p), 4) for p in v[i]] if leaf[i] else [] for i in range(t.node_count)],
        })
    return {"format": 1, "features": FEATURES, "classes": list(classes), "trees": trees, "meta": meta}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("-o", "--out", default="appliance_model.json")
    ap.add_argument("--min-per-class", type=int, default=5)
    ap.add_argument("--trees", type=int, default=40)
    ap.add_argument("--depth", type=int, default=8)
    a = ap.parse_args()
    X, y = load_rows(a.csv, a.min_per_class)
    if len(set(y)) < 2:
        sys.exit("Need at least two appliances with enough confirmed examples.")
    rf = RandomForestClassifier(n_estimators=a.trees, max_depth=a.depth, min_samples_leaf=2,
                                class_weight="balanced", random_state=1)
    folds = min(5, int(min((y == c).sum() for c in set(y))))
    if folds >= 2:
        pred = cross_val_predict(rf, X, y, cv=StratifiedKFold(folds, shuffle=True, random_state=1))
        print(classification_report(y, pred, zero_division=0))
        acc = float((pred == y).mean())
    else:
        acc = None
        print("Too few examples per class for cross-validation.")
    rf.fit(X, y)
    meta = {"rows": int(len(y)), "classes": int(len(set(y))), "cv_accuracy": acc}
    Path(a.out).write_text(json.dumps(export(rf, rf.classes_, meta), separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {a.out} ({Path(a.out).stat().st_size/1024:.0f} kB)", meta)


if __name__ == "__main__":
    main()
