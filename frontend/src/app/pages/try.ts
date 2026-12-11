import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, effect, inject, linkedSignal, signal } from '@angular/core';
import { DataService, Preset } from '../core/data.service';
import { FEATURE_HELP, pct } from '../core/format';
import { RevealDirective } from '../core/motion';
import { Contribution, Flow } from '../core/scoring';
import { ServerPrediction, ServerService } from '../core/server.service';

interface Shown {
  probability: number;
  contributions: Contribution[];
  warnings: string[];
}

const W = 360;
const H = 200;
const PAD = 34;

@Component({
  selector: 'app-try',
  imports: [RevealDirective],
  template: `
    <section class="hero">
      <h1 appReveal>Try the detector</h1>
      <p appReveal="1">
        Pick a recorded network connection or edit the numbers. The model says whether it looks normal or like an attack,
        and which details pushed it that way.
      </p>
    </section>

    @if (flow(); as f) {
      <section>
        <h2>1 · Choose a connection</h2>
        <div class="row" role="group" aria-label="Example connections">
          @for (p of data.presets(); track p.label) {
            <button type="button" class="btn" [attr.aria-pressed]="activePreset() === p.label" (click)="pick(p)">
              {{ p.label }}
            </button>
          }
        </div>
        @if (truth()) {
          <p class="small muted">This example was recorded as: {{ truth() }}. The model does not see that label.</p>
        }

        <div class="fields">
          @for (n of mainNumeric; track n) {
            <div>
              <label [for]="'f-' + n">{{ n }} <span>· {{ help[n] }}</span></label>
              <input [id]="'f-' + n" type="number" min="0" step="any" inputmode="decimal"
                [value]="f[n]" (input)="setNum(n, $any($event.target).value)"
                [attr.aria-invalid]="invalid()[n] ? 'true' : null" [attr.aria-describedby]="invalid()[n] ? 'e-' + n : null" />
              @if (invalid()[n]; as msg) { <div class="small" style="color: var(--attack)" [id]="'e-' + n">{{ msg }}</div> }
            </div>
          }
          @for (c of data.model()!.categorical; track c) {
            <div>
              <label [for]="'f-' + c">{{ c }} <span>· {{ help[c] }}</span></label>
              <input [id]="'f-' + c" [attr.list]="'l-' + c" [value]="f[c]" (input)="setCat(c, $any($event.target).value)" />
              <datalist [id]="'l-' + c">
                @for (v of data.model()!.categories[c]; track v) { <option [value]="v"></option> }
              </datalist>
            </div>
          }
        </div>
        <details style="margin-top: var(--s-4)">
          <summary>All {{ data.model()!.numeric.length }} numeric fields</summary>
          <div class="fields">
            @for (n of data.model()!.numeric; track n) {
              <div>
                <label [for]="'a-' + n">{{ n }}</label>
                <input [id]="'a-' + n" type="number" min="0" step="any" inputmode="decimal"
                  [value]="f[n]" (input)="setNum(n, $any($event.target).value)"
                  [attr.aria-invalid]="invalid()[n] ? 'true' : null" />
              </div>
            }
          </div>
        </details>
      </section>

      <section>
        <h2>2 · The answer</h2>
        <div class="row" role="group" aria-label="Engine">
          <button type="button" class="btn" [attr.aria-pressed]="engine() === 'local'" (click)="engine.set('local')">
            In this browser
          </button>
          <button type="button" class="btn" [attr.aria-pressed]="engine() === 'server'" (click)="useServer()">
            Flask server
          </button>
        </div>
        @if (engine() === 'server') {
          <div class="card" style="margin-top: var(--s-4)">
            <label for="srv">Server address</label>
            <div class="row">
              <input id="srv" style="max-width: 22rem" [value]="server.baseUrl()" (change)="server.setBase($any($event.target).value)" />
              <button type="button" class="btn" (click)="server.check()">Check</button>
              @if (server.online() === true) { <span class="pill ok">online</span> }
              @if (server.online() === false) { <span class="pill bad">not reachable</span> }
              <button type="button" class="btn primary" [disabled]="busy()" (click)="analyse()">
                {{ busy() ? 'Asking…' : 'Analyse on server' }}
              </button>
            </div>
            @if (serverError()) { <p class="small" style="color: var(--attack); margin-top: var(--s-3)" role="alert">{{ serverError() }}</p> }
          </div>
        }

        <div class="card" style="margin-top: var(--s-4)" aria-live="polite">
          @if (shown(); as s) {
            <div class="row" style="justify-content: space-between; align-items: flex-end">
              <div class="verdict" [class.attack]="s.probability >= 0.5" [class.normal]="s.probability < 0.5">
                {{ s.probability >= 0.5 ? 'Looks like an attack' : 'Looks normal' }}
              </div>
              <div class="num">{{ pct(s.probability) }} attack probability</div>
            </div>
            <div class="gauge" style="margin-block: var(--s-4)" role="img" [attr.aria-label]="'Attack probability ' + pct(s.probability)">
              <i [class.attack]="s.probability >= 0.5" [style.transform]="'scaleX(' + Math.max(s.probability, 0.004) + ')'"></i>
            </div>
            @for (w of s.warnings; track w) { <p class="small muted">Note: {{ w }}; treated as no match.</p> }
            @if (s.contributions.length) {
              <h3>What pushed it</h3>
              <p class="small muted">Red bars push towards "attack", teal bars towards "normal".</p>
              @for (c of s.contributions; track c.feature) {
                <div class="contrib">
                  <span class="mono">{{ c.feature }}</span>
                  <span class="track" aria-hidden="true">
                    <i [style.left.%]="barLeft(c, s.contributions)" [style.width.%]="barWidth(c, s.contributions)"
                      [style.background]="c.contribution >= 0 ? 'var(--attack)' : 'var(--normal)'"></i>
                  </span>
                  <span class="num">{{ c.contribution >= 0 ? '+' : '−' }}{{ abs(c.contribution).toFixed(2) }}</span>
                </div>
              }
            }
          } @else {
            <p class="muted">{{ engine() === 'server' ? 'Press "Analyse on server".' : 'Loading the model…' }}</p>
          }
        </div>
      </section>

      <section>
        <h2>3 · What if…</h2>
        <p class="muted">Change one detail and keep the rest. This curve is computed in your browser.</p>
        <div class="row">
          <div>
            <label for="wf">Detail to change</label>
            <select id="wf" [value]="feature()" (change)="feature.set($any($event.target).value)">
              @for (o of whatIfOptions; track o) { <option [value]="o">{{ o }} · {{ help[o] }}</option> }
            </select>
          </div>
        </div>
        <div class="card" style="margin-top: var(--s-4)">
          <label for="wfr">{{ feature() }} = <b class="num">{{ shownValue() }}</b></label>
          <input id="wfr" type="range" min="0" max="1" step="0.005" [value]="t()" (input)="t.set(+$any($event.target).value)" />
          <svg class="chart whatif" [attr.viewBox]="'0 0 ' + W + ' ' + H" role="img" [attr.aria-label]="curveLabel()">
            <line class="axis" [attr.x1]="PAD" [attr.x2]="W - PAD" [attr.y1]="H - PAD" [attr.y2]="H - PAD" />
            <line class="grid-line" [attr.x1]="PAD" [attr.x2]="W - PAD" [attr.y1]="PAD + (H - 2 * PAD) / 2" [attr.y2]="PAD + (H - 2 * PAD) / 2" />
            <text [attr.x]="PAD - 6" [attr.y]="PAD + 4" text-anchor="end">100%</text>
            <text [attr.x]="PAD - 6" [attr.y]="PAD + (H - 2 * PAD) / 2 + 4" text-anchor="end">50%</text>
            <text [attr.x]="PAD - 6" [attr.y]="H - PAD + 4" text-anchor="end">0%</text>
            <path class="curve" [attr.d]="path()" />
            <circle class="marker" r="7" [attr.cx]="px(t())" [attr.cy]="py(markerP())" />
          </svg>
          <p class="num" style="margin: 0">Attack probability at this value: <b>{{ pct(markerP()) }}</b></p>
          @if (engine() === 'server') {
            <div class="row" style="margin-top: var(--s-3)">
              <button type="button" class="btn" (click)="probeServer()">Ask the server about this value</button>
              @if (probeAnswer() !== null) { <span class="num">Server: {{ pct(probeAnswer()) }}</span> }
            </div>
          }
        </div>
      </section>
    } @else if (data.failed()) {
      <p class="notice">The model could not be loaded. Check your connection and reload.</p>
    } @else {
      <p class="muted" aria-live="polite">Loading the model…</p>
    }
  `,
})
export class TryPage {
  protected readonly data = inject(DataService);
  protected readonly server = inject(ServerService);
  protected readonly Math = Math;
  protected readonly W = W;
  protected readonly H = H;
  protected readonly PAD = PAD;
  protected readonly pct = pct;
  protected readonly help = FEATURE_HELP;
  protected readonly mainNumeric = ['sttl', 'sbytes', 'dbytes', 'dur', 'rate', 'spkts', 'dpkts'];
  protected readonly whatIfOptions = ['sttl', 'sbytes', 'dbytes', 'spkts', 'dpkts', 'dur'];

