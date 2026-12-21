"""Paper 2 development iterations 1-4 with the freeze rules SCRIPTED (design section 7 with Deviations D1-D10; no human judgement).

  python scripts/p2_dev.py --iteration 1|2|3|4 [--streams 30] [--workers 3] [--protocol A] [--seeds 100 101 102]
  python scripts/p2_dev.py --iteration all            # 1 -> 4 in order
Reads ONLY Paper 1's VALIDATION predictions (results/paper1/preds/{protocol}_val_seed{seed}.npz). Refuses to run unless the git tag
`paper2-design-v1.1` exists. `--dry-run` skips that check, writes to results/paper2/dev_dryrun/ and labels every output NON-CONFIRMATORY DRY RUN.
Writes results/paper2/dev/ (i1_*.csv ... i4_*.csv, state.json), results/paper2/decisions.md and, after iteration 4, results/paper2/FROZEN.json.
Stream i of a cell uses model seed seeds[i % len(seeds)] and scenario seed 1000 + i (common random numbers across every policy and config).
"""
import argparse, json, os, sys, time
from multiprocessing import Pool as MPool
from pathlib import Path

for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(k, "1")
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
from ids.p2 import runner as R  # noqa: E402
from ids.p2 import stats_p2 as S  # noqa: E402
from ids.p2.baselines import B4  # noqa: E402
from ids.p2.pool import P1_PREDS, PoolContractError, load_p1_pool  # noqa: E402
from ids.p2.recommend_eval import evaluate_incidents, fit_evidence_table  # noqa: E402
from ids.p2.scenarios import make_stream  # noqa: E402

P2 = ROOT / "results/paper2"
DELTA = {"bhbr": 0.025, "leakage": 0.10}        # practical margins (design 5.6); D4 constraint BFL <= 5%
CTX: dict = {}                                    # per-process: pool cache and run options


# ------------------------------------------------------------------------------------------------ worker
def get_pool(opt: dict, ms: int, evasion=None, p_source="cal"):
    key = (opt["protocol"], opt["split"], ms, p_source, evasion)
    c = CTX.setdefault("pools", {})
    if key not in c:
        if len(c) > 3:
            c.clear()
        c[key] = load_p1_pool(opt["protocol"], opt["split"], ms, Path(opt["preds"]), p_source=p_source, evasion_arm=evasion)
    return c[key]


def task(a: dict):
    """One (cell, stream index): run every requested variant/baseline on the same stream."""
    opt = a["opt"]
    cell = a["cell"]
    ev = a.get("evasion")
    pool = get_pool(opt, a["ms"], evasion=ev, p_source=a.get("p_source", "cal"))
    meta = pool.meta
    band = (meta["t_lo"], meta["t_hi"])
    base_cell = "E1" if cell.startswith("E1") else cell
    stream = make_stream(base_cell, pool, a["ms"], a["ss"], band[0])
    fac = {}
    for name, ov in a["variants"].items():
        fac[name] = (lambda ov=ov, name=name: B4(overrides=ov, name=name)) if not ov.get("__arm") else \
            (lambda ov=ov, name=name: B4(overrides={k: v for k, v in ov.items() if k != "__arm"}, arm=ov["__arm"], name=name))
    if a.get("baselines"):
        fac.update(R.make_policies(meta, {}, tuple(a["b3"]), names=tuple(a["baselines"])))
    rows, rrows, irows = R.run_policies(stream, band, fac, rec=a.get("rec", False), i9=a.get("i9"), cell_label=cell)
    for r in rows + rrows + irows:
        r["i"] = a["i"]
    return rows, rrows, irows


def run_tasks(tasks, workers):
    if workers <= 1:
        out = [task(t) for t in tasks]
    else:
        with MPool(workers) as mp:
            out = mp.map(task, tasks, chunksize=1)
    return ([r for o in out for r in o[0]], [r for o in out for r in o[1]], [r for o in out for r in o[2]])


def mk_tasks(opt, cells, n, seeds, variants, **kw):
    return [dict(opt=opt, cell=c, i=i, ms=seeds[i % len(seeds)], ss=1000 + i, variants=variants, **kw) for c in cells for i in range(n)]


# ------------------------------------------------------------------------------------------------ statistics helpers
def cellmean(df, policy, cell, metric):
    g = df[(df.policy == policy) & (df.cell == cell)]
    v = g.groupby("model_seed")[metric].mean().dropna()
    return float(v.mean()) if len(v) else float("nan")


def paired(df, a, b, cell, metric):
    A = df[(df.policy == a) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])[metric]
    B = df[(df.policy == b) & (df.cell == cell)].set_index(["model_seed", "scenario_seed"])[metric]
    d = (A - B).dropna()
    return float(d.groupby(level=0).mean().mean()) if len(d) else float("nan")


