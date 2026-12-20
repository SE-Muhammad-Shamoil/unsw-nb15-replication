import { HttpClient } from '@angular/common/http';
import { DestroyRef, Injectable, inject } from '@angular/core';
import { AuthApi } from './auth';
import { API_BASE_URL, usePhpBackend } from './env';
import { LiveFlow } from './flow';
import { Flow } from './scoring';

const FLUSH_MS = 2000;
const MAX_BATCH = 100;

/**
 * Sends flows the Live page flagged (attack or review) to POST /api/ingest so they become alerts.
 * Only when the app runs against the PHP API and the user is an analyst; otherwise it does nothing.
 * Flows are batched and sent every 2 s. A failure is dropped (the Live page keeps its own list).
 */
@Injectable({ providedIn: 'root' })
export class FlagIngest {
  private readonly http = inject(HttpClient);
  private readonly auth = inject(AuthApi);
  private readonly base = inject(API_BASE_URL);
  private readonly enabled = usePhpBackend();
  private queue: { flow: Flow; src: string; dst: string; port: number; time: number; label?: string }[] = [];
  private timer: ReturnType<typeof setTimeout> | null = null;

  constructor() {
    inject(DestroyRef).onDestroy(() => this.timer && clearTimeout(this.timer));
  }

  flag(f: LiveFlow, features: Flow): void {
    if (!this.enabled || !this.auth.canAct() || f.verdict === 'normal') return;
    this.queue.push({ flow: features, src: f.src, dst: f.dst, port: f.port, time: f.time, ...(f.type ? { label: f.type } : {}) });
    this.timer ??= setTimeout(() => this.flush(), FLUSH_MS);
  }

  flush(): void {
    this.timer = null;
    const batch = this.queue.splice(0, MAX_BATCH);
    if (!batch.length) return;
    this.http.post(`${this.base}/api/ingest`, { source: 'flowwatch-live', flows: batch }).subscribe({ error: () => undefined });
    if (this.queue.length) this.timer = setTimeout(() => this.flush(), FLUSH_MS);
  }
}
