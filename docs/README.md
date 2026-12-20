# docs/ index

| Start here | |
|---|---|
| `PROGRESS.md` | Phase tracker, open items for the user, dated log. Kept current after every milestone |
| `context/00_PROJECT_BRIEF.md` | What the project is, the new direction, constraints. Paste into any new chat |
| `context/STATUS.md` | Where we are right now and what is next |
| `ROADMAP.md` | The phased plan with decision gates |
| `context/01_SCOPE_REQUIREMENTS.md` | Capstone spec, rubric, current-vs-required gap list |
| `context/02_DECISIONS.md` | Every decision, dated |
| `context/03_WORKFLOW.md` | execution assistant chat vs design assistant chat, hand-off steps, paper-writing rule |
| `context/04_PAPER_GUIDELINES.md` | **Instructor's paper revision rules** and a draft checklist. Read before writing any paper text |
| `handoff/` | Briefs sent to the design assistant chat and the decision notes that came back |

## Phase 1 records (history; folder names in them are the old ones)
`PLAN.md`, `LOG.md`, `replication_spec.md`, `gap_candidates.md`, `gap_design.md`, `literature.md`, `lab13_report.md`, `DOCKER_VIVA.md`, `WALKTHROUGH.md`, `EXPLAIN_TO_SIR.md`, `FINAL_SUMMARY.md`.
Old name -> new name: `backend/` -> `ml-service/`, `php-gateway/` -> `backend-php/`, dataset files in root -> `dataset/`.
Compose service names (Phase 4): `backend` -> `ml` (container `ids-ml`), `gateway` -> `php` (`ids-php`), `frontend` -> `web` (`ids-web`); env `BACKEND_URL` -> `ML_URL`. `DOCKER_VIVA.md` still uses the old names, so read `docker compose ps` output there with that mapping.

`course/` holds the lab manual and the capstone brief (git-ignored).
