import { Injectable, Signal, computed, inject, signal } from '@angular/core';
import { mulberry32 } from './mock/rng';
import { ATTACK_TYPES, Verdict } from './verdict';

export type AlertStatus = 'Open' | 'Confirmed' | 'Dismissed';
export interface AlertStep {
  time: number;
  title: string;
  desc: string;
}
export interface AlertItem {
  id: number;
  time: number;
  verdict: Verdict;
  type: string;
  src: string;
  dst: string;
  port: number;
  proto: string;
  service: string;
  p: number;
  sbytes: number;
  dbytes: number;
  dur: number;
  status: AlertStatus;
  assignee: string | null;
  top: { feature: string; contribution: number }[];
  history: AlertStep[];
  notes: string;
}

/** Alerts contract. The PHP backend (Phase 4) will provide the real implementation. */
@Injectable({ providedIn: 'root', useFactory: () => inject(MockAlerts) })
export abstract class AlertsApi {
  abstract readonly alerts: Signal<AlertItem[]>;
  abstract readonly openCount: Signal<number>;
  /** True when the data comes from the server and needs a signed-in user (the mock shows sample alerts to everyone). */
  abstract readonly requiresSignIn: boolean;
  abstract get(id: number): AlertItem | undefined;
  abstract setStatus(id: number, status: AlertStatus, by: string): void;
  abstract setNotes(id: number, notes: string): void;
}

const PROFILES: Record<string, { proto: string; service: string; ports: number[]; why: [string, number][] }> = {
  Generic: { proto: 'udp', service: 'dns', ports: [53], why: [['sttl', 1.2], ['dbytes', 0.7], ['ct_srv_dst', 0.4]] },
  Exploits: { proto: 'tcp', service: 'http', ports: [80, 8080, 445], why: [['sbytes', 1.0], ['sttl', 0.8], ['ct_state_ttl', 0.5]] },
  Fuzzers: { proto: 'tcp', service: 'ftp', ports: [21, 25, 110], why: [['ct_state_ttl', 0.9], ['sbytes', 0.6], ['dur', 0.4]] },
  DoS: { proto: 'tcp', service: '-', ports: [80, 443], why: [['rate', 1.8], ['dbytes', 0.8], ['sttl', 0.5]] },
  Reconnaissance: { proto: 'tcp', service: '-', ports: [22, 23, 3389], why: [['ct_srv_dst', 1.5], ['dbytes', 0.8], ['rate', 0.5]] },
  Analysis: { proto: 'tcp', service: 'http', ports: [80, 443], why: [['ct_srv_dst', 0.7], ['rate', 0.5], ['dur', 0.3]] },
  Backdoor: { proto: 'tcp', service: 'ssh', ports: [22, 4444], why: [['dur', 0.9], ['ct_srv_dst', 0.6], ['sttl', 0.4]] },
  Shellcode: { proto: 'tcp', service: 'http', ports: [80, 8080], why: [['sbytes', 0.9], ['dbytes', 0.7], ['ct_state_ttl', 0.4]] },
  Worms: { proto: 'tcp', service: '-', ports: [445, 135], why: [['ct_srv_dst', 1.0], ['sbytes', 0.8], ['sttl', 0.5]] },
};
const WEIGHTS = [0.26, 0.26, 0.15, 0.12, 0.11, 0.025, 0.025, 0.03, 0.02];

/** MOCK. Generated sample alerts held in memory. Replace with the PHP alerts API. */
@Injectable({ providedIn: 'root' })
export class MockAlerts extends AlertsApi {
  private readonly store = signal<AlertItem[]>(this.generate());
  readonly requiresSignIn = false;
  readonly alerts = this.store.asReadonly();
  readonly openCount = computed(() => this.store().filter((a) => a.status === 'Open').length);

  get(id: number): AlertItem | undefined {
    return this.store().find((a) => a.id === id);
  }

  setStatus(id: number, status: AlertStatus, by: string): void {
    this.store.update((list) =>
      list.map((a) =>
        a.id === id
          ? { ...a, status, assignee: by, history: [...a.history, { time: Date.now(), title: `Marked ${status.toLowerCase()}`, desc: `By ${by}.` }] }
          : a,
      ),
    );
  }

  setNotes(id: number, notes: string): void {
    this.store.update((list) => list.map((a) => (a.id === id ? { ...a, notes } : a)));
  }

  private generate(): AlertItem[] {
    const rnd = mulberry32(20261220);
    const now = Date.now();
    const items: AlertItem[] = [];
    for (let i = 0; i < 26; i++) {
      let r = rnd() * WEIGHTS.reduce((a, b) => a + b, 0);
      let type: string = ATTACK_TYPES[0];
      for (let k = 0; k < WEIGHTS.length; k++) {
        r -= WEIGHTS[k];
        if (r <= 0) {
          type = ATTACK_TYPES[k];
          break;
        }
      }
      const review = rnd() < 0.2;
      const p = review ? 0.36 + rnd() * 0.32 : 0.74 + rnd() * 0.25;
      const prof = PROFILES[type];
      const time = now - Math.round(Math.pow(rnd(), 1.6) * 23.5 * 3600_000) - 60_000 * (i % 5);
      const src = `198.51.100.${10 + Math.floor(rnd() * 5)}`;
      const status: AlertStatus = time < now - 2 * 3600_000 ? (rnd() < 0.5 ? 'Confirmed' : rnd() < 0.5 ? 'Dismissed' : 'Open') : 'Open';
      const assignee = status === 'Open' ? null : 'M. Shamoil';
      const history: AlertStep[] = [
        { time, title: 'Flow observed', desc: `${src} to 203.0.113.${10 + (i % 10)}:${prof.ports[0]}` },
        { time: time + 12, title: 'Scored by the model', desc: `${(p * 100).toFixed(1)}% attack` },
      ];
      if (status !== 'Open') history.push({ time: time + 600_000, title: `Marked ${status.toLowerCase()}`, desc: `By ${assignee}.` });
      items.push({
        id: 0, time, verdict: review ? 'review' : 'attack', type, src, dst: `203.0.113.${10 + (i % 10)}`, port: prof.ports[Math.floor(rnd() * prof.ports.length)],
        proto: prof.proto, service: prof.service, p, sbytes: Math.round(40 + rnd() * 9000), dbytes: Math.round(1 + rnd() * 2000), dur: +(rnd() * 3).toFixed(3),
        status, assignee, top: prof.why.map(([feature, w]) => ({ feature, contribution: +(w * (0.7 + rnd() * 0.6)).toFixed(2) })), history, notes: '',
      });
    }
    return items.sort((a, b) => b.time - a.time).map((a, idx) => ({ ...a, id: 5000 + (items.length - idx) }));
  }
}
