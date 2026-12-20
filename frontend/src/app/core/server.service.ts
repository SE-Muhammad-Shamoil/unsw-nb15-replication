import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { API_BASE_URL, usePhpBackend } from './env';
import { Flow } from './scoring';

export interface MonitorEvent {
  id: number;
  time: number;
  source: string;
  probability: number;
  level: 'normal' | 'watch' | 'alert' | 'critical';
  escalated: boolean;
  actions: { id: string; text: string; status: string }[];
  top: { feature: string; contribution: number }[];
  truth: string;
}

export interface ServerPrediction {
  probability: number;
  label: 'Attack' | 'Normal';
  engine: string;
  top_contributions?: { feature: string; contribution: number }[];
  warnings?: string[];
  /** Review band [low, high] when the model returns one. */
  band?: [number, number];
}

@Injectable({ providedIn: 'root' })
export class ServerService {
  private readonly http = inject(HttpClient);
  private readonly viaApi = usePhpBackend();
  private readonly apiBase = inject(API_BASE_URL);
  readonly baseUrl = signal(this.load());
  readonly online = signal<boolean | null>(null);

  private load(): string {
    if (this.viaApi) return this.apiBase;
    try {
      return localStorage.getItem('serverUrl') || 'http://localhost:5000';
    } catch {
      return 'http://localhost:5000';
    }
  }

  setBase(url: string): void {
    const clean = url.trim().replace(/\/+$/, '');
    this.baseUrl.set(clean);
    try {
      localStorage.setItem('serverUrl', clean);
    } catch {
      /* ignore */
    }
  }

  check(): void {
    this.http.get(`${this.baseUrl()}${this.viaApi ? '/api/health' : '/health'}`).subscribe({
      next: () => this.online.set(true),
      error: () => this.online.set(false),
    });
  }

  /** Full URL of the prediction endpoint: the PHP API's /api/predict, or the ML service's /predict when the mocks are used. */
  predictUrl(): string {
    return `${this.baseUrl()}${this.viaApi ? '/api/predict' : '/predict'}`;
  }

  predict(flow: Flow) {
    return this.http.post<ServerPrediction>(this.predictUrl(), flow);
  }

  reset() {
    return this.http.post(`${this.baseUrl()}/monitor/reset`, {});
  }

  ingest(flow: Flow, source: string, truth: string) {
    return this.http.post<MonitorEvent>(`${this.baseUrl()}/ingest`, { flow, source, truth });
  }

  probe(flow: Flow, feature: string, values: number[]) {
    return this.http.post<{ results: { value: number; probability: number }[] }>(`${this.baseUrl()}/probe`, {
      flow,
      feature,
      values,
    });
  }
}
