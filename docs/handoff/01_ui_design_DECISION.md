# UI decision: Direction C, "Ops product" (v2)

Decided by the owner on 2026-12-20, after two rounds of three directions each. This note is the spec the main chat builds from. Where this note and the mockups disagree, follow the note.

**Reference mockups** (standalone HTML; open in a browser):
- `docs/handoff/ui_mockups/dirC_live.html`: Live page. Includes the mode switch, consent dialog, capture bar and flow detail panel.
- `docs/handoff/ui_mockups/dirC_try.html`: Try a flow, with the Summary, Response and curl tabs.
- `docs/handoff/ui_mockups/img/dirC_*.png`: screenshots of both pages in light, dark, Live-on, the detail panel and phone width.
- `docs/handoff/ui_mockups/index.html`: why this direction was chosen and what was rejected.

In the mockups, the data and the Try scorer are simulated. Wire the real services (`monitor.service.ts`, `scoring.ts`, `server.service.ts`, `data.service.ts`).

## 1. The idea in two lines

A monitoring product with its own identity: an ink sidebar, a petrol-blue brand colour, and red, amber and green used only for meaning (attack, review, normal). Familiar to anyone who has used Sentry or Datadog. Every animation explains a change in state; nothing moves for decoration.

## 2. Hard rules (keep the "AI-generated" look out)

The owner rejected round 1 because it looked machine-made. Do not add any of these back:
- No Inter, no indigo or purple accent, no gradients on text or backgrounds, no glassmorphism, no glow.
- No uppercase, letter-spaced, monospaced "eyebrow" labels above headings. Labels are sentence case, 12–12.5px, `--muted`.
- No card wrapped around every element, no cards inside cards, no bento grid of equal tiles, and no row of three identical icon cards.
- No pill-shaped chips everywhere. Status tags are 4px-radius tinted rectangles (`.tag`).
- No pulsing or blinking dots, and no infinite animations. The only "live" signals are the static red capture bar and its elapsed timer.
- No bounce, spring or overshoot easing. Everything uses `--ease: cubic-bezier(.2,0,0,1)` (a decelerating curve).
- No emoji, sparkles or arrow glyphs on every button.
- No slogans. Copy states what is on the page ("Every flow is scored as it arrives. Only attacks and unclear flows are listed.").
- No developer notes in the UI. Sample data is labelled where it appears ("Sample traffic"), nowhere else.
- Never write "100%". Show `>99%` or `<1%`. Never show an accuracy number that does not come from a results file.

## 3. Design tokens

Replace the token block in `frontend/src/styles.css` with these values. `ThemeService` already sets `data-theme` on `<html>`, so keep it. Keep the existing `prefers-color-scheme` fallback by applying the dark block to `:root:not([data-theme=light])` inside `@media (prefers-color-scheme: dark)`.

```css
:root {
  /* type */
  --ui: "IBM Plex Sans", "Noto Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: "IBM Plex Mono", "Source Code Pro", Consolas, Menlo, monospace;
  /* surfaces */
  --bg: #F6F7F9; --panel: #FFFFFF; --panel-2: #F9FAFB; --border: #E1E5EA; --hair: #EDF0F3;
  --text: #16202A; --muted: #5B6672;
  /* sidebar (ink in both themes) */
  --side: #0F1720; --side-2: #18232F; --side-ink: #D5DDE6; --side-muted: #8D9AA8; --side-line: #223040;
  /* brand */
  --brand: #0A6A92; --brand-ink: #FFFFFF; --brand-tint: #E3F1F7;
  /* meaning */
  --atk: #C4302B; --atk-bg: #FDECEB;   /* attack */
  --rev: #8A5A00; --rev-bg: #FFF3D6;   /* needs review */
  --ok:  #187A3E; --ok-bg:  #E6F4EB;   /* normal */
  --norm-bar: #CDD5DE;                 /* normal flows in charts */
  --cap: #A61B1B; --cap-ink: #FFFFFF;  /* live capture bar */
  /* depth, shape, motion */
  --shadow: 0 1px 2px rgb(16 24 40 / 5%), 0 1px 3px rgb(16 24 40 / 6%);
  --shadow-lg: 0 24px 48px -12px rgb(16 24 40 / 22%);
  --r: 8px; --r-sm: 6px; --r-tag: 4px;
  --ease: cubic-bezier(.2, 0, 0, 1);
  --t-fast: 120ms; --t-base: 220ms; --t-slow: 300ms;
  --s-1: 4px; --s-2: 8px; --s-3: 12px; --s-4: 16px; --s-5: 20px; --s-6: 24px; --s-8: 32px; --s-12: 48px;
  color-scheme: light;
}
[data-theme="dark"] {
  --bg: #0B0F14; --panel: #11171E; --panel-2: #141B23; --border: #232D38; --hair: #1A222B;
  --text: #E4E9EF; --muted: #95A1AE;
  --side: #070A0E; --side-2: #121A23; --side-ink: #D5DDE6; --side-muted: #8592A0; --side-line: #18212B;
  --brand: #4CB3E0; --brand-ink: #04121A; --brand-tint: #0E2633;
  --atk: #FF7A70; --atk-bg: #3A1B1A; --rev: #E3B24C; --rev-bg: #35290F; --ok: #5BC88A; --ok-bg: #12301F;
  --norm-bar: #2F3B48; --cap: #A61B1B; --cap-ink: #FFFFFF;
  --shadow: none; --shadow-lg: 0 24px 48px -12px rgb(0 0 0 / 60%);
  color-scheme: dark;
}
```