def config_key(df, pol):
    """Freeze-rule ranking (design 7 Iteration 1 with D4): feasible configs by mean scalar cost (lambda = 10); otherwise lowest BHBr, then BFL,
    with containment >= 90%; otherwise highest containment."""
    bh = max(cellmean(df, pol, c, "bhbr") for c in ("BG", "NZ"))
    bfl = max(cellmean(df, pol, c, "bfl") for c in ("BG", "NZ"))
    cont = cellmean(df, pol, "B30", "containment_rate")
    cost = float(np.nanmean([cellmean(df, pol, c, "cost_l10") for c in R.DEV_CELLS]))
    feas = bh <= DELTA["bhbr"] and bfl <= 0.05 and cont >= 0.95
    key = (0, cost, 0) if feas else ((1, bh, bfl) if cont >= 0.90 else (2, -cont, 0))
    return key, {"bhbr_max_BG_NZ": bh, "bfl_max_BG_NZ": bfl, "containment_B30": cont, "cost_l10_mean": cost, "feasible": feas}


# ------------------------------------------------------------------------------------------------ outputs
class Out:
    def __init__(self, a):
        self.dry = a.dry_run
        self.dir = P2 / ("dev_dryrun" if a.dry_run else "dev")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_f = self.dir / "state.json"
        self.state = json.loads(self.state_f.read_text()) if self.state_f.exists() else {}
        self.dec_f = (P2 / "decisions_DRYRUN.md") if a.dry_run else (P2 / "decisions.md")

    def save(self):
        self.state_f.write_text(json.dumps(self.state, indent=1, default=str))

    def decision(self, it, text):
        self.state.setdefault("decisions", {})[str(it)] = text
        head = "# Paper 2 development decisions (scripted freeze rules)\n\n" + ("**NON-CONFIRMATORY DRY RUN: not a freeze.**\n\n" if self.dry else "") + \
            "Generated by `scripts/p2_dev.py`; every decision below is the output of a mechanical rule from design section 7 and Deviations D1-D10.\n\n"
        self.dec_f.write_text(head + "\n\n".join(self.state["decisions"][k] for k in sorted(self.state["decisions"])) + "\n")
        self.save()


