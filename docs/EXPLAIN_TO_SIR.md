# Project briefing — in simple words

*(Last updated 2026-12-11. Things marked **[done]** are finished. Things marked **[not yet]** are still to do. Say "so far" for anything not finished.)*

---

## 1. What is this project in one minute?

> "We took a public dataset about network attacks. We found a research paper that
> used it, **re-ran its experiments to check if its results are true**, found
> weak points in how it was tested, and studied one of those weak points
> carefully. Then we built a small website that shows the results and lets
> people try the model, and we packaged it with Docker and set up automatic
> checks and publishing on GitHub."

Three parts:

| Part | What it is |
|---|---|
| **Research** | Re-check a published paper, then study one weakness |
| **Website + server** | A page anyone can open to see results and try the model |
| **DevOps (Lab 13)** | Docker, Docker Compose, GitHub, automatic checks (CI) |

---

## 2. The data and the paper we chose

- **Dataset: UNSW-NB15.** Network traffic recorded in a university lab. Each row is
  one network "conversation", marked **normal** or **attack**. About 175,000 rows
  for training and 82,000 for testing. It is free for academic use.
- **Paper we re-checked:** Mohale and Obagbuwa (2025), *Frontiers in Computer
  Science*. It tests five models on this dataset (Decision Tree, XGBoost,
  CatBoost, Neural Network, Naive Bayes) and says which features matter most.
  It is open access, and other papers cite it 181 times.

---

## 3. What we did so far

**[done]**
- Checked the dataset: how many rows, which attack types, what is wrong with it.
- Found **many repeated rows** (about 38% of the training data are exact copies),
  and some test rows also appear in the training data.
- Built one shared piece of code so every model is trained and tested the
  **same way**.
- Ran the paper's five models **5 times each** — first run withdrawn (reduced data), **re-run in progress** (different random starts) to see how much
  results change by luck, not just once.
- Created the public GitHub project and turned on GitHub Pages.
- Read the closest related papers (see "novelty" below).

**[not yet]**
- Choose the gap (options in docs/gap_candidates.md), run the main experiment, build the website, Docker and CI, write the paper.
- Choose the gap and run the main experiment (the part that makes the paper original).
- Write the research paper.

---

## 4. What did we find about the paper? (so far)

**Correction (11 Dec):** our first set of results used a reduced copy of the data (8
columns missing, including `sttl`). We found it ourselves, fixed it, added an automatic
check, and re-ran everything. The numbers below are from the corrected run.

- **Overall accuracy matches the paper** for Decision Tree, Neural Network, XGBoost and
  CatBoost (about 85–87%). We ran each 5 times.
- **Naive Bayes does not match** with the standard setting (56% vs the paper's 73%); it
  gets close only if we drop some features, so the paper must have preprocessed differently.
- **The F1 score does not match** (ours is 2–4 points higher). We do not know why.
- **False alarms:** on the official test set our models raise a false alarm on about 25%
  of normal traffic; the paper reports 7%. The paper's own numbers (accuracy 87%, false
  alarms 7%, misses 12%) cannot all be true on that test set — the arithmetic does not add up.
  We report this carefully as "cannot be reconciled", not as an accusation.
- The paper ran each model **once**; we run each **5 times** and show how much results move.
- The paper **does not give enough detail** to copy it exactly, so where it was silent we
  used standard default settings and wrote them down.
- **Lesson worth telling sir:** a data file that looks the same can be missing columns.

## 5. What is the novelty? (the question sir will ask)

Be honest here. Say it like this:

> "Our contribution is **not a new model**. It is a **careful, honest re-check** of a
> recent paper using repeated runs and a fair test, plus a **focused study of one
> weak point**, and a **working demo** with proper DevOps."

What is new, in plain words:

1. **Repeated runs with confidence ranges.** The paper reports one number per model.
   We report the average over 5 runs and how uncertain it is, so we can say which
   differences are real and which are just luck.
2. **A fair test without cheating.** The dataset has repeated rows. We test with
   repeats removed and similar rows kept on the same side, so the model cannot
   "remember" the answers.
