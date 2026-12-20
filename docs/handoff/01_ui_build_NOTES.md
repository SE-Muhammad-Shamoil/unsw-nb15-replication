# Frontend build notes (Flowwatch, Direction C)

Built from `docs/handoff/01_ui_design_DECISION.md` on 2026-12-20. All work is inside `frontend/` (plus one dev-server entry in `.dev/launch.json` and the `build_*.png` screenshots in `docs/handoff/ui_mockups/img/`). Nothing is committed.

## What was built

- **Tokens, fonts, base styles:** `frontend/src/styles/{tokens,base,ui,pages}.css`, imported by `src/styles.css`. Old indigo tokens are gone. IBM Plex Sans 400/500/600 and Mono 400/500 (Latin woff2, OFL licence copied next to them) in `src/assets/fonts/`. `ThemeService` and the `data-theme` attribute are unchanged; the `prefers-color-scheme` fallback is in `tokens.css`.
- **Shell and routes:** `src/app/shell/app-shell.ts` (sidebar, top bar at 760px or less, theme toggle, capture bar, toasts). Routes `/`, `/try`, `/live`, `/prevention`, `/alerts`, `/alerts/:id`, `/results`, `/method`, `/login`, all lazy-loaded, titles like "Live traffic · Flowwatch".
- **Primitives (`src/app/ui/`):** Button (directive), SegmentedControl, Panel, PageHeader, VerdictTag, Tabs, Dialog and SidePanel (both native `<dialog>`), Timeline, Toast, Sparkline, KpiStrip/Kpi, VolumeHistogram, ProbabilityChart, FacetBars, ProbBar, ProbabilityMeter, ContributionBars, TypeDistribution, CodeBlock, RangeField, EmptyState, LineChart, and a `appRoll` directive for the counter roll. Charts are hand-written SVG; no chart library, no UI kit.
- **Try:** real scorer (`core/scoring.ts`), optional server engine (`ServerService`, shown only when not on a hosted build), Summary / Response / curl tabs, 7 sliders (log scale for bytes, rate, duration) and a "Show all 42 features" disclosure.
- **Live:** real `MonitorService`. It gained a `source` (sample, replay, pc), a `flows` list, totals, per-type counts and `setSource()`. Kpi strip, histogram, flagged-flow table (max 12), facets, probability chart, drawer, consent dialog, capture bar with timer, pause and clear, one throttled live region.
- **Overview, Results, Method:** every number comes from `public/data/results.json` (shows "–" when missing). Method has the architecture SVG with step highlighting.
- **Prevention, Alerts, Alert detail, Login:** mock services behind abstract classes (see below). Viewer and signed-out visitors are read only; analysts can confirm, dismiss, approve, undo.
- **Tests:** 31 tests in 11 files (existing `policy`, `scoring`, `app` specs kept; `app.spec.ts` updated for the new shell). New: verdict/band/formatP, buckets, capture copy, flow helpers, presets, mock auth/alerts/prevention, motion, segmented/tabs/facets/JSON highlight.

## Deviations from the spec, and why

1. **Fonts live in `src/assets/fonts/`, not `public/`.** CSS `url()` then gets bundled and hashed, so the `--base-href /unsw-nb15-replication/` build still finds them (checked in the built CSS).
2. **Attack type is not model output.** The shipped model is binary. Sample and Replay show the dataset's *recorded* label as the type (the page says so); a live capture has no label and shows "Not classified" / "Unclear". Facet bars count recorded labels only. On Try the "Attack type" block says the model does not name a type. This changes when the multi-class model lands.
3. **Review band is a constant (0.3 / 0.7)** in `core/verdict.ts` (`DEFAULT_BAND`), because the model returns no `band`. `bandOf()` already prefers a `band` field from a model or server response.
4. **Capture wording follows the source.** With the mock source the bar and consent dialog say "Capture preview, simulated flows (no network traffic is read)", not "Capturing network traffic on this PC", so the page never claims real capture. The spec wording is in `captureCopy()` for `kind: 'agent'`.
5. **Timeline times:** the mockup's invented "+12 ms / +14 ms" steps are not used; each step carries the real flow time.
6. **Try endpoint:** the header and curl use `{server address}/predict` (the route that exists today), not `/api/predict`. Presets come from the recorded golden rows: Normal traffic, Reconnaissance, DoS, Exploits, Fuzzers, plus "Unclear one" (the recorded flow closest to 50%). Contributions are in model units, not the mockup's toy numbers. Contribution bars cover the 7 shown fields.
7. **Replay** loops the 200 recorded golden flows ("row n of 200"), not the full 82,332-row test set.
8. **Sample source** adds a steady ~10% attack flows on top of the existing burst logic so the page has content; default rate is 2 flows/s (was 4).
9. **Prevention "Enforce"** with the mock engine shows "Enforce preview. Nothing is blocked, because the prevention engine is not connected yet", not "Blocks are real". `PreventionApi.connected` flips this when the real engine exists.
10. **Results:** only sections that have data are filled. "Improved against baseline", "Per attack type", "Calibration" and "False alarms against coverage" show an empty state because `results.json` has no such keys yet. The optional shapes (`improved`, `per_type`, `calibration`, `coverage`, and a `retracted` note on rows) are typed in `core/data.service.ts`; the retracted rendering (strikethrough plus "Retracted, see note" tag) is implemented but no row uses it yet. The Overview headline is XGBoost accuracy on the official split.
11. **Removed** `RevealDirective`/`CountUpDirective` (scroll fade-ins are forbidden) and `withViewTransitions()` (it cross-fades whole pages).
12. **Hosted detection** is by hostname (`HOSTED_BUILD` in `core/env.ts`): any host other than localhost/127.0.0.1 counts as hosted, which disables "This PC" and hides the server engine on Try.
13. Toasts sit at the bottom left but start right of the 240px sidebar so they do not cover the user block.
14. The product name "Flowwatch" is used in titles as the spec's working name; the owner has not confirmed it for production.
15. Not a single "100%" is printed: `formatP()` returns `>99%` and `<1%`.