# ------------------------------------------------------------------------------------------------ iteration 1
def iteration1(o: Out, a, opt, seeds):
    n = a.streams
    t0 = time.time()
    # --- structure arms
    var = {f"S{k}": R.structure_overrides(k) for k in range(6)}
    rows, _, _ = run_tasks(mk_tasks(opt, R.DEV_CELLS, n, seeds, var), a.workers)
    df = pd.DataFrame(rows)
    df.to_csv(o.dir / "i1_structure_runs.csv", index=False)
    srows, feas = [], None
    for k in range(6):
        key, info = config_key(df, f"S{k}")
        srows.append({"structure": f"S{k}", **info})
        if info["feasible"] and feas is None:
            feas = k
    pd.DataFrame(srows).to_csv(o.dir / "i1_structure.csv", index=False)
    k = feas if feas is not None else 5
    base = R.structure_overrides(k)
    # --- coordinate search over the star parameters on the chosen structure (<= 60 configurations, <= 3 passes)
    coords = [("l3a.strong_min", [2, 3, 4, 5]), ("l3a.ratio_pct", [40, 50, 60, 70]), ("windows.short_ms", [30000, 60000, 120000]),
              ("l2a.score_min", [3, 4, 6]), ("l2a.ratio_pct", [30, 50]), ("l2b.dst_min", [5, 10])]
    default = {"l3a.strong_min": 3, "l3a.ratio_pct": 60, "windows.short_ms": 60000, "l2a.score_min": 4, "l2a.ratio_pct": 30, "l2b.dst_min": 5}

    def ov_of(p):
        o2 = R.merge({}, base)
        for kk, v in p.items():
            s, f = kk.split(".")
            o2.setdefault(s, {})[f] = v
        return o2

    cache, log = {}, []

    def evaluate(plist):
        new = [p for p in plist if json.dumps(p, sort_keys=True) not in cache]
        new = new[: max(0, a.max_configs - len(cache))]
        if new:
            variants = {f"C{len(cache) + j}": ov_of(p) for j, p in enumerate(new)}
            r, _, _ = run_tasks(mk_tasks(opt, R.DEV_CELLS, n, seeds, variants), a.workers)
            d = pd.DataFrame(r)
            for j, p in enumerate(new):
                nm = f"C{len(cache)}"
                key, info = config_key(d, nm)
                cache[json.dumps(p, sort_keys=True)] = (key, info, p)
                log.append({"config": nm, **p, **info, "rank_class": key[0]})
                m = {c: cellmean(d, nm, c, mm) for c in R.DEV_CELLS for mm in ("bhbr", "bfl", "leakage")}
                log[-1].update({f"{c}_{mm}": cellmean(d, nm, c, mm) for c in R.DEV_CELLS for mm in ("bhbr", "bfl", "leakage")})
        return [cache[json.dumps(p, sort_keys=True)] for p in plist if json.dumps(p, sort_keys=True) in cache]

    cur = dict(default)
    best = evaluate([cur])[0]
    for ps in range(3):
        changed = False
        for name, grid in coords:
            cands = [{**cur, name: v} for v in grid]
            res = evaluate(cands)
            for key, info, p in res:
                if key < best[0]:
                    best, cur, changed = (key, info, p), dict(p), True
        if not changed or len(cache) >= a.max_configs:
            break
    pd.DataFrame(log).to_csv(o.dir / "i1_search.csv", index=False)
    chosen = ov_of(cur)
    # --- baselines: B3 tuned on the same rule (3 x 2 grid), B2 fixed at tau_R95, B1 / B1b / B0 as shipped
    b3grid = [(m, f) for m in (3, 5, 10) for f in (60, 600)]
    brows = []
    for (m, f) in b3grid:
        r, _, _ = run_tasks(mk_tasks(opt, R.DEV_CELLS, n, seeds, {}, baselines=["B3"], b3=[m, f]), a.workers)
        d = pd.DataFrame(r); d["policy"] = f"B3_{m}_{f}"
        key, info = config_key(d, f"B3_{m}_{f}")
        brows.append({"maxretry": m, "findtime_s": f, "key": key, **info})
    bdf = pd.DataFrame(brows)
    b3 = min(brows, key=lambda r: r["key"])
    bdf.drop(columns="key").to_csv(o.dir / "i1_b3_tuning.csv", index=False)
    r, _, _ = run_tasks(mk_tasks(opt, R.DEV_CELLS, n, seeds, {"B4": chosen}, baselines=["B0", "B1", "B1b", "B2", "B3"], b3=[b3["maxretry"], b3["findtime_s"]]), a.workers)
    full = pd.DataFrame(r)
    full.to_csv(o.dir / "i1_baselines_runs.csv", index=False)
    summ = full.groupby(["cell", "policy"]).apply(lambda g: g.groupby("model_seed")[["bhbr", "bfl", "leakage", "containment_rate", "incidents", "flagged", "cost_l10"]].mean().mean()).reset_index()
    summ.to_csv(o.dir / "i1_baselines.csv", index=False)
    # --- frontier: B4 search points, structure arms, B2 threshold grid, B3 grid
    fr = []
    for l in log:
        fr.append({"policy": "B4", "param": l["config"], "bhbr": np.nanmean([l["BG_bhbr"], l["NZ_bhbr"]]), "bfl": np.nanmean([l["BG_bfl"], l["NZ_bfl"]]),
                   "leakage": np.nanmean([l["B30_leakage"], l["MIX_leakage"]])})
    for sr in srows:
        d = df[df.policy == sr["structure"]]
        fr.append({"policy": "B4-structure", "param": sr["structure"], "bhbr": np.nanmean([cellmean(df, sr["structure"], c, "bhbr") for c in ("BG", "NZ")]),
                   "bfl": np.nanmean([cellmean(df, sr["structure"], c, "bfl") for c in ("BG", "NZ")]),
                   "leakage": np.nanmean([cellmean(df, sr["structure"], c, "leakage") for c in ("B30", "MIX")])})
    tau0 = get_pool(opt, seeds[0]).meta["thr_r95"]
    from ids.p2.baselines import B2, B3
    # B2 / B3 grids are cheap: single process, 10 streams of the 4 core cells
    from ids.p2.sim import run_stream
    from ids.p2.metrics import compute_metrics
    gtasks = [("B2", float(t), None) for t in np.linspace(0.5, 0.99, 15)] + [("B3", mr, ft) for mr in (2, 3, 5, 8, 10) for ft in (30, 60, 300, 600)]
    acc = {g: [] for g in gtasks}
    for c in ("BG", "NZ", "B30", "MIX"):
        for i in range(min(n, 10)):                       # each stream is generated once and run under every grid point
            ms = seeds[i % len(seeds)]
            pool = get_pool(opt, ms)
            band = (pool.meta["t_lo"], pool.meta["t_hi"])
            s = make_stream(c, pool, ms, 1000 + i, band[0])
            for g in gtasks:
                kind, x, ft = g
                pol = B2(x) if kind == "B2" else B3(pool.meta["thr_r95"], maxretry=x, findtime_ms=ft * 1000)
                m = compute_metrics(s, run_stream(s, pol, band), band[0], pol.name)
                acc[g].append((c, m["bhbr"], m["bfl"], m["leakage"]))
    grid_rows = []
    for (kind, x, ft), rows_ in acc.items():
        a2 = pd.DataFrame(rows_, columns=["cell", "bhbr", "bfl", "leakage"])
        grid_rows.append({"policy": kind, "param": (f"tau={x:.3f}" if kind == "B2" else f"maxretry={x},findtime={ft}"),
                          "bhbr": a2[a2.cell.isin(["BG", "NZ"])].bhbr.mean(), "bfl": a2[a2.cell.isin(["BG", "NZ"])].bfl.mean(),
                          "leakage": a2[a2.cell.isin(["B30", "MIX"])].leakage.mean()})
    pd.DataFrame(fr + grid_rows).to_csv(o.dir / "i1_frontier.csv", index=False)
    pd.DataFrame([{"status": "not_run", "note": "B5 contextual bandit is exploratory (design 5.3); not built in this machinery"}]).to_csv(o.dir / "i1_bandit.csv", index=False)
    info = cache[json.dumps(cur, sort_keys=True)][1]
    o.state["i1"] = {"structure": f"S{k}", "structure_feasible": feas is not None, "params": cur, "overrides": chosen, "b3": [b3["maxretry"], b3["findtime_s"]],
                     "n_configs": len(cache), "dev_check": info, "streams": n, "seeds": seeds}
    cap = [f"S{k}: " + ("feasible" if r["feasible"] else "infeasible") + f" (BHBr {r['bhbr_max_BG_NZ']:.3f}, BFL {r['bfl_max_BG_NZ']:.3f}, containment B30 {r['containment_B30']:.3f})" for k, r in enumerate(srows)]
    o.decision(1, "## Iteration 1: policy structure and parameters\n\nRule: smallest S_k with BHBr <= 2.5% and BFL <= 5% on BG and NZ and containment >= 95% on B30 (D4); parameters = lowest mean scalar cost (lambda = 10) "
                  "among configurations satisfying the three constraints; else lowest BHBr then BFL with containment >= 90%.\n\n" + "\n".join("- " + c for c in cap) +
                  f"\n\n**Frozen structure: S{k}**" + ("" if feas is not None else " (NO structure met the constraints: shortfall reported, full structure used)") +
                  f"\n\n**Frozen parameters** ({len(cache)} configurations evaluated): `{json.dumps(cur)}`; dev check: {json.dumps(info)}\n\n**B3 tuned**: maxretry {b3['maxretry']}, findtime {b3['findtime_s']} s (same rule). "
                  "B2 at Paper 1's tau_R95. B5 bandit: not run.\n\n" + f"Streams per cell: {n}; seeds {seeds}; wall {time.time() - t0:.0f} s.")
    o.save()


