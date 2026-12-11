import { Injectable, computed, inject, signal } from '@angular/core';
import { DataService } from './data.service';
import { PolicyEngine } from './policy';
import { MonitorEvent, ServerService } from './server.service';

/** Small seeded random generator so the mock traffic is reproducible. */
function mulberry32(seed: number): () => number {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

@Injectable({ providedIn: 'root' })
export class MonitorService {
  private readonly data = inject(DataService);
  private readonly server = inject(ServerService);
  private rand = mulberry32(7);
  private timer: ReturnType<typeof setInterval> | null = null;
  private engine: PolicyEngine | null = null;
  private nextId = 1;

  readonly running = signal(false);
  readonly rate = signal(4);
  readonly mode = signal<'browser' | 'server'>('browser');
  readonly events = signal<MonitorEvent[]>([]);
  readonly burstLeft = signal(0);
  readonly error = signal('');
  readonly counts = signal({ total: 0, watch: 0, alert: 0, critical: 0 });
  readonly blocked = signal<Map<string, number>>(new Map());
  readonly now = signal(Date.now() / 1000);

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

  setRate(r: number): void {
    this.rate.set(r);
    if (this.running()) this.schedule();
  }

  burst(): void {
    this.burstLeft.set(12);
  }

  reset(): void {
    this.events.set([]);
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

  private tick(): void {
    this.now.set(Date.now() / 1000);
    const rows = this.data.golden();
    const model = this.data.model();
    if (!rows.length || !model) return;
    if (this.burstLeft() === 0 && this.rand() < 0.03) this.burstLeft.set(12);
    const attacking = this.burstLeft() > 0;
    if (attacking) this.burstLeft.update((n) => n - 1);
    const row = this.pick(rows.filter((r) => (r.attack_cat !== 'Normal') === attacking));
    const source = attacking ? `198.51.100.${10 + Math.floor(this.rand() * 3)}` : `192.0.2.${1 + Math.floor(this.rand() * 40)}`;
    if (this.mode() === 'server') {
      this.server.ingest(row.flow, source, row.attack_cat).subscribe({
        next: (e) => this.record(e),
        error: () => {
          this.error.set(`Cannot reach the server at ${this.server.baseUrl()}. Start it with ./start.sh, or switch to the browser simulation.`);
          this.stop();
        },
      });
      return;
    }
    const p = model.predict(row.flow);
    const d = this.engine!.evaluate(source, p, this.now());
    this.record({
      id: this.nextId++, time: this.now(), source, probability: p, level: d.level, escalated: d.escalated,
      actions: d.actions, top: model.topContributions(row.flow, 3), truth: row.attack_cat,
    });
  }

  private record(e: MonitorEvent): void {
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
