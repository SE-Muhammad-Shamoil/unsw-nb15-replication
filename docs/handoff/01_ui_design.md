# Hand-off to design assistant: UI / UX direction for the IDS web app

(Paste `docs/context/00_PROJECT_BRIEF.md` above this when opening the chat. Attach 2-3 screenshots of the current site: Home, Live, Results.)

## The question
Propose 3 distinct UI directions for this app, show each as a visual mockup (HTML/CSS or SVG, light and dark), and help me choose one. Then specify it precisely enough that another model can implement it in Angular without guessing.

## Design brief (from the owner)
- Good UX, **flex-worthy but not flashy**. Minimalistic yet substantial ("buff"): it should look like serious engineering, not a template.
- Easy to understand and use; a non-technical examiner should grasp each page in about 10 seconds.
- Professional and neat. Animated, tasteful: motion explains things (a verdict flipping, an alert arriving, a gauge settling), it never decorates.
- Looks cool. Light and dark themes both first-class.
- Reference feel (examples, not to copy): Linear, Vercel dashboard, Grafana in its calm mode, Stripe docs.

## What the app is
A network intrusion detector (UNSW-NB15 dataset) with a live demo. Tech: Angular 22 frontend, PHP backend, Python ML service.
Audience: the course instructor and examiners watching a 10-minute demo, plus an analyst persona in the story.

## Pages to design
1. **Home**: one-line pitch, what it does, 3-4 headline numbers, entry to the demo.
2. **Try it**: enter or generate one network flow -> verdict (Normal / Attack), **attack type**, **probability**, uncertainty ("needs review" band), **why** (top contributing features as a chart). Sliders let the user edit a field and watch the verdict change.
3. **Live**: stream of flows. **Mode switch: Mock | Replay | Live (real traffic from this PC)**; Live must be unmistakable (banner/indicator). Alert feed, attack-type breakdown, rolling probability, counters, a way to open an alert.
4. **Prevention console** (Paper 2): what the system did automatically (safe, reversible, dry-run by default), **suggested next steps** with reason and confidence, approve / undo, timeline per incident.
5. **Results**: tables and charts from the experiments: baseline vs improved pipeline, per-attack-type results, calibration curve.
6. **Method**: architecture diagram and how it works, short.
7. **Login + Alerts list/detail**: simple analyst session (viewer / analyst roles).

## Constraints
- Angular 22, standalone components, plain CSS (no heavy UI kit unless you argue for it). Existing files: `frontend/src/app/core/theme.service.ts`, `core/motion.ts`, `styles.css`.
- Must respect `prefers-reduced-motion`; accessible contrast (WCAG AA); works at 375 px phone width and 1280 px desktop.
- Charts: lightweight (SVG/canvas, small library or hand-rolled). The static GitHub Pages build must still work offline-capable in browser mode.
- Realistic data only in mockups (use the fields above); no lorem ipsum, no invented accuracy numbers.

## What I need back
1. Three directions, each with: name, 2-line idea, palette (hex tokens for light and dark), type choices, spacing/radius rules, 2 key mockups (Live and Try it), and the motion language (list of animations and their purpose, durations).
2. A recommendation with reasons.
3. After I pick: a **Decision note** containing design tokens (CSS variables), component list, page-by-page layout, animation specs, and an implementation order. Save the mockups as standalone HTML files I can drop into `docs/handoff/ui_mockups/`.