# ------------------------------------------------------------------------------------------------ iteration 2
def iteration2(o: Out, a, opt, seeds):
    n = a.streams
    ov = o.state["i1"]["overrides"]
    variants = {"D2": ov, "D2_nocrit": R.merge(ov, {"criticality": {}}), "D3_weak_ignored": {**R.merge(ov, {}), "__arm": "A2w"},
                "D3_weak_as_strong": {**R.merge(ov, {}), "__arm": "A2s"}}
    rows, _, _ = run_tasks(mk_tasks(opt, R.DEV_CELLS, n, seeds, variants), a.workers)
    d_cal = pd.DataFrame(rows)
    rows, _, _ = run_tasks(mk_tasks(opt, R.DEV_CELLS, n, seeds, {"D0_raw": ov}, p_source="raw"), a.workers)
    d_raw = pd.DataFrame(rows)
    df = pd.concat([d_cal, d_raw])
    df.to_csv(o.dir / "i2_runs.csv", index=False)
    half = {"bhbr": DELTA["bhbr"] / 2, "leakage": DELTA["leakage"] / 2}

    def include(with_, without):
        """Mechanical component rule: favourable by >= delta/2 on BHBr or leakage with no unfavourable difference > delta/2 on the other axis."""
        dbh = float(np.mean([paired(df, with_, without, c, "bhbr") for c in ("BG", "NZ", "B30", "MIX")]))
        dlk = float(np.mean([paired(df, with_, without, c, "leakage") for c in ("B30", "MIX", "SS45")]))
        fav_b, fav_l = -dbh >= half["bhbr"], -dlk >= half["leakage"]
        unf_b, unf_l = dbh > half["bhbr"], dlk > half["leakage"]
        return bool((fav_b and not unf_l) or (fav_l and not unf_b)), dbh, dlk
    inc_cal, b1, l1 = include("D2", "D0_raw")
    inc_crit, b2, l2 = include("D2", "D2_nocrit")
    costs = {v: float(np.nanmean([cellmean(df, v, c, "cost_l10") for c in R.DEV_CELLS])) for v in ("D2", "D3_weak_ignored", "D3_weak_as_strong")}
    band_mode = min(costs, key=lambda v: (costs[v], v != "D2"))
    pd.DataFrame([{"component": "calibration (cal vs raw)", "included": inc_cal, "d_bhbr": b1, "d_leakage": l1},
                  {"component": "criticality (on vs off)", "included": inc_crit, "d_bhbr": b2, "d_leakage": l2},
                  {"component": "band variant", "included": band_mode, "d_bhbr": np.nan, "d_leakage": np.nan, **{f"cost_{k}": v for k, v in costs.items()}}]).to_csv(o.dir / "i2_components.csv", index=False)
    pd.DataFrame(list({"variant": v, **{c: cellmean(df, v, c, "bhbr") for c in R.DEV_CELLS}} for v in df.policy.unique())).to_csv(o.dir / "i2_detector_inputs.csv", index=False)
    pd.DataFrame([{"variant": v, "cost_l10": c} for v, c in costs.items()]).to_csv(o.dir / "i2_band_variants.csv", index=False)
    pd.DataFrame([{"component": "type guard (D4 of section 7)", "status": "not_implemented", "note": "the engine has no type-unknown guard; type reaches the recommender only"}]).to_csv(o.dir / "i2_type_crit.csv", index=False)
    arm = {"D2": None, "D3_weak_ignored": "A2w", "D3_weak_as_strong": "A2s"}[band_mode]
    final = R.merge(ov, {} if inc_crit else {"criticality": {}})
    o.state["i2"] = {"p_source": "cal" if inc_cal else "raw", "crit": bool(inc_crit), "band_arm": arm, "overrides": final}
    o.decision(2, "## Iteration 2: detector uncertainty and type\n\nRule: include a component if its paired development difference is favourable by >= delta/2 on BHBr (1.25 points) or leakage (5 points) "
                  "with no unfavourable difference > delta/2 on the other axis; otherwise drop it (simplest wins). Band variant = lowest mean scalar cost.\n\n"
                  f"- calibration: {'included' if inc_cal else 'dropped (raw probability used)'} (d BHBr {b1:+.4f}, d leakage {l1:+.4f})\n"
                  f"- criticality: {'included' if inc_crit else 'dropped'} (d BHBr {b2:+.4f}, d leakage {l2:+.4f})\n"
                  f"- band variant: **{band_mode}** (costs {json.dumps({k: round(v, 1) for k, v in costs.items()})})\n- type guard: not implemented in the engine (reported as a null component).\n")
    o.save()


