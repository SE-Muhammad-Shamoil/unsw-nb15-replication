"""Write docs/WALKTHROUGH.md (a spoken script) with numbers read from the result files."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; R = ROOT / "results"
vs = pd.read_csv(R / "replication/vs_paper.csv"); vs = vs[(vs.protocol == "A") & (vs.metric == "accuracy")].set_index("model")
base = pd.read_csv(R / "replication/summary.csv"); bA = base[base.protocol == "A"].set_index("model"); bB = base[base.protocol == "B"].set_index("model")
s1 = pd.read_csv(R / "gap/study1_summary.csv"); s1 = s1[s1.metric == "accuracy"].set_index(["model", "protocol"])
mon = pd.read_csv(R / "monitor/summary.csv").set_index("variant")
site = json.loads((ROOT / "frontend/public/data/results.json").read_text()); ds = site["dataset"]; ab = site["paper_abstract"]
n_match = int((vs.verdict == "consistent").sum())
pc = lambda x, d=0: f"{100 * x:.{d}f}%"
pp = lambda x: f"{100 * x:+.2f}".replace("-", "−")
S, C = mon.loc["shipped policy"], mon.loc["block after 2nd alert (exploratory)"]
def row(m, p):
    r = s1.loc[(m, p)]
    return f"{pp(r['diff'])} points (95% range {pp(r.lo)} to {pp(r.hi)}; {int(r.n_seeds)} runs)"

text = f"""# Walkthrough: what to show and what to say

Total time: about 10 minutes (a 3-minute version is marked **[short]**). Speak slowly. Say the honest parts out loud before he asks.

## Before he arrives (5 minutes)

- [ ] Laptop charged, internet on, browser zoom at 100%.
- [ ] Open these tabs in this order:
  1. https://se-muhammad-shamoil.github.io/unsw-nb15-replication/ (the website)
  2. https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication/actions (the green checks)
  3. `paper/build/paper1.pdf`
  4. `paper/build/paper2.pdf`
- [ ] In a terminal, inside the folder, have this ready (do not run it yet): `./start.sh`
- [ ] Open `docs/FINAL_SUMMARY.md` in a side window as your cheat sheet.
- [ ] Backup if the internet fails: the website works offline after it has loaded once, and both PDFs are in `paper/build/`.

---

## 1. Opening (30 seconds) **[short]**

**Say:** "Sir, my research is about whether a published result in network intrusion detection really holds up. I took a 2025 paper that
tests five models on the UNSW-NB15 dataset, re-ran all of its experiments, five times each instead of once, and tested one of its claims
with a control. I also built a working website and a live monitor, and deployed everything automatically with Docker and GitHub Actions."

**Show:** the website home page. Point at the three numbers.

---

## 2. What the data is (1 minute)

**Say:** "The dataset is network traffic recorded in a lab: {ds['train_rows']:,} rows for training and {ds['test_rows']:,} for testing, each marked normal or attack.
Two problems: {pc(ds['train_duplicate_rows'] / ds['train_rows'])} of the training rows are exact repeats of another row, and {ds['test_rows_also_in_train']:,} test rows also appear in the training data.
So a model can look better than it really is."

**Show:** Home page, third tile (repeats). Then the **Method** page for two seconds.

---

## 3. What I replicated (2 minutes) **[short]**

**Show:** the **Results** page, top chart and the table.

**Say:** "Dot is my average over five runs, the red ring is the paper's number. For {n_match} of the 5 models my accuracy matches the paper.
Two things do not match: the F1 score is higher than theirs for most models, and Naive Bayes only reaches the paper's 73% if I change the preprocessing.
I did not hide this: I report it as not replicated."

**Then the important one. Say:** "The paper's abstract says false alarms are {pc(ab['fpr'])} and misses {pc(ab['fnr'])} at {pc(ab['accuracy'])} accuracy.
On the official test set those three numbers cannot all be true together. When I run the models, XGBoost raises false alarms on {pc(bA.loc['xgboost','fpr'])} of normal traffic.
On a fairer split the rate falls to {pc(bB.loc['xgboost','fpr'])}. I state it as an inconsistency I could not resolve, not as an accusation."

**Why it matters (say it):** "One run gives one number. Five runs show how much the number moves, so I can say which differences are real."

---

## 4. The main test (2 minutes)

**Say:** "The paper claims one detail, called `sttl`, roughly how many hops a message was allowed to travel, is the most important clue.
I wrote my test plan down and saved it in the repository **before** running anything, so I could not change the questions after seeing answers.
I asked two things. Is it the top clue? And is the detector worse without it than without three random clues? The random removal is my luck check."

