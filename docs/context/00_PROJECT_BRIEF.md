# Project brief (read this first in any new chat)

Owner: Muhammad Shamoil (BSSE Sem VII, DevOps course). Repo root: `/home/shamoil/University/devops/Research Project`.
Dataset: UNSW-NB15 official partition (175,341 train / 82,332 test, 45 columns). Files live in `dataset/`.
Base paper: Mohale & Obagbuwa (2025), Front. Comput. Sci. 7:1520741, "Evaluating ML-based IDS with explainable AI".

## What the instructor asked
Pick dataset -> pick base paper -> replicate it -> find a gap and fill it -> train models -> build a demo website.
The DevOps capstone (see `01_SCOPE_REQUIREMENTS.md`) then turns that into a PHP + Angular + Python system with CI/CD, Docker, AWS EC2, Ansible and a LaTeX journal paper.

## Where we are
Phase 1 (done, 2026-12-11): replication, a small TTL-feature study, Angular + Flask demo, Docker, a thin PHP gateway, GitHub Pages deploy. The "gap" was weak (checking one claim of the paper), so the user wants to expand it.

## The new direction (decided 2026-12-20)
Two papers, one system:

- **Paper 1: Detection.** An improved detector built on the base paper. Adds: attack-TYPE classification (multi-class), probability / confidence per flow, an "uncertain / review" band, explanation-guided feature selection, and a per-alert explanation. Measured against the replicated baselines.
- **Paper 2: Prevention.** An automatic response layer: takes safe, reversible steps on its own and recommends the next steps to the analyst.
- **Live mode.** The app switches between mock/replay traffic and real traffic captured on the user's own PC.

One-line pitch for the instructor: "The paper only says attack or not, with many false alarms. Mine also says what kind of attack, raises fewer false alarms, explains each alert, then reacts safely, shown live on our website."

## Hard constraints
- Stack must be: Angular frontend, PHP backend (Composer, PHPUnit, PHPStan), Python ML service. Both PHP and Python are mandatory parts of the story.
- Do not overclaim. Every number in a paper comes from a result file. Retract visibly if a result changes. (Rule carried over from `docs/PLAN.md`.)
- Live capture: user's own machine only, local mode only, never forwarded off the machine. Prevention defaults to dry-run (log what it would do); real enforcement is opt-in and reversible.
- Data files stay out of git (`*.csv`, `*.parquet`).

## Who does what
- User: makes UI/product decisions, gives paper-writing instructions, does AWS account steps (credentials, key pairs).
- Main chat (execution assistant): the hub. Discusses everything with the user, opens the other sessions, implements, runs and waits.
- Design assistant sessions (opened by the main chat): design and hard decisions only; never wait or poll. Rubric in `03_WORKFLOW.md`.