# ------------------------------------------------------------------------------------------------ iteration 3
def frozen_b4(o):
    i2 = o.state["i2"]
    ov = dict(i2["overrides"])
    if i2["band_arm"]:
        ov["__arm"] = i2["band_arm"]
    return ov


def iteration3(o: Out, a, opt, seeds):
    n = a.streams
    ov = o.state["i2"]["overrides"]
    arm_ov = {k: v for k, v in frozen_b4(o).items() if k != "__arm"}
    ps = o.state["i2"]["p_source"]
    b3 = o.state["i1"]["b3"]
    out_rows, rec_all, i9_all, notes = [], [], [], []
    plan = {c: ["A3", "A3-v1"] for c in R.SP_CELLS}
    for c in ("SPV_V5_R10", "SPV_V20_R10", "E2A", "E2B1", "E2B2", "E2B4", "E4", "E1"):
        plan[c] = []
    plan["E3"] = ["A6", "A7", "A6+A7"]
    for cell, arms in plan.items():
        var = {"B4": frozen_b4(o), **{x: {**arm_ov, "__arm": x} for x in arms}}
        ev = "S0" if cell == "E1" else None
        try:
            r, _, ir = run_tasks(mk_tasks(opt, [cell], n, seeds, var, baselines=["B0", "B1", "B2", "B3"], b3=b3, p_source=ps, evasion=ev,
                                          i9=("B4" if cell in R.SP_CELLS else None)), a.workers)
        except Exception as e:                       # E1 needs evasion arrays of the VAL split (contract section 5.1 provides TEST only)
            notes.append(f"{cell}: skipped ({type(e).__name__}: {e})")
            continue
        if cell == "E1" and not get_pool(opt, seeds[0], evasion="S0").meta["has_evasion"]:
            notes.append("E1: skipped (no evasion arrays that cover this split; Paper 1 exports them for the TEST split only)")
            continue
        out_rows += r; i9_all += ir
    df = pd.DataFrame(out_rows)
    df.to_csv(o.dir / "i3_runs.csv", index=False)
    pd.DataFrame(i9_all).to_csv(o.dir / "i3_i9_runs.csv", index=False)
    sp = df[df.cell.isin(R.SP_CELLS + ["SPV_V5_R10", "SPV_V20_R10"])].groupby(["cell", "policy"])[["victims_blocked", "victims", "victims_ratelimited", "victims_bfl", "bhbr"]].mean().reset_index()
    sp.to_csv(o.dir / "i3_spoof.csv", index=False)
    df[df.cell.str.startswith(("E1", "E2", "E4"))].groupby(["cell", "policy"])[["containment_rate", "leakage", "mean_tta2_ms_censored", "bhbr"]].mean().reset_index().to_csv(o.dir / "i3_evasion.csv", index=False)
    df.groupby(["cell", "policy"])[["breaker_trips", "breaker_decisions", "max_concurrent_blocks", "suggestions_cap_withheld"]].mean().reset_index().to_csv(o.dir / "i3_breaker.csv", index=False)
    df[df.policy.isin(["B4", "A3", "A3-v1", "A6", "A7", "A6+A7"])].groupby(["cell", "policy"])[["victims_blocked", "leakage", "rl_pp", "protected_violations", "bhbr"]].mean().reset_index().to_csv(o.dir / "i3_ablation_safety.csv", index=False)
    i9 = pd.DataFrame(i9_all)
    i9s = S.i9_summary(i9.i9_pass.astype(bool).tolist()) if len(i9) else {}
    cap = ov["budget"]["max_active_blocks"] if "budget" in ov else 10
    breaker_ok = bool((df[df.policy == "B4"].max_concurrent_blocks <= 10).all()) if len(df) else True
    vb = float(df[(df.policy == "B4") & df.cell.isin(R.SP_CELLS + ["SPV_V5_R10", "SPV_V20_R10"])].victims_blocked.mean()) if len(df) else float("nan")
    prod = 2 if (not np.isfinite(vb) or vb > 0.01 or (len(i9) and not i9.i9_pass.all())) else 3
    o.state["i3"] = {"i9": i9s, "breaker_budget_changed": False, "breaker_ok": breaker_ok, "victims_blocked_B4_mean": vb, "production_max_auto_level": prod, "notes": notes}
    o.decision(3, "## Iteration 3: attacks on the prevention system\n\nMeasurement only; the one allowed change is the breaker budget, applied only if concurrency exceeds the stated bound "
                  f"(here: {'bound holds, budget unchanged' if breaker_ok else 'BOUND VIOLATED: hub must tighten the budget (one dated deviation)'}).\n\n"
                  f"- I9 on SP streams: {json.dumps(i9s)}\n- mean victims blocked per stream (B4, SP and SPV cells): {vb:.3f}\n"
                  f"- production max_auto_level recommended by the rule (2 if any spoof victim is blocked or I9 fails, else 3): **{prod}** (evaluation and lab keep 3)\n"
                  + "".join(f"- note: {x}\n" for x in notes))
    o.save()