  protected readonly engine = signal<'local' | 'server'>('local');
  protected readonly flow = signal<Flow | null>(null);
  protected readonly activePreset = signal('');
  protected readonly invalid = signal<Record<string, string>>({});
  protected readonly serverResult = signal<ServerPrediction | null>(null);
  protected readonly serverError = signal('');
  protected readonly busy = signal(false);
  protected readonly probeAnswer = signal<number | null>(null);
  protected readonly feature = signal('sttl');

  protected readonly truth = computed(() => this.data.presets().find((p) => p.label === this.activePreset())?.truth ?? '');

  protected readonly local = computed<Shown | null>(() => {
    const m = this.data.model();
    const f = this.flow();
    if (!m || !f) return null;
    return {
      probability: m.predict(f),
      contributions: m.topContributions(f, 6),
      warnings: m.unknownCategories(f).map((c) => `unknown ${c} value`),
    };
  });
  protected readonly shown = computed<Shown | null>(() => {
    if (this.engine() === 'local') return this.local();
    const r = this.serverResult();
    return r ? { probability: r.probability, contributions: r.top_contributions ?? [], warnings: r.warnings ?? [] } : null;
  });

  // what-if slider: position 0..1 along the feature's observed range (cubic scale for heavy-tailed features)
  private readonly curve = computed(() => (this.feature() === 'sttl' ? (t: number) => t : (t: number) => t ** 3));
  private readonly range = computed<[number, number]>(() => this.data.model()?.range(this.feature()) ?? [0, 1]);
  protected readonly t = linkedSignal(() => {
    const f = this.flow();
    const [lo, hi] = this.range();
    if (!f || hi <= lo) return 0;
    const u = Math.min(1, Math.max(0, (Number(f[this.feature()]) - lo) / (hi - lo)));
    return this.feature() === 'sttl' ? u : Math.cbrt(u);
  });
  private valueAt = (t: number): number => {
    const [lo, hi] = this.range();
    const v = lo + (hi - lo) * this.curve()(t);
    return this.feature() === 'sttl' ? Math.round(v) : Number(v.toPrecision(4));
  };
  protected readonly shownValue = computed(() => this.valueAt(this.t()).toLocaleString('en-US'));
  private probAt = (t: number): number => {
    const m = this.data.model();
    const f = this.flow();
    return m && f ? m.predict({ ...f, [this.feature()]: this.valueAt(t) }) : 0;
  };
  protected readonly markerP = computed(() => this.probAt(this.t()));
  protected readonly path = computed(() => {
    const pts = Array.from({ length: 41 }, (_, i) => i / 40);
    return pts.map((t, i) => `${i ? 'L' : 'M'}${this.px(t).toFixed(1)} ${this.py(this.probAt(t)).toFixed(1)}`).join(' ');
  });
  protected readonly curveLabel = computed(
    () => `Attack probability as ${this.feature()} changes; currently ${pct(this.markerP())} at ${this.shownValue()}`,
  );
  protected px = (t: number): number => PAD + t * (W - 2 * PAD);
  protected py = (p: number): number => H - PAD - p * (H - 2 * PAD);

