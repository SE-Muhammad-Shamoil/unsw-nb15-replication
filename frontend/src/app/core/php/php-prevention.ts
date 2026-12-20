import { HttpClient } from '@angular/common/http';
import { DestroyRef, Injectable, computed, effect, inject, signal, untracked } from '@angular/core';
import { API_BASE_URL } from '../env';
import { ActionStatus, Enforcement, Incident, PreventionApi, ResponseAction, Suggestion } from '../prevention';
import { POLL_MS } from './php-alerts';
import { SessionStore } from './session';

/**
 * Incidents, actions and suggestions from the PHP API (refetched every 5 s while signed in).
 * Approve, dismiss, undo, redo and the mode switch show their result at once and are rolled back if the server refuses.
 */
@Injectable({ providedIn: 'root' })
export class PhpPrevention extends PreventionApi {
  private readonly http = inject(HttpClient);
  private readonly base = inject(API_BASE_URL);
  private readonly session = inject(SessionStore);
  readonly requiresSignIn = true;
  private readonly clock = signal(Date.now());
  private readonly mode = signal<Enforcement>('dry');
  private readonly link = signal(false);
  private readonly acts = signal<ResponseAction[]>([]);
  private readonly sugg = signal<Suggestion[]>([]);
  private tempId = -1;
  private timer: ReturnType<typeof setInterval> | null = null;

  /** Taken from GET /api/actions: false until a real prevention engine is attached. */
  get connected(): boolean {
    return this.link();
  }
  readonly now = this.clock.asReadonly();
  readonly enforcement = this.mode.asReadonly();
  readonly incidents = signal<Incident[]>([]);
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

  constructor() {
    super();
    effect(() => {
      const signedIn = this.session.user() !== null;
      untracked(() => (signedIn ? this.startPolling() : this.reset()));
    });
    inject(DestroyRef).onDestroy(() => this.stopPolling());
  }

  private statusOf(a: ResponseAction): ActionStatus {
    if (a.undone || a.status === 'Undone') return 'Undone';
    if (this.clock() >= a.startedAt + a.ttlMs) return 'Expired';
    return a.status === 'Active' ? 'Active' : 'Simulated';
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
    this.acts.set([]);
    this.sugg.set([]);
    this.incidents.set([]);
    this.mode.set('dry');
    this.link.set(false);
  }

  refresh(): void {
    const b = `${this.base}/api`;
    this.http.get<{ incidents: Incident[] }>(`${b}/incidents`).subscribe({ next: (r) => this.incidents.set(r.incidents), error: () => undefined });
    this.http.get<{ suggestions: Suggestion[] }>(`${b}/suggestions`).subscribe({ next: (r) => this.sugg.set(r.suggestions), error: () => undefined });
    this.http.get<{ actions: ResponseAction[]; enforcement: Enforcement; connected: boolean }>(`${b}/actions`).subscribe({
      next: (r) => {
        this.acts.set(r.actions.map((a) => ({ ...a, undone: a.undone || a.status === 'Undone' })));
        this.mode.set(r.enforcement);
        this.link.set(r.connected);
      },
      error: () => undefined,
    });
  }

  tick(): void {
    this.clock.set(Date.now());
  }

  setEnforcement(mode: Enforcement): void {
    const prev = this.mode();
    this.mode.set(mode);
    this.http.put<{ enforcement: Enforcement; connected: boolean }>(`${this.base}/api/prevention/mode`, { enforcement: mode }).subscribe({
      next: (r) => {
        this.mode.set(r.enforcement);
        this.link.set(r.connected);
      },
      error: () => this.mode.set(prev),
    });
  }

  approve(id: number): ResponseAction | null {
    const s = this.sugg().find((x) => x.id === id);
    if (!s) return null;
    const temp: ResponseAction = {
      id: this.tempId--, src: s.src, action: s.step, target: s.src, status: this.mode() === 'enforce' ? 'Active' : 'Simulated',
      startedAt: Date.now(), ttlMs: 15 * 60_000, undone: false,
    };
    this.sugg.update((l) => l.filter((x) => x.id !== id));
    this.acts.update((l) => [temp, ...l]);
    this.http.post<ResponseAction>(`${this.base}/api/suggestions/${id}/approve`, {}).subscribe({
      next: (a) => this.acts.update((l) => l.map((x) => (x.id === temp.id ? { ...a, undone: false } : x))),
      error: () => {
        this.acts.update((l) => l.filter((x) => x.id !== temp.id));
        this.sugg.update((l) => [s, ...l]);
        this.refresh();
      },
    });
    return temp;
  }

  dismiss(id: number): void {
    const s = this.sugg().find((x) => x.id === id);
    this.sugg.update((l) => l.filter((x) => x.id !== id));
    this.http.post(`${this.base}/api/suggestions/${id}/dismiss`, {}).subscribe({
      error: () => {
        if (s) this.sugg.update((l) => [s, ...l]);
        this.refresh();
      },
    });
  }

  undo(id: number): void {
    this.toggle(id, true);
  }

  redo(id: number): void {
    this.toggle(id, false);
  }

  private toggle(id: number, undone: boolean): void {
    const prev = this.acts().find((a) => a.id === id);
    if (!prev || id < 0) return;
    this.acts.update((l) => l.map((a) => (a.id === id ? { ...a, undone, startedAt: undone ? a.startedAt : Date.now() } : a)));
    this.http.post<ResponseAction>(`${this.base}/api/actions/${id}/${undone ? 'undo' : 'redo'}`, {}).subscribe({
      next: (a) => this.acts.update((l) => l.map((x) => (x.id === id ? { ...a, undone: a.status === 'Undone' } : x))),
      error: () => {
        this.acts.update((l) => l.map((a) => (a.id === id ? prev : a)));
        this.refresh();
      },
    });
  }
}
