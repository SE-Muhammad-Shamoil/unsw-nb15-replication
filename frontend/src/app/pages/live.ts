import { Component, OnDestroy, computed, effect, inject, signal, untracked } from '@angular/core';
import { AuthApi } from '../core/auth';
import { bucketize } from '../core/buckets';
import { AgentService, START_COMMAND } from '../core/agent.service';
import { captureCopy } from '../core/capture';
import { DataService } from '../core/data.service';
import { maskAddr } from '../core/addr';
import { HOSTED_BUILD } from '../core/env';
import { FlowGroup, groupFlows, groupTitle, isGroup } from '../core/flow-groups';
import { LiveFlow, typeLabel } from '../core/flow';
import { shiftOf } from '../core/shift';
import { duration, featureLabel, hhmmss, int } from '../core/format';
import { MonitorService, SourceKind } from '../core/monitor.service';
import { ATTACK_TYPES, VERDICT_WORD, formatP } from '../core/verdict';
import { ButtonDirective } from '../ui/button';
import { ContributionBars } from '../ui/contribution-bars';
import { FeatureChips } from '../ui/feature-chips';
import { AgentPanel, LiveStrip, ShiftGauge } from '../ui/live-panels';
import { Dialog } from '../ui/dialog';
import { EmptyState } from '../ui/empty-state';
import { FacetBars } from '../ui/facet-bars';
import { Kpi, KpiStrip } from '../ui/kpi';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';
import { ProbBar } from '../ui/prob-bar';
import { ProbabilityChart } from '../ui/probability-chart';
import { ProbabilityMeter } from '../ui/probability-meter';
import { SegOption, SegmentedControl } from '../ui/segmented';
import { SidePanel } from '../ui/side-panel';
import { Timeline, TimelineStep } from '../ui/timeline';
import { ToastService } from '../ui/toast';
import { VerdictTag } from '../ui/verdict-tag';
import { VolumeHistogram } from '../ui/volume-histogram';

const MAX_ROWS = 12;

