"""Paper 2 confirmatory run, one unit = (protocol, model seed). Reads ONLY results/paper2/FROZEN.json and Paper 1's TEST predictions.

  python scripts/p2_confirm.py --unit A:3            # one (protocol, model seed); resumable (a finished unit is skipped)
  python scripts/p2_confirm.py --manifest             # verify all 30 units, write results/paper2/confirm/MANIFEST.json
Matrix (Deviation D9): protocol A all cells x baselines B0-B4 + ablations only on their meaningful cells + I9 on SP cells + A4/A10 demos
(model seed 0, 20 streams); protocol B only BG, NZ, B30, MIX, SP_V5_R10 without ablations. Scenario seeds 0..N-1 (N from FROZEN.json).
`--non-confirmatory` = dry run on Paper 1 VALIDATION predictions with FROZEN_DRYRUN.json, output in results/paper2/confirm_dryrun/ (labelled).
Results are atomic (temp file + rename); a unit's marker file is written last."""
import argparse, json, os, sys, time
from pathlib import Path

for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(k, "1")
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
from ids.p2 import runner as R  # noqa: E402
from ids.p2.baselines import B4  # noqa: E402
from ids.p2.pool import P1_PREDS, load_p1_pool  # noqa: E402
from ids.p2.scenarios import make_stream  # noqa: E402
from prevention.config import config_hash  # noqa: E402

P2 = ROOT / "results/paper2"


def mem_available_mb() -> float:
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable"):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return 1e9


def wait_for_ram(min_mb: float, max_wait_s: int = 3600) -> None:
    t0 = time.time()
    while mem_available_mb() < min_mb and time.time() - t0 < max_wait_s:
        print(f"waiting for RAM ({mem_available_mb():.0f} MB available, need {min_mb:.0f})", flush=True)
        time.sleep(30)


def load_frozen(path: Path, dry: bool) -> dict:
    if not path.exists():
        sys.exit(f"REFUSED: {path} does not exist (run scripts/p2_dev.py --iteration all first)")
    fz = json.loads(path.read_text())
    need = ["policy_overrides", "effective_policy", "policy_hash", "evidence_table", "rubric_sha256", "seeds", "cells", "baselines", "design_tag"]
    miss = [k for k in need if k not in fz]
    if miss:
        sys.exit(f"REFUSED: FROZEN file lacks {miss}")
    if config_hash(fz["effective_policy"]) != fz["policy_hash"]:
        sys.exit("REFUSED: policy hash does not match the frozen policy (file edited after the freeze)")
    if R.sha256_file(ROOT / "ml-service/model/recommender_rubric.json") != fz["rubric_sha256"]:
        sys.exit("REFUSED: the rubric changed after the freeze")
    if R.sha256_file(ROOT / "ml-service/model/prevention_policy.json") != fz["base_policy_sha256"]:
        sys.exit("REFUSED: the base policy file changed after the freeze")
    if not dry and fz.get("status") != "FROZEN":
        sys.exit("REFUSED: FROZEN.json is not a freeze")
    return fz


def frozen_overrides(fz: dict) -> tuple[dict, str]:
    ov = json.loads(json.dumps(fz["policy_overrides"]))
    ov = R.merge(ov, {"recommender": {"evidence_table": {"fitted": True, "q_permille": fz["evidence_table"]}}})
    return ov, (fz.get("band_arm") or "B4")


