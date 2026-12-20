# Decisions log (append only; newest last)

| Date | Decision | Why |
|---|---|---|
| 2026-12-11 | Dataset UNSW-NB15 official CSVs; base paper Mohale & Obagbuwa 2025 | Course task; replicated 4 of 5 models |
| 2026-12-11 | Phase 1 gap = TTL-feature necessity test | Cheap, honest, but weak as a contribution |
| 2026-12-20 | Expand to a real improvement: multi-class + probability + uncertainty + explanation-guided features (Paper 1) | User wants to "add to and improve" the paper, not audit it |
| 2026-12-20 | Paper 2 = automatic safe prevention + recommended next steps | User request; detection then prevention |
| 2026-12-20 | App has a mock/replay <-> live-capture switch (live = user's own PC only) | User request |
| 2026-12-20 | Folder renamed to match the spec: `backend/` -> `ml-service/`, `php-gateway/` -> `backend-php/`, data -> `dataset/`, course PDFs -> `docs/course/` | Spec layout; compose service names (`backend`, `gateway`) intentionally unchanged until Phase 4 |
| 2026-12-20 | Complex reasoning goes to a separate design assistant chat; results come back here as a short decision note | User workflow (see `03_WORKFLOW.md`) |
| 2026-12-20 | UI is chosen by the user from shown options before building | User request; gates are D1-D3 in the roadmap |
| 2026-12-20 | Prevention defaults to dry-run; real enforcement opt-in and reversible | Safety: never block the user's own network by surprise |

| 2026-12-20 | UI options are produced in the design assistant chat (brief: minimal, pro, animated, flex-worthy, not flashy) | User request |
| 2026-12-20 | Instructor's paper guidelines saved in `04_PAPER_GUIDELINES.md`; DevOps content goes under "System Architecture, DevOps Pipeline and Reproducibility" | Instructor message |
| 2026-12-20 | Main execution assistant chat opens all other sessions itself and stays the hub; design assistant designs and decides, execution assistant runs and waits (Colab, CI, builds); the split is decided per task using the rubric in `03_WORKFLOW.md` | User instruction |
| 2026-12-20 | Hold the build phases until the UI direction is chosen | User instruction |
| 2026-12-20 | **UI = Direction C "Ops product" (v2); product name "Flowwatch"**. Spec: `docs/handoff/01_ui_design_DECISION.md`. Built by a execution assistant session | User confirmed in chat |
| 2026-12-20 | **Paper 1 design approved** (`docs/handoff/02_paper1_design_DECISION.md`): calibrated, abstaining, type-aware detector; 4 iterations + frozen confirmatory run; full data with learning curve; seeds dev 100-102 / confirm 0-9; ~260 fits | User approved |
| 2026-12-21 | **Paper format = IEEE** (IEEEtran / `ieeeaccess` class); AWS account exists (logged in on the user's Firefox) | User instruction |

## Open questions
- Real deadline (stated 2026-12-19 has passed).
- Template: IEEE chosen by the user (2026-12-21); journal scope/fees of IEEE Access still unverified.
- AWS account and budget (free tier t3.micro vs t3.small).
- Which UNSW features can a live flow exporter honestly reproduce? (Phase 3, design assistant.)

## Decisions log, continued (Paper 2; append only)

| Date | Decision | Why |
|---|---|---|
| 2026-12-21 | **Paper 2 design pre-stated**: sections 1 and 3-9 of `docs/handoff/04_prevention_design_DECISION.md` copied verbatim to `docs/design_paper2.md` (rule-based, integer-only seven-level ladder, automatic levels 0-3, analyst levels 4-5, validation gate, block-budget breaker, dry-run default, enforcement only in a Docker lab; learned policy exploratory only). To be committed and tagged by the hub before any development or confirmatory run | Same procedure as Paper 1; build session P2-0 |
| 2026-12-21 | Pilot (P2-4) runs on the current light-model pool and is NON-CONFIRMATORY: numbers never go in a paper and no parameter chosen on it is carried into development | Design note section 15 |
| 2026-12-21 | Recommender rubric `ml-service/model/recommender_rubric.json` written before any recommender run (section 4) | Pre-registration of the quality instrument |
