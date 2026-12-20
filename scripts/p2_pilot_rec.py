"""P2-6 pilot of the recommender evaluation on light-model streams. *** NON-CONFIRMATORY ***; uses the PLACEHOLDER evidence table.
Writes results/paper2/pilot/recommender_pilot.csv (per incident x ranker) and recommender_pilot_summary.csv."""
import os, sys
for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(k, "1")
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml-service")); sys.path.insert(0, str(ROOT / "src"))
from ids.p2.baselines import B4  # noqa: E402
from ids.p2.pool import build_light_pool  # noqa: E402
from ids.p2.recommend_eval import brier, ece, evaluate_incidents  # noqa: E402
from ids.p2.scenarios import make_stream  # noqa: E402
from ids.p2.sim import run_stream  # noqa: E402

OUT = ROOT / "results/paper2/pilot"
CELLS = ["BG", "NZ", "B30", "MIX", "SS45", "SP_V5_R10", "E4"]

pool = build_light_pool(OUT / "pool_light.npz")
rows = []
for ms in range(2):
    sub = pool.subsample(np.random.default_rng([ms, 99]), 0.5)
    for cell in CELLS:
        for ss in range(3):
            s = make_stream(cell, sub, ms, ss)
            pol = B4()
            res = run_stream(s, pol)
            rows += evaluate_incidents(pol.cfg, s, res.episodes, res.out["incident_records"])
df = pd.DataFrame(rows)
df.to_csv(OUT / "recommender_pilot.csv", index=False)
g = df.groupby("ranker")[["ndcg3", "p1", "harmful_top1", "harmful_top3", "regret", "analyst_steps", "analyst_minutes"]].mean()
ours = df[df.ranker == "R-ours"]
e, pts = ece(ours.q, ours.label)
g.loc["R-ours", "ece"] = e
g.loc["R-ours", "brier"] = brier(ours.q, ours.label)
g["n_incidents"] = df.groupby("ranker").size()
g.to_csv(OUT / "recommender_pilot_summary.csv")
print(g.round(3).to_string())
print(df[df.ranker == "R-ours"].groupby("kind").size().to_dict())
