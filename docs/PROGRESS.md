# Progress (maintained by the main chat after every milestone)

Last updated: 2026-12-21. Legend: done / running / waiting / todo / blocked-on-user.

## Phase tracker

| Phase | What | State | Notes |
|---|---|---|---|
| 0 | Folder reorganisation, context files, roadmap | done | `docs/context/`, `docs/ROADMAP.md` |
| 1 | UI design (Direction C "Ops product", name Flowwatch) | done | `docs/handoff/01_ui_design_DECISION.md` |
| 1b | Frontend build to the spec | done, unverified bits | Lint, 31 tests, both builds pass. Reduced-motion, Lighthouse, Firefox/Safari, real server run not verified. `docs/handoff/01_ui_build_NOTES.md` |
| 6.1-6.3 | DevOps plumbing: `.env.example`, compose network/tags, 4 split workflows, ESLint, PHP project files, data dictionary, `develop` branch | done, unverified bits | PHP tools, Docker builds and GitHub runs not verified (no PHP here, Docker daemon was off) |
| 2.1 | Paper 1 experiment design (design assistant) | done, approved | `docs/handoff/02_paper1_design_DECISION.md` |
| 2.2 (steps 0-2) | Timing probe, pre-stated design file, library + tests, run engine | done | 56 tests pass; full programme ~2.2 h compute (not 14-16 h). Design committed and tagged `paper1-design-v1` |
| 2.2 (steps 3-5) | Learning curve, dev iterations, freeze gates, `FROZEN.json` | running (session `p1-dev-runs`) | resumable; check `results/paper1/` and `docs/handoff/02_paper1_dev_NOTES.md` |
| 2.2 (steps 6-9) | Confirmatory runs, tables, site export, paper draft | waiting | After FROZEN.json is committed |
| 3.1 | Live capture design (design assistant) | done | `docs/handoff/03_live_capture_DECISION.md`; S0-S3 and unprivileged S7 done (188 tests; prototype model, never cite). S4-S6 running (session `livecap-build-b`). Owner sudo steps: `sudo pacman -S --needed tcpdump nmap`, `sudo lab/netns_up.sh`. Argus not obtainable: V1 uses tshark + formula checks, ships the 21-feature `live_core` |
| 5.1 | Prevention design / Paper 2 (design assistant) | done; build P2-0..4,6 done (290 py + 73 ts tests; TS engine reproduces 106 cases + digests; legacy scenario reproduces Phase 1 numbers). Pilot found a spoof-safety flaw; design assistant decided deviations D1-D9 (appended to `docs/design_paper2.md`, commit d30394e). Implementing: `p2-engine-v11` (engine/recommender, Python+TS) and `p2-sim-v2` (generator/simulator/metrics); then hub runs pilot v2 and tags `paper2-design-v1.1`. Design committed, tag `paper2-design-v1`. P2-5+ waits for those decisions and Paper 1 FROZEN.json | `docs/handoff/04_prevention_design_DECISION.md`; build P2-0..4,6 running (session `p2-build-a`); P2-5, 7+ waiting |
| 4 | PHP backend + compose rename + E2E script | done, verified in Docker | PHPStan 6, 22 PHPUnit, 36 E2E checks pass; GitHub workflows not run. Frontend switch-over done: Php* services, usePhpBackend() mode, Pages build keeps mocks; lint, 39 tests, builds, real-stack run pass (Chromium only) |
| 7 | AWS EC2 + Ansible | prepared, committed | Playbook verified locally (run1 changed=1, run2 changed=0 on ml/php/web). Not verified: anything on AWS. User steps: follow `docs/AWS_RUNBOOK.md` (console clicks: key pair, launch, security group) |
| 8 | Papers 1 and 2 in LaTeX | waiting | Draft to the user's section instructions + `docs/context/04_PAPER_GUIDELINES.md` |
| 9 | Final README, evidence screenshots, viva update | waiting | |
| 10 | Demo video with human-like voice-over (about 1 min per paper, no the assistant desktop on screen) | last step | Plan in `docs/ROADMAP.md` Phase 10 |