Every text pair passes WCAG AA (4.5:1) in both themes. This includes `--muted` on `--bg`, `--panel` and `--hair`, every meaning colour on its own `-bg` tint, `--side-muted` on `--side`, and white on `--cap`. Keep them that way: never put `--muted` text on `--border`.

**Type scale.** Body 14px/1.5. Table cells 13.5px and data cells 12.5px mono. Labels 12–12.5px. Panel titles 14px/600. Page title 24px/600 with -0.02em tracking. KPI values 30px/600 sans with tabular figures. Verdict and P(attack) hero 30px/600. Use mono only for times, IPs, ports, byte counts, small numeric columns, code and JSON. Never use it for labels or headings.

**Fonts.** Self-host IBM Plex Sans (400, 500, 600) and IBM Plex Mono (400, 500) as woff2 in `frontend/src/assets/fonts/`, with `font-display: swap`. They are OFL-licensed, so they ship with the app. This keeps the GitHub Pages build working offline with no CDN. Subset to Latin.

**Shape.** Panels have an 8px radius, a 1px `--border` and `--shadow` (none in dark). Buttons and inputs are 6px. Tags are 4px. Table rows are 42px with `--hair` separators. Tables have a `--panel-2` header row with 12px/500 `--muted` labels.

**Layout.** A 240px sidebar plus content with 32px side padding and a maximum width of 1440px. Main grids:
- **Live:** `minmax(0,1fr) 300px`.
- **Try:** `1fr 1.1fr`.

Gaps between panels are 16px.

## 4. Components (Angular standalone, plain CSS, no UI kit)

Put shared primitives in `frontend/src/app/ui/`. Each one is a small standalone component, or a directive where noted.

