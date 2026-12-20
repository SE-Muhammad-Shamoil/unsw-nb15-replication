# Status (update at the end of every session)

**Last updated:** 2026-12-20

## Done
- Phase 1 work (replication, TTL study, Angular + Flask demo, Docker, thin PHP gateway, GitHub Pages) – see `docs/FINAL_SUMMARY.md`.
- Phase 0 organise: folder renames, `dataset/`, `docs/course/`, context files, roadmap. 23 Python tests pass.

## DevOps plumbing (2026-12-20)
Done: `.env.example`, compose on custom bridge network `ids-net` with env-driven ports and image tags (`vX` + `latest`), ESLint for the frontend (`npm run lint`), PHP project files (Composer, PHPStan level 5, PHPUnit HTTP tests), data dictionary, `develop` branch, four path-filtered workflows (`backend-ci`, `frontend-ci`, `ml-ci`, `integration-e2e` which also gates the Pages deploy). The old combined `ci.yml` was removed.
**Verified locally:** frontend lint, tests (7) and build; pytest (23); `docker compose config`; workflow YAML parses.
**NOT verified:** PHP tooling (no PHP on this machine, Docker daemon was not running), image builds with the new compose, and every workflow on GitHub. First push may need fixes (most likely PHPStan level or a PHPUnit test).

## Not committed yet
All Phase 0 changes are uncommitted in the working tree (renames are staged with `git mv`; `ci.yml` deleted, new workflows added). Review with `git status`, then commit when ready.

## Next step
Paper 1 build plan steps 0-2 (timing probe, pre-stated design file, library + tests, run engine) in a execution assistant session. No real experiment runs until the user has committed the pre-stated design (`docs/design_paper1.md`) and tagged it. Then steps 3-9 per `docs/handoff/02_paper1_design_DECISION.md` §14. Still to open after that: live-capture and prevention design assistant design sessions (briefs 03, 04). Open question for the user: ask Sir about the paper template.

(older) UI direction: user takes `docs/handoff/01_ui_design.md` to a new design assistant chat, picks a direction, and pastes the Decision note back here (save as `docs/handoff/01_ui_design_DECISION.md`). Mockups go in `docs/handoff/ui_mockups/`.

## Design assistant briefs ready (open one chat per brief, paste back the Decision note)
- `docs/handoff/01_ui_design.md` (session already started: `ui-design-design`)
- `docs/handoff/02_paper1_design.md` (Paper 1 experiments)
- `docs/handoff/03_live_capture.md` (live traffic)
- `docs/handoff/04_prevention_design.md` (Paper 2)
- Instructor paper rules: `docs/context/04_PAPER_GUIDELINES.md`

## Known issues / watch-outs
- Stated capstone deadline (2026-12-19) has passed: confirm with the instructor.
- Compose service names are still `backend` / `gateway` (the folders were renamed, the services were not). Rename in Phase 4.
- Old docs (`DOCKER_VIVA.md`, `lab13_report.md`, `LOG.md`, `PLAN.md`) still mention `backend/` and `php-gateway/`; they are dated records of Phase 1. Mapping: `backend/` = `ml-service/`, `php-gateway/` = `backend-php/`.
- CI (`.github/workflows/ci.yml`) was edited for the new path but has not been run on GitHub since the rename.
- Papers 1 and 2 in `paper/` are Phase 1 versions and will be superseded.