3. **A focused gap study.** The chosen gap is still being decided. The one we have
   narrowed down: *the paper says a feature called `sttl` is the most important.
   Does that conclusion still hold if we remove the related features?* We also
   test it against a "luck check" (removing random features instead).
4. **A working, deployed demo** with automatic testing — most papers have none.

**Say clearly what is NOT new** (this protects you):
- We did **not** discover that this dataset has repeated rows. Other people noticed.
- We did **not** discover the "TTL feature" problem. Another paper (Sarhan et al.)
  reported it first. We only test whether *this paper's specific claim* survives.
- One related paper (Computers & Security 2026) we **could not read** (paywalled),
  so we do not use its numbers.

**Final answer on the gap (the part we chose and tested):**
The paper says one detail of a network connection, called `sttl` (roughly "how many hops it was allowed to travel"), is the most
important clue. We tested two things. (1) Is it really the top clue? **Yes**, in almost every run. (2) Is the detector worse
without it than without three random clues? **Slightly, on the official test (about one percentage point or less); on our fairer
test, not clearly.** So "most used clue" is true, but the detector does not collapse without it, because other clues cover for it.
We wrote this plan down before running it, and we say plainly that someone else (Sarhan et al.) had already noticed that these
features dominate. Our contribution is the careful test of this paper's specific claim, with a luck check.

**What did not get finished (say it before sir asks):** the cloud (Colab) session that held our main runs was reset by Google and
its results were lost, so we re-ran the main test on the laptop with fewer repeats (5-6 instead of 10), the second experiment
about false alarms was not completed, and two of the five models (CatBoost, the neural network) only have a couple of runs.
The paper marks those as exploratory.

---

## 6. What does the project do? (the website)

**[done]** — live at https://se-muhammad-shamoil.github.io/unsw-nb15-replication/ (tested on desktop and phone width, light and dark).

A clean, simple website with smooth, quiet animations (light and dark mode). Four pages:

| Page | What the user sees |
|---|---|
| **Home** | One-line summary, the main result, a few animated number tiles |
| **Try it** | Pick a sample network connection (or edit it). The model says **"normal" or "attack"** with a probability bar, and which details influenced it most. A slider lets you change one value and watch the answer change |
| **Results** | Our table versus the paper's, with charts showing the uncertainty |
| **Method** | How we tested, limits, links to the paper and the code |

Two ways it works:
- **In the browser (default):** a small model runs directly in the page. No server needed, and it works offline.
- **With the server:** the page sends the connection to a small Python (Flask) server
  and shows the server's answer.

How to say it to sir: *"You enter details of a network connection; the website tells you if it looks like an attack and why."*

> Important to say: this is a **research demo**, not a real security product.

---

## 7. Lab 13 — what it asks and how we do it

**Lab 13 asks:** take our project and show it runs locally, then in **Docker**, then
with **Docker Compose**, put it on **GitHub**, and set up **GitHub Actions** to check
it automatically. Write what we did in the paper.

| Lab step | What we do | Status |
|---|---|---|
| Frontend + backend | Angular website + Flask server | **[done]** |
| Connect them | Website sends a request, server replies (tested in the browser: same answer as the in-browser model) | **[done]** |
| Docker | One Dockerfile for the website, one for the server | **[done]** |
| Docker Compose | One file starts both; `docker compose ps` shows both Up, the server "healthy" | **[done]** |
| Git + GitHub | One project, uploaded to GitHub | **[done]** |
| GitHub Actions | On every push: run tests, build both Docker images, then publish the site | **[done]**, run green |
| Report | `docs/lab13_report.md` with the captured outputs | **[done]**; screenshots still to add for the paper |

Extra beyond the lab: the website is published automatically with GitHub Pages after the tests pass **[done]**.

**Be careful what you claim.** The lab itself says a green build only proves **the
images build**. It does **not** prove the model is accurate, or that the project is
"in production". Say exactly that.

---

## 8. How to show sir that it works (demo script)

When everything is built, use this order:

