# How we work

## Chats (rules set by the user on 2026-12-20)
- **Main chat (the coding assistant, execution assistant) is the hub.** Everything is discussed here first. The main chat opens the other sessions itself (`start_session`) and hands the user a link; the user does not open chats on their own. While a session runs, the main chat waits; when the session finishes it reports back and we continue here.
- **design assistant sessions think and design; they do not wait.** No polling, no babysitting long runs, no watching CI.
- **execution assistant sessions execute and wait.** Anything that has to run and be watched (Colab or long local training runs, CI, Docker builds, deployments, data collection) is run and monitored by execution assistant. Typical split: design assistant writes the program or protocol, a execution assistant session runs it and reports results.

## Waiting costs nothing (rule set 2026-12-21)
Long jobs are started with `scripts/jobrun.py start` and awaited with one background `scripts/jobrun.py wait` task, then the session ends its turn (details: `docs/JOBS.md`). No polling loops, no LLM or external API involved in waiting.

## What deserves design assistant (decide per task)
Use design assistant for work where a wrong decision is expensive or hard to see later:
- experiment and statistics design, decision rules, claims the paper can defend (Paper 1 design)
- the live-capture feature mapping and honesty caveats
- the prevention policy, its safety model and threat model (Paper 2)
- novelty and related-work judgement, paper argument structure
- UI/UX direction and the design system (one-off, taste-heavy)
- debugging that has already defeated a execution assistant attempt
Use execution assistant for everything mechanical or verifiable by running it: implementing a spec, writing tests, CI and Docker plumbing, Ansible, AWS steps, running experiments, generating tables and figures from `results/`, filling templates, refactors, docs upkeep, building pages from a chosen design.
When unsure: execution assistant drafts, and design assistant is brought in only for the specific decision that is blocking.

## Hand-off protocol
1. Main chat writes a self-contained brief in `docs/handoff/NN_topic.md` (template: `docs/handoff/TEMPLATE.md`) after discussing it with the user.
2. Main chat starts the design assistant session with the brief and gives the user the link. The user goes there and talks it through. If the session does not start on design assistant the app may ignore the model request: the user switches the model in that session's picker.
3. The design assistant session ends with a **Decision note** saved as `docs/handoff/NN_topic_DECISION.md`.
4. The main chat reads the note, logs it in `02_DECISIONS.md`, and implements or delegates execution to execution assistant sessions.

## UI decisions
UI directions are produced in an design assistant session (mockups in `docs/handoff/ui_mockups/`). The user picks; the pick is logged in `02_DECISIONS.md`; execution assistant then builds it.

## Paper writing
The instructor's rules are in `04_PAPER_GUIDELINES.md` and apply to every draft.
The assistant does not write paper text on its own. The user gives the instructions for each section (structure, tone, template). The assistant drafts to those instructions; numbers are read from `results/` by script, never typed by hand.

## Rules carried over
- Pre-state a design before running an experiment; record deviations dated, never silently.
- Single-seed results are hypotheses. Report what did not work.
- Commit only when the user asks. Branches: `main`, `develop`, `feature/*`.
- Update `STATUS.md` at the end of every working session.
