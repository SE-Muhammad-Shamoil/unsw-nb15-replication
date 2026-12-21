"""Paper 2 pipeline machinery: pool contract, structure arms, refusals (P2-5, P2-9, P2-10)."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))

from ids.p2 import runner as R  # noqa: E402
from ids.p2.pool import PoolContractError, REQUIRED_FIELDS, load_p1_pool  # noqa: E402
from prevention import load_config  # noqa: E402


def good(n=20):
    d = {"row_id": np.arange(n), "y10": np.zeros(n, dtype=np.int8), "yb": np.zeros(n, dtype=np.int8), "p_attack_raw": np.full(n, 0.1, dtype=np.float32),
         "p_attack_cal": np.full(n, 0.1, dtype=np.float32), "type_proba": np.full((n, 10), 0.1, dtype=np.float32), "band_decision": np.zeros(n, dtype=np.int8),
         "t_lo": np.float64(0.3), "t_hi": np.float64(0.7), "tau_type": np.float64(0.5), "thr_r95": np.float64(0.6), "type_top": np.ones(n, dtype=np.int8),
         "type_top_conf": np.full(n, 0.9, dtype=np.float32), "type_known": np.zeros(n, dtype=bool),
         "y10_names": np.array(["Normal", "Analysis", "Backdoor", "DoS", "Exploits", "Fuzzers", "Generic", "Reconnaissance", "Shellcode", "Worms"])}
    return d


def put(tmp, d, name="A_val_seed1.npz"):
    np.savez(tmp / name, **d)


def test_pool_contract_missing_file_and_fields(tmp_path):
    with pytest.raises(PoolContractError, match="missing predictions file"):
        load_p1_pool("A", "val", 1, tmp_path)
    for k in REQUIRED_FIELDS:
        d = good(); del d[k]
        put(tmp_path, d)
        with pytest.raises(PoolContractError, match="missing fields"):
            load_p1_pool("A", "val", 1, tmp_path)


def test_pool_contract_inconsistencies(tmp_path):
    d = good(); d["p_attack_cal"] = d["p_attack_cal"][:5]; put(tmp_path, d)
    with pytest.raises(PoolContractError, match="length"):
        load_p1_pool("A", "val", 1, tmp_path)
    d = good(); d["p_attack_cal"] = np.full(20, 1.5, dtype=np.float32); put(tmp_path, d)
    with pytest.raises(PoolContractError, match="probabilities"):
        load_p1_pool("A", "val", 1, tmp_path)
    d = good(); d["t_lo"] = np.float64(0.9); put(tmp_path, d)
    with pytest.raises(PoolContractError, match="band"):
        load_p1_pool("A", "val", 1, tmp_path)
    d = good(); d["yb"] = np.ones(20, dtype=np.int8); put(tmp_path, d)
    with pytest.raises(PoolContractError, match="inconsistent"):
        load_p1_pool("A", "val", 1, tmp_path)
    d = good(); d["row_id"] = np.zeros(20, dtype=int); put(tmp_path, d)
    with pytest.raises(PoolContractError, match="unique"):
        load_p1_pool("A", "val", 1, tmp_path)
    d = good(); d["type_proba"] = d["type_proba"][:, :9]; put(tmp_path, d)
    with pytest.raises(PoolContractError, match="10 class names"):
        load_p1_pool("A", "val", 1, tmp_path)


@pytest.mark.skipif(not (ROOT / "results/paper1/preds/A_val_seed100.npz").exists(), reason="no Paper 1 predictions yet")
def test_pool_joins_real_predictions_and_detects_wrong_frame(tmp_path):
    p = load_p1_pool("A", "val", 100)
    assert p.n == len(p.p) and p.meta["t_lo"] <= p.meta["t_hi"] and set(p.cat[p.attack_idx]) <= set(p.types) and p.tclass is not None
    assert 0.2 < p.validated[p.attack_idx].mean() < 0.5 < p.validated[p.normal_idx].mean()
    z = dict(np.load(ROOT / "results/paper1/preds/A_val_seed100.npz", allow_pickle=True))
    z["row_id"] = z["row_id"][::-1].copy(); z["y10"] = z["y10"].copy()      # shuffled ids no longer carry the stored classes
    np.savez(tmp_path / "A_val_seed100.npz", **z)
    with pytest.raises(PoolContractError, match="joined dataset classes"):
        load_p1_pool("A", "val", 100, tmp_path)


def test_structure_arms_are_valid_engine_configs_and_cumulative():
    for k in range(6):
        load_config(None, R.structure_overrides(k))
    assert R.structure_overrides(5) == {}
    assert R.structure_overrides(0)["l3a"]["strong_min"] == 1
    assert "budget" in R.structure_overrides(3) and "budget" not in R.structure_overrides(5)


def test_d9_matrix():
    assert set(R.ABLATIONS["A3"]) == set(R.SP_CELLS) and R.ABLATIONS["A6"] == ["E3"] and "A8" not in R.ABLATIONS
    assert set(R.B_CELLS) == {"BG", "NZ", "B30", "MIX", "SP_V5_R10"} and R.DEMOS == {"A4": "SPV_V20_R10", "A10": "BG"}


def _tag_present():
    return R.DESIGN_TAG in R.git_tags()


@pytest.mark.skipif(_tag_present(), reason="the design tag exists: the refusal cannot be tested without side effects")
def test_dev_and_confirm_refuse_without_design_tag():
    r = subprocess.run([sys.executable, "scripts/p2_dev.py", "--iteration", "1"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0 and "paper2-design-v1.1" in (r.stdout + r.stderr)
    r = subprocess.run([sys.executable, "scripts/p2_confirm.py", "--unit", "A:0"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0 and "REFUSED" in (r.stdout + r.stderr)


def test_confirm_refuses_tampered_freeze(tmp_path):
    import json
    fz = tmp_path / "F.json"
    fz.write_text(json.dumps({"policy_overrides": {}, "effective_policy": {"a": 1}, "policy_hash": "0" * 64, "evidence_table": [], "rubric_sha256": "x",
                              "seeds": {}, "cells": {}, "baselines": {}, "design_tag": "t"}))
    r = subprocess.run([sys.executable, "scripts/p2_confirm.py", "--unit", "A:0", "--frozen", str(fz), "--non-confirmatory"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0 and "policy hash" in (r.stdout + r.stderr)
