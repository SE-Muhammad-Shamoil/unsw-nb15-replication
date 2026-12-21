"""Stored-predictions export for Paper 2 (docs/handoff/04_prevention_design_DECISION.md section 5.1).

Everything here works on the raw stored probabilities of one run (npz from scripts/p1_fit.py) and the
frozen configuration; nothing is refitted except the calibrator (CAL only) and the band (VAL only),
exactly as in the pipeline. Output fields per (protocol, split, seed):
row_id, y10 (index) and y10_names, yb, p_attack_raw, p_attack_cal, type_proba (calibrated, 10 classes),
band_decision (1 alert / 0 normal / -1 review), t_lo, t_hi, tau_type, thr_r95, type_top, type_top_conf,
type_known (attack decision with top-type confidence >= tau_type).
"""
from __future__ import annotations

import numpy as np

from . import calib, metrics, selective


def tau_type_fit(P_val_cal: np.ndarray, y_val: np.ndarray, target_acc: float = 0.90, min_n: int = 20):
    """Smallest tau such that top-type accuracy among true attacks with P(type|attack) top >= tau is >= target_acc
    (VAL). Returns (tau, coverage, accuracy); tau None if no tau reaches the target."""
    att = y_val != 0
    Pa = P_val_cal[att][:, 1:]
    cond = Pa / np.maximum(Pa.sum(1, keepdims=True), 1e-12)
    top, arg = cond.max(1), cond.argmax(1) + 1
    ok = arg == y_val[att]
    for t in np.linspace(0, 0.999, 500):
        sel = top >= t
        if sel.sum() >= min_n and ok[sel].mean() >= target_acc:
            return float(t), float(sel.mean()), float(ok[sel].mean())
    return None, 0.0, float("nan")


def export_arrays(P_cal, y_cal, P_val, y_val, yb_val, P_target, cfg: dict, row_id=None, y_target=None, yb_target=None) -> dict:
    """Fit calibrator (CAL) and band / R95 / tau_type (VAL) from the frozen cfg, apply to P_target.

    cfg keys: calibrator ('none'|'temperature'|'isotonic'|'dirichlet'), band {max_fnr,max_fpr,min_coverage,n_candidates},
    r95_recall, tau_type_acc."""
    P_cal, P_val, P_target = (np.asarray(a, dtype=np.float64) for a in (P_cal, P_val, P_target))
    cal = calib.MULTICLASS[cfg["calibrator"]]().fit(P_cal, np.asarray(y_cal, dtype=int))
    Cv, Ct = cal.predict(P_val), cal.predict(P_target)
    pv = calib.p_attack(Cv)
    b = cfg.get("band", {})
    band = selective.fit_margin_band(pv, yb_val, max_fnr=b.get("max_fnr", 0.03), max_fpr=b.get("max_fpr", 0.07),
                                     n_candidates=b.get("n_candidates", 400), min_coverage=b.get("min_coverage", 0.05))
    thr = metrics.r95_threshold(yb_val, pv, cfg.get("r95_recall", 0.95))
    tau, tcov, tacc = tau_type_fit(Cv, np.asarray(y_val, dtype=int), cfg.get("tau_type_acc", 0.90))
    pt = calib.p_attack(Ct)
    dec = selective.apply_band(pt, band["t_lo"], band["t_hi"])
    Pa = Ct[:, 1:]
    cond = Pa / np.maximum(Pa.sum(1, keepdims=True), 1e-12)
    top_conf = cond.max(1)
    out = {
        "row_id": np.arange(len(P_target)) if row_id is None else np.asarray(row_id),
        "p_attack_raw": (1.0 - P_target[:, 0]).astype(np.float32),
        "p_attack_cal": pt.astype(np.float32),
        "type_proba": Ct.astype(np.float32),
        "band_decision": dec.astype(np.int8),
        "t_lo": np.float64(band["t_lo"]), "t_hi": np.float64(band["t_hi"]),
        "tau_type": np.float64(np.nan if tau is None else tau),
        "thr_r95": np.float64(thr),
        "type_top": (cond.argmax(1) + 1).astype(np.int8),
        "type_top_conf": top_conf.astype(np.float32),
        "type_known": ((dec == 1) & (tau is not None) & (top_conf >= (tau if tau is not None else 2.0))),
    }
    if y_target is not None:
        out["y10"] = np.asarray(y_target).astype(np.int8)
    if yb_target is not None:
        out["yb"] = np.asarray(yb_target).astype(np.int8)
    return out
