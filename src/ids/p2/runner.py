"""Shared machinery of the development and confirmatory runs (P2-5, P2-9): policy construction from an overrides dict, one
(cell, stream) evaluation of a set of policies, the D9 cell/arm matrix and the structure arms of Iteration 1.

Everything here is a deterministic function of its arguments (pool, seeds, overrides); no file is read except through the pool loader."""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
from .baselines import B0, B1, B2, B3, B4  # noqa: E402
from .metrics import compute_metrics  # noqa: E402
from .recommend_eval import evaluate_incidents  # noqa: E402
from .scenarios import make_stream  # noqa: E402
from .sim import i9_check, run_stream  # noqa: E402

BIG = 10 ** 9
DESIGN_TAG = "paper2-design-v1.1"
SP_CELLS = ["SP_V1_R2", "SP_V5_R2", "SP_V20_R2", "SP_V1_R10", "SP_V5_R10", "SP_V20_R10"]
CORE = ["BG", "NZ", "B30", "MIX"]
DEV_CELLS = ["BG", "NZ", "B30", "MIX", "SS45"]                     # Iteration 1 / 2 search cells
D7_CELLS = ["BG", "NZ", "B30", "MIX", "SS45", "SP_V5_R10", "E4"]    # evidence-table cells (D7)
ALL_A_CELLS = ["NZ", "BG", "BG-v1", "B30", "B90", "MIX", "SS15", "SS45", "SS90", *SP_CELLS, "SPV_V5_R10", "SPV_V20_R10", "E1", "E1-S2", "E2A",
               "E2B1", "E2B2", "E2B4", "E3", "E4"]
B_CELLS = ["BG", "NZ", "B30", "MIX", "SP_V5_R10"]
# D9: ablations only on their meaningful cells
ABLATIONS = {"A1": CORE, "A2w": CORE, "A2s": CORE, "A3": SP_CELLS, "A3-v1": SP_CELLS, "A6": ["E3"], "A6+A7": ["E3"],
             "A7": ["SS15", "SS45", "SS90", "E2A", "E3"], "A9": CORE + ["SP_V5_R10", "SPV_V20_R10"]}
DEMOS = {"A4": "SPV_V20_R10", "A10": "BG"}                          # deterministic invariant demonstrations, one cell, 20 streams, model seed 0
REC_CELLS = D7_CELLS


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        return "unknown"


def git_tags() -> list[str]:
    try:
        return subprocess.run(["git", "tag"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    except Exception:
        return []


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


# ------------------------------------------------------------------------------------------------ structure arms (Iteration 1)
def structure_overrides(k: int) -> dict:
    """Cumulative structure arms S0..S5 as engine overrides (design section 7, Iteration 1)."""
    off_prot = {"protected": {"gateway": [], "allow_list": []}}
    nobreak = {"budget": {"max_active_blocks": BIG, "max_new_blocks_10min": BIG, "max_blocks_per_prefix24_10min": BIG}}
    nomem = {"memory": {"offence_ms": 0, "probation_ms": 0}}
    nolong = {"l2b": {"dst_min": BIG}, "l3b": {"strong_min": BIG}}
    noratio = {"l2a": {"ratio_pct": 0}, "l3a": {"ratio_pct": 0}}
    if k == 0:       # thresholds only: a strong flow alone decides (no counts, no validation)
        return {"l3_gate": "off", "l3a": {"strong_min": 1, "strong_floor": 1, "flows_min": 1, "ratio_pct": 0},
                "l2a": {"score_min": 2, "flows_min": 1, "ratio_pct": 0}, **nolong, **nomem, **nobreak, **off_prot}
    if k == 1:       # + short-window counts
        return {**noratio, **nolong, **nomem, **nobreak, **off_prot}
    if k == 2:       # + ratio rules
        return {**nolong, **nomem, **nobreak, **off_prot}
    if k == 3:       # + long window and fan-out
        return {**nomem, **nobreak, **off_prot}
    if k == 4:       # + repeat memory, probation, TTL doubling
        return {**nobreak, **off_prot}
    return {}        # S5 + circuit breaker and protected lists = the full policy


def merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "criticality":
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


# ------------------------------------------------------------------------------------------------ policies
def make_policies(pool_meta: dict, b4_overrides: dict, b3: tuple[int, int], names=("B0", "B1", "B1b", "B2", "B3", "B4")) -> dict:
    """Factories (fresh policy per run). tau for B2/B3 is Paper 1's R95 threshold on the calibrated probability."""
    tau = pool_meta["thr_r95"]
    f = {"B0": lambda: B0(), "B1": lambda: B1(), "B1b": lambda: B1("corroborate"), "B2": lambda: B2(tau),
         "B3": lambda: B3(tau, maxretry=b3[0], findtime_ms=b3[1] * 1000), "B4": lambda: B4(overrides=b4_overrides)}
    return {n: f[n] for n in names}


def arm_factory(arm: str, b4_overrides: dict):
    if arm == "A4":
        big = {"budget": {"max_active_blocks": BIG, "max_new_blocks_10min": BIG, "max_blocks_per_prefix24_10min": BIG}}
        return lambda: B4(overrides=merge(b4_overrides, big), name="A4")
    if arm == "A10":
        off = {"protected": {"gateway": [], "allow_list": []}}
        return lambda: B4(overrides=merge(b4_overrides, off), name="A10")
    return lambda: B4(overrides=b4_overrides, arm=arm)


SCALAR_SKIP = {"episodes"}


def scalar_row(m: dict) -> dict:
    return {k: v for k, v in m.items() if k not in SCALAR_SKIP and (np.isscalar(v) or v is None)}


def run_policies(stream, band, factories: dict, b0_needed: bool = False, rec: bool = False, i9: str | None = None, cell_label: str | None = None):
    """Run each factory on one stream. Returns (metric rows, recommender rows, i9 rows)."""
    rows, rrows, irows = [], [], []
    b0_leaked = None
    order = sorted(factories, key=lambda n: n != "B0")                # B0 first (E3 needs its leaked flows)
    for name in order:
        pol = factories[name]()
        res = run_stream(stream, pol, band)
        m = compute_metrics(stream, res, band[0], pol.name, b0_leaked=b0_leaked)
        if cell_label:
            m["cell"] = cell_label
        if pol.name == "B0":
            b0_leaked = m.get("leaked_flows")
        rows.append(scalar_row(m))
        if rec and pol.name == "B4":
            for r in evaluate_incidents(pol.cfg, stream, res.episodes, res.out["incident_records"]):
                r["cell"] = cell_label or r["cell"]
                rrows.append(r)
    if i9:
        r = i9_check(stream, factories[i9], band)
        irows.append({"cell": cell_label or stream.cell, "model_seed": stream.model_seed, "scenario_seed": stream.scenario_seed,
                      **{k: v for k, v in r.items() if np.isscalar(v)}})
    return rows, rrows, irows


def build_stream(cell: str, pool, ms: int, ss: int, band_lo: float):
    return make_stream(cell, pool, ms, ss, band_lo)