@Component({
  selector: 'app-live',
  imports: [
    PageHeader, Panel, SegmentedControl, KpiStrip, Kpi, VolumeHistogram, VerdictTag, ProbBar, FacetBars, ProbabilityChart, ProbabilityMeter,
    SidePanel, Dialog, Timeline, ContributionBars, EmptyState, ButtonDirective, FeatureChips, AgentPanel, LiveStrip, ShiftGauge,
  ],
  template: `
    <app-page-header crumb="Monitor / Live traffic" title="Live traffic" description="Every flow is scored as it arrives. Only attacks and unclear flows are listed.">
      <span class="status" [class]="statusClass()"><i aria-hidden="true"></i><span>{{ statusText() }}</span></span>
      <button appBtn type="button" [attr.aria-pressed]="paused()" (click)="togglePause()">{{ paused() ? 'Resume' : 'Pause' }}</button>
      <button appBtn type="button" (click)="monitor.reset()">Clear</button>
    </app-page-header>

    <div class="toolbar">
      <span class="fl-label" id="src-l">Source</span>
      <app-segmented label="Source" [options]="sourceOptions()" [value]="monitor.source()" (changed)="chooseSource($event)" />
      <span class="srcnote">{{ sourceNote() }}@if (hosted) { <span> Live capture runs only in the local app.</span> }</span>
      @if (monitor.source() === 'pc') {
        <label class="addr-toggle"><input type="checkbox" [checked]="fullAddr()" (change)="fullAddr.set(!fullAddr())" /> Show full addresses</label>
      } @else if (agentSeen() && !hosted) {
        <span class="srcnote">A capture agent is running on this computer. Choose This PC to capture.</span>
      }
    </div>
    @if (monitor.usingAgent()) { <app-live-strip [service]="agent.source.service()" /> }
    @if (monitor.source() === 'pc' && !hosted) {
      <app-panel title="Capture agent">
        <app-agent-panel [status]="agent.source.status()" [service]="agent.source.service()" [pullError]="agent.source.pullError()" (copied)="copyCmd($event)" />
      </app-panel>
    }
    @if (monitor.error(); as e) { <p class="ferr" role="alert" style="margin: 0 0 12px">{{ e }}</p> }

    <app-kpi-strip>
      <app-kpi label="Flows scored" [value]="fmt(totals().flows)" [series]="series().flows" [delta]="delta(series().flows)" />
      <app-kpi [label]="observe() ? 'Flagged as attack' : 'Attacks'" tone="attack" [value]="fmt(totals().attacks)" [series]="series().attacks" [delta]="delta(series().attacks)">
        @if (monitor.usingAgent()) { <span class="kd">{{ monitor.lowReliability().attack }} of low reliability</span> }
      </app-kpi>
      <app-kpi label="Needs review" tone="review" [value]="fmt(totals().review)" [series]="series().review" [delta]="delta(series().review)">
        @if (monitor.usingAgent()) { <span class="kd">{{ monitor.lowReliability().review }} of low reliability</span> }
      </app-kpi>
      <app-kpi [label]="observe() ? 'Responses' : 'Responses (dry run)'" [value]="observe() ? '–' : fmt(totals().responses)">
        <span class="kd">Attack share <b class="num">{{ share() }}</b></span>
        <span class="kd">{{ observe() ? 'Observe-only: nothing is raised or enforced.' : 'Nothing enforced. Every action can be undone.' }}</span>
      </app-kpi>
    </app-kpi-strip>

    <app-panel title="Flow volume">
      <span panelLead class="legend"><i class="lg-attack"></i>Attack<i class="lg-review"></i>Review<i class="lg-normal"></i>Normal</span>
      <span panelMeta class="muted small meta">3 s per bar · hover a bar for counts</span>
      <app-volume-histogram [buckets]="buckets()" [pulse]="totals().flows" />
    </app-panel>

    <div class="split">
      <app-panel title="Flagged flows">
        <span panelMeta class="muted small count">newest first · press Enter on a row to investigate</span>
        <div class="tscroll">
          <table class="flows">
            <thead>
              <tr>
                <th class="c-time" scope="col">Time</th>
                <th scope="col">Verdict</th>
                <th scope="col">Type</th>
                <th class="c-src" scope="col">Source</th>
                <th class="c-dst" scope="col">Destination</th>
                <th class="c-p" scope="col">P(attack)</th>
              </tr>
            </thead>
            <tbody>
              @for (it of items(); track key(it)) {
                @if (asGroup(it); as g) {
                  <tr class="row grp">
                    <td class="c-time num">{{ time(g) }}</td>
                    <td><app-verdict-tag [verdict]="g.verdict" /></td>
                    <td class="c-type" colspan="2">
                      <button class="grpbtn" type="button" [attr.aria-expanded]="isOpen(g)" (click)="toggle(g)">{{ isOpen(g) ? '▾' : '▸' }} {{ gtitle(g) }}</button>
                      @if (g.lowReliability) { <span class="lowlead">{{ g.lowReliability }} of {{ g.count }} low reliability</span> }
                    </td>
                    <td class="c-dst num"></td>
                    <td class="c-p num"><app-prob-bar [p]="g.pMax" [verdict]="g.verdict" />{{ formatP(g.pMax) }}</td>
                  </tr>
                  @if (isOpen(g)) {
                    @for (f of g.flows.slice(0, 30); track f.id) {
                      <tr class="row sub" (click)="open(f, $event)">
                        <td class="c-time num">{{ time(f) }}</td>
                        <td><button class="rowbtn" type="button" [attr.aria-label]="rowLabel(f)" (click)="open(f, $event)"><app-verdict-tag [verdict]="f.verdict" [outlined]="low(f)" /></button></td>
                        <td class="c-type">{{ type(f) }}</td>
                        <td class="c-src num">{{ addr(f.src) }}</td>
                        <td class="c-dst num">{{ addr(f.dst) }}:{{ f.port }}</td>
                        <td class="c-p num">{{ formatP(f.p) }}</td>
                      </tr>
                    }
                    @if (g.count > 30) { <tr class="sub"><td colspan="6">and {{ g.count - 30 }} more flows in this group</td></tr> }
                  }
                } @else if (asFlow(it); as f) {
                <tr class="row" [class.new]="f.time > clock() - 1500" [attr.aria-selected]="detail()?.id === f.id ? 'true' : null" (click)="open(f, $event)">
                  <td class="c-time num">{{ time(f) }}</td>
                  <td>
                    <button class="rowbtn" type="button" [attr.aria-label]="rowLabel(f)" (click)="open(f, $event)"><app-verdict-tag [verdict]="f.verdict" [outlined]="low(f)" /></button>
                  </td>
                  <td class="c-type">{{ type(f) }}@if (low(f)) { <span class="lowlead">Low reliability</span> }</td>
                  <td class="c-src num">{{ addr(f.src) }}</td>
                  <td class="c-dst num">{{ addr(f.dst) }}:{{ f.port }}</td>
                  <td class="c-p num"><app-prob-bar [p]="f.p" [verdict]="f.verdict" />{{ formatP(f.p) }}</td>
                </tr>
                }
              } @empty {
                <tr class="empty-row">
                  <td colspan="6">
                    <app-empty text="No flagged flows yet. Normal flows are counted, not listed.">
                      @if (paused()) { <button appBtn small type="button" (click)="togglePause()">Resume</button> }
                    </app-empty>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </app-panel>

      <aside class="facets" aria-label="Breakdown">
        <app-panel title="Attack type">
          <span panelMeta class="muted small meta">share of flagged</span>
          <app-facet-bars [types]="types" [counts]="monitor.byType()" />
          @if (monitor.source() === 'pc') { <p class="muted small cap-note">A live capture has no recorded labels. {{ monitor.usingAgent() ? 'The current model is binary: it does not name attack types.' : 'Flows are not typed.' }}</p> }
        </app-panel>
        @if (monitor.usingAgent()) {
          <app-panel title="Shift from training data">
            <app-shift-gauge [r]="shift()" />
          </app-panel>
        }
        <app-panel title="Attack probability">
          <span panelMeta class="pill-count num">{{ mean() }}</span>
          <app-probability-chart [values]="probs()" [band]="monitor.band()" />
          <p class="muted small cap-note">Mean of the last 20 flows. Shaded band: needs review.</p>
        </app-panel>
      </aside>
    </div>

    <div class="sr-only" aria-live="polite" aria-atomic="true">{{ announce() }}</div>

    <app-side-panel [open]="detail() !== null" [title]="'Flow #' + (detail()?.id ?? '')" (closed)="close()">
      @if (detail(); as f) {
        <div class="dhero">
          <app-verdict-tag [verdict]="f.verdict" [big]="true" [outlined]="low(f)" />
          <span class="dtype">{{ type(f) }}</span>
          <span class="dp num">{{ formatP(f.p, 1) }}<small>P(attack)</small></span>
        </div>
        <div style="margin-top: 14px"><app-probability-meter [p]="f.p" [band]="monitor.band()" /></div>
        <h3 class="dsec">Connection</h3>
        <dl class="kv2">
          <div><dt>Source</dt><dd class="num">{{ addr(f.src) }}</dd></div>
          <div><dt>Destination</dt><dd class="num">{{ addr(f.dst) }}:{{ f.port }}</dd></div>
          <div><dt>Protocol</dt><dd>{{ f.proto.toUpperCase() }}{{ f.service !== '-' ? ', ' + f.service : '' }}</dd></div>
          @if (f.live; as l) { <div><dt>Direction</dt><dd>{{ l.direction }}, ended by {{ l.endReason }}</dd></div> }
          <div><dt>Duration</dt><dd class="num">{{ dur(f.dur) }}</dd></div>
          <div><dt>Bytes sent</dt><dd class="num">{{ fmt(f.sbytes) }}</dd></div>
          <div><dt>Bytes returned</dt><dd class="num">{{ fmt(f.dbytes) }}</dd></div>
          @if (f.row) { <div><dt>Sample row</dt><dd class="num">{{ f.row }} of {{ data.golden().length }}</dd></div> }
        </dl>
        @if (f.live; as l) {
          <h3 class="dsec">Reliability</h3>
          <p class="note-line"><b>{{ l.reliability === 'low' ? 'Low reliability' : 'Normal reliability' }}</b>{{ reliabilityWhy(f) }}</p>
        }
        <h3 class="dsec">Why the model scored it this way</h3>
        <app-contribution-bars [items]="why(f)" [stagger]="true" />
        @if (f.live; as l) {
          <h3 class="dsec">Feature values</h3>
          <app-feature-chips [features]="l.features" [tiers]="l.tiers" />
        }
        <h3 class="dsec">Timeline</h3>
        <app-timeline [steps]="steps(f)" [stagger]="true" />
        <div class="dactions">
          @if (auth.canAct()) {
            <button appBtn="primary" type="button" (click)="decide(f, 'confirmed as an attack')">Confirm attack</button>
            <button appBtn type="button" (click)="decide(f, 'dismissed as normal')">Dismiss as normal</button>
            @if (f.verdict === 'attack') { <button appBtn="ghost" type="button" (click)="undo(f)">Undo response</button> }
          } @else {
            <p class="note-line">Sign in as an analyst to confirm, dismiss or undo.</p>
          }
        </div>
      }
    </app-side-panel>

    <app-dialog [open]="consent()" [title]="copy().consentTitle" id="consent" (closed)="consent.set(false)">
      @for (line of copy().consent; track line) { <p>{{ line }}</p> }
      @if (copy().status !== 'Capturing') {
        <p>To capture real traffic instead, start the agent in a terminal: <code>{{ startCommand }}</code></p>
      }
      @if (consentError(); as e) { <p class="ferr" role="alert">{{ e }}</p> }
      <ng-container dialogActions>
        <button appBtn type="button" (click)="consent.set(false)">Cancel</button>
        <button appBtn="danger" type="button" [disabled]="starting()" (click)="startCapture()">{{ copy().status === 'Capturing' ? 'Start capture' : 'Start preview' }}</button>
      </ng-container>
    </app-dialog>
  `,
})
export class LivePage implements OnDestroy {
  protected readonly monitor = inject(MonitorService);
  protected readonly data = inject(DataService);
  protected readonly auth = inject(AuthApi);
  private readonly toast = inject(ToastService);
  protected readonly hosted = inject(HOSTED_BUILD);
  protected readonly agent = inject(AgentService);
  protected readonly startCommand = START_COMMAND;
  protected readonly fullAddr = signal(false);
  protected readonly consentError = signal('');
  protected readonly starting = signal(false);
  private readonly expanded = signal<Set<string>>(new Set());
  private readonly release = this.agent.watch();
  protected readonly types = ATTACK_TYPES;
  protected readonly formatP = formatP;
  protected readonly fmt = int;
  protected readonly dur = duration;