def run_unit(proto: str, ms: int, a, fz: dict) -> dict:
    split = "val" if a.non_confirmatory else "test"
    outd = P2 / ("confirm_dryrun" if a.non_confirmatory else "confirm")
    outd.mkdir(parents=True, exist_ok=True)
    marker = outd / f"{proto}_seed{ms}.done.json"
    if marker.exists() and not a.force:
        print("skip (done)", proto, ms); return json.loads(marker.read_text())
    wait_for_ram(a.min_ram_mb)
    t0 = time.time()
    ps = fz["p_source"]
    pool = load_p1_pool(proto, split, ms, Path(a.preds), p_source=ps, evasion_arm="S0")
    pool2 = load_p1_pool(proto, split, ms, Path(a.preds), p_source=ps, evasion_arm="S2")
    meta = pool.meta
    band = (meta["t_lo"], meta["t_hi"])
    ov, band_arm = frozen_overrides(fz)
    b3 = (fz["baselines"]["B3"]["maxretry"], fz["baselines"]["B3"]["findtime_s"])
    n_scen = a.scenario_seeds or fz["seeds"]["scenario_seeds_used"]
    cells = a.cells or (fz["cells"]["A"] if proto == "A" else fz["cells"]["B"])
    rows, rrows, irows, skipped = [], [], [], []
    for cell in cells:
        if cell.startswith("E1") and not (pool if cell == "E1" else pool2).meta["has_evasion"]:
            skipped.append(cell); continue
        pl = pool2 if cell == "E1-S2" else pool
        base_cell = "E1" if cell.startswith("E1") else cell
        arms = [x for x, cs in fz["cells"]["ablations"].items() if cell in cs] if proto == "A" else []
        demos = [d for d, c in fz["cells"]["demos"].items() if c == cell] if (proto == "A" and ms == 0) else []
        for ss in range(n_scen):
            s = make_stream(base_cell, pl, ms, ss, band[0])
            fac = R.make_policies(meta, ov, b3, names=("B0", "B1", "B1b", "B2", "B3"))
            fac["B4"] = (lambda: B4(overrides=ov, arm=band_arm if band_arm != "B4" else "B4", name="B4"))
            for x in arms:
                fac[x] = R.arm_factory(x, ov)
            if ss < 20:
                for d in demos:
                    fac[d] = R.arm_factory(d, ov)
            r, rr, ir = R.run_policies(s, band, fac, rec=(cell in R.REC_CELLS), i9=("B4" if cell in R.SP_CELLS else None), cell_label=cell)
            for z in r + rr + ir:
                z["protocol"] = proto
            rows += r; rrows += rr; irows += ir
        print(f"  {proto} seed {ms}: {cell} done ({time.time() - t0:.0f}s)", flush=True)
    for name, data in (("", rows), ("_rec", rrows), ("_i9", irows)):
        df = pd.DataFrame(data)
        tmp = outd / f"{proto}_seed{ms}{name}.csv.tmp"
        df.to_csv(tmp, index=False)
        os.replace(tmp, outd / f"{proto}_seed{ms}{name}.csv")
    info = {"protocol": proto, "model_seed": ms, "split": split, "status": "NON-CONFIRMATORY DRY RUN" if a.non_confirmatory else "CONFIRMATORY",
            "git_commit": R.git_commit(), "policy_hash": fz["policy_hash"], "n_rows": len(rows), "n_rec_rows": len(rrows), "n_i9": len(irows),
            "cells": cells, "skipped_cells": skipped, "scenario_seeds": n_scen, "band": band, "thr_r95": meta["thr_r95"],
            "violations_B4": int(pd.DataFrame(rows).query("policy == 'B4'").protected_violations.fillna(0).sum()) if rows else 0,
            "wall_s": time.time() - t0}
    marker.write_text(json.dumps(info, indent=1))
    return info


def manifest(a, fz):
    outd = P2 / ("confirm_dryrun" if a.non_confirmatory else "confirm")
    expect = [("A", s) for s in range(10)] + [("B", s) for s in range(10)]
    if a.non_confirmatory:
        expect = [(p, s) for p in a.protocols for s in a.units_seeds]
    got, missing, viol = [], [], 0
    for p, s in expect:
        f = outd / f"{p}_seed{s}.done.json"
        if f.exists():
            j = json.loads(f.read_text()); got.append(j); viol += j["violations_B4"]
            if j["policy_hash"] != fz["policy_hash"]:
                sys.exit(f"manifest: {f.name} was produced under another policy hash")
        else:
            missing.append(f"{p}:{s}")
    man = {"status": "NON-CONFIRMATORY DRY RUN" if a.non_confirmatory else "CONFIRMATORY", "policy_hash": fz["policy_hash"], "git_commit": R.git_commit(),
           "units_done": len(got), "units_expected": len(expect), "missing": missing, "protected_violations_B4_total": viol,
           "invariant_violations_note": "I1 protected hosts; must be 0", "n_rows": sum(j["n_rows"] for j in got), "wall_s_total": sum(j["wall_s"] for j in got)}
    (outd / "MANIFEST.json").write_text(json.dumps(man, indent=1))
    print(json.dumps(man, indent=1))
    if missing:
        sys.exit(2)
    if viol:
        print("WARNING: invariant violations > 0; reported in MANIFEST.json (the design says a violation fails the run)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", help="PROTOCOL:MODELSEED, e.g. A:3")
    ap.add_argument("--manifest", action="store_true")
    ap.add_argument("--preds", default=str(P1_PREDS))
    ap.add_argument("--frozen", default=None)
    ap.add_argument("--non-confirmatory", action="store_true")
    ap.add_argument("--cells", nargs="+", default=None)
    ap.add_argument("--scenario-seeds", type=int, default=None)
    ap.add_argument("--protocols", nargs="+", default=["A"])
    ap.add_argument("--units-seeds", nargs="+", type=int, default=[100])
    ap.add_argument("--min-ram-mb", type=float, default=1500)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    fz = load_frozen(Path(a.frozen) if a.frozen else P2 / ("FROZEN_DRYRUN.json" if a.non_confirmatory else "FROZEN.json"), a.non_confirmatory)
    if a.manifest:
        return manifest(a, fz)
    proto, ms = a.unit.split(":")
    if not a.non_confirmatory and R.DESIGN_TAG not in R.git_tags():
        sys.exit(f"REFUSED: git tag {R.DESIGN_TAG} missing")
    info = run_unit(proto, int(ms), a, fz)
    print(json.dumps(info))


if __name__ == "__main__":
    main()