## Mock data to replace later

| What | File | Replace with |
|---|---|---|
| Sign-in (`analyst` / `viewer`, any non-empty password) | `core/auth.ts` (`MockAuth`) | PHP session API (Phase 4) |
| Alerts, status changes, notes | `core/alerts.ts` (`MockAlerts`, seeded generator) | PHP alerts API |
| Incidents, actions, suggestions, enforcement | `core/prevention.ts` (`MockPrevention`) | Prevention engine API (Phase 5) |
| "This PC" flows | `core/capture.ts` (`MockCaptureSource`, `CAPTURE_SOURCE` token) | Capture agent source with `kind: 'agent'` |
| Confirm / Dismiss / Undo on a live flow | `pages/live.ts` (`decide`, `undo`: toast only) | Alerts/prevention API calls |
| Review band | `core/verdict.ts` (`DEFAULT_BAND`) | `band` from the model response |
| Navigation counts (Alerts, Prevention) | `AlertsApi.openCount`, `PreventionApi.waitingCount` | same, from the API |

The abstract classes `AuthApi`, `AlertsApi` and `PreventionApi` are the interfaces; swap the `useFactory` in each `@Injectable` (or provide the real class in `app.config.ts`).

## Verified by running

- `npm run lint` clean; `npx ng test --no-watch` 31 passed; `npx ng build` and `npx ng build --base-href /unsw-nb15-replication/` both succeed with no warnings (initial bundle 350 kB raw, 94 kB transfer).
- Dev server in the built-in browser: all nine routes at 1280px and 375px, light and dark; no horizontal overflow at 375px; no console errors.
- Text contrast scripted over every route in both themes (computed colours against effective background): zero failures below 4.5:1 (3:1 for large text), main content and sidebar.
- Keyboard: source switch (arrow keys move focus, Space/Enter select), consent dialog (focus lands on Cancel, Tab to Start capture, Esc closes), capture start gives the 44px red bar with a ticking timer and Stop. Drawer opens on Enter, Esc closes it. Login shows inline errors, analyst sign-in works, Approve/Undo/Redo toast work on Prevention.
- Hosted mode: opened the dev server through the LAN address; "This PC" is disabled with "This PC needs the local app (docker compose up)."
- Screenshots: `docs/handoff/ui_mockups/img/build_{live,try}_{light,dark,phone}.png` and `build_live_capture.png`. Live screenshots were taken with Pause pressed, so the status reads "Paused".

## Not verified

- **Reduced motion in a real browser.** The pane cannot emulate `prefers-reduced-motion`. Covered by: the global CSS rule in `base.css`, `reducedMotion()` guards in JS (count-up tween, roll, histogram grow, suggestion collapse), and a unit test of `playOnce`. Nobody has watched it with the OS setting on.
- Lighthouse accessibility score (target 95) was not run; no screen reader was used. The drawer and dialogs rely on native `<dialog>` focus handling (tested in Chromium only).
- The server engine on Try and server mode in `MonitorService` were not run against a live Flask or PHP server.
- Firefox and Safari were not tried. The GitHub Pages deployment itself was not run (only the base-href build).
- The prevention TTL bars and "expiring in 5 min" count were seen working for a few minutes, not through a full expiry.