# ------------------------------------------------------------------------------------------------ iteration 4 and freeze
def iteration4(o: Out, a, opt, seeds):
    n = a.streams
    ps = o.state["i2"]["p_source"]
    b3 = o.state["i1"]["b3"]
    var = {"B4": frozen_b4(o)}
    r, rec, _ = run_tasks(mk_tasks(opt, R.D7_CELLS, n, seeds, var, p_source=ps, rec=True), a.workers)
    df = pd.DataFrame(r)
    rec = pd.DataFrame(rec)
    rec.to_csv(o.dir / "i4_incident_rows_placeholder_table.csv", index=False)
    # D7: fit the table on even streams, apply the freeze rule on odd streams (same development streams, disjoint halves)
    from ids.p2.runner import REC_CELLS
    cfg0 = B4(overrides={k: v for k, v in frozen_b4(o).items() if k != "__arm"}).__class__  # noqa: F841 (import check)
    import copy
    from prevention import load_config
    cfg = load_config(None, o.state["i2"]["overrides"])
    # re-collect incident features: run once more with feature capture (cheap: same streams)
    inc = collect_incidents(o, a, opt, seeds, ps)
    fit = [x for x in inc if x["i"] % 2 == 0]
    ev = [x for x in inc if x["i"] % 2 == 1]
    tab = fit_evidence_table(cfg, [{"features": x["features"], "label": x["label"]} for x in fit])
    cfg_fit = copy.deepcopy(cfg)
    cfg_fit["recommender"]["evidence_table"]["q_permille"] = tab
    cfg_fit["recommender"]["evidence_table"]["fitted"] = True
    rows = []
    from ids.p2.recommend_eval import evaluate_ranking, is_attack_label, load_rubric, rankers, ece, brier
    from prevention.recommender import candidates
    rub = load_rubric()
    for x in ev:
        ctx = x["ctx"]
        items = candidates(cfg_fit, ctx)
        if not items:
            continue
        for name, ranked in rankers(cfg_fit, ctx, x["seed"]).items():
            m = evaluate_ranking(rub, ranked, items, x["kind"], ctx["crit"], x["label"])
            rows.append({"ranker": name, "kind": x["kind"], "label": x["label"], "q": items[0]["confidence_permille"] / 1000, "top1": ranked[0]["step"], **m})
    rr = pd.DataFrame(rows)
    rr.to_csv(o.dir / "i4_recommender_runs.csv", index=False)
    g = rr.groupby("ranker")[["ndcg3", "p1", "harmful_top1", "harmful_top3", "regret", "analyst_steps", "analyst_minutes"]].mean() if len(rr) else pd.DataFrame()
    g.to_csv(o.dir / "i4_recommender.csv")
    ours = rr[rr.ranker == "R-ours"] if len(rr) else rr
    e, pts = ece(ours.q, ours.label) if len(ours) else (float("nan"), [])
    pd.DataFrame([{"ece": e, "brier": brier(ours.q, ours.label) if len(ours) else float("nan"), "n": len(ours)}]).to_csv(o.dir / "i4_calibration.csv", index=False)
    pd.DataFrame(pts, columns=["confidence", "rate", "n"]).to_csv(o.dir / "i4_reliability.csv", index=False)
    w = df[df.cell.isin(["MIX", "B30", "SS45", "BG"])].groupby("cell")[["incidents", "flagged", "workload_ratio"]].mean().reset_index()
    w.to_csv(o.dir / "i4_workload.csv", index=False)
    pd.DataFrame([{"tau_min": t, "mean_minutes_ours": float(ours.analyst_steps.mean() * t) if len(ours) else np.nan} for t in (2, 5, 10)]).to_csv(o.dir / "i4_analyst_sim.csv", index=False)
    nd = (g.loc["R-ours", "ndcg3"] - g.loc["R-static", "ndcg3"]) if len(g) else float("nan")
    hm = g.loc["R-ours", "harmful_top1"] if len(g) else float("nan")
    keep = bool(np.isfinite(nd) and nd >= 0.05 and hm <= 0.02)
    # sample-size rule on the development data
    r2, _, _ = run_tasks(mk_tasks(opt, ["BG", "NZ"], n, seeds, {"B4": frozen_b4(o)}, baselines=["B1", "B2", "B3"], b3=b3, p_source=ps), a.workers)
    d2 = pd.DataFrame(r2)
    worst, rule = 0.0, {}
    for cell in ("BG", "NZ"):
        for ref in ("B1", "B2", "B3"):
            A = d2[(d2.policy == "B4") & (d2.cell == cell)].set_index(["model_seed", "scenario_seed"]).bhbr
            B = d2[(d2.policy == ref) & (d2.cell == cell)].set_index(["model_seed", "scenario_seed"]).bhbr
            dd = (A - B).dropna()
            ns = max(1, int(dd.groupby(level=0).size().min()))
            means = dd.groupby(level=0).mean()
            sw2 = float(dd.groupby(level=0).var(ddof=1).mean()) if len(dd) > len(means) else 0.0
            sb2 = max(0.0, (float(means.var(ddof=1)) if len(means) > 1 else 0.0) - sw2 / ns)
            from scipy import stats
            proj = {k: float(stats.t.ppf(0.975, 9) * np.sqrt((sb2 + sw2 / k) / 10)) for k in (20, 50)}
            rule[f"{cell}_B4_minus_{ref}"] = proj
            worst = max(worst, proj[20])
    n_scen = 20 if worst <= DELTA["bhbr"] / 2 else 50
    (o.dir / "i4_sample_size_rule.json").write_text(json.dumps({"projected_half_width": rule, "target": DELTA["bhbr"] / 2, "rule_scenario_seeds": n_scen}, indent=1))
    o.state["i4"] = {"table": tab, "recommender_claim": keep, "ndcg3_gain_vs_static": nd, "harmful_top1": hm, "ece": e, "rule_scenario_seeds": n_scen, "n_fit": len(fit), "n_eval": len(ev)}
    o.decision(4, "## Iteration 4: recommendation quality\n\nEvidence table (D7 features) fitted on even development streams; freeze rule on odd streams: keep the recommender iff nDCG@3(ours) - nDCG@3(static) >= 0.05 and harmful top-1 <= 2%.\n\n"
                  f"- incidents: fit {len(fit)}, evaluation {len(ev)}\n- nDCG@3 gain vs static: {nd:+.3f}; harmful top-1 (ours): {hm:.3f}; ECE {e:.3f}\n"
                  f"- **recommender quality claim: {'KEPT' if keep else 'NOT KEPT: documented heuristic only, no quality claim'}**\n"
                  f"- stream-count rule: worst projected half-width at 20 scenario seeds {worst:.4f} (target {DELTA['bhbr'] / 2:.4f}) -> **{n_scen} scenario seeds** by the rule\n")
    freeze(o, a, seeds, cfg_fit)
    o.save()


