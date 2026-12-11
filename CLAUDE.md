# Project rules (read every session)

The full plan is `docs/PLAN.md`. Work through it in order, tick boxes, and add a
dated entry to `docs/LOG.md` after each step. Stop at every **STOP** marker and
ask the user.

- Python: always `.venv/bin/python` (Python 3.12). Shared code lives in `src/ids/`;
  every model must get its data from `ids.data.make_split` — never write a
  separate loader or split.
- GitHub: only account `SE-Muhammad-Shamoil`. Before any push run
  `gh api user --jq .login` and stop if it prints anything else.
- Ask before: creating/publicising the repo, enabling Pages or other repo/cloud
  settings, the first push, downloads > ~100 MB, jobs > ~15 min or > ~2 GB RAM,
  deleting anything. Never type passwords/tokens or accept terms (including
  Colab/Google dialogs) — ask the user to click them.
- Long jobs: start in the background and wait for the notification; never poll.
  Colab: launcher cells run once; check with the separate status cell only.
- Honesty: single-seed results are hypotheses; report mean + 95% CI over ≥ 5
  seeds and paired differences; "not distinguishable" if the CI includes 0;
  report what did not replicate; retract visibly if a result changes.
- No hand-typed numbers in the paper, README or site — generate from `results/`.
- `docs/replication_spec.md` and (later) `docs/gap_design.md` are pre-stated.
  Do not change their defaults after seeing results; add named variants instead.
- Data (`*.csv`, `*.parquet`) and heavy weights stay out of git.
- UI work: follow the design spec in `docs/PLAN.md` §5.5 and run the
  ui-consistency skills (finding-patterns → planning → implementing → verifying).
