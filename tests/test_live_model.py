"""Prototype Live model: JSON scorer parity with XGBoost, calibrator, loader, V0 table shape."""
import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service"))
sys.path.insert(0, str(ROOT / "src"))
from scoring import LiveModel  # noqa: E402
from ids.features_live import LIVE_CORE_FEATURES, LIVE_FEATURES  # noqa: E402

M = ROOT / "ml-service" / "model"
pytestmark = pytest.mark.skipif(not (M / "live_model.json").exists(), reason="run scripts/export_live_model.py --prototype")


def test_parity_with_xgboost_on_1000_rows():
    model = LiveModel.load(M / "live_model.json", M / "live_reference.json")
    gold = json.loads((M / "live_golden.json").read_text())["rows"]
    assert len(gold) == 1000
    worst = max(abs(model.predict(g["flow"]) - g["proba"]) for g in gold)
    assert worst < 1e-5, worst


def test_version_and_feature_contract():
    spec = json.loads((M / "live_model.json").read_text())
    assert "live-proto" in spec["version"] and spec["prototype"] is True
    assert spec["features"] == LIVE_CORE_FEATURES and set(spec["features"]) <= set(LIVE_FEATURES)
    assert spec["band"]["placeholder"] is True
    assert set(spec["categorical"]) == {"proto", "state"}


def test_calibrator_monotone_bounded_and_verdict():
    model = LiveModel.load(M / "live_model.json", M / "live_reference.json")
    ps = [i / 200 for i in range(201)]
    cs = [model.calibrate(p) for p in ps]
    assert all(0.0 <= c <= 1.0 for c in cs) and all(b >= a - 1e-12 for a, b in zip(cs, cs[1:]))
    assert model.verdict(0.1) == "normal" and model.verdict(0.5) == "review" and model.verdict(0.9) == "attack"


def test_out_of_range_and_reference():
    model = LiveModel.load(M / "live_model.json", M / "live_reference.json")
    gold = json.loads((M / "live_golden.json").read_text())["rows"]
    flow = dict(gold[0]["flow"])
    assert isinstance(model.out_of_range(flow), list)
    flow["ct_src_ltm"] = 1e6
    assert "ct_src_ltm" in model.out_of_range(flow)
    ref = json.loads((M / "live_reference.json").read_text())
    assert len(ref["numeric"]["dur"]["deciles"]) == 9
    assert abs(sum(ref["categorical"]["proto"].values()) - 1) < 1e-6


def test_unknown_category_is_ignored_not_fatal():
    model = LiveModel.load(M / "live_model.json")
    flow = dict(json.loads((M / "live_golden.json").read_text())["rows"][0]["flow"])
    flow["proto"] = "quic-not-a-proto"
    assert 0.0 <= model.predict(flow) <= 1.0 and "proto" in model.unknown_categories(flow)


@pytest.mark.skipif(not (ROOT / "results/live/v0_masking.csv").exists(), reason="V0 not run")
def test_v0_table_shape():
    rows = list(csv.DictReader((ROOT / "results/live/v0_masking.csv").open()))
    assert {r["variant"] for r in rows} == {"all42", "masked42", "live_core21"}
    assert {r["protocol"] for r in rows} == {"A", "B"}
    for r in rows:
        assert 0 <= float(r["accuracy"]) <= 1 and 0 <= float(r["fpr"]) <= 1
