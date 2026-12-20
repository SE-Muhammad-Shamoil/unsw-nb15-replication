import { Injectable, computed, effect, inject, signal, untracked } from '@angular/core';
import { AgentService } from './agent.service';
import { CAPTURE_SOURCE, CaptureSource, ScoredRecord, describeAgentError } from './capture';
import { DataService } from './data.service';
import { FlagIngest } from './flag-ingest';
import { LiveFlow, RawFlow, portFor } from './flow';
import { tierOf } from './live-features';
import { PolicyEngine } from './policy';
import { MonitorEvent, ServerService } from './server.service';
import { ATTACK_TYPES, Band, DEFAULT_BAND, Verdict, verdictOf } from './verdict';

export type SourceKind = 'sample' | 'replay' | 'pc';
/** What "This PC" is showing: the simulated preview, or the real capture agent. Fixed when the source is chosen. */
export type PcMode = 'mock' | 'agent';

/** Small seeded random generator so the sample traffic is reproducible. */
function mulberry32(seed: number): () => number {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const EMPTY_TYPES = (): Record<string, number> => Object.fromEntries(ATTACK_TYPES.map((t) => [t, 0]));

@Injectable({ providedIn: 'root' })
export class MonitorService {
  private readonly data = inject(DataService);
  private readonly server = inject(ServerService);
  private readonly mock: CaptureSource = inject(CAPTURE_SOURCE);
  protected readonly agent = inject(AgentService);
  private readonly flagIngest = inject(FlagIngest);
  private rand = mulberry32(7);
  private timer: ReturnType<typeof setInterval> | null = null;
  private engine: PolicyEngine | null = null;
  private nextId = 1;
  private replayAt = 0;

  readonly running = signal(false);
  readonly rate = signal(2);
  readonly mode = signal<'browser' | 'server'>('browser');
  readonly source = signal<SourceKind>('sample');
  readonly events = signal<MonitorEvent[]>([]);
  readonly burstLeft = signal(0);
  readonly error = signal('');
  readonly counts = signal({ total: 0, watch: 0, alert: 0, critical: 0 });
  readonly blocked = signal<Map<string, number>>(new Map());
  readonly now = signal(Date.now() / 1000);

  /** Every scored flow, newest first (normal flows too, for the volume chart). */
  readonly flows = signal<LiveFlow[]>([]);
  readonly totals = signal({ flows: 0, attacks: 0, review: 0, normal: 0, responses: 0 });
  readonly byType = signal<Record<string, number>>(EMPTY_TYPES());
  readonly replayPos = signal(0);
  /** Epoch ms when the capture preview started, or null. */
  readonly captureSince = signal<number | null>(null);
  readonly band = signal<Band>(DEFAULT_BAND);
  /** Fixed when "This PC" is chosen: the real agent when it was reachable then, else the simulated preview. */
  readonly pcMode = signal<PcMode | null>(null);
  readonly usingAgent = computed(() => this.source() === 'pc' && this.pcMode() === 'agent');
  /** The source whose wording the UI uses: the agent while it is the one in use or merely reachable, else the mock. */
  readonly captureSource = computed<CaptureSource>(() => (this.pcMode() === 'agent' || (this.pcMode() === null && this.agent.source.reachable()) ? this.agent.source : this.mock));
  /** What the capture bar shows. Follows the agent's own report: it can be on even if this page did not start it. */
  readonly capturing = computed(() => (this.source() === 'pc' && this.pcMode() !== 'agent' ? true : this.agent.source.capturing()));
  /** Epoch ms the capture began: the agent's own start time when a real capture runs. */
  readonly captureStartedAt = computed<number | null>(() => {
    const st = this.agent.source.status();
    if (st?.capturing && st.started) return st.started * 1000;
    return this.pcMode() === 'mock' ? this.captureSince() : null;
  });
  /** Attacks and reviews among live flows that the model itself marks as low reliability. */
  readonly lowReliability = signal({ attack: 0, review: 0 });
  /** Live strip data. */
  readonly liveModel = computed(() => this.agent.source.service());

  /** Attacks and unclear flows, newest first. Kept apart from `flows` so a flood of normal flows (a scan) cannot push them out. */
  readonly flagged = signal<LiveFlow[]>([]);
  readonly blockedList = computed(() =>
    [...this.blocked().entries()].filter(([, until]) => until > this.now()).map(([source, until]) => ({ source, left: Math.round(until - this.now()) })),
  );
  readonly latestAlert = computed(() => this.events().find((e) => e.level === 'alert' || e.level === 'critical') ?? null);
  readonly threat = computed(() => {
    const last = this.events().slice(0, 12);
    return last.length ? last.reduce((s, e) => s + e.probability, 0) / last.length : 0;
  });

  constructor() {
    // Keep the agent polled while a capture runs, even if the Live page is closed (the agent stops itself after 60 s).
    let release: (() => void) | null = null;
    effect(() => {
      const need = this.agent.source.capturing() || this.source() === 'pc';
      if (need && !release) release = this.agent.watch();
      else if (!need && release) {
        release();
        release = null;
      }
    });
    // The agent stopped or vanished while the UI was attached to it: say so and leave the capture source.
    effect(() => {
      const capturing = this.agent.source.capturing();
      const reachable = this.agent.source.reachable();
      untracked(() => {
        if (!this.usingAgent() || this.starting) return;
        if (!reachable) this.agentLost('Lost contact with the capture agent. Capture has stopped.');
        else if (!capturing) {
          const why = this.agent.source.status()?.stopped_reason;
          this.agentLost(`The capture agent stopped${why ? ` (${why})` : ''}.`);
        }
      });
    });
  }

  private starting = false;

  private agentLost(msg: string): void {
    this.setSource('sample');
    this.error.set(msg);
  }

  /**
   * Choose "This PC". With a reachable agent this asks it to start capturing (the consent dialog was accepted);
   * without one it starts the clearly labelled simulated preview. Resolves with an error text, or '' on success.
   */
  async startPc(): Promise<string> {
    const useAgent = this.agent.source.reachable();
    if (useAgent) {
      this.starting = true;
      try {
        if (!this.agent.source.capturing()) await this.agent.source.start();
        await this.agent.source.attach();
      } catch (e) {
        this.starting = false;
        return describeAgentError(e);
      }
    }
    this.setSource('pc', useAgent ? 'agent' : 'mock');
    this.starting = false;
    return '';
  }

  /** Stop button: ends the real capture if one is running, and leaves "This PC". */
  async stopCapture(): Promise<void> {
    const wasCapturing = this.agent.source.capturing();
    this.setSource('sample'); // first, so the "agent stopped" notice below never fires for a stop the user asked for
    if (wasCapturing) await this.agent.source.stop();
  }

  start(): void {
    if (this.running() || !this.data.model() || !this.data.policy()) return;
    this.engine ??= new PolicyEngine(this.data.policy()!);
    this.running.set(true);
    this.schedule();
  }

  stop(): void {
    this.running.set(false);
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }

  /** Switches the traffic source. Clears the list so samples and captured flows never mix. */
  setSource(kind: SourceKind, pcMode: PcMode = 'mock'): void {
    if (kind === this.source() && (kind !== 'pc' || pcMode === this.pcMode())) return;
    this.source.set(kind);
    this.pcMode.set(kind === 'pc' ? pcMode : null);
    this.reset();
    this.replayAt = 0;
    this.replayPos.set(0);
    this.captureSince.set(kind === 'pc' ? Date.now() : null);
    if (kind !== 'pc') this.band.set(DEFAULT_BAND);
  }

  setRate(r: number): void {
    this.rate.set(r);
    if (this.running()) this.schedule();
  }

  burst(): void {
    this.burstLeft.set(12);
  }

  reset(): void {
    this.events.set([]);
    this.flows.set([]);
    this.flagged.set([]);
    this.totals.set({ flows: 0, attacks: 0, review: 0, normal: 0, responses: 0 });
    this.byType.set(EMPTY_TYPES());
    this.counts.set({ total: 0, watch: 0, alert: 0, critical: 0 });
    this.blocked.set(new Map());
    this.lowReliability.set({ attack: 0, review: 0 });
    this.engine?.reset();
    this.error.set('');
    this.burstLeft.set(0);
    if (this.mode() === 'server') this.server.reset().subscribe({ error: () => undefined });
  }

  private schedule(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = setInterval(() => this.tick(), 1000 / this.rate());
  }

  private pick<T>(xs: T[]): T {
    return xs[Math.floor(this.rand() * xs.length)];
  }

  /** Next flow from the active source. */
  private nextRaw(): RawFlow | null {
    const rows = this.data.golden();
    if (!rows.length) return null;
    const kind = this.source();
    if (kind === 'pc') return this.mock.next();
    if (kind === 'replay') {
      const i = this.replayAt++ % rows.length;
      this.replayPos.set(i + 1);
      const row = rows[i];
      const attack = row.attack_cat !== 'Normal';
      const src = attack ? `198.51.100.${10 + (i % 3)}` : `192.0.2.${1 + (i % 40)}`;
      return { flow: row.flow, truth: row.attack_cat, src, dst: `203.0.113.${10 + (i % 10)}`, port: portFor(String(row.flow['service']), i), row: i + 1 };
    }
    if (this.burstLeft() === 0 && this.rand() < 0.03) this.burstLeft.set(12);
    const bursting = this.burstLeft() > 0;
    if (bursting) this.burstLeft.update((n) => n - 1);
    const attacking = bursting || this.rand() < 0.1;
    const row = this.pick(rows.filter((r) => (r.attack_cat !== 'Normal') === attacking));
    const src = attacking ? `198.51.100.${10 + Math.floor(this.rand() * 3)}` : `192.0.2.${1 + Math.floor(this.rand() * 40)}`;
    return { flow: row.flow, truth: row.attack_cat, src, dst: `203.0.113.${10 + Math.floor(this.rand() * 10)}`, port: portFor(String(row.flow['service']), Math.floor(this.rand() * 1e6)), row: null };
  }

  private lastPull = 0;
  private pulling = false;

  /** Scored records from the agent, via the service. At most one request per second. */
  private async pullAgent(): Promise<void> {
    const t = Date.now();
    if (this.pulling || t - this.lastPull < 900) return;
    this.pulling = true;
    this.lastPull = t;
    try {
      const recs = await this.agent.source.pull();
      if (this.usingAgent()) for (const r of recs) this.recordLive(r);
    } finally {
      this.pulling = false;
    }
  }

  /** A record scored by the Live model. Never goes to the browser model, the policy engine or the alert store. */
  private recordLive(r: ScoredRecord): void {
    const st = this.agent.source.service();
    const band = { low: r.band.lo, high: r.band.hi };
    if (band.low !== this.band().low || band.high !== this.band().high) this.band.set(band);
    const verdict = r.verdict as Verdict;
    const approx = st?.approx_features ?? null;
    const flow: LiveFlow = {
      id: r.seq_id, time: Date.now(), src: r.src, dst: r.dst, port: r.dport, proto: r.proto, service: '-',
      sbytes: r.sbytes, dbytes: r.dbytes, dur: r.dur, row: null, p: r.p_attack, verdict,
      type: r.type, level: 'normal', escalated: false, actions: [],
      top: r.top.map((t) => ({ feature: t.feature, contribution: t.contribution })),
      live: {
        reliability: r.reliability, why: r.reliability_why, approxUsed: r.approx_used, features: r.features,
        tiers: Object.fromEntries(Object.keys(r.features).map((k) => [k, tierOf(k, approx)])),
        direction: r.direction, endReason: r.end_reason, sport: r.sport,
        observe: r.level === 'observe', model: st?.model_version ?? '', prototype: st?.prototype ?? true,
      },
    };
    this.flows.update((list) => [flow, ...list].slice(0, 500));
    if (verdict !== 'normal') this.flagged.update((list) => [flow, ...list].slice(0, 500));
    this.totals.update((t) => ({
      flows: t.flows + 1,
      attacks: t.attacks + (verdict === 'attack' ? 1 : 0),
      review: t.review + (verdict === 'review' ? 1 : 0),
      normal: t.normal + (verdict === 'normal' ? 1 : 0),
      responses: t.responses,
    }));
    if (r.reliability === 'low' && verdict !== 'normal') this.lowReliability.update((c) => ({ ...c, [verdict]: c[verdict as 'attack' | 'review'] + 1 }));
  }

  private tick(): void {
    this.now.set(Date.now() / 1000);
    if (this.usingAgent()) {
      void this.pullAgent();
      return;
    }
    const model = this.data.model();
    if (!model) return;
    const raw = this.nextRaw();
    if (!raw) return;
    if (this.mode() === 'server') {
      this.server.ingest(raw.flow, raw.src, raw.truth ?? '').subscribe({
        next: (e) => this.record(e, raw),
        error: () => {
          this.error.set(`Cannot reach the server at ${this.server.baseUrl()}. Start it with ./start.sh, or switch to the browser simulation.`);
          this.stop();
        },
      });
      return;
    }
    const p = model.predict(raw.flow);
    const d = this.engine!.evaluate(raw.src, p, this.now());
    this.record(
      { id: this.nextId++, time: this.now(), source: raw.src, probability: p, level: d.level, escalated: d.escalated, actions: d.actions, top: model.topContributions(raw.flow, 3), truth: raw.truth ?? '' },
      raw,
    );
  }

  private record(e: MonitorEvent, raw: RawFlow): void {
    const verdict: Verdict = verdictOf(e.probability, this.band());
    const type = raw.truth && raw.truth !== 'Normal' ? raw.truth : null;
    const flow: LiveFlow = {
      id: e.id, time: Math.round(e.time * 1000), src: e.source, dst: raw.dst, port: raw.port,
      proto: String(raw.flow['proto']), service: String(raw.flow['service']),
      sbytes: Number(raw.flow['sbytes']), dbytes: Number(raw.flow['dbytes']), dur: Number(raw.flow['dur']),
      row: raw.row, p: e.probability, verdict, type, level: e.level, escalated: e.escalated, actions: e.actions, top: e.top,
    };
    this.flagIngest.flag(flow, raw.flow);
    this.flows.update((list) => [flow, ...list].slice(0, 500));
    if (verdict !== 'normal') this.flagged.update((list) => [flow, ...list].slice(0, 500));
    this.totals.update((t) => ({
      flows: t.flows + 1,
      attacks: t.attacks + (verdict === 'attack' ? 1 : 0),
      review: t.review + (verdict === 'review' ? 1 : 0),
      normal: t.normal + (verdict === 'normal' ? 1 : 0),
      responses: t.responses + (e.level === 'alert' || e.level === 'critical' ? 1 : 0),
    }));
    if (verdict !== 'normal' && type && type in this.byType()) this.byType.update((m) => ({ ...m, [type]: m[type] + 1 }));
    this.events.update((list) => [e, ...list].slice(0, 120));
    this.counts.update((c) => ({
      total: c.total + 1,
      watch: c.watch + (e.level === 'watch' ? 1 : 0),
      alert: c.alert + (e.level === 'alert' ? 1 : 0),
      critical: c.critical + (e.level === 'critical' ? 1 : 0),
    }));
    if (e.actions.some((a) => a.id === 'block')) {
      const until = e.time + (this.data.policy()?.block_minutes ?? 15) * 60;
      this.blocked.update((m) => new Map(m).set(e.source, until));
    }
  }
}
