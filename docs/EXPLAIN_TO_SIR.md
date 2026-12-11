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
- Ran the paper's five models **5 times each** (50 runs in total) (different random starts) to see how much
  results change by luck, not just once.
- Created the public GitHub project and turned on GitHub Pages.
- Read the closest related papers (see "novelty" below).

**[not yet]**
- Extra checks on the Naive Bayes gap, and a table-by-table check of why the F1 scores differ.
- Choose the gap and run the main experiment (the part that makes the paper original).
- Build the website and the server.
- Docker and the automatic checks (Lab 13).
- Write the research paper.

---

## 4. What did we find about the paper? (so far)

Stay careful when saying this: these are **early results**.

- Some of the paper's numbers we **could reproduce**: the overall accuracy of
  Decision Tree, XGBoost and CatBoost came out close to the paper's (around 86–87%).
- Some we **could not reproduce**: the Neural Network came out about 3 points lower,
  and Naive Bayes came out much lower (about 56% vs the paper's 73%).
- The paper's **F1 score** (a second quality measure) did **not** match for the tree
  models: ours is 2–3 points higher. We do not yet know why. One possibility is that
  the paper averages it differently, but that is a guess, not a result.
- On the official test split, all pairs of models differ clearly, **but** that split
  never changes between our 5 runs, so those differences only reflect the models'
  own randomness. This is a weak kind of evidence. The repeated-split test (Protocol B)
  is the stronger one.
- The paper **does not give enough detail** to copy it exactly (no settings, no
  code, and it says two different things about balancing the data). Where it was
  silent we used standard default settings and wrote them down.
- The paper ran each model **once**. We ran each **5 times** and show how much the
  results move.

---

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

**Final answer on the gap:** *[not yet — choose after the quick tests; update this
section then.]*

---

## 6. What does the project do? (the website)

**[not yet built]** — this is the plan. Describe it as "what it will do".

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
| Frontend + backend | Angular website + Flask server | [not yet] |
| Connect them | Website sends a request, server replies | [not yet] |
| Docker | One Dockerfile for the website, one for the server | [not yet] |
| Docker Compose | One file that starts both together | [not yet] |
| Git + GitHub | One project, uploaded to GitHub | **[done]** (public repo created) |
| GitHub Actions | On every push: run tests, build both Docker images | [not yet] |
| Report | Screenshots and results in the paper | [not yet] |

Extra beyond the lab: automatic publishing of the website with GitHub Pages
(**turned on [done]**, publishing workflow not yet written).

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