  protected readonly clock = signal(Date.now());
  protected readonly paused = signal(false);
  protected readonly consent = signal(false);
  protected readonly detail = signal<LiveFlow | null>(null);
  protected readonly announce = signal('');
  private lastAnnounce = 0;
  private lastSeen = 0;
  private readonly timer = setInterval(() => this.clock.set(Date.now()), 1000);

  protected readonly copy = computed(() => captureCopy(this.monitor.captureSource()));
  protected readonly totals = this.monitor.totals;
  protected readonly sourceOptions = computed<SegOption[]>(() => [
    { value: 'sample', label: 'Sample' },
    { value: 'replay', label: 'Replay dataset' },
    { value: 'pc', label: 'This PC', disabled: this.hosted, tone: 'cap' },
  ]);

  protected readonly statusClass = computed(() => {
    if (this.paused()) return 'paused';
    return this.monitor.source() === 'pc' ? 'live' : this.monitor.source() === 'replay' ? 'replay' : '';
  });
  protected readonly statusText = computed(() => {
    if (this.paused()) return 'Paused';
    const s = this.monitor.source();
    return s === 'pc' ? this.copy().status : s === 'replay' ? 'Replaying dataset' : 'Sample traffic';
  });
  protected readonly sourceNote = computed(() => {
    const s = this.monitor.source();
    if (s === 'sample') return "Generated flows. Nothing is being captured. Types are the dataset's recorded labels.";
    if (s === 'replay') return `Recorded test flows played back in order, row ${this.monitor.replayPos()} of ${this.data.golden().length}. Types are the dataset's recorded labels.`;
    return this.copy().note;
  });

