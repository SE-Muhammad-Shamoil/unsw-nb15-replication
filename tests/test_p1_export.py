import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import numpy as np
from ids import export

def _synth(n, rng):
    y = rng.choice(10, size=n, p=[0.5] + [0.5 / 9] * 9)
    logits = rng.normal(size=(n, 10)); logits[np.arange(n), y] += 3.0
    P = np.exp(logits); return P / P.sum(1, keepdims=True), y

def test_export_contract_fields_and_consistency():
    rng = np.random.default_rng(0)
    Pc, yc = _synth(3000, rng); Pv, yv = _synth(3000, rng); Pt, yt = _synth(1000, rng)
    cfg = {"calibrator": "temperature", "band": {"max_fnr": 0.05, "max_fpr": 0.1}, "r95_recall": 0.95, "tau_type_acc": 0.8}
    out = export.export_arrays(Pc, yc, Pv, yv, (yv != 0).astype(int), Pt, cfg, row_id=np.arange(1000) + 5, y_target=yt, yb_target=(yt != 0).astype(int))
    for k in ("row_id", "y10", "p_attack_raw", "p_attack_cal", "type_proba", "band_decision", "t_lo", "t_hi", "tau_type", "thr_r95"):
        assert k in out, k
    assert out["type_proba"].shape == (1000, 10) and np.allclose(out["type_proba"].sum(1), 1, atol=1e-4)
    assert np.allclose(out["p_attack_cal"], 1 - out["type_proba"][:, 0], atol=1e-4)
    assert set(np.unique(out["band_decision"])) <= {-1, 0, 1}
    assert out["t_lo"] <= out["t_hi"] and out["row_id"][0] == 5
    # band decisions follow the thresholds
    p = out["p_attack_cal"].astype(np.float64)
    assert np.all(out["band_decision"][p < out["t_lo"]] == 0) and np.all(out["band_decision"][p >= out["t_hi"]] == 1)
    assert not out["type_known"][out["band_decision"] != 1].any()