1. **Open the GitHub project** — show the code and the green tick from the automatic checks.
2. **Open the live website** (the GitHub Pages link) — try a "normal" example, then an "attack" example.
3. **Move the slider** — show how the answer changes.
4. **Open the Results page** — show our table versus the paper, and explain "we ran it 5 times".
5. **Show Docker running locally:** in a terminal run `docker compose up --build`,
   then `docker compose ps` (both services "Up"), then open `http://localhost:4200`
   and press the button that calls the server.
6. **Show the Actions tab** — one run with all checks passing.
7. **Show the paper PDF.**

Do a full practice run the night before.

---

## 9. Likely questions from sir, and honest answers

| Question | Short honest answer |
|---|---|
| What is novel? | Careful re-check with repeated runs and a fair test, a focused gap study, and a deployed demo. Not a new model. |
| Why this dataset/paper? | Popular dataset, recent open-access paper with many citations, and not enough detail in it to trust the numbers without checking. |
| Did you reproduce the paper? | Partly. Some numbers matched, some did not. We report both. |
| Why not a new, better model? | The aim is trustworthy evaluation, not chasing a higher score. |
| Is the demo production-ready? | No. It is a research demo. |
| What does CI prove? | That the code tests pass and the Docker images build. Nothing more. |
| What could be wrong? | Details the paper leaves out, one dataset only, one paper we could not read. |

---

## 10. Things to check yourself before showing sir

- [ ] Run the full demo yourself once, start to finish.
- [ ] Re-read the paper's claims against our final tables (numbers change until the last run finishes).
- [ ] Confirm the dataset terms are fine for you (free for academic use; the dataset's five required papers must be cited — they are listed in the plan).
- [ ] Make sure the live website link opens on your phone.
- [ ] Update section 5 ("final answer on the gap") and this file's status marks.
- [ ] Be ready to say what was **not** done (for example, the unreadable paper) — the paper will state it too.


---

## 11. Added at the end: the Live monitor and the second paper

**What it is, in one sentence:** a page that watches a stream of network connections, raises an alert when something
looks like an attack, and shows what the system *would do* and what a person *should check*.

**How it works, simply:**
1. Each connection gets a score (how likely it is an attack).
2. The score becomes a level: normal, watch, alert, or critical.
3. Each level has a list of actions. Some are "done" (but only **recorded**, nothing real is touched): rate-limit the sender,
   start a short packet capture, notify the admin, block the sender for 15 minutes.
   Others are only **suggested** to a person: isolate the machine being attacked, review firewall rules and logins.
4. If one sender triggers several alerts within 10 seconds, the level is raised automatically.

**Is it real traffic?** No. The traffic is **mock**: real rows from the dataset with invented addresses. A script can feed a log
file into the system, but turning real network packets into the numbers the model needs requires an extra tool that we did not
build. Say this clearly. The actions are **simulated on purpose**: it is a research demo, never a real firewall.

**What the second paper found (honest and useful):** every attack burst raised an alert, but the first version also blocked
some innocent computers, because one wrongly flagged connection was enough to trigger a block. We tried a stricter rule
("block only after a second alert") and it blocked far fewer innocent computers, at the cost of waiting about one more connection.
We say clearly that this stricter rule was invented after seeing the problem, so it is an idea to test, not a proven fix.

**How to demo it:**
1. Open the site, click **Live**, press **Start traffic**: connections scroll by, most are green "normal".
2. Press **Simulate an attack**: red rows appear, the right panel shows the actions, blocked addresses appear with a countdown.
3. Switch **Engine** to **Flask server** (after running `./start.sh`): the same thing, but scored by the Python server.

## 12. How to start everything

```bash
./start.sh        # backend on :5000, website on :4200; Ctrl+C stops both
```

Or Docker: `docker compose up --build -d`, then open http://localhost:4200.

## 13. Where the papers are

- `paper/build/paper1.pdf`: the replication and the study of the `sttl` claim.
- `paper/build/paper2.pdf`: the live monitor and its response policy.
- Word and LaTeX versions sit next to the PDFs. Every number in them is produced by a script from the result files.
- Read `docs/FINAL_SUMMARY.md` last: it lists what is verified, what is not, and what to check before the meeting.