def collect_incidents(o, a, opt, seeds, ps):
    """Run the frozen B4 on the D7 cells and return incident-level examples with truth (features, label, kind, ctx)."""
    from ids.p2.recommend_eval import incident_kind, is_attack_label, load_rubric
    from ids.p2.sim import run_stream
    rub = load_rubric()
    out = []
    for c in R.D7_CELLS:
        for i in range(a.streams):
            ms = seeds[i % len(seeds)]
            pool = get_pool(opt, ms, p_source=ps)
            band = (pool.meta["t_lo"], pool.meta["t_hi"])
            s = make_stream(c, pool, ms, 1000 + i, band[0])
            pol = B4(overrides={k: v for k, v in frozen_b4(o).items() if k != "__arm"}, arm=o.state["i2"]["band_arm"] or "B4")
            res = run_stream(s, pol, band)
            for r in res.out["incident_records"]:
                if not r["rec"]:
                    continue
                kind = incident_kind(rub, res.episodes, r["src"], r["start"], r["last"])
                out.append({"i": i, "cell": c, "seed": int(r["id"][1:]) + 7919 * i, "features": r["rec"]["ctx"]["features"], "ctx": r["rec"]["ctx"],
                            "label": is_attack_label(kind), "kind": kind})
    return out


def freeze(o: Out, a, seeds, cfg_fit):
    from prevention.config import config_hash
    i1, i2, i3, i4 = (o.state[k] for k in ("i1", "i2", "i3", "i4"))
    eff = json.loads(json.dumps(cfg_fit))
    eff["band"] = {"t_lo": None, "t_hi": None}              # replaced by Paper 1's frozen band of each (protocol, seed) pool at run time
    scen = min(i4["rule_scenario_seeds"], a.max_scenario_seeds)
    fz = {"status": "NON-CONFIRMATORY DRY RUN: NOT A FREEZE" if o.dry else "FROZEN", "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "git_commit": R.git_commit(), "design_tag": R.DESIGN_TAG, "design_sha256": R.sha256_file(ROOT / "docs/design_paper2.md"),
          "base_policy_sha256": R.sha256_file(ROOT / "ml-service/model/prevention_policy.json"), "rubric_sha256": R.sha256_file(ROOT / "ml-service/model/recommender_rubric.json"),
          "policy_overrides": i2["overrides"], "band_arm": i2["band_arm"], "p_source": i2["p_source"], "structure": i1["structure"], "params": i1["params"],
          "effective_policy": eff, "policy_hash": config_hash(eff), "evidence_table": i4["table"], "recommender_claim": i4["recommender_claim"],
          "baselines": {"B2_tau": "paper1 thr_r95 of each pool (calibrated P(attack))", "B3": {"maxretry": i1["b3"][0], "findtime_s": i1["b3"][1]}, "B1": "ml-service/model/policy.json as shipped"},
          "seeds": {"dev_model": seeds, "dev_scenario": [1000, 1000 + a.streams - 1], "confirm_model": list(range(10)), "scenario_seeds_rule": i4["rule_scenario_seeds"],
                    "scenario_seeds_used": scen},
          "cells": {"A": R.ALL_A_CELLS, "B": R.B_CELLS, "ablations": R.ABLATIONS, "demos": R.DEMOS, "rec_cells": R.REC_CELLS},
          "production_max_auto_level": i3["production_max_auto_level"], "i9_dev": i3["i9"],
          "deviation_note": ("scenario seeds capped below the rule (rule asks %d, used %d): dated deviation for the hub to record" % (i4["rule_scenario_seeds"], scen))
          if scen < i4["rule_scenario_seeds"] else None}
    f = P2 / ("FROZEN_DRYRUN.json" if o.dry else "FROZEN.json")
    f.write_text(json.dumps(fz, indent=1))
    print("wrote", f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iteration", required=True)
    ap.add_argument("--streams", type=int, default=30)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--protocol", default="A")
    ap.add_argument("--seeds", type=int, nargs="+", default=None)
    ap.add_argument("--preds", default=str(P1_PREDS))
    ap.add_argument("--max-configs", type=int, default=60, help="configuration budget of the coordinate search (design: <= 60)")
    ap.add_argument("--max-scenario-seeds", type=int, default=20)
    ap.add_argument("--dry-run", action="store_true", help="skip the design-tag check; write to results/paper2/dev_dryrun (NON-CONFIRMATORY)")
    a = ap.parse_args()
    if not a.dry_run and R.DESIGN_TAG not in R.git_tags():
        sys.exit(f"REFUSED: git tag {R.DESIGN_TAG} is missing (the hub tags the design before any development run). Use --dry-run for a non-confirmatory test.")
    a.workers = min(a.workers, 3)
    seeds = a.seeds or [s for s in (100, 101, 102) if (Path(a.preds) / f"{a.protocol}_val_seed{s}.npz").exists()]
    if not seeds:
        sys.exit(f"no {a.protocol}_val_seed{{100,101,102}}.npz in {a.preds}")
    opt = {"protocol": a.protocol, "split": "val", "preds": a.preds}
    o = Out(a)
    steps = [1, 2, 3, 4] if a.iteration == "all" else [int(a.iteration)]
    fn = {1: iteration1, 2: iteration2, 3: iteration3, 4: iteration4}
    for it in steps:
        need = {2: "i1", 3: "i2", 4: "i3"}.get(it)
        if need and need not in o.state:
            sys.exit(f"iteration {it} needs iteration results {need} (run the earlier iterations first)")
        print(f"== iteration {it} (streams {a.streams}, seeds {seeds}, {'DRY RUN' if a.dry_run else 'development'})", flush=True)
        fn[it](o, a, opt, seeds)


if __name__ == "__main__":
    main()
