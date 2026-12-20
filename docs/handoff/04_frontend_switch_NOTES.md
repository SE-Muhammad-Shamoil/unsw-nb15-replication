# Frontend switch-over to the PHP backend (Phase 4b)

Done 2026-12-20/21, all inside `frontend/` (plus these notes and `switch_*.png` screenshots). Nothing is committed. No compose or `.env.example` change was needed.

## How the mode is chosen (explicit, no guessing)

`core/env.ts` `usePhpBackend()`:

1. A build whose `<base href>` is not `/` (the Pages build, `ng build --base-href /unsw-nb15-replication/`) uses **mocks**. This is the rule that makes the plain `--base-href` command work, because the existing workflows do not pass a configuration.
2. Otherwise `environment.usePhpBackend` decides: `src/environments/environment.ts` is `true` (default build, dev server, compose `web` image), `environment.pages.ts` is `false`. `ng build --configuration pages` (new configuration in `angular.json`) therefore also gives mocks.

`apiBaseUrl` (same environment files): empty means "this page's host, port 8080" so `127.0.0.1:4200` talks to `127.0.0.1:8080` and the Lax session cookie stays same-site. Set a full origin to override. It is baked into the build; changing `PHP_PORT` in `.env` needs a matching `apiBaseUrl`.

## What changed

- `core/php/`: `PhpAuth`, `PhpAlerts`, `PhpPrevention`, `SessionStore` + `apiInterceptor` (`withCredentials`, `X-CSRF-Token` on POST/PUT/PATCH/DELETE, 401 clears the session, one de-duplicated toast per 429 / network failure / 403 / 5xx; sign-in and predict errors are shown by their own UI). `app.config.ts` provides them only in PHP mode; otherwise the `Mock*` defaults stay.
- Abstract API shapes: kept. Three additive members: `AuthApi.ready` (session checked at startup via `GET /api/auth/me`), `AlertsApi.requiresSignIn`, `PreventionApi.requiresSignIn` (mocks: `true`/`false` accordingly). `PhpPrevention.connected` is a getter fed by `GET /api/actions`.
- Polling: alerts and prevention refetch every 5 s while signed in (skipped when the tab is hidden); stop on sign-out. Optimistic updates with rollback and refetch for confirm/dismiss/notes, approve/dismiss/undo/redo and the mode switch. `approve()` returns a temporary action (negative id) that is replaced by the server's.
- Pages: Alerts and Prevention show "Sign in to view …" (with a Sign in button) when signed out; the header says "From the server" instead of "Sample traffic"; Alert detail shows "Sign in to view this alert."; the Prevention incident selection now falls back to the first incident (data arrives after construction).
- Try: server engine posts to `POST {api}/api/predict`; the endpoint label and the curl line use `ServerService.predictUrl()`. The address field still exists but is ignored in PHP mode.
- Live: `core/flag-ingest.ts` (`FlagIngest`) sends every flagged flow (attack or review) to `POST /api/ingest` in batches every 2 s, **only** in PHP mode as an analyst. Chosen as the simplest faithful behaviour: alerts appear without extra clicks. Consequence: sample and replay traffic create real alerts in the database while an analyst has Live open. Confirm/Dismiss/Undo inside the Live drawer remain toasts only (the alert id is not known there); use the Alerts page. Viewers and signed-out visitors ingest nothing.
- Shared files touched minimally: `core/monitor.service.ts` (inject `FlagIngest`, one call in `record()`), `core/server.service.ts` (PHP-mode base URL, `/api/health`, `predictUrl()`). `core/capture.ts` untouched.
- Tests: `core/php/php-services.spec.ts` (8 tests, HTTP test double) covering session restore, 401 on `me`, login 401/429 messages, CSRF header and 401 sign-out, alerts load/optimistic/rollback/lazy detail, prevention approve/dismiss/mode. Total 39 tests.

## Verified

- `npm run lint` clean; `ng test --no-watch` 39 pass; `ng build` and `ng build --base-href /unsw-nb15-replication/` build without warnings.
- Real stack (`docker compose up -d --build --wait`, all three healthy), browser at `http://localhost:4200` and PHP at `:8080` (cross-origin, CORS with credentials, preflights 204):
  - signed out: Alerts and Prevention show the sign-in state; wrong password shows "The username or password is wrong."
  - analyst: sign-in, session restored on reload, Live flagged flows ingested (`POST /api/ingest` 201) and appear on Alerts with the nav badge; alert detail loads; Confirm updates status, history and badge; Prevention approve, then Undo, with the counters following.
  - viewer: Prevention shows no Approve/Dismiss/Undo, the read-only note appears.
  - Try, server engine: `POST http://localhost:8080/api/predict` 200 (seen in the PHP log).
  - `python3 scripts/e2e_api.py`: all checks pass (before and after the browser session).
  - Pages build served under `/unsw-nb15-replication/` with no PHP: Alerts shows mock "Sample traffic", zero requests to :8080.
  - Screenshots (headless Chromium, Alerts/Prevention/Login, dark and light, 1280 and 375): `docs/handoff/ui_mockups/img/switch_*.png`.
- Stack stopped with `docker compose down`, the `.env` I created was deleted, Docker Desktop (started by me) was stopped. The `php-data` volume still exists.

## Not verified

- Safari and Firefox; only Chromium. `SameSite=None` over HTTPS (a hosted site on another domain); the Lax cookie only works because page and API share the host.
- 429 toast and the login throttle message in the browser (covered by unit tests and by `e2e_api.py --check-login-throttle` on the API side only).
- Viewer role was checked on Prevention, not on every control of Alert detail. The 5 s polling over a long session and tab hiding were not watched in a real browser for long.
- The Live drawer's Confirm/Dismiss are still mock toasts.
- Contrast and reduced-motion checks from the UI build were not repeated for the new empty states.

## For the PHP API / workflows

- `.github/workflows/integration-e2e.yml` builds the Pages artefact with `--base-href` only; that works with the rule above. If a future Pages workflow builds at base `/`, it must pass `--configuration pages`.
- API suggestions: a `limit` above 200 on `GET /api/alerts` is clamped, so the Alerts page shows the newest 200 only. Sample/replay traffic floods alerts at 2 flows/s; consider a `source` filter or a demo cleanup endpoint. Pass-through preflights (`/probe`, `/monitor/reset`) still come from Flask without credentials; the Try page's probe features, if used in server mode, may need PHP to answer them too. Not tested.
