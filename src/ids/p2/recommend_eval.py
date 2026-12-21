"""Recommender evaluation without analysts (design sections 4 and 5.5): rubric grades, nDCG@3, precision@1, harmful-top-1,
cost regret, ECE/Brier of the incident confidence, rankers (ours, static, type-only, random) and the modelled analyst.

The rubric (ml-service/model/recommender_rubric.json) was written and fixed BEFORE any recommender run. It is the authors' own;
the modelled analyst is a model of an analyst, not a measurement of people.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ml-service"))
from prevention.recommender import candidates, rank  # noqa: E402

RUBRIC_PATH = ROOT / "ml-service/model/recommender_rubric.json"
STATIC_ORDER = ["investigate", "preserve_evidence", "extend_block", "block_source", "isolate_host", "check_service", "upstream",
                "block_subnet", "dismiss", "undo_auto"]
TYPE_ORDER = {   # type-only lookup: ignores evidence, confidence and cost
    "dos": ["upstream", "preserve_evidence", "investigate", "extend_block", "block_source", "block_subnet", "check_service", "isolate_host", "dismiss", "undo_auto"],
    "exploit_class": ["check_service", "investigate", "isolate_host", "preserve_evidence", "extend_block", "block_source", "block_subnet", "upstream", "dismiss", "undo_auto"],
    "fuzz_class": ["check_service", "investigate", "preserve_evidence", "extend_block", "block_source", "block_subnet", "isolate_host", "upstream", "dismiss", "undo_auto"],
    "scan_class": ["investigate", "preserve_evidence", "check_service", "block_source", "extend_block", "block_subnet", "isolate_host", "upstream", "dismiss", "undo_auto"],
    "unknown": ["investigate", "preserve_evidence", "check_service", "extend_block", "block_source", "isolate_host", "upstream", "block_subnet", "dismiss", "undo_auto"],
}


def load_rubric(path=RUBRIC_PATH) -> dict:
    return json.loads(Path(path).read_text())


def type_group(rub: dict, typ) -> str:
    for g, names in rub["type_groups"].items():
        if typ in names:
            return g
    return "unknown"


def incident_kind(rub: dict, episodes: list, src: str, start: int, last: int, gap: int = 600_000) -> str:
    """Truth kind of an incident from the ground-truth episodes of its source (rubric `kind_rules`)."""
    hit = [e for e in episodes if e["src"] == src and e["start"] - gap <= last and e["end"] + gap >= start]
    if not hit:
        return "benign"
    e = hit[0]
    k = e["kind"]
    if k == "spoof":
        return "spoof_flood"
    if k == "rotating":
        return "rotating_subnet"
    if k == "scan":
        return "slow_scan"
    g = type_group(rub, e.get("type"))
    return {"dos": "burst_dos", "exploit_class": "burst_exploit_class", "fuzz_class": "burst_fuzz_class", "scan_class": "slow_scan"}.get(g, "burst_fuzz_class")


def grade(rub: dict, kind: str, step: str, crit: int = 1) -> int:
    for o in rub.get("overrides", []):
        if o["kind"] == kind and o["step"] == step and o["when"] == "crit>=2" and crit >= 2:
            return o["grade"]
    step = rub["step_aliases"].get(step, step)
    return rub["kinds"][kind][step]


def is_attack_label(kind: str) -> int:
    return 0 if kind in ("benign", "spoof_flood") else 1       # the incident's source: a spoof victim is a benign source


def ndcg_at_k(grades: list[int], ideal_pool: list[int], k: int = 3) -> float:
    gain = lambda g: 0.0 if g < 0 else 2.0 ** g - 1.0                  # noqa: E731
    disc = [1.0 / np.log2(i + 2) for i in range(k)]
    dcg = sum(gain(g) * d for g, d in zip(grades[:k], disc))
    ideal = sorted((gain(g) for g in ideal_pool), reverse=True)[:k]
    idcg = sum(g * d for g, d in zip(ideal, disc))
    return dcg / idcg if idcg > 0 else 1.0


def _rank_with(order: list[str], items: list[dict]) -> list[dict]:
    pos = {s: i for i, s in enumerate(order)}
    return sorted(items, key=lambda r: (pos.get(r["step"], 99), r["_i"]))


def rankers(cfg: dict, ctx: dict, kind_seed: int) -> dict[str, list[dict]]:
    items = candidates(cfg, ctx)
    rub = load_rubric()
    rng = np.random.default_rng(kind_seed)
    shuffled = [items[i] for i in rng.permutation(len(items))]
    return {"R-ours": rank(items), "R-static": _rank_with(STATIC_ORDER, items),
            "R-type": _rank_with(TYPE_ORDER[type_group(rub, ctx["type"])], items), "R-random": shuffled}


def cost_under_truth(item: dict, label: int) -> int:
    return item["c_a_eff"] if label else item["c_b_eff"]


def evaluate_ranking(rub: dict, ranked: list[dict], all_items: list[dict], kind: str, crit: int, label: int, tau_min: int = 5) -> dict:
    g = [grade(rub, kind, r["step"], crit) for r in ranked]
    pool = [grade(rub, kind, r["step"], crit) for r in all_items]
    best = min(cost_under_truth(r, label) for r in all_items)
    first_ok = next((i for i, x in enumerate(g) if x == 2), None)
    return {"ndcg3": ndcg_at_k(g, pool, 3), "p1": float(g[0] >= 1), "harmful_top1": float(g[0] == -1), "harmful_top3": float(any(x == -1 for x in g[:3])),
            "regret": cost_under_truth(ranked[0], label) - best,
            "analyst_steps": (first_ok + 1) if first_ok is not None else len(g), "analyst_resolved": first_ok is not None,
            "analyst_minutes": ((first_ok + 1) if first_ok is not None else len(g)) * tau_min}


def ece(conf, label, bins: int = 10) -> tuple[float, list]:
    """Equal-mass bins. Returns (ECE, reliability points [(mean confidence, rate, n)])."""
    c = np.asarray(conf, dtype=float); y = np.asarray(label, dtype=float)
    if len(c) == 0:
        return float("nan"), []
    order = np.argsort(c, kind="stable")
    parts = [p for p in np.array_split(order, min(bins, len(c))) if len(p)]
    e = sum(len(p) / len(c) * abs(c[p].mean() - y[p].mean()) for p in parts)
    return float(e), [(float(c[p].mean()), float(y[p].mean()), int(len(p))) for p in parts]


def brier(conf, label) -> float:
    c = np.asarray(conf, dtype=float); y = np.asarray(label, dtype=float)
    return float(np.mean((c - y) ** 2)) if len(c) else float("nan")


def evaluate_incidents(cfg: dict, stream, episodes: list, incident_records: list, tau_min: int = 5) -> list[dict]:
    """One row per (incident, ranker). Incidents without a stored recommendation are skipped."""
    rub = load_rubric()
    rows = []
    for inc in incident_records:
        if not inc["rec"]:
            continue
        ctx = inc["rec"]["ctx"]
        kind = incident_kind(rub, episodes, inc["src"], inc["start"], inc["last"])
        label = is_attack_label(kind)
        items = candidates(cfg, ctx)
        if not items:
            continue
        q = items[0]["confidence_permille"] / 1000.0
        for name, ranked in rankers(cfg, ctx, int(inc["id"][1:])).items():
            r = evaluate_ranking(rub, ranked, items, kind, ctx["crit"], label, tau_min)
            rows.append({"cell": stream.cell, "model_seed": stream.model_seed, "scenario_seed": stream.scenario_seed, "incident": inc["id"], "src": inc["src"],
                         "kind": kind, "label": label, "q": q, "ranker": name, "top1": ranked[0]["step"], **r})
    return rows


def fit_evidence_table(cfg: dict, incidents: list[dict], smooth: float = 1.0) -> list:
    """Fit the evidence table (the only learned object) from DEVELOPMENT incidents [{features, label}] with the D7 incident-level
    features (`inc_S`, `inc_strong_pm`, `inc_valid`, as stored in `incident["rec"]["ctx"]["features"]`). Permille, smoothed, monotone in the
    score bucket per (strong-share bucket, validated) cell by pooling adjacent violators (cells without data fall back to the smoothed prior)."""
    from prevention.recommender import evidence_cell
    tab = cfg["recommender"]["evidence_table"]
    ns, nj = len(tab["score_edges"]), len(tab["strong_pm_edges"])
    pos = np.zeros((ns, nj, 2)); tot = np.zeros((ns, nj, 2))
    for inc in incidents:
        i, j, k = evidence_cell(cfg, inc["features"])
        pos[i, j, k] += inc["label"]; tot[i, j, k] += 1
    prior = (pos.sum() + smooth / 2) / (tot.sum() + smooth)
    q = (pos + smooth * prior) / (tot + smooth)
    for j in range(nj):
        for k in range(2):
            q[:, j, k] = _pava(q[:, j, k], tot[:, j, k] + smooth)
    return np.rint(q * 1000).astype(int).tolist()


def _pava(y, w):
    y = list(map(float, y)); w = list(map(float, w))
    blocks = [[y[i], w[i], 1] for i in range(len(y))]
    out = []
    for b in blocks:
        out.append(b)
        while len(out) > 1 and out[-2][0] > out[-1][0]:
            a, c = out[-2], out[-1]
            tw = a[1] + c[1]
            out[-2:] = [[(a[0] * a[1] + c[0] * c[1]) / tw, tw, a[2] + c[2]]]
    res = []
    for v, _, n in out:
        res += [v] * n
    return np.array(res)
