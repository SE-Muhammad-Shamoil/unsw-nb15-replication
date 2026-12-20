"""Detector pool for the simulations: calibrated attack probability, truth, class and source-validation flag per flow.

Pilot pool (P2-4, NON-CONFIRMATORY): the exported light model scores the official TEST CSV (no calibration, no band, no types).
The real pool loader for Paper 1's stored predictions (design section 5.1) is step P2-5 and is not part of this build.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]


def is_validated_arr(proto, tcprtt) -> np.ndarray:
    return (np.asarray(proto) == "tcp") & (np.asarray(tcprtt, dtype=float) > 0)


@dataclass
class Pool:
    p: np.ndarray                 # attack probability per flow (float64)
    y: np.ndarray                 # 0 normal, 1 attack
    cat: np.ndarray               # class name per flow (object)
    validated: np.ndarray         # bool
    type_pred: np.ndarray | None = None       # predicted type per flow (None entries = unknown); None array = no type output
    p_evade: np.ndarray | None = None         # probability after the TTL stress shift (attack rows), NaN elsewhere
    meta: dict = field(default_factory=dict)
    tclass: np.ndarray | None = None          # traffic class per flow "proto|state|service" (D3); None = one single class

    def __post_init__(self):
        self.n = len(self.p)
        self.normal_idx = np.flatnonzero(self.y == 0)
        self.attack_idx = np.flatnonzero(self.y == 1)
        self.types = sorted(set(self.cat[self.attack_idx]))
        self.by_type = {t: np.flatnonzero((self.cat == t) & (self.y == 1)) for t in self.types}
        self.type_freq = np.array([len(self.by_type[t]) for t in self.types], dtype=float)
        self.type_freq /= self.type_freq.sum()

    def hard_normal(self, t_lo: float) -> np.ndarray:
        h = self.normal_idx[self.p[self.normal_idx] >= t_lo]
        return h if len(h) else self.normal_idx

    def subsample(self, rng: np.random.Generator, frac: float = 0.5) -> "Pool":
        """Pilot stand-in for a 'model seed': a seeded half of the rows (the pilot has one fitted model only)."""
        keep = np.sort(rng.choice(self.n, size=int(self.n * frac), replace=False))
        return Pool(self.p[keep], self.y[keep], self.cat[keep], self.validated[keep],
                    None if self.type_pred is None else self.type_pred[keep],
                    None if self.p_evade is None else self.p_evade[keep], dict(self.meta, subsample=frac),
                    None if self.tclass is None else self.tclass[keep])

    def r95_threshold(self) -> float:
        """Largest threshold keeping attack recall >= 95% (smallest FPR). Pilot only: computed on the pool itself."""
        return float(np.quantile(self.p[self.attack_idx], 0.05))

    def fpr_at(self, thr: float) -> float:
        return float((self.p[self.normal_idx] >= thr).mean())


def make_tclass(proto, state, service) -> np.ndarray:
    """Traffic class label "proto|state|service" per flow (generator v2, Deviation D3)."""
    return np.array([f"{a}|{b}|{c}" for a, b, c in zip(proto, state, service)], dtype=object)


def build_light_pool(cache: Path | None = None, evade_sttl: float = 62.0) -> Pool:
    """Score the official TEST CSV with the exported light model (about 10 s) and cache the arrays."""
    if cache is not None and Path(cache).exists():
        z = np.load(cache, allow_pickle=True)
        if "tclass" in z.files:
            tc = z["tclass"]
        else:                                               # the v1 cache has no classes: add them from the CSV (row order is the same)
            sys.path.insert(0, str(ROOT / "src"))
            from ids.data import _read  # noqa: E402
            df = _read("testing-set.csv")
            tc = make_tclass(df["proto"], df["state"], df["service"])
        return Pool(z["p"], z["y"], z["cat"], z["validated"], None, z["p_evade"], {"source": "light model on official TEST CSV (cached)"}, tc)
    sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
    from scoring import LightModel  # noqa: E402
    from ids.data import _read  # noqa: E402
    m = LightModel.load(ROOT / "ml-service/model/light_model.json")
    df = _read("testing-set.csv")
    cols = [c for c in df.columns if c not in ("id", "attack_cat", "label")]
    rows = df[cols].to_dict("records")
    p = np.array([m.predict(r) for r in rows])
    y = df["label"].to_numpy().astype(np.int8)
    cat = df["attack_cat"].astype(str).to_numpy(dtype=object)
    validated = is_validated_arr(df["proto"], df["tcprtt"])
    p_evade = np.full(len(df), np.nan)
    for i in np.flatnonzero(y == 1):                       # pilot proxy of Paper 1's TTL stress: set sttl to a benign-like value
        r = dict(rows[i]); r["sttl"] = evade_sttl
        p_evade[i] = m.predict(r)
    tc = make_tclass(df["proto"], df["state"], df["service"])
    if cache is not None:
        Path(cache).parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache, p=p, y=y, cat=cat, validated=validated, p_evade=p_evade, tclass=tc)
    return Pool(p, y, cat, validated, None, p_evade, {"source": "light model on official TEST CSV"}, tc)


def golden_pool():
    """The 200-row golden pool used by the Phase 1 evaluation (for the LEG scenario)."""
    import json
    sys.path.insert(0, str(ROOT / "ml-service"))
    from scoring import LightModel  # noqa: E402
    model = LightModel.load(ROOT / "ml-service/model/light_model.json")
    rows = json.loads((ROOT / "ml-service/model/golden.json").read_text())["rows"]
    for r in rows:
        r["p"] = model.predict(r["flow"])
    normal = [r for r in rows if r["attack_cat"] == "Normal"]
    attack = [r for r in rows if r["attack_cat"] != "Normal"]
    return rows, normal, attack