## Scope for the deadline (morning of 2026-12-22; set 2026-12-21)
Goal: two publishable, showable papers. Everything that cannot be done honestly by then moves to each paper's "Limitations and Future Work".
- **Paper 1 (core, full design):** dev freeze -> confirmatory runs (~2.2 h compute) -> tables/figures -> site export -> IEEE draft.
- **Paper 2 (core, reduced matrix):** apply the design assistant pilot decisions as dated deviations; run development on Paper 1's frozen predictions; confirmatory on a reduced matrix sized for this laptop (12 cores, 7 GB RAM); IEEE draft. Lab enforcement (P2-7) and extra scenarios move to future work if time runs out.
- **Live capture:** shipped as a working, mock-tested prototype with the safety design; validation shortened to what one day allows (lab runs V1/V2 plus one to three benign sessions today) and reported as a limited pilot; the 3-day benign study, the learned per-user baseline and Arm-L-in-the-paper go to Future Work.
- **AWS:** user does console clicks; Ansible/deploy ready.
- **Papers:** drafted by the hub to the design outlines + instructor rules; the user may override any section by instruction. LaTeX cannot be compiled on this machine (no TeX): compile on Overleaf.
- Waiting uses `scripts/jobrun.py` (zero-token wait), see `docs/JOBS.md`.

## Open items for the user
1. (account done) Create the EC2 key pair and launch the instance when the runbook is ready; or approve me to do it. Nothing else is required of you yet. design assistant design sessions were told to decide themselves, so you do not need to talk to them.
2. (done) Paper format: IEEE.
3. Confirm the real capstone deadline (the brief said 2026-12-19).
4. After the AWS account exists: I prepare Ansible/deploy. Also: Sudo steps for live capture will be listed in `docs/handoff/03_live_build_NOTES.md`.
5. Tell me when to push to GitHub (repo is public; nothing has been pushed since the work started).

