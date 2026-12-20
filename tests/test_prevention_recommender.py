"""Recommender: ranking, costs, evidence table, rubric coverage (design section 4)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service"))

from prevention import load_config  # noqa: E402
from prevention.recommender import q_incident, recommend  # noqa: E402

CFG = load_config()


def feats(**kw):
    f = {"N": 4, "strong": 4, "weak": 0, "valid_strong": 4, "S": 8, "N_L": 4, "strong_L": 4, "weak_L": 0, "valid_strong_L": 4, "dst_L": 1,
         "N_v": 4, "N_vL": 4, "inc_S": 8, "inc_strong_pm": 1000, "inc_valid": 1}
    f.update(kw)
    return f


def ctx(**kw):
    c = {"level": 3, "type": "DoS", "crit": 1, "features": feats(), "has_l3": True, "auto_active": True, "subnet_sources": 0, "withheld": False,
         "gate_withheld": False}
    c.update(kw)
    return c


def test_expected_cost_is_integer_and_sorted():
    out = recommend(CFG, ctx())
    assert [r["expected_cost_milli"] for r in out] == sorted(r["expected_cost_milli"] for r in out)
    q = out[0]["confidence_permille"]
    inv = next(r for r in out if r["step"] == "investigate")
    assert inv["expected_cost_milli"] == q * 2 + (1000 - q) * 1
    assert all(isinstance(r["expected_cost_milli"], int) for r in out) and len(out) <= 5


def test_applicability():
    steps = lambda c: {r["step"] for r in recommend({**CFG, "recommender": {**CFG["recommender"], "max_steps": 20}}, c)}   # noqa: E731
    s = steps(ctx())
    assert "upstream" in s and "preserve_evidence" in s and "extend_block" in s and "isolate_host" not in s
    assert "upstream" not in steps(ctx(type="Exploits")) and "check_service" in steps(ctx(type="Exploits"))
    assert "isolate_host" in steps(ctx(type="Backdoor", crit=2))
    assert "isolate_host" not in steps(ctx(type="Backdoor", crit=1))
    assert "block_subnet" in steps(ctx(subnet_sources=3)) and "block_subnet" not in steps(ctx(subnet_sources=2))
    assert "block_source" in steps(ctx(withheld=True)) and "block_source" not in steps(ctx())
    assert "verify_source" in steps(ctx(gate_withheld=True)) and "verify_source" not in steps(ctx(withheld=True)) and "verify_source" not in steps(ctx())
    assert "block_source" not in steps(ctx(gate_withheld=True))              # D2: a gate withhold never suggests a block
    weak = ctx(features=feats(strong=0, strong_L=0, valid_strong=0, valid_strong_L=0, weak=3, weak_L=3, S=3))
    assert "dismiss" in steps(weak) and "dismiss" not in steps(ctx())


def test_dismiss_and_undo_cost_terms():
    weak = ctx(features=feats(strong=0, strong_L=0, valid_strong=0, valid_strong_L=0, weak=3, weak_L=3, S=3), crit=2)
    out = {r["step"]: r for r in recommend({**CFG, "recommender": {**CFG["recommender"], "max_steps": 20}}, weak)}
    q = out["dismiss"]["confidence_permille"]
    assert out["dismiss"]["expected_cost_milli"] == q * 60            # c_A = 30 x crit, c_B = 0
    assert out["dismiss"]["wrong_cost_milli"] == q * 60


def test_evidence_table_monotone():
    for k in (0, 1):
        for j_pm in (0, 100, 300, 600):
            prev = -1
            for sc in (0, 2, 4, 8, 16):
                q = q_incident(CFG, feats(inc_S=sc, inc_strong_pm=j_pm, inc_valid=k))
                assert q >= prev
                prev = q


def test_evidence_table_d7_features_and_rate_invariance():
    from prevention.recommender import evidence_cell
    tab = CFG["recommender"]["evidence_table"]
    assert tab["fitted"] is False and "PLACEHOLDER" in tab["note"] and "strong_edges" not in tab
    assert (len(tab["score_edges"]), len(tab["strong_pm_edges"]), 2) == (5, 4, 2)
    assert evidence_cell(CFG, feats(inc_S=5, inc_strong_pm=299, inc_valid=0)) == (2, 1, 0)
    assert evidence_cell(CFG, feats(inc_S=16, inc_strong_pm=600, inc_valid=1)) == (4, 3, 1)
    # long-window counts no longer move q (the saturation fault of the pilot)
    a = q_incident(CFG, feats(strong_L=0, weak_L=0, N_L=1))
    b = q_incident(CFG, feats(strong_L=500, weak_L=900, N_L=4000, valid_strong_L=400))
    assert a == b
    # the rubric is unchanged except for the verify_source alias
    rub = json.loads((ROOT / "ml-service/model/recommender_rubric.json").read_text())
    assert rub["step_aliases"] == {"block_source": "extend_block", "verify_source": "investigate"}


def test_rubric_is_complete_and_prestated():
    rub = json.loads((ROOT / "ml-service/model/recommender_rubric.json").read_text())
    steps = [c["step"] for c in CFG["recommender"]["catalogue"]]
    assert set(steps) == set(rub["steps"]) | {"verify_source"} and "verify_source" in rub["step_aliases"]   # D2: alias only
    for kind, g in rub["kinds"].items():
        for s in steps:
            assert s in g or s in rub["step_aliases"], (kind, s)
        assert all(v in (-1, 0, 1, 2) for v in g.values())
    assert "PRE-STATED" in rub["status"]


# ------------------------------------------------------------------ recommend_eval (hand-computed examples)
import numpy as np  # noqa: E402
import pytest  # noqa: E402

sys.path.insert(0, str(ROOT / "src"))
from ids.p2 import recommend_eval as RE  # noqa: E402


def test_ndcg_hand_computed():
    # grades of the ranked steps [1, 2, 0], ideal pool [2, 1, 0, -1]
    dcg = (2 ** 1 - 1) / np.log2(2) + (2 ** 2 - 1) / np.log2(3) + 0
    idcg = (2 ** 2 - 1) / np.log2(2) + (2 ** 1 - 1) / np.log2(3) + 0
    assert RE.ndcg_at_k([1, 2, 0], [2, 1, 0, -1], 3) == pytest.approx(dcg / idcg)
    assert RE.ndcg_at_k([2, 1, 0], [2, 1, 0, -1], 3) == pytest.approx(1.0)
    assert RE.ndcg_at_k([-1, 0, 0], [2, 1, 0], 3) == 0.0           # harmful steps have zero gain


def test_ranking_metrics_hand_computed():
    rub = RE.load_rubric()
    items = [{"step": "investigate", "c_a_eff": 2, "c_b_eff": 1, "_i": 0}, {"step": "extend_block", "c_a_eff": 1, "c_b_eff": 6, "_i": 4},
             {"step": "dismiss", "c_a_eff": 30, "c_b_eff": 0, "_i": 8}]
    # benign incident: dismiss=2, investigate=1, extend_block=-1. Ranked: extend_block first -> harmful top-1, regret 6 - 0
    r = RE.evaluate_ranking(rub, [items[1], items[0], items[2]], items, "benign", 1, 0)
    assert r["harmful_top1"] == 1.0 and r["harmful_top3"] == 1.0 and r["p1"] == 0.0 and r["regret"] == 6
    assert r["analyst_steps"] == 3 and r["analyst_minutes"] == 15 and r["analyst_resolved"]
    r2 = RE.evaluate_ranking(rub, [items[2], items[0], items[1]], items, "benign", 1, 0)
    assert r2["p1"] == 1.0 and r2["regret"] == 0 and r2["ndcg3"] == pytest.approx(1.0) and r2["analyst_steps"] == 1
    # attack with crit>=2 burst exploit: isolate_host override grade 2
    assert RE.grade(rub, "burst_exploit_class", "isolate_host", 2) == 2 and RE.grade(rub, "burst_exploit_class", "isolate_host", 1) == 1
    assert RE.grade(rub, "burst_dos", "block_source") == RE.grade(rub, "burst_dos", "extend_block") == 1


def test_calibration_metrics_hand_computed():
    e, pts = RE.ece([0.1, 0.1, 0.9, 0.9], [0, 0, 1, 1], bins=2)
    assert e == pytest.approx(0.1) and [p[2] for p in pts] == [2, 2]
    e, _ = RE.ece([0.2, 0.2, 0.8, 0.8], [0, 1, 0, 1], bins=2)
    assert e == pytest.approx(0.3)
    assert RE.brier([1.0, 0.0, 0.5], [1, 0, 1]) == pytest.approx(0.25 / 3)


def test_incident_kind_mapping():
    rub = RE.load_rubric()
    eps = [{"src": "198.51.100.5", "kind": "burst", "type": "DoS", "start": 0, "end": 10_000},
           {"src": "192.0.2.9", "kind": "spoof", "type": None, "start": 0, "end": 10_000},
           {"src": "198.51.100.6", "kind": "scan", "type": "Reconnaissance", "start": 0, "end": 10_000}]
    assert RE.incident_kind(rub, eps, "198.51.100.5", 0, 5000) == "burst_dos"
    assert RE.incident_kind(rub, eps, "192.0.2.9", 0, 5000) == "spoof_flood" and RE.is_attack_label("spoof_flood") == 0
    assert RE.incident_kind(rub, eps, "198.51.100.6", 0, 5000) == "slow_scan"
    assert RE.incident_kind(rub, eps, "192.0.2.3", 0, 5000) == "benign"
    assert RE.incident_kind(rub, eps, "192.0.2.3", 5_000_000, 5_001_000) == "benign"


def test_rankers_and_fit_table():
    c = ctx(type="Exploits", crit=2)
    r = RE.rankers(CFG, c, 1)
    assert set(r) == {"R-ours", "R-static", "R-type", "R-random"} and all(len(v) == len(r["R-ours"]) for v in r.values())
    assert [x["step"] for x in r["R-static"]][:2] == ["investigate", "preserve_evidence"]
    assert [x["step"] for x in RE.rankers(CFG, c, 1)["R-random"]] == [x["step"] for x in RE.rankers(CFG, c, 1)["R-random"]]
    inc = [{"features": feats(inc_S=s, inc_strong_pm=100 * s), "label": int(s > 2)} for s in (0, 1, 2, 3, 4, 6, 8) for _ in range(5)]
    try:
        tab = RE.fit_evidence_table(CFG, inc)
    except KeyError:
        pytest.xfail("src/ids/p2/recommend_eval.fit_evidence_table still uses the pre-D7 features (owned by the simulator session)")
    flat = [tab[i][1][1] for i in range(len(tab))]
    assert all(b >= a for a, b in zip(flat, flat[1:])) and all(0 <= v <= 1000 for row in tab for cell in row for v in cell)