  constructor() {
    effect(() => {
      const presets = this.data.presets();
      if (!this.flow() && presets.length && this.data.model()) this.pick(presets[0]);
    });
  }

  protected pick(p: Preset): void {
    this.flow.set({ ...p.flow });
    this.activePreset.set(p.label);
    this.invalid.set({});
    this.serverResult.set(null);
    this.probeAnswer.set(null);
  }

  protected setNum(name: string, raw: string): void {
    const v = Number(raw);
    if (raw.trim() === '' || !Number.isFinite(v) || v < 0) {
      this.invalid.update((e) => ({ ...e, [name]: 'Enter a number that is 0 or more.' }));
      return;
    }
    this.invalid.update(({ [name]: _drop, ...rest }) => rest);
    this.flow.update((f) => ({ ...f, [name]: v }));
    this.activePreset.set('');
  }

  protected setCat(name: string, raw: string): void {
    this.flow.update((f) => ({ ...f, [name]: raw }));
    this.activePreset.set('');
  }

  protected useServer(): void {
    this.engine.set('server');
    this.server.check();
  }

  protected analyse(): void {
    const f = this.flow();
    if (!f) return;
    this.busy.set(true);
    this.serverError.set('');
    this.server.predict(f).subscribe({
      next: (r) => {
        this.serverResult.set(r);
        this.busy.set(false);
      },
      error: (e: HttpErrorResponse) => {
        this.busy.set(false);
        this.serverResult.set(null);
        this.serverError.set(
          e.status === 0
            ? `Cannot reach the server at ${this.server.baseUrl()}. Start it (python backend/app.py) or use the in-browser engine.`
            : (e.error?.error ?? 'The server rejected this request.'),
        );
      },
    });
  }

  protected probeServer(): void {
    const f = this.flow();
    if (!f) return;
    this.server.probe(f, this.feature(), [this.valueAt(this.t())]).subscribe({
      next: (r) => this.probeAnswer.set(r.results[0]?.probability ?? null),
      error: () => this.serverError.set(`Cannot reach the server at ${this.server.baseUrl()}.`),
    });
  }

  protected abs = (x: number): number => Math.abs(x);
  private maxAbs = (cs: Contribution[]): number => Math.max(0.0001, ...cs.map((c) => Math.abs(c.contribution)));
  protected barWidth = (c: Contribution, cs: Contribution[]): number => (Math.abs(c.contribution) / this.maxAbs(cs)) * 50;
  protected barLeft = (c: Contribution, cs: Contribution[]): number =>
    c.contribution >= 0 ? 50 : 50 - this.barWidth(c, cs);
}
