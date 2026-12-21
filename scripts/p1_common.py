"""Shared loaders for Paper 1 post-hoc analysis (reads stored npz only)."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ids import pipeline  # noqa
R = ROOT / "results" / "paper1"
CL = pipeline.CLASSES

def load(stage, key):
    return np.load(R / stage / "preds" / f"{key}.npz")

def att_score(P):
    """P(attack) from either a (n,2) binary or (n,10) multi-class output."""
    return P[:, 1].astype(float) if P.shape[1] == 2 else 1.0 - P[:, 0].astype(float)
