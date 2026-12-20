# Progress (maintained by the main chat after every milestone)

Last updated: 2026-12-20 (evening). Legend: done / running / waiting / todo / blocked-on-user.

## Phase tracker

| Phase | What | State | Notes |
|---|---|---|---|
| 0 | Folder reorganisation, context files, roadmap | done | `docs/context/`, `docs/ROADMAP.md` |
| 1 | UI design (Direction C "Ops product", name Flowwatch) | done | `docs/handoff/01_ui_design_DECISION.md` |
| 1b | Frontend build to the spec | done, unverified bits | Lint, 31 tests, both builds pass. Reduced-motion, Lighthouse, Firefox/Safari, real server run not verified. `docs/handoff/01_ui_build_NOTES.md` |
| 6.1-6.3 | DevOps plumbing: `.env.example`, compose network/tags, 4 split workflows, ESLint, PHP project files, data dictionary, `develop` branch | done, unverified bits | PHP tools, Docker builds and GitHub runs not verified (no PHP here, Docker daemon was off) |
| 2.1 | Paper 1 experiment design (design assistant) | done, approved | `docs/handoff/02_paper1_design_DECISION.md` |
| 2.2 (steps 0-2) | Timing probe, pre-stated design file, library + tests, run engine | running | Session `p1-build-prep` |
| 2.2 (steps 3-9) | Learning curve, 4 iterations, confirmatory runs, tables, site export, paper draft | waiting | Starts after the pre-stated design is committed and tagged |
| 3.1 | Live capture design (design assistant) | running | Session `livecap-design-design`; output `docs/handoff/03_live_capture_DECISION.md` |
| 5.1 | Prevention design / Paper 2 (design assistant) | running | Session `prevent-design-design`; output `docs/handoff/04_prevention_design_DECISION.md` |
| 4 | PHP backend (auth, alerts, incidents, predict, ingest) + compose service rename + E2E script | running | Session `php-build`; also tries to get PHP/Docker verification working |
| 7 | AWS EC2 + Ansible | waiting | Runbook and playbooks can be prepared first; **only the AWS account and key pair need the user** |
| 8 | Papers 1 and 2 in LaTeX | waiting | Draft to the user's section instructions + `docs/context/04_PAPER_GUIDELINES.md` |
| 9 | Final README, evidence screenshots, viva update | waiting | |

## Open items for the user
1. Create the AWS account (and a key pair when asked). Nothing else is required of you yet. design assistant design sessions were told to decide themselves, so you do not need to talk to them.
2. Ask Sir whether he mandates a paper template other than IEEE Access.
3. Confirm the real capstone deadline (the brief said 2026-12-19).
4. Tell me when to push to GitHub (repo is public; nothing has been pushed since the work started).

## Log (newest first)
- 2026-12-20: Decisions delegated to the main chat. Started in parallel: live-capture design, Paper 2 design (design assistant, deciding on their own), PHP backend build (execution assistant), alongside the Paper 1 prep build.
- 2026-12-20: Paper 1 design approved; execution assistant session started for steps 0-2.
- 2026-12-20: Flowwatch frontend built and independently re-checked (lint, 31 tests, build).
- 2026-12-20: UI direction C chosen; name Flowwatch confirmed.
- 2026-12-20: DevOps plumbing written (4 workflows, compose network, env template, ESLint, PHP project files).
- 2026-12-20: Folder reorganised to the capstone layout (`ml-service/`, `backend-php/`, `dataset/`); 23 Python tests pass.
- 2026-12-20: Workflow rules fixed: main execution assistant chat is the hub; design assistant designs; execution assistant runs and waits.