## Log (newest first)
- 2026-12-21 (later): **Standing instructions from the owner (do not forget):** (1) AWS: the owner signed in to the built-in browser pane; the hub may do the console steps for the capstone only (budget alarm, key pair, Security Group, one EC2 instance, deploy, screenshots; no extra compute); show instance size and hourly cost and get a yes before launching anything that bills; default region Mumbai (ap-south-1) unless told otherwise; $100 AWS Free Tier credit confirmed. (2) Sudo: the owner will not store a password; instead they run `sudo bash lab/install_sudoers.sh` once in terminal tab `c1` (installs five root-owned wrappers in `/usr/local/lib/ids-lab/` plus `/etc/sudoers.d/ids-lab`; remove with `sudo rm -rf /usr/local/lib/ids-lab /etc/sudoers.d/ids-lab`). After that the hub runs lab steps via `sudo /usr/local/lib/ids-lab/{netns_up.sh,netns_down.sh,ns-run,lab-tcpdump,agent-run}` only, never arbitrary sudo, and never types passwords. If not installed yet, use tab `c1` only when the owner has run `sudo -v` there (the app blocks typing into a tab the owner typed in: open a new tab or ask the owner). (3) Papers are IEEE format; deadline 10:00 on 2026-12-22; drafts follow the approved outlines and `docs/context/04_PAPER_GUIDELINES.md`; owner may override per section. (4) Free tools to wait and wake: see `docs/JOBS.md`; usage rule: above ~85% of the 5-hour limit, queue long jobs and stop token-heavy work. (5) Final deliverable includes the demo video (Phase 10).
- 2026-12-21 02:40 PKT: user signed in to AWS in the built-in browser pane (account console host `132629405518-gyet6m3t...console.aws.amazon.com`, default region ap-southeast-2). Verified read-only: Billing > Credits shows **$100.00 remaining (AWS Free Tier credit), $0 used**; account uses the new AWS Settings/Projects UI (`settings.aws.com`). Do NOT navigate to the generic console host (it forces a re-login): use the account-specific host. AWS clicking is paused at 92% usage (resets 05:30 PKT). Next AWS steps, in order: budget alarm; pick region (suggest ap-south-1 Mumbai for latency, or stay in the default); key pair; Security Group (22 from owner IP, 80, 8080); launch one Ubuntu 24.04 instance using `aws/user-data.sh` AFTER showing the owner size and hourly cost; deploy with `scripts/deploy_ec2.sh`; Ansible run; screenshots per `docs/AWS_RUNBOOK.md`. Terminal tab `c1` is open for sudo lab steps (owner runs `sudo -v` there).
- 2026-12-21 02:20 PKT: usage 88% of the 5-hour limit (resets 05:30 PKT), weekly 37% (Pro plan). Built free tools: `scripts/jobrun.py`, `scripts/autopilot.py` (queue with dependencies, RAM guard, watchdog, timed wake), `scripts/failsafe.sh` (restarts autopilot; tested). Autopilot and failsafe are running as jobs; headless wake (the assistant CLI) is set for 05:35 PKT; Paper 1 confirmatory runs auto-start when FROZEN.json and scripts/p1_confirm_all.sh exist. The wake command itself is NOT yet test-run (would spend usage). Sessions still working: p1-dev-runs, p2-sim-v2 (p2-engine-v11 finishing its checks).
- 2026-12-21: design assistant decided Paper 2 pilot findings (D1-D9: validated-sub-stream blocking, per-host heterogeneity generator, benign-flow-loss safety metric, effective containment, E3 7200 s with 2x2 ablations, recommender evidence table fixed, matrix sized for the laptop). Deadline taken as 10:00 on 2026-12-22. Started `p2-engine-v11` and `p2-sim-v2`.
- 2026-12-21: committed live-capture part B (S4-S6). Added `scripts/jobrun.py` (zero-token job waiting) and told running sessions to use it. Deadline fixed to the morning of 12-22; scope cut recorded above.
- 2026-12-21: committed AWS/Ansible prep and Paper 2 build; tagged `paper2-design-v1`. Pilot (non-confirmatory) found: spoofed-source victims get blocked by rule L3_SLOW; benign false positives i.i.d. per flow; recommender fails its freeze rule on placeholder evidence; confirmatory compute 16-31 CPU-h. design assistant session started to decide. User ran `sudo pacman -S --needed tcpdump nmap` (exit 0).
- 2026-12-21: committed frontend switch-over and live-capture build A. Started `aws-ansible-prep` and `livecap-build-b`. Running now: `p1-dev-runs`, `p2-build-a`, `aws-ansible-prep`, `livecap-build-b`. Paper format fixed to IEEE.
- 2026-12-21: note for later: wire `FEATURE_SETS` (in `src/ids/features_live.py`) into `src/ids/data.py` once `p1-dev-runs` is idle (Addendum L); Pages workflow builds with `--base-href` so mocks are selected.
- 2026-12-21: limit reset; four sessions resumed (`p1-dev-runs` has its 48 learning-curve and 84 dev runs on disk; `p2-build-a`, `livecap-build-a`, `frontend-switch` restarted from scratch). Answers given: Paper 1 dev gates use VAL of dev seeds only; imbalance gate first, then tuning.
- 2026-12-20 (late): all work committed locally in 4 commits on `main` (`develop` aligned, nothing pushed). Four execution assistant sessions started: `p1-dev-runs`, `frontend-switch`, `p2-build-a`, `livecap-build-a`. Their changes are NOT committed; review and commit when each reports. Usage limit hit: resume by reading this file.
- 2026-12-20: Decisions delegated to the main chat. Started in parallel: live-capture design, Paper 2 design (design assistant, deciding on their own), PHP backend build (execution assistant), alongside the Paper 1 prep build.
- 2026-12-20: Paper 1 design approved; execution assistant session started for steps 0-2.
- 2026-12-20: Flowwatch frontend built and independently re-checked (lint, 31 tests, build).
- 2026-12-20: UI direction C chosen; name Flowwatch confirmed.
- 2026-12-20: DevOps plumbing written (4 workflows, compose network, env template, ESLint, PHP project files).
- 2026-12-20: Folder reorganised to the capstone layout (`ml-service/`, `backend-php/`, `dataset/`); 23 Python tests pass.
- 2026-12-20: Workflow rules fixed: main execution assistant chat is the hub; design assistant designs; execution assistant runs and waits.
