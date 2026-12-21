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


# =============================================================================================== Paper 1 stored predictions (section 5.1)
P1_PREDS = ROOT / "results/paper1/preds"
REQUIRED_FIELDS = ["row_id", "y10", "yb", "p_attack_raw", "p_attack_cal", "type_proba", "band_decision", "t_lo", "t_hi", "tau_type",
                   "thr_r95", "type_top", "type_top_conf", "type_known", "y10_names"]


class PoolContractError(ValueError):
    """A stored-predictions file does not satisfy the section 5.1 contract (missing or inconsistent field)."""


_RAW_CACHE: dict = {}


def _raw_frames(protocol: str, seed: int):
    """(train, test) raw columns needed for the join, positional like Paper 1's `idx_*` (outer train frame for val, outer test frame for test)."""
    key = (protocol, seed if protocol == "B" else 0)
    if key not in _RAW_CACHE:
        sys.path.insert(0, str(ROOT / "src"))
        from ids import data  # noqa: E402
        tr, te, _ = data.outer_frames(protocol, seed)
        cols = ["proto", "state", "service", "tcprtt", "attack_cat"]
        _RAW_CACHE.clear()                                   # keep one entry (RAM: the machine is shared)
        _RAW_CACHE[key] = (tr[cols].reset_index(drop=True), te[cols].reset_index(drop=True))
    return _RAW_CACHE[key]


def load_p1_pool(protocol: str, split: str, seed: int, preds_dir: Path | None = None, p_source: str = "cal",
                 evasion_arm: str | None = None, evasion_sttl: int = 31, label: str = "") -> Pool:
    """Pool from Paper 1's stored predictions `{protocol}_{split}_seed{seed}.npz` joined to the dataset by row_id.

    Fails loudly (PoolContractError) on a missing file or field, on inconsistent shapes or values, and when the joined dataset rows do not carry
    the stored class (which would mean the wrong frame or seed). split 'val' = development, 'test' = confirmatory (only after FROZEN.json).
    p_source 'cal' (calibrated, default) or 'raw'. evasion_arm 'S0'/'S1'/'S2' adds `p_evade` from `{protocol}_evasion_{arm}_seed{seed}.npz`
    when it covers every attack row of the pool (otherwise p_evade stays None: E1 is then not runnable on this pool)."""
    d = Path(preds_dir or P1_PREDS)
    f = d / f"{protocol}_{split}_seed{seed}.npz"
    if not f.exists():
        raise PoolContractError(f"missing predictions file {f}")
    z = np.load(f, allow_pickle=True)
    miss = [k for k in REQUIRED_FIELDS if k not in z.files]
    if miss:
        raise PoolContractError(f"{f.name}: missing fields {miss}")
    n = len(z["row_id"])
    for k in ("y10", "yb", "p_attack_raw", "p_attack_cal", "band_decision", "type_top", "type_top_conf", "type_known"):
        if len(z[k]) != n:
            raise PoolContractError(f"{f.name}: field {k} has length {len(z[k])}, expected {n}")
    if z["type_proba"].shape != (n, 10) or len(z["y10_names"]) != 10:
        raise PoolContractError(f"{f.name}: type_proba must be (n, 10) with 10 class names")
    pc, pr = np.asarray(z["p_attack_cal"], dtype=np.float64), np.asarray(z["p_attack_raw"], dtype=np.float64)
    if not (np.isfinite(pc).all() and np.isfinite(pr).all() and pc.min() >= 0 and pc.max() <= 1 and pr.min() >= 0 and pr.max() <= 1):
        raise PoolContractError(f"{f.name}: probabilities must be finite and in [0, 1]")
    t_lo, t_hi = float(z["t_lo"]), float(z["t_hi"])
    if not (np.isfinite(t_lo) and np.isfinite(t_hi) and t_lo <= t_hi):
        raise PoolContractError(f"{f.name}: invalid band t_lo={t_lo} t_hi={t_hi}")
    names = [str(x) for x in z["y10_names"]]
    y10, yb = np.asarray(z["y10"]).astype(int), np.asarray(z["yb"]).astype(int)
    if names[0] != "Normal" or ((y10 != 0).astype(int) != yb).any():
        raise PoolContractError(f"{f.name}: y10 / yb / class names inconsistent")
    rid = np.asarray(z["row_id"]).astype(int)
    if len(np.unique(rid)) != n:
        raise PoolContractError(f"{f.name}: row_id not unique")
    tr, te = _raw_frames(protocol, seed)
    raw = tr if split == "val" else te
    if rid.min() < 0 or rid.max() >= len(raw):
        raise PoolContractError(f"{f.name}: row_id outside the {'train' if split == 'val' else 'test'} frame ({len(raw)} rows)")
    r = raw.iloc[rid]
    if (r["attack_cat"].astype(str).to_numpy() != np.array(names, dtype=object)[y10]).any():
        raise PoolContractError(f"{f.name}: joined dataset classes differ from the stored classes (wrong frame, protocol or seed)")
    cat = np.array(names, dtype=object)[y10]
    validated = is_validated_arr(r["proto"].to_numpy(), r["tcprtt"].to_numpy())
    tclass = make_tclass(r["proto"].to_numpy(), r["state"].to_numpy(), r["service"].to_numpy())
    known = np.asarray(z["type_known"]).astype(bool)
    top = np.asarray(z["type_top"]).astype(int)
    type_pred = np.array([names[t] if k else None for t, k in zip(top, known)], dtype=object)
    p = pc if p_source == "cal" else pr
    p_evade = None
    if evasion_arm:
        ef = d / f"{protocol}_evasion_{evasion_arm}_seed{seed}.npz"
        if ef.exists():
            e = np.load(ef)
            key = f"p_attack_sttl{evasion_sttl}"
            if key not in e.files or "row_id" not in e.files:
                raise PoolContractError(f"{ef.name}: fields row_id / {key} required")
            pos = {int(x): i for i, x in enumerate(rid)}
            pe = np.full(n, np.nan)
            for x, v in zip(e["row_id"], e[key]):
                if int(x) in pos:
                    pe[pos[int(x)]] = float(v)
            if not np.isnan(pe[yb == 1]).any():
                p_evade = pe
    meta = {"source": f"paper1 {f.name}", "protocol": protocol, "split": split, "seed": seed, "t_lo": t_lo, "t_hi": t_hi,
            "tau_type": float(z["tau_type"]), "thr_r95": float(z["thr_r95"]), "p_source": p_source, "evasion_arm": evasion_arm,
            "has_evasion": p_evade is not None, "label": label, "n": n}
    return Pool(p, yb.astype(np.int8), cat, validated, type_pred, p_evade, meta, tclass)