**Say the result:** "`sttl` is the top clue in about nine runs out of ten. But removing it hurts only a little.
On the official test, removing the TTL clues changes accuracy by {row('decision_tree', 'A')} for the Decision Tree and {row('xgboost', 'A')} for XGBoost, compared with removing random clues.
On my fairer test the difference is not clear. So 'most used' does not mean 'cannot work without it'; other clues cover for it."

**Say the honest limits:** "Another paper by Sarhan and colleagues already showed that these features dominate, so I do not claim to have discovered that.
My contribution is testing this paper's specific claim carefully."

---

## 5. The website and the live monitor (2 minutes) **[short]**

1. Click **Try it**. Click a preset (for example "Exploits"). **Say:** "The model runs inside the browser, so it works offline. It says attack, and these bars show which details pushed it there."
2. Move the **what-if** slider. **Say:** "If only this detail changed, here is how the probability moves."
3. Click **Live**. Press **Start traffic**. **Say:** "This is mock traffic: real rows from the dataset with invented addresses. Most are normal."
4. Press **Simulate an attack**. **Say:** "Alerts appear. On the right is what the system does: block the sender, notify the admin, and it **suggests** that a person isolate the machine and review the firewall.
   The actions are only **recorded**. Nothing real is touched, on purpose."
5. Optional: in the terminal run `./start.sh`, then on the Live page choose **Flask server**. **Say:** "Same thing, scored by the Python server."

**Say the honest part:** "This is not real network traffic. To feed real packets I would need an extra tool that turns packets into the 42 measurements. I did not build that."

---

## 6. The second research paper (1 minute)

**Show:** `paper2.pdf`, the results table.

**Say:** "In the live monitor every attack burst raised an alert, but the first policy also blocked about {S.normal_sources_blocked:.1f} of 40 innocent computers per run,
because one wrongly flagged connection was enough to trigger a block. A stricter rule, block only after a second alert, cut that to {C.normal_sources_blocked:.2f}.
I invented that rule after seeing the problem, so I call it a hypothesis, not a proven fix."

---

## 7. The Lab 13 part (1 minute)

**Show:** the GitHub **Actions** tab with the green checks, then `docs/lab13_report.md`.

**Say:** "Frontend in Angular, backend in Flask, both in Docker, started together with Docker Compose. On every push GitHub Actions runs the tests, builds both Docker images,
and only if all pass, publishes the website to GitHub Pages. This shows the code builds and tests pass on a clean machine. It does **not** show the model is accurate,
and the Flask server is not hosted publicly. GitHub Pages only serves the static website."

---

## 8. Close with what is not done (30 seconds) **[short]**

**Say:** "Three things did not finish. The cloud session that held my main runs was reset by Google and its results were lost, so I re-ran the main test on my laptop with fewer repeats
(5 to 6 instead of 10). The second experiment about false alarms was not completed. And the Naive Bayes, CatBoost and neural network numbers have fewer runs, so the paper marks them as exploratory.
One 2026 paper on evaluation methods was behind a paywall; I cite it only as a record and use none of its numbers."

---

## Questions he may ask, and short answers

| Question | Answer |
|---|---|
| What is new here? | A careful re-check of a recent paper with repeated runs; a test plan fixed in advance with a luck check; a documented failure of the paper's false-alarm numbers; a working, tested, automatically deployed demo. Not a new model. |
| Why not build a better model? | The goal is trustworthy evaluation, not a higher score. |
| Is the replication exact? | No. The paper gives no settings, no code, and contradicts itself about class balancing. I used standard defaults and wrote each choice down. |
| Why do your numbers differ from the paper's? | Missing details (above), and the paper ran each model once. Where I match, I say so; where not, I say not. |
| What went wrong along the way? | My first runs used a data copy missing 8 columns, including `sttl`. A test caught it. I withdrew those results openly in the log and redid everything. |
| Is the live monitor real? | No. Mock traffic, simulated actions. It is a design and a first evaluation, not a product. |
| What does the green check prove? | The code builds and the tests pass on a clean machine. Nothing about accuracy. |
| What would you do with more time? | Finish 10 seeds and the false-alarm experiment, archive raw results, add a real flow exporter, and test on real captured traffic. |
| Did you read all related papers? | I read three in full (the replicated paper, the TTL paper by Sarhan et al., and Campos 2026). One was paywalled; I did not use it. |
| Where are the numbers from? | A script reads the result files and writes every table; I typed none of them into the papers. |

## If something goes wrong

- **Website will not load:** open `paper1.pdf` and talk through the tables; say the site is deployed automatically and the check marks are on GitHub.
- **`./start.sh` fails:** skip it; the Live page already works in the browser without the server.
- **He asks something you do not know:** "I did not test that. It is in what I would do next."
"""
(ROOT / "docs/WALKTHROUGH.md").write_text(text)
print("ok", len(text))
