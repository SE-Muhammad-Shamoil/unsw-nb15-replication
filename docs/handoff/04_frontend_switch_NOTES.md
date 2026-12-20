# Frontend switch-over notes (NOT STARTED)

Status: the session hit its usage limit after reading only. No code was changed, nothing was built or run.

Read so far: `docs/handoff/04_php_build_NOTES.md` (API table, CSRF and cookie rules, "Frontend switch-over needs"), and `frontend/src/app/core/` `env.ts`, `auth.ts`, `alerts.ts`, `prevention.ts`, `server.service.ts`, `app.config.ts`.

Findings useful for whoever continues:
- `AuthApi`, `AlertsApi`, `PreventionApi` are abstract classes with `providedIn: 'root'` and `useFactory: () => inject(Mock*)`. The Php* classes need to be provided in `app.config.ts` only when the runtime switch says so.
- `env.ts` only has `HOSTED_BUILD` (decided by hostname). It is a guess, so add an explicit setting, for example `USE_PHP_BACKEND` plus `API_BASE_URL`, set through Angular build configurations (default dev and the compose web image use PHP; the `--base-href /unsw-nb15-replication/` Pages build uses mocks).
- The abstract APIs are synchronous and Signal-based. The Php* classes need polling or refetch plus optimistic updates. `PreventionApi.approve` returns `ResponseAction | null` synchronously, so it must return an optimistic placeholder.
- `ServerService` uses `localStorage` `serverUrl` (default `http://localhost:5000`) with `/predict`, `/ingest`, `/probe`. Point the server engine at `/api/predict`.
- Still to do: all six task items (Php services, interceptor, restore via `/api/auth/me`, 401/429 handling, signed-out empty states, Try/Live wiring, specs, lint/test/build, compose run, screenshots).