| Component | Notes |
|---|---|
| `AppShell` | Ink sidebar with the logo mark (an SVG in the mockup: a rounded square in `--brand`, three flow lines and one red dot). Workspace line "UNSW-NB15 testbed". Grouped nav: Overview · Monitor (Live traffic, Alerts [count], Prevention [count]) · Investigate (Try a flow) · Research (Results, Method). User block at the bottom with a theme toggle. At ≤760px it collapses to a top bar with horizontally scrolling nav. |
| `CaptureBar` | Full-width bar in `--cap`, sticky at the top, shown only when capture mode is Live. Text: "**Capturing network traffic on this PC** (wlan0) for **mm:ss**. Metadata only. Nothing leaves this machine." Has a [Stop capture] button. The timer ticks every second. The bar is a static red block: no pulse. |
| `PageHeader` | Breadcrumb (12px muted), H1, one-line description, and right-aligned actions or status. |
| `SegmentedControl` | Rectangular group (8px outer radius) with a sliding thumb that moves to the selected option. Uses `role=radiogroup` with arrow-key support. In Live mode the thumb turns `--cap` and the label white. Also used for presets on Try. |
| `Panel` | Title row (14px/600 plus optional legend, meta or tabs on the right), then the body. |
| `KpiStrip` / `KpiCell` | One panel split into four cells by hairlines. Each cell has a label, a big value, a 28px `Sparkline` and a delta line ("9 in last 30 s"). Attack and review cells use their meaning colour for the value and the line. |
| `Sparkline` | SVG polyline with a 10%-opacity area underneath. Uses `vector-effect: non-scaling-stroke`. |
| `VolumeHistogram` | 30 bars, 3s per bar, stacked attack/review/normal. Has two gridlines, the max value at the top left, and an axis reading −90s, −60s, −30s, now. Hovering a bar highlights it and shows its counts (a native `<title>` is enough; a custom tooltip is optional). Re-buckets every second. |
| `FlowTable` | Columns: Time · Verdict (`VerdictTag`) · Type · Source · Destination:port · P(attack) (`ProbBar` plus %). Newest first, maximum 12 rows on Live. Rows are focusable buttons; Enter opens the detail panel. At ≤760px hide Time, Source and Destination. |
| `VerdictTag` | `Attack` / `Review` / `Normal`: tinted background, coloured text, 12px/600, 4px radius. |
| `ProbBar` | 44px × 4px inline meter in the verdict colour (28px at ≤1360px; hidden on phones). |
| `FacetBars` | Attack-type rows: name, bar, count, share of flagged. Zero rows are muted. Always lists all 9 UNSW-NB15 attack types in a fixed order. |
| `ProbabilityChart` | Last 60 flows as a 5-flow moving average. The review band is shaded `--rev-bg` with dashed edges. Labels 0, 30%, 70% and 100% are drawn on the right. The line is `--brand`. |
| `SidePanel` (drawer) | 480px from the right over a 40% scrim, with a sticky title row ("Flow #80", `Esc` key hint, Close). Esc and scrim click close it, and focus returns to the row. Contents in order: hero (tag, type, P(attack)), a mini meter, a Connection key-value grid, Why (contribution bars), a `Timeline`, then actions (Confirm attack · Dismiss as normal · Undo response). |
| `Timeline` | Vertical list with a 2px `--hair` rail. Each step has a time (mono, muted), a bold title and a muted description. Completed steps have a filled `--brand` dot; a waiting step has a hollow dot. Example steps: Flow observed → Scored by the model → Automatic response → Waiting for an analyst. Reused on Prevention and Alert detail. |
| `ContributionBars` | Diverging bars around a centre line: red pushes toward attack, green toward normal, signed value on the right. Order follows the model's feature order on Try, and sorts by size in the detail panel. |
| `ProbabilityMeter` | 10px track in three zones (`--ok-bg` 0–30, `--rev-bg` 30–70, `--atk-bg` 70–100), a 4px marker with a `--panel` ring, and a mono scale reading 0%, 30%, 70%, 100%. Band edges come from the model output (`band`), not constants. |
| `TypeDistribution` | Top-3 attack types with bars and percentages. |
| `Tabs` | Small segmented tabs in a panel title row (Summary · Response · curl). Uses `role=tablist`. |
| `CodeBlock` | Mono 12.5px on `--panel-2`. JSON highlighting: keys `--brand`, strings `--ok`, numbers `--rev`, true/false/null `--atk`. A header line shows status ("200 OK · application/json"). Has a copy button. |
| `RangeField` | Label, value chip (mono on `--hair`), slider (16px thumb ringed in `--brand`) and a one-line help text. Byte, rate and duration sliders use a log scale. |
| `ConsentDialog` | Native `<dialog>` shown before Live capture starts: what is read, that packet contents are not read, and that nothing leaves the PC. Buttons: [Cancel] and [Start capture] (in `--cap`). |
| `Toast` | Bottom-left, 4s, with an action, e.g. "Rate-limit on 175.45.176.3 undone. Redo". Polite `aria-live`. |
| `Button` | Variants: default (panel plus border plus shadow), primary (`--brand`), danger (`--cap`), ghost. 32px tall (28px small). |
| `EmptyState` | A muted sentence plus one action, e.g. "No flagged flows yet. Normal flows are counted, not listed." |

Charts are hand-written SVG components with no chart library. This keeps the bundle small and the static build simple.

## 5. Pages

Every page starts with `PageHeader` (breadcrumb, title, one line of description, actions).

**Overview (`/`).**
- KPI strip with dataset facts only: 175,341 train flows, 82,332 test flows, 10 classes (9 attack types plus normal), and the headline result loaded from `results.json`. If a value is missing, show "–"; never a hard-coded number.
- Below that, a horizontal pipeline diagram (SVG): Capture → Score → Explain → Respond. Each node has one sentence under it. On first view a single dot travels along the line once (1.2s), then stops.
- Then two entry buttons: Open Live traffic (primary) and Try a flow.
- Then a short "What is new compared with the base paper" list of three items, set as text, not cards.

