# PHP backend build notes (Phase 4)

Built 2026-12-20 in `backend-php/` plus the Compose, CI and script changes listed at the end. Nothing is committed. The frontend was not touched.

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Runtime | PHP 8.3 (Apache image), no framework. A 100-line router inside `App\Kernel`, PSR-4 autoload through Composer. | Smallest dependency surface; the capstone needs Composer, PHPUnit and PHPStan, not a framework. Composer runs `--no-dev` in a build stage. |
| Layout | `index.php` (3 lines) -> `src/Kernel.php` (rate limit, body limit, CORS, routing, auth checks, proxy). `Controllers.php` holds all handlers. `*Repository`/`PreventionStore` use PDO. `bin/migrate.php` creates schema and demo users. | Everything else stays testable and under PHPStan level 6. |
| Database | SQLite through PDO on the `php-data` Docker volume (`/data/ids.sqlite`), WAL mode. The schema is created idempotently on first use (`PRAGMA user_version`). | No extra container; survives `docker compose down` (not `down -v`). |
| Passwords | `password_hash` (bcrypt default); unknown users are verified against a dummy hash. Failed sign-ins per IP are counted in SQLite: 8 in 5 minutes gives 429 (survives restarts, so a locked-out demo needs 5 minutes or `down -v`). | Brute-force and user-enumeration resistance. |
| Sessions | Native PHP sessions, cookie `ids_session`: HttpOnly, SameSite=Lax (configurable), Secure when `COOKIE_SECURE=1`, no persistent lifetime, 8 h server-side limit, strict mode, ID regenerated at login, read-and-close on reads. | SPA at `localhost:4200` and API at `localhost:8080` are the same site, so Lax cookies work. Hosted on another domain needs `COOKIE_SAMESITE=None` + HTTPS (Secure is forced). |
| CSRF | Session holds a random token, returned by login and `/api/auth/me`. Every state-changing request that relies on the cookie must send it in `X-CSRF-Token`. In addition, a mutating request whose `Origin` header is not in `ALLOWED_ORIGINS` gets 403. | Token cannot be read by another origin; Origin check is a second layer. |
| Roles | `viewer` and `analyst`, stored per user, enforced in `Kernel::authorise` (server side): viewers read alerts/incidents/actions/suggestions; only analysts patch alerts, approve/dismiss, undo/redo, set the mode, and ingest from the browser. | |
| Demo users | Created from `DEMO_VIEWER_PASSWORD` / `DEMO_ANALYST_PASSWORD`. `.env.example` has clearly fake values (`demo-viewer-not-a-secret`, `demo-analyst-not-a-secret`). No password is in code. An empty value skips that user. | |
| Verdict band | `BAND_LOW=0.3`, `BAND_HIGH=0.7` (same as the frontend's `DEFAULT_BAND`): score >= high is `attack`, >= low is `review` (both stored as alerts), below is `normal` (not stored). | Matches `core/verdict.ts`. |
| Attack type | Not model output (the shipped model is binary). `type` is the optional `label` the sender gives (e.g. the dataset's recorded category), otherwise `"Not classified"`. | Consistent with the UI's honesty rule. |
| Prevention | Thin CRUD only: `PreventionStore` (suggestions, actions with TTL, incidents derived from alerts, enforcement mode) behind the `PreventionEngine` interface. `RuleStubEngine` is a placeholder (suggests "Block the source for 15 minutes" once a source has 3 open alerts). Nothing is blocked anywhere; `connected: false` is returned. The real policy from the separate Phase 5 design replaces `RuleStubEngine` and, for enforce mode, adds an enforcement backend. | As instructed. |
| Ingest auth | Analyst session + CSRF, or the header `X-Ingest-Key` equal to `INGEST_API_KEY` (for the capture agent; no session, no CSRF; disabled when the variable is empty). | The agent has no browser session. |
| Old behaviour | `/gateway/health` and pass-through of every non-`/api` path to Flask are unchanged (same logs, request IDs, 1 MB limit, rate limit, 502/504 JSON). | The current frontend keeps working until it is switched over. |
| CORS | Only `ALLOWED_ORIGINS`, with `Access-Control-Allow-Credentials: true` on API answers (and on PHP-made errors such as 429). `/api/*` preflights are answered by PHP (204, not rate-limited). Pass-through preflights still come from Flask (no credentials). | |
| Rate limit | Same per-IP fixed window as before, applied to all routes except OPTIONS and `GET /api/health`. | |
| Names | Compose services `ml`, `php`, `web` (containers `ids-ml`, `ids-php`, `ids-web`); env `ML_URL` (falls back to `BACKEND_URL`). | |
| Static analysis | PHPStan level 6 (was 5), paths `index.php`, `src`, `bin`. | |

## API

Common: JSON in and out. Errors are `{"error": "...", ...}`. Every response has `X-Request-Id`. Roles: **public**, **user** (viewer or analyst), **analyst**. "CSRF" means header `X-CSRF-Token` is required. Field names match the frontend types (`AlertItem`, `ResponseAction`, `Suggestion`, `Incident`, `User`).

| Method and path | Role | Request | Response |
|---|---|---|---|
| `GET /api/health` | public | | `200/503 {status: ok\|degraded, php, database: ok\|down, ml_service: ok\|unreachable, model_version}`. 503 only when the database is down. |
| `POST /api/auth/login` | public (Origin checked) | `{username, password}` | `200 {user: {id, username, name, role, initials}, csrf_token}` + session cookie. `400` bad body, `401 {error}` wrong credentials, `429` too many failures. |
| `POST /api/auth/logout` | public | | `204`, cookie cleared, session destroyed. |
| `GET /api/auth/me` | user | | `200 {user, csrf_token}`, else `401`. |
| `POST /api/predict?engine=light\|heavy` | public | One flow object (flat object of numbers and short strings), or `{flows: [..]}` (max 500) | The ML service's answer unchanged with its status: `{probability, label, engine, warnings, top_contributions}` or `{results: [...]}`. `400` for bad shape or the ML service's `{error, fields}`; `502/504` if ML is down or slow. |
| `POST /api/ingest` | analyst + CSRF, or `X-Ingest-Key` | `{source?, flows: [{flow: {...features}, src?, dst?, port?, time? (ms), label?}]}` (max 100) or a single item at top level | `201 {results: [{probability, verdict: attack\|review\|normal, alert_id\|null}], stored}`. Flagged flows become alerts (with top contributions from the ML service). |
| `GET /api/alerts` | user | query: `status` Open\|Confirmed\|Dismissed, `verdict` attack\|review, `type`, `src`, `q` (src/dst/type contains), `min_p` 0-1, `since` (ms), `limit` (1-200, default 50), `offset` | `200 {alerts: [AlertItem without history], total, limit, offset, open_count}`, newest first. |
| `GET /api/alerts/{id}` | user | | `200 AlertItem {id, time, verdict, type, src, dst, port, proto, service, p, sbytes, dbytes, dur, status, assignee, top: [{feature, contribution}], history: [{time, title, desc}], notes}`, `404`. |
| `PATCH /api/alerts/{id}` | analyst + CSRF | `{status?: Open\|Confirmed\|Dismissed, notes?}` (at least one) | `200` the updated AlertItem. Each change adds a history row ("Marked confirmed", "Notes updated") and sets `assignee`. |
| `GET /api/incidents` | user | | `200 {incidents: [{src, verdict, type, flows, lastSeen, timeline}]}`, derived from non-dismissed alerts grouped by source. |
| `GET /api/actions` | user | | `200 {actions: [{id, src, action, target, status: Simulated\|Active\|Expired\|Undone, startedAt, ttlMs, undone}], enforcement: dry\|enforce, connected: false}`. Status is computed at read time from TTL. |
| `GET /api/suggestions` | user | | `200 {suggestions: [{id, src, step, reason, confidence}]}` (pending only). |
| `POST /api/suggestions/{id}/approve` | analyst + CSRF | | `201` the new action (TTL `ACTION_TTL_SECONDS`, default 900; `Simulated` in dry mode). `404`, `409` if already decided. |
| `POST /api/suggestions/{id}/dismiss` | analyst + CSRF | | `200 {id, status: dismissed}`. |
| `POST /api/actions/{id}/undo` | analyst + CSRF | | `200` the action with `status: Undone`. |
| `POST /api/actions/{id}/redo` | analyst + CSRF | | `200` the action, restarted. (Added because the frontend's `PreventionApi` has `redo`.) |
| `PUT /api/prevention/mode` | analyst + CSRF | `{enforcement: dry\|enforce}` | `200 {enforcement, connected: false}`. Stored only. |
| `GET /gateway/health` | public | | Unchanged legacy health. |
| any other path | public | | Forwarded to Flask unchanged (`/predict`, `/probe`, `/events`, `/ingest`, ...). |

Unknown `/api/...` path: `404`; wrong method: `405` with `Allow`.

## Verified by running (this machine, via Docker; no PHP on the host)

- `composer install` (Composer 2, PHP 8.3 images), `composer.lock` generated.
- `php -l` on every file; PHPStan level 6 on `index.php src bin`: no errors.
- PHPUnit 11: 22 tests, 129 assertions pass (5 old gateway tests, 17 new API tests; the API tests start the real `index.php` on PHP's built-in server with a stub ML service and a fresh SQLite file, so they run without Docker).
- `docker compose up -d --build --wait`: `ids-ml`, `ids-php`, `ids-web` all healthy. PHP container runs as `www-data` (uid 33), healthcheck passes, `/data/ids.sqlite` owned by it.
- `scripts/e2e_api.py --check-login-throttle`: 36 checks pass (401 unauthenticated, cookie flags, predict equals golden probability, ingest -> alerts, viewer 403, CSRF 403, foreign-origin 403, status change and history, suggestion -> approve -> undo, CORS allowed/foreign, logout, login throttle).
- `scripts/gateway_smoke.py --limit 20` after restarting `php` with `GATEWAY_RATE_LIMIT=20`: all pass. `scripts/e2e_api.py --rate-limit 20`: 429 with `Retry-After` and CORS header.
- Database volume kept across a `php` container recreation (the login lockout survived it, which also proved persistence).

## Not verified

- The GitHub Actions workflows themselves were not run (no GitHub here). `integration-e2e.yml` steps use the same commands that were run locally; the final step sleeps 61 s to get a fresh rate-limit window.
- `backend-ci.yml` was only edited (added `pdo_sqlite, sqlite3` extensions); `composer validate --strict` was not run.
- Not tried: `COOKIE_SAMESITE=None` over HTTPS, a browser talking to the API (no frontend change yet), concurrent write load, session cookies behind a reverse proxy.
- `heavy` engine through PHP (no heavy model installed).
- DOCKER_VIVA.md and the root README still describe the old gateway/names; a mapping is in `docs/README.md`. The root README rewrite is a later step.

## Frontend switch-over needs

1. New `PhpAuth`, `PhpAlerts`, `PhpPrevention` classes for the abstract `AuthApi`, `AlertsApi`, `PreventionApi` (provide them in `app.config.ts`); keep the Mock* classes for the hosted GitHub Pages build (no PHP there).
2. API base URL setting (e.g. `http://localhost:8080`), requests with `withCredentials: true` (cookies), and an interceptor that adds `X-CSRF-Token` to POST/PUT/PATCH/DELETE. Get the token from `login` and `GET /api/auth/me` (call `me` at startup to restore the session; `401` means signed out).
3. `AuthApi.login` is async and already throws on failure: map `401` to "The username or password is wrong." and `429` to a wait message. Initials come from the server. `canAct` stays `role === 'analyst'`.
4. Alerts, incidents, actions and suggestions require sign-in (401 otherwise): signed-out visitors can no longer see mock alerts, so Alerts/Prevention pages need a "sign in to view" state. The mocks returned bare arrays; the API wraps lists (`{alerts}`, `{incidents}`, `{actions}`, `{suggestions}`). List alerts have `history: []`; call `GET /api/alerts/{id}` for the detail page. `time` fields are epoch milliseconds like the mocks.
5. `AlertsApi`/`PreventionApi` are synchronous Signal-based; the HTTP versions need polling or refetch after each action (e.g. a 5 s poll while a page is open) and optimistic updates for confirm/dismiss/approve/undo. `setStatus(id, status, by)` -> `PATCH` (the `by` argument is ignored: the server uses the session user).
6. The Live page's Confirm/Dismiss on a flow should call `POST /api/ingest` (to create the alert) then `PATCH`; or ingest flagged flows automatically when signed in as analyst. Try page: switch the server engine URL to `/api/predict`.
7. The Prevention page's `connected` flag: take it from `GET /api/actions` (`connected: false` until the real engine exists), so Enforce keeps the "preview, nothing is blocked" wording.
8. Hosted build (GitHub Pages): keep mocks, since there is no PHP there.

## Files changed

`backend-php/` (new `src/`, `bin/`, `tests/Api/`, `tests/fixtures/`, `composer.lock`, `docker-entrypoint.sh`; rewritten `index.php`, `Dockerfile`, `.dockerignore`, `composer.json`, `phpstan.neon`, `phpunit.xml`), `compose.yaml`, `.env.example`, `.github/workflows/integration-e2e.yml`, `.github/workflows/backend-ci.yml` (extensions), `scripts/gateway_smoke.py` (docstring), `scripts/e2e_api.py` (new), `docs/README.md` (name mapping), this note. A local `.env` was created from `.env.example` for the run (git-ignored).
