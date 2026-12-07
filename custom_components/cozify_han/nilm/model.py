"""Tiny tree-ensemble predictor in pure Python (no numpy/onnx needed on the Pi).

The model file is JSON written by tools/train.py from a scikit-learn random forest.
"""
from __future__ import annotations

import json
from pathlib import Path

from .features import FEATURES, features
from .signatures import Cycle

FORMAT = 1


class Model:
    def __init__(self, data: dict):
        if data.get("format") != FORMAT:
            raise ValueError("unsupported model format")
        if data["features"] != FEATURES:
            raise ValueError("model was trained with different features")
        self.classes: list[str] = data["classes"]
        self.trees: list[dict] = data["trees"]
        self.meta: dict = data.get("meta", {})

    @classmethod
    def load(cls, path: str | Path) -> "Model":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def _leaf(self, tree: dict, x: list[float]) -> list[float]:
        n = 0
        feat, thr, left, right = tree["f"], tree["t"], tree["l"], tree["r"]
        while left[n] != -1:
            n = left[n] if x[feat[n]] <= thr[n] else right[n]
        return tree["v"][n]

    def predict_proba(self, x: list[float]) -> dict[str, float]:
        acc = [0.0] * len(self.classes)
        for t in self.trees:
            for i, p in enumerate(self._leaf(t, x)):
                acc[i] += p
        n = float(len(self.trees))
        return {c: a / n for c, a in zip(self.classes, acc)}

    def predict(self, cyc: Cycle) -> tuple[str, float]:
        pr = self.predict_proba(features(cyc))
        k = max(pr, key=pr.get)
        return k, pr[k]
