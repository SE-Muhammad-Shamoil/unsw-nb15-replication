import { Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { DataService, Preset } from '../core/data.service';
import { HOSTED_BUILD } from '../core/env';
import { FEATURE_HELP, duration, featureLabel, featureReason, int } from '../core/format';
import { reducedMotion } from '../core/motion';
import { PolicyEngine } from '../core/policy';
import { Flow } from '../core/scoring';
import { ServerPrediction, ServerService } from '../core/server.service';
import { Band, VERDICT_HERO, Verdict, bandOf, formatP, verdictOf } from '../core/verdict';
import { ButtonDirective } from '../ui/button';
import { CodeBlock } from '../ui/code-block';
import { Contribution, ContributionBars } from '../ui/contribution-bars';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';
import { ProbabilityMeter } from '../ui/probability-meter';
import { RangeField } from '../ui/range-field';
import { RollDirective } from '../ui/roll';
import { SegmentedControl } from '../ui/segmented';
import { TabDef, Tabs } from '../ui/tabs';

interface FieldDef {
  key: string;
  min: number;
  max: number;
  step?: number;
  log?: boolean;
  format: (v: number) => string;
}

const FIELDS: FieldDef[] = [
  { key: 'dur', min: 0.0001, max: 60, log: true, format: duration },
  { key: 'sbytes', min: 20, max: 1e6, log: true, format: (v) => `${int(Math.round(v))} B` },
  { key: 'dbytes', min: 1, max: 1e6, log: true, format: (v) => `${int(Math.round(v))} B` },
  { key: 'rate', min: 1, max: 200000, log: true, format: (v) => `${int(Math.round(v))} /s` },
  { key: 'sttl', min: 0, max: 255, step: 1, format: (v) => String(Math.round(v)) },
  { key: 'ct_state_ttl', min: 0, max: 6, step: 1, format: (v) => String(Math.round(v)) },
  { key: 'ct_srv_dst', min: 1, max: 60, step: 1, format: (v) => String(Math.round(v)) },
];

interface Shown {
  probability: number;
  band: Band;
  /** Per-feature contribution in model units, all features. */
  contrib: Map<string, number>;
  top: { feature: string; contribution: number }[];
  warnings: string[];
  raw: unknown;
}

const TABS: TabDef[] = [
  { id: 'summary', label: 'Summary' },
  { id: 'response', label: 'Response' },
  { id: 'curl', label: 'curl' },
];

@Component({
  selector: 'app-try',
  imports: [PageHeader, Panel, SegmentedControl, Tabs, RangeField, ProbabilityMeter, ContributionBars, CodeBlock, ButtonDirective, RollDirective],
  template: `
    <app-page-header crumb="Investigate / Try a flow" title="Try a flow" description="Change a field and watch the prediction update. The same scorer runs on the Live page.">
      <code class="endpoint">{{ engine() === 'local' ? 'In-browser model (no server)' : 'POST ' + server.baseUrl() + '/predict' }}</code>
    </app-page-header>

    @if (flow(); as f) {
      <div class="toolbar">
        <span class="fl-label" id="presets-l">Start from</span>
        <app-segmented label="Start from" [options]="presetOptions()" [value]="activePreset()" (changed)="pick($event)" />
        <span class="srcnote">Recorded label: <b>{{ truth() }}</b> (the model never sees it)</span>
        @if (!hosted) {
          <span class="grow"></span>
          <span class="fl-label">Scored by</span>
          <app-segmented label="Scoring engine" [options]="engineOptions" [value]="engine()" (changed)="setEngine($event)" />
        }
      </div>
      @if (engine() === 'server') {
        <div class="toolbar">
          <label class="fl-label" for="srv">Server address</label>
          <input id="srv" class="input" style="max-width: 20rem" [value]="server.baseUrl()" (change)="server.setBase($any($event.target).value)" />
          <button appBtn small type="button" (click)="server.check()">Check</button>
          @if (server.online() === true) { <span class="tag normal">Online</span> }
          @if (server.online() === false) { <span class="tag attack">Not reachable</span> }
        </div>
      }

      <div class="split try">
        <app-panel title="Flow fields">
          <span panelMeta class="muted small meta">{{ FIELDS.length }} of {{ total() }} features shown</span>
          @for (d of FIELDS; track d.key) {
            <app-range-field
              [id]="'f-' + d.key"
              [label]="label(d.key)"
              [help]="help[d.key]"
              [value]="num(f, d.key)"
              [min]="d.min"
              [max]="d.max"
              [step]="d.step ?? 1"
              [log]="!!d.log"
              [format]="d.format"
              (changed)="setNum(d.key, $event)"
            />
          }
          <details class="fld all">
            <summary>Show all {{ total() }} features</summary>
            <div class="fields">
              @for (n of otherNumeric(); track n) {
                <div>
                  <label class="lab" [for]="'a-' + n">{{ n }}</label>
                  <input
                    class="input num"
                    [id]="'a-' + n"
                    type="number"
                    min="0"
                    step="any"
                    inputmode="decimal"
                    [value]="f[n]"
                    [attr.aria-invalid]="invalid()[n] ? 'true' : null"
                    [attr.aria-describedby]="invalid()[n] ? 'e-' + n : null"
                    (input)="setRaw(n, $any($event.target).value)"
                  />
                  @if (invalid()[n]; as msg) { <div class="ferr" [id]="'e-' + n">{{ msg }}</div> }
                </div>
              }
              @for (c of categorical(); track c) {
                <div>
                  <label class="lab" [for]="'a-' + c">{{ c }}</label>
                  <input class="input num" [id]="'a-' + c" [attr.list]="'l-' + c" [value]="f[c]" (input)="setCat(c, $any($event.target).value)" />
                  <datalist [id]="'l-' + c">
                    @for (v of data.model()!.categories[c]; track v) { <option [value]="v"></option> }
                  </datalist>
                </div>
              }
            </div>
          </details>
        </app-panel>

        <app-panel title="Prediction" class="resp">
          <app-tabs panelMeta prefix="try" label="Prediction views" [tabs]="tabs" [(value)]="tab" />
          @if (shown(); as s) {
            @if (tab() === 'summary') {
              <div role="tabpanel" id="try-panel-summary" aria-labelledby="try-tab-summary" class="tabbody">
                <div class="hero" aria-live="polite" aria-atomic="true">
                  <div>
                    <span class="hl">Verdict</span>
                    <span class="verdict" [class]="verdict()" [appRoll]="heroWord()"></span>
                  </div>
                  <div class="hp">
                    <span class="hl">P(attack)</span>
                    <span class="ptext num">{{ pText() }}</span>
                  </div>
                </div>
                <app-probability-meter [p]="s.probability" [band]="s.band" />
                <p class="sentence">{{ sentence() }}</p>
                <div class="facts">
                  <div>
                    <span class="hl">Attack type</span>
                    <span class="atype">{{ verdict() === 'normal' ? 'Not an attack' : 'Not classified' }}</span>
                    <p class="muted small">{{ verdict() === 'normal' ? 'The flow looks normal.' : 'This model scores attack against normal. It does not name a type.' }}</p>
                  </div>
                  <div>
                    <span class="hl">Response</span>
                    <p class="policy">{{ policyText() }}</p>
                  </div>
                </div>
                <div class="pt sub">
                  <h3>Contributions</h3>
                  <span class="grow"></span>
                  <span class="legend"><i class="lg-ok"></i>toward normal<i class="lg-attack"></i>toward attack</span>
                </div>
                <app-contribution-bars [items]="bars()" />
                @for (w of s.warnings; track w) { <p class="muted small" style="margin-top: 8px">{{ w }}</p> }
              </div>
            }
            @if (tab() === 'response') {
              <div role="tabpanel" id="try-panel-response" aria-labelledby="try-tab-response">
                <app-code-block [code]="responseJson()" [header]="engine() === 'local' ? 'In-browser model (no server) · application/json' : '200 OK · application/json'" />
              </div>
            }
            @if (tab() === 'curl') {
              <div role="tabpanel" id="try-panel-curl" aria-labelledby="try-tab-curl">
                <app-code-block [code]="curl()" lang="shell" header="Same request from a terminal" />
              </div>
            }
          } @else {
            <div class="tabbody">
              <p class="muted" role="status">
                @if (serverError(); as e) { {{ e }} } @else if (engine() === 'server') { Asking the server… } @else { Loading the model… }
              </p>
            </div>
          }
        </app-panel>
      </div>
    } @else if (data.failed()) {
      <p class="muted" role="alert">The model could not be loaded. Check your connection and reload.</p>
    } @else {
      <p class="muted" role="status">Loading the model…</p>
    }
  `,
})
export class TryPage {
  protected readonly data = inject(DataService);
  protected readonly server = inject(ServerService);
  protected readonly hosted = inject(HOSTED_BUILD);
  protected readonly FIELDS = FIELDS;
  protected readonly tabs = TABS;
  protected readonly help = FEATURE_HELP;
  protected readonly engineOptions = [
    { value: 'local', label: 'In this browser' },
    { value: 'server', label: 'Server' },
  ];

  protected readonly tab = signal('summary');
  protected readonly flow = signal<Flow | null>(null);
  protected readonly activePreset = signal('');
  protected readonly truth = signal('–');
  protected readonly engine = signal<'local' | 'server'>('local');
  protected readonly invalid = signal<Record<string, string>>({});
  protected readonly serverResult = signal<ServerPrediction | null>(null);
  protected readonly serverError = signal('');
  protected readonly displayP = signal(0);
  private raf = 0;
  private firstTween = true;
  private serverTimer: ReturnType<typeof setTimeout> | null = null;

  protected readonly presetOptions = computed(() => this.data.presets().map((p) => ({ value: p.label, label: p.label })));
  protected readonly total = computed(() => (this.data.model() ? this.data.model()!.numeric.length + this.data.model()!.categorical.length : 0));
  protected readonly otherNumeric = computed(() => this.data.model()?.numeric.filter((n) => !FIELDS.some((f) => f.key === n)) ?? []);
  protected readonly categorical = computed(() => this.data.model()?.categorical ?? []);

  protected readonly shown = computed<Shown | null>(() => {
    const f = this.flow();
    const model = this.data.model();
    if (!f) return null;
    if (this.engine() === 'server') {
      const r = this.serverResult();
      if (!r) return null;
      const band = bandOf(r.band);
      const top = r.top_contributions ?? [];
      return { probability: r.probability, band, contrib: new Map(top.map((t) => [t.feature, t.contribution])), top, warnings: r.warnings ?? [], raw: r };
    }
    if (!model) return null;
    const p = model.predict(f);
    const band = bandOf(null);
    const { contrib } = model.contributions(f);
    const top = model.topContributions(f, 5);
    const warnings = model.unknownCategories(f).map((c) => `The value for ${c} was not seen in training, so it counts as unknown.`);
    return {
      probability: p, band, contrib, top, warnings,
      raw: { engine: 'in-browser', model_version: model.version, probability: +p.toFixed(6), label: p >= 0.5 ? 'Attack' : 'Normal', verdict: verdictOf(p, band), band: [band.low, band.high], top_contributions: top.map((t) => ({ feature: t.feature, contribution: +t.contribution.toFixed(3) })), warnings },
    };
  });

  protected readonly verdict = computed<Verdict>(() => {
    const s = this.shown();
    return s ? verdictOf(s.probability, s.band) : 'normal';
  });
  protected readonly heroWord = computed(() => VERDICT_HERO[this.verdict()]);
  protected readonly pText = computed(() => formatP(this.displayP()));

  protected readonly bars = computed<Contribution[]>(() => {
    const s = this.shown();
    if (!s) return [];
    return FIELDS.map((d) => ({ label: featureLabel(d.key), value: s.contrib.get(d.key) ?? 0 }));
  });

  protected readonly sentence = computed(() => {
    const s = this.shown();
    if (!s) return '';
    const ranked = [...s.contrib.entries()].sort((a, b) => b[1] - a[1]);
    if (!ranked.length) return '';
    const v = this.verdict();
    const up = ranked.slice(0, 2).map(([k]) => featureReason(k, true));
    const down = ranked.slice(-2).reverse().map(([k]) => featureReason(k, false));
    if (v === 'attack') return `Flagged because ${up[0]}${up[1] ? ` and ${up[1]}` : ''}.`;
    if (v === 'normal') return `Looks normal because ${down[0]}${down[1] ? ` and ${down[1]}` : ''}.`;
    return `The signals disagree: ${up[0]}, but ${down[0]}. A person should look at this one.`;
  });

  protected readonly policyText = computed(() => {
    const s = this.shown();
    const spec = this.data.policy();
    const v = this.verdict();
    if (!s) return '';
    if (v === 'normal') return 'Nothing.';
    if (v === 'review') return 'Nothing automatic. Held for an analyst.';
    if (!spec) return 'Would log this source.';
    const level = new PolicyEngine(spec).levelFor(s.probability);
    const auto = spec.actions[level].filter((a) => a.auto).map((a) => a.text.charAt(0).toLowerCase() + a.text.slice(1));
    return `Dry run: ${auto.join('; ') || 'log this source'}. Logged, not enforced.`;
  });

  protected readonly responseJson = computed(() => JSON.stringify(this.shown()?.raw ?? {}, null, 2));
  protected readonly curl = computed(() => {
    const f = this.flow() ?? {};
    return `curl -s -X POST ${this.server.baseUrl()}/predict \\\n  -H 'Content-Type: application/json' \\\n  -d '${JSON.stringify(f)}'`;
  });

  constructor() {
    effect(() => {
      const presets = this.data.presets();
      if (presets.length && !untracked(() => this.flow())) {
        this.pick(presets.find((p) => p.label === 'Unclear one')?.label ?? presets[0].label);
      }
    });
    effect(() => {
      const p = this.shown()?.probability;
      if (p == null) return;
      untracked(() => this.tween(p));
    });
    effect(() => {
      const f = this.flow();
      if (this.engine() !== 'server' || !f) return;
      untracked(() => this.scheduleServer(f));
    });
  }

  protected label = featureLabel;
  protected num = (f: Flow, k: string): number => Number(f[k]);

  protected pick(label: string): void {
    const p: Preset | undefined = this.data.presets().find((x) => x.label === label);
    if (!p) return;
    this.flow.set({ ...p.flow });
    this.activePreset.set(label);
    this.truth.set(p.truth);
    this.invalid.set({});
  }

  protected setNum(key: string, v: number): void {
    this.update(key, v);
  }

  protected setRaw(key: string, raw: string): void {
    const n = Number.parseFloat(raw);
    if (raw.trim() === '' || !Number.isFinite(n) || n < 0) {
      this.invalid.update((i) => ({ ...i, [key]: 'Enter a number, 0 or more.' }));
      return;
    }
    this.invalid.update(({ [key]: _gone, ...rest }) => rest);
    this.update(key, n);
  }

  protected setCat(key: string, v: string): void {
    this.update(key, v);
  }

  private update(key: string, v: number | string): void {
    this.flow.update((f) => ({ ...f!, [key]: v }));
    this.activePreset.set('');
    this.truth.set('Edited by you');
  }

  protected setEngine(v: string): void {
    this.engine.set(v === 'server' ? 'server' : 'local');
    this.serverResult.set(null);
    this.serverError.set('');
    if (v === 'server') this.server.check();
  }

  private scheduleServer(f: Flow): void {
    if (this.serverTimer) clearTimeout(this.serverTimer);
    this.serverTimer = setTimeout(() => {
      this.server.predict(f).subscribe({
        next: (r) => {
          this.serverResult.set(r);
          this.serverError.set('');
        },
        error: () => {
          this.serverResult.set(null);
          this.serverError.set(`Cannot reach the server at ${this.server.baseUrl()}. Start it with ./start.sh, or switch to the in-browser model.`);
        },
      });
    }, 250);
  }

  private tween(target: number): void {
    cancelAnimationFrame(this.raf);
    if (reducedMotion() || this.firstTween) {
      this.firstTween = false;
      this.displayP.set(target);
      return;
    }
    const from = this.displayP();
    const t0 = performance.now();
    const step = (now: number) => {
      const k = Math.min(1, (now - t0) / 260);
      this.displayP.set(from + (target - from) * (1 - Math.pow(1 - k, 3)));
      if (k < 1) this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }
}
