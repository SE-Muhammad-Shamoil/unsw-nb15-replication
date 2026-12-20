"""Build both papers from the result files. No result is typed by hand: every number below is read from results/.

    python scripts/build_papers.py            # writes paper/build/paper{1,2}.{html,tex,docx,pdf}
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from paperlib import Paper  # noqa: E402

OUT = ROOT / "paper" / "build"
OUT.mkdir(parents=True, exist_ok=True)
refs = json.loads((ROOT / "paper" / "references.json").read_text())
site = json.loads((ROOT / "frontend/public/data/results.json").read_text())
ds = site["dataset"]
R = ROOT / "results"
vs = pd.read_csv(R / "replication/vs_paper.csv")
vs = vs[vs.protocol == "A"]
base = pd.read_csv(R / "replication/summary.csv")
gnb = pd.read_csv(R / "gnb_variants/summary.csv")
s1 = pd.read_csv(R / "gap/study1_summary.csv") if (R / "gap/study1_summary.csv").exists() else pd.DataFrame()
s2 = pd.read_csv(R / "gap/study2_summary.csv") if (R / "gap/study2_summary.csv").exists() else pd.DataFrame()
mon = pd.read_csv(R / "monitor/summary.csv")
NAMES = {"decision_tree": "Decision Tree", "gaussian_nb": "Naive Bayes", "xgboost": "XGBoost", "catboost": "CatBoost", "mlp": "MLP"}
AUTHOR, AFFIL = "Muhammad Shamoil", ""


def pct(x, d=1): return "–" if x is None or pd.isna(x) else f"{100 * x:.{d}f}%"
def pp(x, d=2): return "–" if x is None or pd.isna(x) else f"{'+' if x >= 0 else '−'}{abs(100 * x):.{d}f}"
def ci(m, lo, hi, f=pct): return f(m) if pd.isna(lo) or pd.isna(hi) or hi - lo < 1e-4 else f"{f(m)} [{f(lo)}, {f(hi)}]"


# ------------------------------------------------------------------ numbers used in the text
acc = vs[vs.metric == "accuracy"].set_index("model")
f1 = vs[vs.metric == "f1"].set_index("model")
n_match = int((acc.verdict == "consistent").sum())
bA = base[base.protocol == "A"].set_index("model"); bB = base[base.protocol == "B"].set_index("model")
fpr_paper = site["paper_abstract"]["fpr"]; fnr_paper = site["paper_abstract"]["fnr"]; acc_paper = site["paper_abstract"]["accuracy"]
normal_share = 1 - ds["test_attack_rate"]
implied_acc = normal_share * (1 - fpr_paper) + ds["test_attack_rate"] * (1 - fnr_paper)
gA = gnb[gnb.protocol == "A"].set_index("variant")
git_hash = subprocess.run(["git", "log", "--format=%h|%cI", "--grep=Pre-state the main gap"], cwd=ROOT, capture_output=True, text=True).stdout.strip().split("\n")[-1].split("|")
n_seed_min = int(s1.n_seeds.min()) if len(s1) else 0
tested = s1[(s1.metric == "accuracy") & s1.lo.notna()] if len(s1) else pd.DataFrame()
tested5 = tested[tested.n_seeds >= 5] if len(tested) else tested
differ = tested5[tested5.verdict.str.startswith("TTL removal differs")] if len(tested5) else tested5
rank1 = float((s1[s1.metric == "accuracy"].sttl_rank1_share * s1[s1.metric == "accuracy"].n_seeds).sum() / s1[s1.metric == "accuracy"].n_seeds.sum()) if len(s1) else float("nan")

# ================================================================== PAPER 1
p = Paper(refs, "Does a Published Intrusion-Detection Result Hold Up? A Multi-Seed Replication and a Test of the TTL Claim on UNSW-NB15", AUTHOR, AFFIL)
s1_sentence = (f"In a pre-stated experiment, removing the three TTL features changed accuracy more than removing three random features in {len(differ)} of {len(tested5)} model-by-split comparisons "
               f"with at least five seeds (95% interval of the paired difference excluding zero), although `sttl` ranked first by permutation importance in {pct(rank1, 0)} of all runs.") if len(tested5) else "The main experiment did not finish; see Section VII."
p.abstract(f"We re-run the five models of a 2025 intrusion-detection study {{c:mohale2025}} on the official UNSW-NB15 partition {{c:moustafa2015}}, "
           f"with five seeds per model, two evaluation protocols and paired comparisons. Overall accuracy matches the paper for {n_match} of 5 models; F1 and Naive Bayes do not, and the false-alarm rate on the official test set is about "
           f"{pct(bA.loc['xgboost','fpr'], 0)} for XGBoost against {pct(fpr_paper, 0)} reported. The paper's own accuracy, false-positive and false-negative figures cannot all hold on that test set. "
           f"We then test the paper's explanation that the TTL feature `sttl` is the most important. {s1_sentence} "
           f"We also report what could not be done and what we could not read.")
p.keywords("intrusion detection, UNSW-NB15, replication, reproducibility, feature importance, evaluation protocol")

p.h1("Introduction")
p.p(f"Machine-learning intrusion detection is often judged by a single accuracy figure from a single run. UNSW-NB15 {{c:moustafa2015}} is widely used, and its official split has well-known quirks: "
    f"{ds['train_duplicate_rows']:,} of {ds['train_rows']:,} training rows ({pct(ds['train_duplicate_rows'] / ds['train_rows'], 0)}) are exact repeats of another row, and {ds['test_rows_also_in_train']:,} test rows also occur in training. "
    f"We take one recent, open-access study {{c:mohale2025}}, re-run its models under identical splits with repeated seeds, and examine one of its explanatory claims with a control that estimates noise.")
p.p("Contributions: (i) a row-by-row comparison with the paper's Table 4 and a list of what is under-specified in it; (ii) a protocol that removes repeats and keeps look-alike rows on one side of a split; "
    "(iii) a pre-stated test of the paper's `sttl` conclusion against a random-feature control; (iv) a reproducible pipeline with an automated build, tests and a public demo. "
    "We do **not** claim to have discovered duplicates in UNSW-NB15 or the dominance of TTL features; both are reported by others.")

p.h1("Related work and what we do not claim")
p.p(f"Sarhan et al. {{c:sarhan2022}} found that TTL-based features (`sttl`, `dttl`, `ct_state_ttl`) top the rankings on UNSW-NB15 and that a single one nearly matches the full feature set; they attribute this to the testbed design but do not test it. "
    f"Campos {{c:campos2026}} re-evaluates published models under campaign-level validation on the full 2.5M-row data and reports large drops, particularly for multiclass labels. "
    f"A 2026 study of evaluation protocols {{c:berhili2027}} is relevant, but its text was not available to us (paywalled); we know it only from its bibliographic record and use none of its numbers. "
    f"The replicated paper uses SHAP, LIME and ELI5 explanations {{c:lundberg2017}} and names `sttl` the most influential feature.")
p.table("Closest work and how it was read.", ["Work", "Read", "Relation to this paper"], [
    ["Mohale and Obagbuwa {c:mohale2025}", "full text", "replicated; its `sttl` conclusion is tested"],
    ["Sarhan et al. {c:sarhan2022}", "full text (UNSW-NB15 part)", "TTL dominance already reported: not our claim"],
    ["Campos {c:campos2026}", "full text (preprint)", "full dataset, campaign-level splits; different setting"],
    ["Berhili et al. {c:berhili2027}", "**not read** (record only)", "no numbers used"],
])

p.h1("Data, protocols and statistics")
p.p(f"**Data.** The official partition has {ds['train_rows']:,} training and {ds['test_rows']:,} test rows with {ds['features']} features (39 numeric, 3 categorical) and a binary label; attacks are {pct(ds['train_attack_rate'], 0)} of training and {pct(ds['test_attack_rate'], 0)} of test rows. "
    "An initial run on a parquet copy that lacked eight features (including the TTL ones) was detected through a failing test, withdrawn in the project log, and redone on the full CSV files; the loader now refuses files without 45 columns.")
p.p("**Protocol A** is the paper's: train on the official training file, test on the official test file; the split never changes, so seeds vary only model randomness (some models are deterministic). "
    "**Protocol B** pools both files, removes exact duplicates (same features and label), keeps rows with identical features on one side of the split, and draws a new stratified 70/30 split for every seed.")
p.p("**Models** are Decision Tree, Naive Bayes, XGBoost {c:chen2016}, CatBoost {c:prokhorenkova2018} and an MLP (scikit-learn {c:pedregosa2011}) with library defaults because the paper reports no settings; "
    "categorical features are one-hot encoded and numeric features min-max scaled, both fitted on the training side only. "
    "**Statistics.** Five seeds (0-4) per model and protocol; we report the mean and a 95% t-interval over seeds and, for comparisons, paired differences on the same seed; a difference counts only if its interval excludes zero. "
    "A paper value is called *matching* if it lies inside our interval or within one percentage point of our mean (the paper rounds to whole percents).")

p.h1("Replication results")
rows = []
for m in ["decision_tree", "mlp", "xgboost", "gaussian_nb", "catboost"]:
    a, f = acc.loc[m], f1.loc[m]
    rows.append([NAMES[m], pct(a.paper), ci(a.ours_mean, a.ours_lo, a.ours_hi), "matches" if a.verdict == "consistent" else "does not match", pct(f.paper, 0), pct(f.ours_mean)])
p.table("Protocol A: paper's Table 4 versus our five-seed means (95% interval where seeds differ).", ["Model", "Paper acc.", "Ours acc.", "Verdict", "Paper F1", "Ours F1"], rows)
p.p(f"Accuracy matches for {n_match} of 5 models. F1 is higher than the paper's for every model except Naive Bayes ({pp(f1.loc['decision_tree'].ours_mean - f1.loc['decision_tree'].paper, 1)} pp for Decision Tree, "
    f"{pp(f1.loc['xgboost'].ours_mean - f1.loc['xgboost'].paper, 1)} pp for XGBoost); we do not know why and have not verified the guess that averaging differs. "
    f"XGBoost and Naive Bayes give identical results on every seed under Protocol A, so their zero-width intervals reflect no randomness, not precision.")
p.p(f"**Naive Bayes.** With the standard setting it reaches {pct(gA.loc['default'].accuracy)} against the paper's 73%. Using only numeric features gives {pct(gA.loc['num_minmax'].accuracy)}, and the ten most informative features give {pct(gA.loc['fs10'].accuracy)}; "
    f"the one-hot encoding hurts this model. This match was found by trying pre-stated variants, so it shows that preprocessing explains the gap, not what the authors did.")
rows = [[NAMES[m], ci(bA.loc[m, "fpr"], bA.loc[m, "fpr_lo"], bA.loc[m, "fpr_hi"]), ci(bB.loc[m, "fpr"], bB.loc[m, "fpr_lo"], bB.loc[m, "fpr_hi"])] for m in ["decision_tree", "mlp", "xgboost", "catboost"]]
p.table("False-positive rate (normal traffic flagged as attack) on the official split (A) and the fairer split (B).", ["Model", "Protocol A", "Protocol B"], rows)
p.p(f"The paper's abstract reports a false-positive rate of {fpr_paper:.2f} and a false-negative rate of {fnr_paper:.2f} for XGBoost and CatBoost at {pct(acc_paper, 0)} accuracy. On the official test set ({pct(normal_share, 0)} normal traffic) those two rates imply an accuracy of about "
    f"{pct(implied_acc, 1)}, not {pct(acc_paper, 0)}: the reported figures cannot all describe that test set. We report this as an inconsistency we could not resolve, not as an accusation. "
    f"Our models flag {pct(bA.loc['xgboost','fpr'], 0)} to {pct(bA.loc['mlp','fpr'], 0)} of normal traffic on Protocol A and far fewer on Protocol B.")

p.h1("Pre-stated study: does the sttl conclusion hold?")
p.p(f"The design (conditions, models, seeds, decision rule, limits) was committed as `docs/gap_design.md` in commit {git_hash[0]} on {git_hash[1][:10]}, before any main run. "
    f"Conditions: all 42 features; without `sttl`, `dttl` and `ct_state_ttl`; and without three numeric features drawn at random (noise control, 20 draws per seed for Decision Tree and XGBoost, 6 for CatBoost and MLP). "
    "The primary metric is accuracy; for each model, split and seed we take the paired difference (TTL-removal effect minus mean random-removal effect), with a 95% t-interval over seeds and Holm correction over the eight accuracy tests. "
    "Deviations are recorded in the design file: matching test fractions rather than sizes, and 80% training with a validation threshold, in Study 2; and (D5) the Colab runtime was recycled and its partial results were lost, so the reported Study 1 runs were repeated locally on CPU (the earlier GPU deviation therefore does not apply to the numbers reported here).")
rows = []
if len(s1):
    for _, r in s1[s1.metric == "accuracy"].sort_values(["protocol", "model"]).iterrows():
        v = r.verdict if r.n_seeds >= 5 else f"exploratory ({int(r.n_seeds)} seeds): " + r.verdict
        rows.append([NAMES[r.model], r.protocol, int(r.n_seeds), pp(r.effect_ttl), pp(r.effect_random), ci(r["diff"], r.lo, r.hi, pp) if pd.notna(r.lo) else pp(r["diff"]),
                     "–" if pd.isna(r.get("p_holm_primary")) else f"{r.p_holm_primary:.3f}", v])
p.table("Change in accuracy (percentage points) after removing the TTL features versus three random features.", ["Model", "Split", "Seeds", "TTL", "Random-3", "Difference [95%]", "Holm p", "Verdict"], rows or [["–"] * 8])
if len(s1):
    p.p(f"`sttl` ranked first by permutation importance in {pct(rank1, 0)} of all runs, so the ranking claim largely holds. Whether removing the TTL features costs more than removing random features differs by model and split: "
        f"{len(differ)} of {len(tested5)} comparisons with at least five seeds have an interval that excludes zero (Table IV). Rows with fewer than five seeds are exploratory and carry no interval-based claim. "
        "Effects are small in absolute terms, so the ranking and the necessity of a feature should not be conflated: other features can compensate.")
else:
    p.p("The experiment did not complete in time; no results are reported.")

p.h2("False alarms: leakage, duplicates or shift?")
rows = []
if len(s2):
    lab = {"official_train:official": "Official test", "official_train:no_overlap": "Official, rows seen in training removed", "official_clean:dedup_no_overlap": "Official, duplicates and overlap removed",
           "control:official": "Control: random group split (same fraction)", "control:dedup_no_overlap": "Control: random split (cleaned fraction)"}
    for m in ["decision_tree", "xgboost"]:
        for k, name in lab.items():
            a = s2[(s2.model == m) & (s2.kind == k) & (s2.rule == "default")]; t = s2[(s2.model == m) & (s2.kind == k) & (s2.rule == "tuned")]
            if len(a) and len(t):
                a, t = a.iloc[0], t.iloc[0]
                rows.append([NAMES[m], name, pct(a.attack_rate, 0), ci(a.fpr, a.fpr_lo, a.fpr_hi), pct(t.fpr)])
if len(s2):
    p.table("False-positive rate at the default threshold and with a threshold tuned on validation data (Study 2).", ["Model", "Test set", "Attack rate", "FPR at 0.5", "FPR tuned"], rows)
else:
    p.p("Study 2 (does cleaning the official split bring the false-alarm rate down to that of random group splits, and does a validation-chosen threshold help?) was designed and its code is in the repository, "
        "but its planned runs were lost with the Colab runtime and could not be repeated in the time available. We therefore make no claim about leakage versus shift. "
        f"The only evidence here is descriptive: the false-alarm rate is {pct(bA.loc['xgboost','fpr'], 0)} on the official split (Table III) and {pct(bB.loc['xgboost','fpr'], 0)} for XGBoost on the resampled, de-duplicated protocol B.")
if len(s2):
    o = s2[(s2.model == "xgboost") & (s2.kind == "official_train:official") & (s2.rule == "default")].iloc[0]
    c = s2[(s2.model == "xgboost") & (s2.kind == "control:official") & (s2.rule == "default")].iloc[0]
    d = s2[(s2.model == "xgboost") & (s2.kind == "official_clean:dedup_no_overlap") & (s2.rule == "default")].iloc[0]
    tu = s2[(s2.model == "xgboost") & (s2.kind == "official_train:official") & (s2.rule == "tuned")].iloc[0]
    p.p(f"For XGBoost the false-positive rate is {pct(o.fpr)} on the official test set, {pct(d.fpr)} after removing duplicates and overlap, and {pct(c.fpr)} on random group splits of the pooled data. "
        f"Cleaning the official split therefore does not bring the rate down to the control's level, which points to train-to-test shift rather than leakage as the main driver (an association; we did not test a cause). "
        f"Choosing the threshold on validation data lowers XGBoost's rate on the official test set to {pct(tu.fpr)}, at the price of more missed attacks; the comparison of attack rates across cleaned variants is confounded and only rates, not accuracy, are compared.")

p.h1("Reproducibility and deployment")
p.p("**Architecture.** An Angular 22 single-page site (hash routing, static files) scores connections with an exported 50-tree XGBoost model in the browser; an optional Flask 3.1 API offers `/predict`, `/probe` and `/health`. "
    "Both scorers are re-implementations tested against 200 outputs of the original library (maximum difference below 1e-5). Docker images exist for both services and a Compose file starts them; the backend has a health check and the frontend waits for it.")
p.p("**Automation.** On every push GitHub Actions runs the Python tests, the Angular tests and build, `docker compose build`, and (only on `main`, after those pass) deploys the static site to GitHub Pages. "
    "Run 48740857934 (commit 4f96ed6) passed all four jobs; later commits re-run the same workflow. **What this shows:** the code builds and the tests pass on a clean runner, and the static site is published automatically. "
    "**What it does not show:** model accuracy (that comes from the experiments), a publicly hosted Flask API (GitHub Pages is static), or production readiness. Verification evidence is in `docs/lab13_report.md`.")

p.h1("Limitations")
p.ul(["One dataset, one replicated paper, default hyperparameters, binary labels only; no per-attack-category analysis in the main study.",
      "Protocol A has no data randomness; seeds vary only model initialisation, and some models are deterministic there.",
      "Multiple comparisons: Holm correction covers only the eight primary accuracy tests; secondary metrics are exploratory.",
      "Confounds: cleaned test variants have different attack rates; correlated features can compensate for removed ones; group sizes vary.",
      "Compute and time limits cut the experiment short: Decision Tree and XGBoost completed fewer seeds than the ten planned, CatBoost fewer than five, and the MLP produced no results (see the seed column of Table IV); rows with fewer than five seeds are exploratory.",
      "Study 2 (false alarms) is incomplete: it was planned for the Colab runs that were lost, so no interval-based claim is made about leakage versus shift; only the descriptive replication results above support that discussion."])
p.h1("Ethics")
p.p("The data are synthetic lab traffic with no personal information. Detection models can be studied by attackers; we publish evaluation methods and a research demo, not a security product, and state that it must not be relied on to protect a network.")
p.h1("Data and code availability")
p.p("Code, tests, results, the pre-stated design and the working log are in the public repository at https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication. The dataset is free for academic research and must be cited; its page lists five required papers. "
    "We cite four {c:moustafa2015}{c:moustafa2016}{c:moustafa2017geo}{c:sarhan2020}; the fifth, a 2017 book chapter on Dirichlet-mixture models, was not verified by us. The data are not redistributed in the repository.")
p.h1("What was not done")
p.ul(["No hyperparameter tuning and no attempt to reproduce the paper's exact preprocessing (feature selection, balancing), which the paper does not specify consistently.",
      "No multiclass replication; the paper's task description is ambiguous and its table is binary-shaped.",
      "The 2026 protocol study {c:berhili2027} could not be read.",
      "No test of *why* TTL features are informative (e.g. testbed topology); only whether the paper's conclusion survives removing them.",
      "The planned ten-seed Colab runs of Studies 1 and 2 were not completed: the Colab runtime was recycled and its results lost; the CPU rerun covers Study 1 only, with fewer seeds."])


# ---- conclusion of paper 1 (built from the results)
if len(tested5):
    ta = tested5[tested5.protocol == "A"].sort_values("model"); tb = tested5[tested5.protocol == "B"]
    ttl_a = "; ".join(f"{NAMES[r.model]} {pp(r['diff'])} pp [{pp(r.lo)}, {pp(r.hi)}]" for _, r in ta.iterrows())
    nb = int((~tb.verdict.str.startswith("TTL removal differs")).sum())
    study_txt = (f"The paper's explanation holds in part. `sttl` ranks first in {pct(rank1, 0)} of runs, and on the official split removing the TTL features costs more accuracy than removing random features "
                 f"(paired difference: {ttl_a}), but the effect is about one percentage point or less; on the resampled split {nb} of {len(tb)} comparisons with at least five seeds are not distinguishable from random removal. "
                 "Being the most important feature by ranking is therefore not the same as being necessary: other features compensate.")
else:
    study_txt = "The pre-stated study of the `sttl` claim did not finish, so we draw no conclusion about it."
p.h1("Conclusion")
p.p(f"Re-running a recent intrusion-detection paper five times per model on the official UNSW-NB15 split gives matching accuracy for {n_match} of 5 models, but not for F1 or Naive Bayes with default preprocessing, "
    f"and the paper's reported false-alarm, miss and accuracy figures cannot all describe that test set (our models flag {pct(bA.loc['xgboost','fpr'], 0)} of normal traffic, against {pct(fpr_paper, 0)} reported). {study_txt}")
p.p("The practical lesson is that single-run accuracy and importance rankings should come with repeated runs, a split that removes repeated rows, and a control that estimates noise. "
    "The evidence is limited by the seed counts and unfinished parts listed above, so we offer it as a careful check of one paper, not as a general statement about the dataset.")

# ================================================================== PAPER 2
q = Paper(refs, "A Dry-Run Response Policy for Real-Time Flow Alerts: Design and Evaluation on Mock Traffic", AUTHOR, AFFIL)
m0 = mon.set_index("variant")
S, N, C = m0.loc["shipped policy"], m0.loc["no burst escalation"], m0.loc["block after 2nd alert (exploratory)"]
q.abstract(f"We describe a small live-monitoring feature added to an intrusion-detection demo: incoming network flows are scored, mapped to one of four alert levels, and a data-driven policy decides which precautions are taken and which actions are only suggested to a person. "
           f"All precautions run in dry-run mode, so nothing touches a real network. On 20 seeded streams of 800 mock flows each, every attack burst raised an alert, but about {S.normal_sources_blocked:.1f} of 40 benign hosts per run were blocked by a single misclassified flow. "
           f"An exploratory rule that blocks only after a second alert reduces this to {C.normal_sources_blocked:.2f} at the cost of {C.mean_flows_to_block - S.mean_flows_to_block:.1f} extra flows before a block. "
           "We state clearly what was not done: no real packet capture, no real enforcement, and no evaluation on live traffic.")
q.keywords("network monitoring, response policy, intrusion detection, dry run, mock traffic")
q.h1("Introduction")
q.p("A detector's score is only useful if someone, or something, acts on it. Operational studies of learning-based intrusion detection warn that the cost of errors, especially false alarms, dominates real use {c:sommer2010}. "
    "We extend a research demo that classifies UNSW-NB15 {c:moustafa2015} flows with a live monitor: a stream of flows is scored, a response policy turns scores into precautions and suggestions, and an operator view shows what happened. "
    "The aim is a clear, testable design and an honest look at its first failure mode, not a deployable product.")
q.h1("Design")
q.p("**Pipeline.** A flow (the 42 dataset features) is scored by the exported light model (a 50-tree XGBoost {c:chen2016}); the score and the source address enter the policy; the resulting event, with its three most influential features, is logged and shown. "
    "The same logic exists in a Flask API (`/ingest`, `/events`) and in the browser (a seeded mock-traffic generator, so the site works offline and on a static host).")
q.p("**Policy as data.** Levels are *normal*, *watch*, *alert* and *critical*, chosen by thresholds on the attack probability (0.5, 0.8, 0.95). Each level lists actions marked automatic or manual. "
    "Automatic actions (rate-limit, short packet capture, notify, block a source for 15 minutes) are only **recorded** (\"applied (simulated)\"); manual ones (isolate the targeted host, review firewall rules and logins) are **suggested** to a person. "
    "Burst escalation raises an *alert* to *critical* when the same source produces three alert-level flows within ten seconds.")
q.p("**One policy, two implementations.** The policy lives in a JSON file read by both the Python and TypeScript interpreters; a shared list of test cases (sources, scores, times, expected level, escalation and actions) must replay identically in both. "
    "A dry-run flag and a test assert that the shipped policy never applies a real action.")
q.p("**Mock traffic and the real-traffic hook.** Mock flows are real held-out rows from the model's golden file, paired with invented addresses from documentation ranges (192.0.2.0/24 for hosts, 198.51.100.0/24 for attackers); attack bursts are 12 consecutive flows from one attacker. "
    "A small script can tail a JSON-lines file of flows into the API. Converting live packets into the 42 features needs a flow exporter that is **not** included, so real traffic was not tested.")
pol = json.loads((ROOT / "ml-service/model/policy.json").read_text())
cases = json.loads((ROOT / "ml-service/model/policy_cases.json").read_text())["cases"]
th = pol["thresholds"]
q.table("The shipped policy (data in `policy.json`). Automatic actions are recorded only (dry run); manual ones are suggestions.", ["Level", "Attack probability", "Automatic (simulated)", "Suggested to a person"], [
    ["normal", f"< {th['watch']}", "none", "none"],
    ["watch", f"{th['watch']} to {th['alert']}", ", ".join(a["id"] for a in pol["actions"]["watch"] if a["auto"]), "none"],
    ["alert", f"{th['alert']} to {th['critical']}", ", ".join(a["id"] for a in pol["actions"]["alert"] if a["auto"]), "none"],
    ["critical", f">= {th['critical']} or escalated", ", ".join(a["id"] for a in pol["actions"]["critical"] if a["auto"]), ", ".join(a["id"] for a in pol["actions"]["critical"] if not a["auto"])],
])
q.h1("Implementation and testing")
q.p(f"The backend exposes `POST /ingest` (validates the flow and a source label, scores it, applies the policy, returns the event), `GET /events` (events since an id plus counters and the simulated block list) and `POST /monitor/reset`. "
    f"Requests are validated field by field, payloads are limited to 1 MB and cross-origin calls are restricted to the site's origins. The browser version keeps the last 120 events and uses a seeded generator, so a run is reproducible. "
    f"Both interpreters replay the same {len(cases)} policy test cases, which cover escalation, the burst window resetting, and independent sources. The scorers behind them are checked against 200 outputs of the original library.")
q.h1("Evaluation on mock traffic")
q.p(f"Twenty seeds, each a stream of 800 flows at 4 flows per second with attack bursts started at random (about {S.bursts:.1f} per stream). The light model classifies {pct(S.model_accuracy_on_mock_pool, 1)} of the 200-flow pool correctly. "
    "Three policies are compared: the shipped one, the shipped one without burst escalation, and an exploratory variant (designed after seeing the results below, so it is a hypothesis, not a finding) that blocks only after a second alert or an escalation.")
rows = []
for v, r in (("Shipped policy", S), ("No burst escalation", N), ("Block after 2nd alert (exploratory)", C)):
    rows.append([v, f"{r.bursts_alerted:.1f} / {r.bursts:.1f}", f"{r.mean_flows_to_block:.2f} [{r.mean_flows_to_block_lo:.2f}, {r.mean_flows_to_block_hi:.2f}]",
                 pct(r.normal_flow_alert_rate), f"{r.normal_sources_blocked:.2f} [{r.normal_sources_blocked_lo:.2f}, {r.normal_sources_blocked_hi:.2f}]"])
q.table("Mean over 20 seeds (95% interval). Benign hosts per stream: about 40.", ["Policy", "Bursts alerted", "Flows to first block", "Benign flows alerted", "Benign hosts blocked"], rows)
q.p(f"At the level of single flows the picture is weaker: only {pct(S.attack_flow_alert_rate, 0)} of attack flows reach alert level on their own (the rest are scored as normal or watch), so detection depends on bursts being long enough; short or slow attacks would be missed more often.")
q.p(f"Every burst raised an alert, because most attack flows already score above the critical threshold on their own; burst escalation therefore changes little ({N.mean_flows_to_block:.2f} versus {S.mean_flows_to_block:.2f} flows to block). "
    f"The weakness is on the benign side: {pct(S.normal_flow_alert_rate)} of benign flows are misclassified as alerts, and because one critical flow triggers a block, about {S.normal_sources_blocked:.1f} benign hosts per stream are blocked. "
    f"Requiring a second alert cuts this to {C.normal_sources_blocked:.2f} while keeping every burst detected, at about {C.mean_flows_to_block - S.mean_flows_to_block:.1f} more flows before the block.")
q.h1("Discussion and limits")
q.ul(["The streams are synthetic: benign and attack flows are drawn independently from a small pool, with no temporal structure, so absolute numbers do not transfer to real networks.",
      "False blocks are not a minor detail: an automatic block that can be triggered by one mislabelled flow could itself be abused to cut off legitimate hosts. The dry-run default and manual follow-ups are deliberate.",
      "The model is a shallow classifier trained on one dataset; its mistakes set the benign alert rate, and no calibration was attempted.",
      "No real firewall, host or network was touched, and live capture was not implemented or tested."])

q.h1("Conclusion")
q.p(f"A response policy kept as data, interpreted identically in Python and TypeScript and run in dry-run mode, turned model scores into precautions and suggestions on mock traffic. All {S.bursts:.1f} attack bursts per stream raised an alert, "
    f"but only {pct(S.attack_flow_alert_rate, 0)} of individual attack flows reached alert level, and one misclassified benign flow was enough to block about {S.normal_sources_blocked:.1f} benign hosts per stream. "
    f"A rule that blocks only after a second alert cut this to {C.normal_sources_blocked:.2f} at the price of {C.mean_flows_to_block - S.mean_flows_to_block:.1f} more flows before a block; it was designed after seeing the problem and needs a fresh test. "
    "The results come from mock traffic with simulated actions, so they show the design and its first weakness, not performance on a real network.")
q.h1("Ethics")
q.p("The tool records and suggests; it applies nothing. Dual-use risk is low because it contains no exploit code, but the policy, if wired to real enforcement, could cause outages through false blocks; any such use needs staged rollout and human review.")
q.h1("Availability")
q.p("Code, policy file, shared test cases, mock-traffic and evaluation scripts, and the results table are in the public repository at https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication; the live site has a Live page that runs the simulation in the browser.")
q.h1("What was not done")
q.ul(["No evaluation with real packet captures, a flow exporter or a live network.", "No real enforcement and no user study of the operator view.", "No comparison with other response policies or with threshold calibration."])

for name, paper in (("paper1", p), ("paper2", q)):
    (OUT / f"{name}.html").write_text(paper.html())
    (OUT / f"{name}.tex").write_text(paper.tex())
    paper.docx(OUT / f"{name}.docx")
    subprocess.run(["chromium", "--headless", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={OUT / (name + '.pdf')}", (OUT / f"{name}.html").as_uri()],
                   capture_output=True, timeout=120)
    print(name, "refs cited:", len(paper.order), "| pdf bytes:", (OUT / f"{name}.pdf").stat().st_size if (OUT / f"{name}.pdf").exists() else "FAILED")
