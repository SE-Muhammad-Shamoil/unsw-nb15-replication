import { Injectable, computed, inject, signal } from '@angular/core';
import { CAPTURE_SOURCE } from './capture';
import { DataService } from './data.service';
import { FlagIngest } from './flag-ingest';
import { LiveFlow, RawFlow, portFor } from './flow';
import { PolicyEngine } from './policy';
import { MonitorEvent, ServerService } from './server.service';
import { ATTACK_TYPES, DEFAULT_BAND, Verdict, verdictOf } from './verdict';

export type SourceKind = 'sample' | 'replay' | 'pc';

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
  private readonly capture = inject(CAPTURE_SOURCE);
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
  readonly band = signal(DEFAULT_BAND);
  readonly captureSource = this.capture;

  readonly flagged = computed(() => this.flows().filter((f) => f.verdict !== 'normal'));
  readonly blockedList = computed(() =>
    [...this.blocked().entries()].filter(([, until]) => until > this.now()).map(([source, until]) => ({ source, left: Math.round(until - this.now()) })),
  );
  readonly latestAlert = computed(() => this.events().find((e) => e.level === 'alert' || e.level === 'critical') ?? null);
  readonly threat = computed(() => {
    const last = this.events().slice(0, 12);
    return last.length ? last.reduce((s, e) => s + e.probability, 0) / last.length : 0;
  });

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
  setSource(kind: SourceKind): void {
    if (kind === this.source()) return;
    this.source.set(kind);
    this.reset();
    this.replayAt = 0;
    this.replayPos.set(0);
    this.captureSince.set(kind === 'pc' ? Date.now() : null);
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
    this.totals.set({ flows: 0, attacks: 0, review: 0, normal: 0, responses: 0 });
    this.byType.set(EMPTY_TYPES());
    this.counts.set({ total: 0, watch: 0, alert: 0, critical: 0 });
    this.blocked.set(new Map());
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
    if (kind === 'pc') return this.capture.next();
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

  private tick(): void {
    this.now.set(Date.now() / 1000);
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
    this.flows.update((list) => [flow, ...list].slice(0, 400));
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