  protected readonly buckets = computed(() => bucketize(this.monitor.flows(), this.clock()));
  protected readonly series = computed(() => {
    const b = this.buckets();
    return { flows: b.map((x) => x.attack + x.review + x.normal), attacks: b.map((x) => x.attack), review: b.map((x) => x.review) };
  });
  protected readonly share = computed(() => {
    const t = this.totals();
    return t.flows ? `${((t.attacks / t.flows) * 100).toFixed(1)}%` : '–';
  });
  protected readonly rows = computed(() => this.monitor.flagged().slice(0, MAX_ROWS));
  /** A scan becomes one expandable row. Live capture only; counts stay per flow. */
  protected readonly items = computed(() => (this.monitor.usingAgent() ? groupFlows(this.monitor.flagged()).slice(0, MAX_ROWS) : this.rows()));
  protected readonly observe = computed(() => this.monitor.usingAgent() && this.agent.source.service()?.gate_l1 !== true);
  protected readonly agentSeen = computed(() => this.agent.source.reachable());
  protected readonly shift = computed(() =>
    shiftOf(this.monitor.flows().filter((f) => f.live).map((f) => ({ features: f.live!.features, reliability: f.live!.reliability })), this.agent.reference()),
  );
  protected readonly probs = computed(() =>
    this.monitor.flows().slice(0, 64).map((f) => f.p).reverse(),
  );
  protected readonly mean = computed(() => {
    const p = this.monitor.flows().slice(0, 20);
    return p.length ? `${Math.round((p.reduce((s, f) => s + f.p, 0) / p.length) * 100)}%` : '–';
  });

