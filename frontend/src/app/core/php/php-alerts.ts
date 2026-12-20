import { HttpClient } from '@angular/common/http';
import { DestroyRef, Injectable, effect, inject, signal, untracked } from '@angular/core';
import { AlertItem, AlertStatus, AlertsApi } from '../alerts';
import { API_BASE_URL } from '../env';
import { SessionStore } from './session';

export const POLL_MS = 5000;

interface ListReply {
  alerts: AlertItem[];
  open_count: number;
}

/** Alerts from the PHP API. Lists are refetched every 5 s while signed in; changes show at once and are confirmed by the server. */
@Injectable({ providedIn: 'root' })
export class PhpAlerts extends AlertsApi {
  private readonly http = inject(HttpClient);
  private readonly base = inject(API_BASE_URL);
  private readonly session = inject(SessionStore);
  readonly requiresSignIn = true;
  private readonly list = signal<AlertItem[]>([]);
  private readonly details = signal<Record<number, AlertItem>>({});
  private readonly requested = new Set<number>();
  private readonly serverOpen = signal(0);
  readonly alerts = this.list.asReadonly();
  readonly openCount = this.serverOpen.asReadonly();
  private timer: ReturnType<typeof setInterval> | null = null;

  constructor() {
    super();
    effect(() => {
      const signedIn = this.session.user() !== null;
      untracked(() => (signedIn ? this.startPolling() : this.reset()));
    });
    inject(DestroyRef).onDestroy(() => this.stopPolling());
  }

  private startPolling(): void {
    this.stopPolling();
    this.refresh();
    this.timer = setInterval(() => {
      if (typeof document === 'undefined' || document.visibilityState !== 'hidden') this.refresh();
    }, POLL_MS);
  }

  private stopPolling(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }

  private reset(): void {
    this.stopPolling();
    this.list.set([]);
    this.details.set({});
    this.requested.clear();
    this.serverOpen.set(0);
  }

  refresh(): void {
    this.http.get<ListReply>(`${this.base}/api/alerts?limit=200`).subscribe({
      next: (r) => {
        this.list.set(r.alerts);
        this.serverOpen.set(r.open_count);
      },
      error: () => undefined,
    });
  }

  private peek(id: number): AlertItem | undefined {
    return this.details()[id] ?? this.list().find((a) => a.id === id);
  }

  get(id: number): AlertItem | undefined {
    const detail = this.details()[id];
    const row = this.list().find((a) => a.id === id);
    if (!detail && this.session.user() && !this.requested.has(id)) {
      this.requested.add(id);
      this.http.get<AlertItem>(`${this.base}/api/alerts/${id}`).subscribe({
        next: (a) => this.details.update((d) => ({ ...d, [id]: a })),
        error: () => this.requested.delete(id),
      });
    }
    return detail ?? row;
  }

  private patchLocal(id: number, change: Partial<AlertItem>): void {
    this.list.update((l) => l.map((a) => (a.id === id ? { ...a, ...change } : a)));
    this.details.update((d) => (d[id] ? { ...d, [id]: { ...d[id], ...change } } : d));
  }

  setStatus(id: number, status: AlertStatus, by: string): void {
    const before = this.peek(id);
    if (!before) return;
    const prev = { status: before.status, assignee: before.assignee, history: before.history };
    this.patchLocal(id, {
      status,
      assignee: by,
      history: [...before.history, { time: Date.now(), title: `Marked ${status.toLowerCase()}`, desc: `By ${by}.` }],
    });
    this.serverOpen.update((n) => Math.max(0, n + (status === 'Open' ? 1 : 0) - (prev.status === 'Open' ? 1 : 0)));
    this.http.patch<AlertItem>(`${this.base}/api/alerts/${id}`, { status }).subscribe({
      next: (a) => {
        this.details.update((d) => ({ ...d, [id]: a }));
        this.list.update((l) => l.map((x) => (x.id === id ? { ...a, history: [] } : x)));
        this.refresh();
      },
      error: () => {
        this.patchLocal(id, prev);
        this.refresh();
      },
    });
  }

  setNotes(id: number, notes: string): void {
    const before = this.peek(id);
    if (!before) return;
    const prev = before.notes;
    this.patchLocal(id, { notes });
    this.http.patch<AlertItem>(`${this.base}/api/alerts/${id}`, { notes }).subscribe({
      next: (a) => this.details.update((d) => ({ ...d, [id]: a })),
      error: () => this.patchLocal(id, { notes: prev }),
    });
  }
}
