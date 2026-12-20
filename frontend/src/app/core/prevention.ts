import { Injectable, Signal, computed, inject, signal } from '@angular/core';
import { AlertStep } from './alerts';
import { Verdict } from './verdict';

export type ActionStatus = 'Simulated' | 'Active' | 'Expired' | 'Undone';
export type Enforcement = 'dry' | 'enforce';

export interface Incident {
  src: string;
  verdict: Verdict;
  type: string;
  flows: number;
  lastSeen: number;
  timeline: AlertStep[];
}
export interface ResponseAction {
  id: number;
  src: string;
  action: string;
  target: string;
  status: ActionStatus;
  startedAt: number;
  ttlMs: number;
  /** Set when an analyst undoes it. */
  undone: boolean;
}
export interface Suggestion {
  id: number;
  src: string;
  step: string;
  reason: string;
  confidence: number;
}

/** Prevention contract. The prevention engine (Phase 5) will provide the real implementation. */
@Injectable({ providedIn: 'root', useFactory: () => inject(MockPrevention) })
export abstract class PreventionApi {
  /** True when a real prevention engine is connected. The mock is not, so Enforce changes nothing on any network. */
  abstract readonly connected: boolean;
  /** True when the data comes from the server and needs a signed-in user. */
  abstract readonly requiresSignIn: boolean;
  abstract readonly enforcement: Signal<Enforcement>;
  abstract readonly incidents: Signal<Incident[]>;
  abstract readonly actions: Signal<ResponseAction[]>;
  abstract readonly suggestions: Signal<Suggestion[]>;
  abstract readonly now: Signal<number>;
  abstract readonly waitingCount: Signal<number>;
  abstract readonly stats: Signal<{ active: number; expiring: number; waiting: number; undone: number }>;
  abstract setEnforcement(mode: Enforcement): void;
  abstract approve(id: number): ResponseAction | null;
  abstract dismiss(id: number): void;
  abstract undo(id: number): void;
  abstract redo(id: number): void;
  /** Recomputes time-based state. Called once a second by the pages that show countdowns. */
  abstract tick(): void;
}

/** MOCK. In-memory incidents, actions and suggestions. Replace with the prevention engine API. */
@Injectable({ providedIn: 'root' })
export class MockPrevention extends PreventionApi {
  private readonly clock = signal(Date.now());
  private readonly mode = signal<Enforcement>('dry');
  private readonly acts = signal<ResponseAction[]>(this.seedActions());
  private readonly sugg = signal<Suggestion[]>(this.seedSuggestions());
  private nextId = 100;
  readonly connected = false;
  readonly requiresSignIn = false;
  readonly now = this.clock.asReadonly();
  readonly enforcement = this.mode.asReadonly();
  readonly incidents = signal<Incident[]>(this.seedIncidents()).asReadonly();
  readonly actions = computed(() => this.acts().map((a) => ({ ...a, status: this.statusOf(a) })));
  readonly suggestions = this.sugg.asReadonly();
  readonly waitingCount = computed(() => this.sugg().length);
  readonly stats = computed(() => {
    const now = this.clock();
    const live = this.actions().filter((a) => a.status === 'Active' || a.status === 'Simulated');
    return {
      active: live.length,
      expiring: live.filter((a) => a.startedAt + a.ttlMs - now <= 5 * 60_000).length,
      waiting: this.sugg().length,
      undone: this.acts().filter((a) => a.undone).length,
    };
  });

  private statusOf(a: ResponseAction): ActionStatus {
    if (a.undone) return 'Undone';
    if (this.clock() >= a.startedAt + a.ttlMs) return 'Expired';
    return a.status === 'Active' ? 'Active' : 'Simulated';
  }

  tick(): void {
    this.clock.set(Date.now());
  }

  setEnforcement(mode: Enforcement): void {
    this.mode.set(mode);
  }

  approve(id: number): ResponseAction | null {
    const s = this.sugg().find((x) => x.id === id);
    if (!s) return null;
    const action: ResponseAction = {
      id: this.nextId++, src: s.src, action: s.step, target: s.src, status: this.mode() === 'enforce' ? 'Active' : 'Simulated',
      startedAt: Date.now(), ttlMs: 15 * 60_000, undone: false,
    };
    this.sugg.update((l) => l.filter((x) => x.id !== id));
    this.acts.update((l) => [action, ...l]);
    return action;
  }

  dismiss(id: number): void {
    this.sugg.update((l) => l.filter((x) => x.id !== id));
  }

  undo(id: number): void {
    this.acts.update((l) => l.map((a) => (a.id === id ? { ...a, undone: true } : a)));
  }

  redo(id: number): void {
    this.acts.update((l) => l.map((a) => (a.id === id ? { ...a, undone: false, startedAt: Date.now() } : a)));
  }

  private seedIncidents(): Incident[] {
    const now = Date.now();
    const mk = (src: string, verdict: Verdict, type: string, flows: number, ago: number, dst: string): Incident => ({
      src, verdict, type, flows, lastSeen: now - ago,
      timeline: [
        { time: now - ago - 40_000, title: 'Flow observed', desc: `${src} to ${dst}, first flagged flow` },
        { time: now - ago - 39_900, title: 'Scored by the model', desc: `${flows} flagged flows from this source` },
        { time: now - ago - 39_800, title: verdict === 'attack' ? 'Automatic response' : 'No automatic response', desc: verdict === 'attack' ? 'Rate-limited the source. Dry run, so it was logged and not enforced.' : 'Held for an analyst to decide.' },
        { time: now, title: 'Waiting for an analyst', desc: 'Approve or dismiss the suggested steps.' },
      ],
    });
    return [
      mk('198.51.100.10', 'attack', 'Reconnaissance', 14, 20_000, '203.0.113.14:22'),
      mk('198.51.100.11', 'attack', 'DoS', 9, 95_000, '203.0.113.10:80'),
      mk('198.51.100.12', 'review', 'Exploits', 3, 410_000, '203.0.113.17:445'),
    ];
  }

  private seedActions(): ResponseAction[] {
    const now = Date.now();
    return [
      { id: 1, src: '198.51.100.10', action: 'Rate-limit the source', target: '198.51.100.10', status: 'Simulated', startedAt: now - 60_000, ttlMs: 15 * 60_000, undone: false },
      { id: 2, src: '198.51.100.11', action: 'Block the source for 15 minutes', target: '198.51.100.11', status: 'Simulated', startedAt: now - 11 * 60_000, ttlMs: 15 * 60_000, undone: false },
      { id: 3, src: '198.51.100.10', action: 'Short packet capture', target: '198.51.100.10', status: 'Simulated', startedAt: now - 3 * 60_000, ttlMs: 5 * 60_000, undone: false },
    ];
  }

  private seedSuggestions(): Suggestion[] {
    return [
      { id: 11, src: '198.51.100.10', step: 'Block the source for 15 minutes', reason: '14 alerts in 40 s from this source', confidence: 0.94 },
      { id: 12, src: '198.51.100.10', step: 'Review firewall rules on the targeted host', reason: 'The same host was probed on 9 ports', confidence: 0.78 },
      { id: 13, src: '198.51.100.11', step: 'Isolate the targeted host', reason: 'Sustained flood, 9 flagged flows', confidence: 0.66 },
    ];
  }
}