**Try a flow (`/try`).** Matches `dirC_try.html`.
- Toolbar: "Start from" SegmentedControl with 6 recorded presets, plus "Recorded label: X (the model never sees it)".
- Left panel "Flow fields": RangeFields plus a "Show all 42 features" disclosure.
- Right panel "Prediction" with three tabs:
  - **Summary:** hero (Verdict word in its colour, P(attack) big), ProbabilityMeter, one-sentence reason, then Attack type (TypeDistribution) and Response (what the policy would do, "Dry run" stated), then ContributionBars.
  - **Response:** the raw JSON returned by `POST /api/predict`.
  - **curl:** the same request as a curl command.
- In browser mode (GitHub Pages), the Response tab shows the in-browser scorer's output object and the header says "In-browser model (no server)".

**Live traffic (`/live`).** Matches `dirC_live.html`.
- Actions: status (dot plus "Sample traffic" / "Replaying dataset" / "Capturing"), Pause, Clear.
- Toolbar: Source SegmentedControl with Sample, Replay dataset and This PC, plus a one-line description of the mode.
- Below the toolbar, in order: KpiStrip → VolumeHistogram panel → split of FlowTable (left) and FacetBars plus ProbabilityChart (right). Clicking a row opens the SidePanel.
- **This PC** opens the ConsentDialog, then the CaptureBar. In browser mode (GitHub Pages) **This PC** is disabled with the note "Needs the local app (docker compose up)". Mock and Replay still work there.

**Prevention (`/prevention`).** Not mocked; build it from the same parts.
- Header actions: an Enforcement SegmentedControl with "Dry run" (default) and "Enforce". Enforce needs a confirm dialog and shows an amber strip: "Enforcing. Blocks are real and expire automatically."
- KpiStrip: Active responses · Expiring in 5 min · Suggestions waiting · Undone today.
- Split layout:
  - **Left, Incidents list:** grouped by source address, with VerdictTag, attack type, flow count and last seen.
  - **Right, selected incident:**
    - (a) Timeline of what happened.
    - (b) "Automatic actions" table: Action · Target · Status (Simulated / Active / Expired / Undone) · Time left, with a TTL bar that shrinks in real time · [Undo].
    - (c) "Suggested next steps" rows. Each shows a step, its reason ("3 alerts in 10 s from this source"), a confidence ProbBar with % and [Approve] [Dismiss]. These are rows, not cards.
- Approving moves the row into the actions table. Undo shows a Toast with Redo.

**Alerts (`/alerts`, `/alerts/:id`).**
- **List:** a FlowTable with extra columns: Status (Open / Confirmed / Dismissed) and Assignee. Filters: status segmented control, type facet, time range (15 min, 1 h, 24 h).
- **Detail:** a full page using the SidePanel content, plus an analyst notes box and a status history in the Timeline.
- Viewers see everything but have no action buttons. Analysts can confirm, dismiss and undo.

**Results (`/results`).** Every number comes from the result files, rendered as Panels.
- Baseline vs improved table, with inline bars for deltas and confidence intervals as whiskers.
- Per-attack-type table: precision, recall and F1 bars for each of the 9 types.
- Calibration (reliability) curve as SVG, with the diagonal for reference and ECE in the title row.
- False-alarm vs coverage curve for the review band.
- If a result is withdrawn, show it struck through with a `Review`-style tag "Retracted, see note" (project rule: retract visibly).

**Method (`/method`).**
- Architecture diagram (SVG): Angular → PHP API → Python ML service, capture agent → `/ingest`, plus SQLite and the prevention engine.
- Next to it, a numbered list of 5 short steps. Hovering or focusing a step highlights its part of the diagram.

**Login (`/login`).**
- A 380px panel centred on `--bg`, with the logo mark and "Sign in to Flowwatch". Username, password, [Sign in].
- One muted line explains roles: viewer (read only) and analyst (can confirm and undo).
- No hero art. Errors appear inline under the field.

**Responsive.** Check 1280px and 375px.
- **≤1180px:** splits stack; on Try the Prediction panel goes first; KPIs become 2×2.
- **≤760px:** the sidebar becomes a top bar; the table drops Time, Source and Destination; panel-title meta text hides.