  constructor() {
    effect(() => {
      if (this.data.model() && this.data.policy() && !untracked(() => this.paused())) untracked(() => this.monitor.start());
    });
    effect(() => {
      const f = this.rows()[0];
      if (!f || f.id === this.lastSeen) return;
      this.lastSeen = f.id;
      const now = Date.now();
      if (now - this.lastAnnounce < 3000) return;
      this.lastAnnounce = now;
      this.announce.set(`${VERDICT_WORD[f.verdict]}: ${typeLabel(f)} from ${f.src}, ${formatP(f.p)}.`);
    });
  }

  protected delta = (s: number[]): string => `${s.slice(-10).reduce((a, b) => a + b, 0)} in last 30 s`;
  protected time = (f: { time: number }): string => hhmmss(f.time);
  protected type = (f: LiveFlow): string => {
    if (f.live) return f.verdict === 'attack' ? 'Attack, type unknown' : f.verdict === 'review' ? 'Unclear' : 'Normal';
    return typeLabel(f);
  };
  protected rowLabel(f: LiveFlow): string {
    return `${VERDICT_WORD[f.verdict]}${this.low(f) ? ', low reliability' : ''}, ${this.type(f)}, from ${this.addr(f.src)} to ${this.addr(f.dst)} port ${f.port}, probability ${Math.round(f.p * 100)} percent. Open details.`;
  }

  protected chooseSource(v: string): void {
    const kind = v as SourceKind;
    if (kind === this.monitor.source()) return;
    if (kind === 'pc') {
      this.consent.set(true);
      return;
    }
    this.monitor.setSource(kind);
    this.announce.set(kind === 'sample' ? 'Sample traffic.' : 'Replaying dataset.');
    this.resume();
  }

  protected async startCapture(): Promise<void> {
    this.consentError.set('');
    this.starting.set(true);
    const err = await this.monitor.startPc();
    this.starting.set(false);
    if (err) {
      this.consentError.set(err);
      return;
    }
    this.consent.set(false);
    this.announce.set(`${this.copy().status} started.`);
    this.resume();
  }

  protected copyCmd(text: string): void {
    void navigator.clipboard?.writeText(text).then(() => this.toast.show('Command copied.'), () => undefined);
  }

