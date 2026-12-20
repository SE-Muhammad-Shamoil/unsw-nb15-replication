"""Paper 1 run engine: one fitted (stage, protocol, seed, model, variant) -> one npz + one json.

    python scripts/p1_fit.py --stage dev --protocol A B --seed 100 101 102 --model xgboost --variant multi
    python scripts/p1_fit.py --stage lc  --protocol B --seed 100 --model xgboost --variant multi --frac 0.05 0.25 1
    python scripts/p1_fit.py --stage confirm --protocol A --seed 0 1 2 3 4 --model xgboost --variant multi
    python scripts/p1_fit.py --manifest                 # rebuild results/paper1/MANIFEST.json
    python scripts/p1_fit.py --archive dev              # tar.gz + sha256 into results/archive/
    python scripts/p1_fit.py --stage dev ... --sample 0.05    # smoke test, writes to results/paper1/smoke/

Layout (design note section 7): results/paper1/<stage>/preds/<key>.npz (+ <key>.json), models in
<stage>/models/. A key is done when BOTH files exist; files are written to a temp name and renamed
atomically, so a killed run leaves no half-written result and a relaunch skips finished keys.
Seeds are enforced per stage (lc/dev: 100-199, confirm: 0-9) and the confirmatory stage refuses to
start without a valid results/paper1/FROZEN.json. Variants: see ids.pipeline.parse_variant.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import resource
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ids import pipeline  # noqa: E402

RESULTS = ROOT / "results" / "paper1"
ARCHIVE = ROOT / "results" / "archive"
DESIGN = ROOT / "docs" / "design_paper1.md"
SEED_RANGES = {"lc": range(100, 200), "dev": range(100, 200), "confirm": range(0, 10)}
BIN_CLASSES = ["Normal", "Attack"]


# ------------------------------------------------------------------ helpers
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_state() -> dict:
    def run(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()

    return {"commit": run("rev-parse", "HEAD") or None, "dirty": bool(run("status", "--porcelain", "--", "src", "scripts"))}


def versions() -> dict:
    import catboost
    import imblearn
    import pandas
    import scipy
    import sklearn
    import xgboost

    return {"python": sys.version.split()[0], "numpy": np.__version__, "pandas": pandas.__version__,
            "scipy": scipy.__version__, "scikit-learn": sklearn.__version__, "xgboost": xgboost.__version__,
            "catboost": catboost.__version__, "imbalanced-learn": imblearn.__version__}


def atomic_write(path: Path, writer) -> None:
    """writer(fileobj) writes the content; the file appears under `path` only when complete."""
    tmp = path.with_name(f".tmp-{os.getpid()}-{path.name}")
    with open(tmp, "wb") as f:
        writer(f)
        f.flush()
        os.fsync(f.fileno())
    if os.environ.get("P1_TEST_KILL_BEFORE_RENAME") == path.suffix:  # test hook: die with a temp file left behind
        os._exit(137)
    os.replace(tmp, path)


def key_of(a: dict) -> str:
    k = f"{a['protocol']}_s{a['seed']}_{a['model']}_{a['variant']}"
    if a["stage"] == "lc":
        k += f"_f{a['frac']:g}"
    if a["inner"] == "cluster":
        k += "_cl"
    return k


def check_frozen() -> None:
    """The confirmatory stage needs FROZEN.json whose design hash equals the committed design file."""
    fz = RESULTS / "FROZEN.json"
    if not fz.exists():
        sys.exit("confirm stage refused: results/paper1/FROZEN.json does not exist (freeze the design first)")
    if not DESIGN.exists():
        sys.exit("confirm stage refused: docs/design_paper1.md is missing")
    want = json.loads(fz.read_text()).get("design_sha256")
    if want != sha256_file(DESIGN):
        sys.exit("confirm stage refused: FROZEN.json design_sha256 does not match docs/design_paper1.md")
    r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", str(DESIGN)], cwd=ROOT)
    if r.returncode != 0:
        sys.exit("confirm stage refused: docs/design_paper1.md differs from the committed version")


# ------------------------------------------------------------------ one unit of work
def run_unit(a: dict, root: Path, prep: pipeline.Prepared, save_model: bool, n_jobs: int) -> str:
    key = key_of(a)
    d = root / a["stage"] / "preds"
    npz, js = d / f"{key}.npz", d / f"{key}.json"
    if npz.exists() and js.exists():
        return "skip"
    t0 = time.perf_counter()
    P, info, mods = pipeline.fit_predict(prep, a["model"], a["variant"], a["seed"], n_jobs=n_jobs, root=ROOT)
    classes = BIN_CLASSES if info["task"] == "bin" else pipeline.CLASSES
    arrays = {"classes": np.array(classes), "class10": np.array(pipeline.CLASSES)}
    for part in ("cal", "val", "test"):
        arrays[f"P_{part}"] = P[part].astype(np.float32)
        arrays[f"y_{part}"] = prep.y[part].astype(np.int8)
        arrays[f"yb_{part}"] = prep.yb[part].astype(np.int8)
        arrays[f"idx_{part}"] = prep.idx[part].astype(np.int64)
        arrays[f"group_{part}"] = prep.group[part]
    arrays["y_fit"] = prep.y["fit"].astype(np.int8)
    arrays["idx_fit"] = prep.idx["fit"].astype(np.int64)
    d.mkdir(parents=True, exist_ok=True)
    if save_model and a["model"] == "xgboost":
        md = root / a["stage"] / "models"
        md.mkdir(parents=True, exist_ok=True)
        for name, m in mods.items():
            atomic_write(md / f"{key}.{name}.json", lambda f, m=m: f.write(bytes(m.get_booster().save_raw("json"))))
    atomic_write(npz, lambda f: np.savez_compressed(f, **arrays))
    git = git_state()
    cfg = {k: a[k] for k in ("stage", "protocol", "seed", "model", "variant", "frac", "inner", "sample")}
    meta = {
        "key": key, **cfg,
        "config_hash": hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:16],
        "script": "scripts/p1_fit.py", **git, "versions": versions(),
        "fit_seconds": info["fit_seconds"], "wall_seconds": time.perf_counter() - t0,
        "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        "n_jobs": n_jobs, "finished_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "prep": prep.info, "fit": {k: v for k, v in info.items() if k != "fit_seconds"},
    }
    atomic_write(js, lambda f: f.write(json.dumps(meta, indent=1).encode()))  # json last: it marks the key done
    return "done"


# ------------------------------------------------------------------ manifest and archive
def build_manifest(root: Path = RESULTS) -> Path:
    """MANIFEST.json: every file under results/paper1 (smoke/ excluded) with size, sha256, producer."""
    out = root / "MANIFEST.json"
    old = {}
    if out.exists():
        old = {e["path"]: e for e in json.loads(out.read_text()).get("files", [])}
    files = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if not p.is_file() or rel == "MANIFEST.json" or rel.startswith("smoke/") or p.name.startswith(".tmp-"):
            continue
        size, mtime = p.stat().st_size, int(p.stat().st_mtime)
        e = old.get(rel)
        if e and e["size"] == size and e.get("mtime") == mtime:
            files.append(e)
            continue
        producer = None
        sidecar = p.with_suffix(".json")
        if p.suffix == ".npz" and sidecar.exists():
            m = json.loads(sidecar.read_text())
            producer = {"script": m.get("script"), "commit": m.get("commit"), "dirty": m.get("dirty")}
        files.append({"path": rel, "size": size, "mtime": mtime, "sha256": sha256_file(p), "producer": producer})
    atomic_write(out, lambda f: f.write(json.dumps({"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                                                    "files": files}, indent=1).encode()))
    return out


def archive_stage(stage: str, root: Path = RESULTS, dest: Path = ARCHIVE, copy_to: Path | None = None) -> Path:
    """tar.gz of results/paper1/<stage> with a sha256 file; optional second copy elsewhere."""
    src = root / stage
    if not src.exists():
        sys.exit(f"nothing to archive: {src} does not exist")
    dest.mkdir(parents=True, exist_ok=True)
    tgz = dest / f"paper1_{stage}_{dt.date.today().isoformat()}.tar.gz"
    tmp = tgz.with_name(".tmp-" + tgz.name)
    with tarfile.open(tmp, "w:gz") as t:
        t.add(src, arcname=f"paper1/{stage}", filter=lambda ti: None if Path(ti.name).name.startswith(".tmp-") else ti)
    os.replace(tmp, tgz)
    digest = sha256_file(tgz)
    tgz.with_name(tgz.name + ".sha256").write_text(f"{digest}  {tgz.name}\n")
    if copy_to:
        import shutil

        copy_to.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tgz, copy_to)
        shutil.copy2(tgz.with_name(tgz.name + ".sha256"), copy_to)
    print(f"archived {src} -> {tgz} sha256={digest[:16]}")
    return tgz


# ------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=["lc", "dev", "confirm"])
    ap.add_argument("--protocol", nargs="+", choices=["A", "B"])
    ap.add_argument("--seed", nargs="+", type=int)
    ap.add_argument("--model", nargs="+", default=["xgboost"])
    ap.add_argument("--variant", nargs="+", default=["multi"])
    ap.add_argument("--frac", nargs="+", type=float, default=[1.0], help="learning curve: fraction of FIT (stage lc only)")
    ap.add_argument("--inner", choices=["random", "cluster"], default="random", help="cluster = V2 held-out-cluster VAL")
    ap.add_argument("--sample", type=float, default=None, help="smoke test: keep this fraction of groups (writes to results/paper1/smoke)")
    ap.add_argument("--n-jobs", type=int, default=6)
    ap.add_argument("--no-save-model", action="store_true")
    ap.add_argument("--manifest", action="store_true")
    ap.add_argument("--archive", metavar="STAGE")
    ap.add_argument("--archive-copy", type=Path, help="also copy the archive to this folder (second disk / Drive)")
    ap.add_argument("--results-root", type=Path, default=RESULTS, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)

    if a.manifest:
        print(build_manifest(a.results_root))
        return 0
    if a.archive:
        archive_stage(a.archive, a.results_root, copy_to=a.archive_copy)
        return 0
    if not (a.stage and a.protocol and a.seed):
        ap.error("--stage, --protocol and --seed are required to fit")
    bad = [s for s in a.seed if s not in SEED_RANGES[a.stage]]
    if bad:
        ap.error(f"seeds {bad} not allowed for stage {a.stage} (allowed {SEED_RANGES[a.stage].start}-{SEED_RANGES[a.stage].stop - 1})")
    if a.stage != "lc" and a.frac != [1.0]:
        ap.error("--frac is for stage lc only")
    if a.stage == "confirm" and not a.sample:
        check_frozen()
    if a.n_jobs > 6:
        ap.error("n_jobs must be <= 6 (RAM-limited laptop, design section 7)")

    root = a.results_root / "smoke" if a.sample else a.results_root
    for stale in root.glob("*/*/.tmp-*"):
        stale.unlink()  # leftovers of a killed run
    fracs = a.frac if a.stage == "lc" else [1.0]
    n_done = n_skip = 0
    for protocol in a.protocol:
        for seed in a.seed:
            for frac in fracs:
                units = [dict(stage=a.stage, protocol=protocol, seed=seed, model=m, variant=v, frac=frac,
                              inner=a.inner, sample=a.sample) for m in a.model for v in a.variant]
                todo = [u for u in units if not ((root / a.stage / "preds" / f"{key_of(u)}.json").exists()
                                                 and (root / a.stage / "preds" / f"{key_of(u)}.npz").exists())]
                n_skip += len(units) - len(todo)
                if not todo:
                    continue
                prep = pipeline.prepare(protocol, seed, sample=a.sample, inner_kind=a.inner, fit_frac=frac)
                print(f"[{protocol} s{seed} f{frac:g}] fit={prep.info['n_fit']} cal={prep.info['n_cal']} "
                      f"val={prep.info['n_val']} test={prep.info['n_test']}", flush=True)
                for u in todo:
                    t0 = time.perf_counter()
                    status = run_unit(u, root, prep, not a.no_save_model, a.n_jobs)
                    n_done += status == "done"
                    print(f"  {status:4s} {key_of(u)} ({time.perf_counter() - t0:.1f}s)", flush=True)
    if not a.sample:
        build_manifest(a.results_root)
    print(f"finished: {n_done} fitted, {n_skip} skipped (already done)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
