import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { AgentCaptureSource, AgentHttpError, AgentTransport } from './capture';
import { HOSTED_BUILD, apiBaseUrl, usePhpBackend } from './env';
import { LiveReference } from './shift';

export const AGENT_PORT = 5055;
export const START_COMMAND = './scripts/live-agent.sh';

/** Origin of the agent's control API on the page's own host name (localhost or 127.0.0.1: both are allowed by the agent). */
export function agentBase(): string {
  const host = typeof location === 'undefined' ? 'localhost' : location.hostname;
  return `http://${host === '127.0.0.1' ? '127.0.0.1' : 'localhost'}:${AGENT_PORT}`;
}

async function call(url: string, init?: RequestInit): Promise<unknown> {
  // Plain fetch on purpose: no cookies, no CSRF header, nothing of the PHP session is ever sent to the agent.
  const r = await fetch(url, { ...init, credentials: 'omit', cache: 'no-store' });
  const body = (await r.json().catch(() => ({}))) as { error?: string; detail?: string };
  if (!r.ok) throw new AgentHttpError(r.status, body.error ?? `http_${r.status}`, body.detail ?? '');
  return body;
}

export class FetchTransport implements AgentTransport {
  constructor(
    private readonly agent: string,
    private readonly service: string,
  ) {}

  agentGet(path: string): Promise<unknown> {
    return call(this.agent + path);
  }

  agentPost(path: string, body: unknown): Promise<unknown> {
    return call(this.agent + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  }

  serviceGet(path: string): Promise<unknown> {
    return call(this.service + path);
  }
}

/**
 * Keeps the agent source fresh while somebody needs it (the Live page is open, or a capture is running) and
 * never otherwise. In the hosted build, or with the mock services, it does nothing: no request to this computer.
 */
@Injectable({ providedIn: 'root' })
export class AgentService {
  private readonly http = inject(HttpClient);
  /** Live capture exists only in the local app. */
  readonly enabled = !inject(HOSTED_BUILD) && usePhpBackend();
  readonly source = new AgentCaptureSource(new FetchTransport(agentBase(), apiBaseUrl()));
  readonly reference = signal<LiveReference | null>(null);
  private watchers = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private busy = false;

  /** Register interest in fresh agent state; call the returned function to release it. */
  watch(): () => void {
    if (!this.enabled) return () => undefined;
    this.watchers++;
    if (this.watchers === 1) {
      void this.loadReference();
      void this.cycle(true);
    }
    let released = false;
    return () => {
      if (released) return;
      released = true;
      this.watchers = Math.max(0, this.watchers - 1);
      if (this.watchers === 0 && this.timer) {
        clearTimeout(this.timer);
        this.timer = null;
      }
    };
  }

  /** One refresh now (used after start/stop). */
  async refreshNow(): Promise<void> {
    if (this.enabled) await this.source.refresh();
  }

  private async cycle(first = false): Promise<void> {
    if (this.busy && !first) return;
    this.busy = true;
    try {
      await this.source.refresh();
    } finally {
      this.busy = false;
    }
    if (this.watchers > 0) {
      // 2 s while an agent answers (the agent stops itself after 60 s without a poll), 5 s while looking for one
      this.timer = setTimeout(() => void this.cycle(), this.source.reachable() ? 2000 : 5000);
    }
  }

  private async loadReference(): Promise<void> {
    if (this.reference()) return;
    this.http.get<LiveReference>('model/live_reference.json').subscribe({ next: (r) => this.reference.set(r), error: () => undefined });
  }
}