  /** Remote addresses are masked to a /24 on "This PC" unless the toggle is on; sample and replay data is shown as is. */
  protected addr = (ip: string): string => (this.monitor.source() === 'pc' ? maskAddr(ip, this.fullAddr()) : ip);
  protected low = (f: LiveFlow): boolean => f.live?.reliability === 'low';
  protected key = (it: LiveFlow | FlowGroup): string => (isGroup(it) ? it.key : String(it.id));
  protected asGroup = (it: LiveFlow | FlowGroup): FlowGroup | null => (isGroup(it) ? it : null);
  protected asFlow = (it: LiveFlow | FlowGroup): LiveFlow | null => (isGroup(it) ? null : it);
  protected gtitle = (g: FlowGroup): string => groupTitle(g, (ip) => this.addr(ip));
  protected isOpen = (g: FlowGroup): boolean => this.expanded().has(g.key);
  protected toggle(g: FlowGroup): void {
    this.expanded.update((s) => {
      const n = new Set(s);
      if (!n.delete(g.key)) n.add(g.key);
      return n;
    });
  }

  protected reliabilityWhy(f: LiveFlow): string {
    const l = f.live;
    if (!l || l.reliability === 'ok') return '.';
    const ood = l.why.filter((w) => w.startsWith('ood:')).length;
    const parts: string[] = [];
    if (ood) parts.push(`unfamiliar traffic (${ood} feature${ood === 1 ? '' : 's'} outside the training range)`);
    if (l.why.includes('approx_top')) parts.push('the biggest push came from an approximated feature');
    return `: ${parts.join('; ')}.`;
  }

  private resume(): void {
    this.paused.set(false);
    this.monitor.start();
  }

  protected togglePause(): void {
    if (this.paused()) {
      this.paused.set(false);
      this.monitor.start();
    } else {
      this.paused.set(true);
      this.monitor.stop();
    }
  }

  protected open(f: LiveFlow, e: Event): void {
    e.stopPropagation();
    // A mouse click on the row should still leave focus on the row's button, so closing returns there.
    (e.currentTarget as HTMLElement).closest('tr')?.querySelector('button')?.focus();
    this.detail.set(f);
  }

  protected close(): void {
    this.detail.set(null);
  }

  protected why(f: LiveFlow) {
    return [...f.top]
      .sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
      .map((t) => ({ label: featureLabel(t.feature), value: t.contribution, approx: f.live?.tiers[t.feature] === 'approx' }));
  }

  protected steps(f: LiveFlow): TimelineStep[] {
    const t = hhmmss(f.time);
    const auto = f.actions.filter((a) => a.status.startsWith('applied')).map((a) => a.text);
    const response = f.live
      ? 'None. Observe-only: nothing is raised, blocked or enforced.'
      : f.verdict === 'attack'
        ? `Dry run, so it was logged and not enforced: ${auto.join('; ') || 'keep logging this source'}.`
        : f.verdict === 'review'
          ? 'None. Held for an analyst to decide.'
          : 'None.';
    return [
      { time: t, title: 'Flow observed', desc: `${this.addr(f.src)} to ${this.addr(f.dst)}:${f.port}, ${f.proto.toUpperCase()}${f.service !== '-' ? ' ' + f.service : ''}`, done: true },
      { time: t, title: f.live ? `Scored by the Live model${f.live.prototype ? ' (prototype)' : ''}` : 'Scored by the model', desc: `${formatP(f.p, 1)} attack${f.verdict !== 'normal' && f.type ? `, recorded type ${f.type}` : ''}`, done: true },
      { time: t, title: f.verdict === 'attack' ? 'Automatic response' : 'No automatic response', desc: response, done: true },
      { time: 'now', title: 'Waiting for an analyst', desc: 'Confirm or dismiss below. Every response can be undone.', done: false },
    ];
  }

  protected decide(f: LiveFlow, what: string): void {
    this.toast.show(`Flow #${f.id} ${what}.`);
    this.close();
  }

  protected undo(f: LiveFlow): void {
    this.toast.show(`Response for flow #${f.id} undone.`);
    this.close();
  }

  ngOnDestroy(): void {
    clearInterval(this.timer);
    this.release();
    if (this.monitor.source() !== 'pc') this.monitor.stop();
  }
}