## 6. Motion spec

General rules:
- Use CSS transitions and keyframes, plus Angular's `animate.enter` / `animate.leave` for list rows if available in 22.x (otherwise add and remove a class on insert).
- Use one curve everywhere: `--ease`.
- Respect reduced motion: when `prefers-reduced-motion: reduce` is set, remove every animation and transition, show final states and skip count-ups. `core/motion.ts` already has `reducedMotion()`; reuse it.

| Moment | What it shows | Spec |
|---|---|---|
| Source switch | Which traffic source is active | Thumb slides to the option: transform and width, 220ms |
| Live turns on | That real capture has started | CaptureBar height 0→44px, 240ms. Thumb turns `--cap`. Header status turns red "Capturing". Timer ticks each second. **No loop.** |
| New flagged flow | A new alert arrived, at the top | Row cells slide from −8px and fade in, 260ms. Row background fades from `--brand-tint` to clear over 1.6s |
| Counter changes | Which number moved | Value rolls up 7px and fades in, 260ms |
| Histogram | Traffic just arrived | The current bar grows from 40% height, 240ms, only when a flow arrives (not on the 1s re-bucket) |
| Facet bars | Share of each type changing | Width, 400ms |
| Sparkline and probability chart | Trend | Redrawn each tick, no tween (data moves, the chart does not wobble) |
| Open flow detail | Focus moves to one flow | Panel slides in from the right, 260ms. Scrim fades 240ms. Contribution bars grow from 0 with a 60ms stagger. Timeline steps fade up with a 60ms stagger |
| Slider moved (Try) | Cause and effect | Meter marker `left` 300ms. P(attack) counts to the new value over 260ms (ease-out cubic). Contribution bars 300ms. Verdict colour 200ms; the word rolls in only when the class changes |
| Tab switch | Different view of the same result | Panel fades in, 180ms |
| Consent dialog | Needs a decision | Fade and rise 6px with 0.985 scale, 200ms |
| Approve suggestion (Prevention) | The step became an action | Suggestion row collapses, 200ms. The new action row appears with the 1.6s tint |
| TTL bar (Prevention) | Time left on a block | Linear shrink in real time, updated each second |
| Undo | Reversible | Status changes to Undone, the TTL bar clears, and a Toast slides up 8px, 200ms, staying 4s |
| Overview pipeline | How the system works | One dot travels Capture → Respond once, 1.2s, on first view only |
| Theme toggle | Theme change | Background and text colour transition 200ms |

Do not animate anything else: no scroll-triggered fade-ins of whole sections, no hover lift on panels, no parallax.

## 7. Accessibility checklist

- The mode switch is a `radiogroup` with arrow keys. Tabs use `tablist`/`tab`/`tabpanel`. The drawer is a `dialog` with Esc to close, a focus trap and focus return.
- Flow rows are focusable with an `aria-label` that reads the whole row. New alerts are announced politely through one off-screen live region (throttle to at most 1 announcement per 3 s).
- Colour is never the only signal: every tag has a word, and every chart has a legend or labels.
- Focus ring: 2px `--brand`, 2px offset.

## 8. Implementation order

1. Tokens, self-hosted Plex fonts, base styles in `styles.css`. Remove the old indigo tokens.
2. `AppShell`, `PageHeader` and new routes (`/prevention`, `/alerts`, `/alerts/:id`, `/login`), plus page titles in the form "Live traffic · Flowwatch".
3. Primitives: Button, SegmentedControl, Panel, VerdictTag, Tabs, Dialog, SidePanel, Timeline, Toast.
4. Try a flow: it is the existing scoring path, so it gives a quick visible win. Add the Response and curl tabs.
5. Live: monitor service modes, KpiStrip with Sparklines, VolumeHistogram, FlowTable, FacetBars, ProbabilityChart, SidePanel, CaptureBar and ConsentDialog, plus the browser-mode limits.
6. Prevention console (once the 5.x engine exists, start with mocked incidents behind the same interfaces).
7. Alerts list and detail, plus Login and roles.
8. Overview, Results, Method.
9. Polish pass: 375px and 1280px in both themes, reduced motion, keyboard-only run-through, contrast spot-check, Lighthouse accessibility ≥ 95.

The product name "Flowwatch" is a working name. Confirm it with the owner before changing page titles in the build.
