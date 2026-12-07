"""Training/export round trip and model use in the engine (no Home Assistant needed)."""
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

PKG = Path(__file__).parent.parent / "custom_components" / "cozify_han"
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PKG))

from nilm import Library, Model, NilmEngine, Store  # noqa: E402
from nilm.features import features, signature_id  # noqa: E402
from nilm.signatures import Cycle, Signature  # noqa: E402

rng = np.random.default_rng(0)


def synth(path, n=40):
    """Two made-up appliances that the seed library cannot separate by power alone."""
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["start", "end", "dp1", "dp2", "dp3", "dq1", "dq2", "dq3", "rise", "label_id", "label_src"])
        for _ in range(n):
            p = rng.normal(900, 40)       # A: 900 W for ~10 min, strong reactive part
            w.writerow([0, rng.normal(600, 40), 0, 0, p, 0, 0, p * 0.6, 4, "p_pump", "user"])
            p = rng.normal(900, 40)       # B: 900 W for ~90 s, resistive
            w.writerow([0, rng.normal(90, 10), 0, 0, p, 0, 0, p * 0.02, 1, "p_toaster", "user"])
        w.writerow([0, 100, 0, 0, 500, 0, 0, 0, 1, "p_guess", "auto:seed"])   # must be ignored


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    d = tmp_path_factory.mktemp("train")
    synth(d / "c.csv")
    out = d / "m.json"
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "train.py"), str(d / "c.csv"), "-o", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return out


def test_exported_model_is_small_and_ignores_auto_labels(trained):
    m = Model.load(trained)
    assert set(m.classes) == {"p_pump", "p_toaster"}
    assert trained.stat().st_size < 400_000


def test_pure_python_prediction_matches_the_data(trained):
    m = Model.load(trained)
    pump = Cycle(0, 600, [0, 0, 900], [0, 0, 540], 4)
    toaster = Cycle(0, 90, [0, 0, 900], [0, 0, 18], 1)
    assert m.predict(pump)[0] == "p_pump"
    assert m.predict(toaster)[0] == "p_toaster"
    assert m.predict(pump)[1] > 0.8


def test_engine_uses_model_where_rules_cannot_tell_apart(trained, tmp_path):
    lib = Library([Signature("p_pump", "Pump", "x", 1, 900, 0.3, 60, 2000, source="seed", confidence=0.3),
                   Signature("p_toaster", "Toaster", "x", 1, 900, 0.3, 30, 300, source="seed", confidence=0.3)])
    e = NilmEngine(Store(tmp_path / "e.db"), library=lib, model=Model.load(trained))
    t, res = 1_700_000_000.0, []
    for n, p in [(30, 100), (60, 1000), (30, 100)]:           # 600 s at 900 W
        for _ in range(n):
            res += e.feed(t, [100.0, 100.0, float(p)], [0.0, 0.0, 600.0 if p > 500 else 0.0])
            t += 10
    assert res and res[0].label == "Pump"
    assert e.store.get_cycle(res[0].cycle_id)[1]["label_src"] == "auto:model"


def test_bad_model_file_is_rejected():
    with pytest.raises(ValueError):
        Model({"format": 99, "features": [], "classes": [], "trees": []})


def test_signature_id_matches_engine_rule(tmp_path):
    e = NilmEngine(Store(tmp_path / "x.db"))
    e.store.add_cycle(Cycle(0, 600, [0, 0, 700], [0, 0, 0], 1))
    e.label(1, "Luft avfuktare")
    assert signature_id("Luft avfuktare") in {s.id for s in e.store.personal_signatures()}


def test_the_charger_and_the_multi_split_indoor_unit_are_in_the_catalogue():
    from custom_components.cozify_han.nilm.signatures import find_model
    assert find_model("ev", "2 x Wallbox Pulsar Max")["id"] == "wallbox_pulsar_max"
    assert find_model("air_heat_pump", "Panasonic CS-TZ25WKEW multisplit")["id"] == "panasonic_cs_tz25wkew"
    assert find_model("air_heat_pump", "Panasonic cs-tz25wkew")["confirmed"] == "family"
    assert find_model("air_heat_pump", "Panasonic NZ25VKE")["id"] == "panasonic_cs_nz25vke"      # the single split, not the multi-split
    assert find_model("air_heat_pump", "Panasonic CS-NZ25YKE")["id"] == "panasonic_cs_nz25vke"
    assert find_model("air_heat_pump", "Panasonic") is None                                                  # a brand alone is not a model
