import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Flow } from './scoring';

export interface ServerPrediction {
  probability: number;
  label: 'Attack' | 'Normal';
  engine: string;
  top_contributions?: { feature: string; contribution: number }[];
  warnings?: string[];
}

@Injectable({ providedIn: 'root' })
export class ServerService {
  private readonly http = inject(HttpClient);
  readonly baseUrl = signal(this.load());
  readonly online = signal<boolean | null>(null);

  private load(): string {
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
    this.http.get(`${this.baseUrl()}/health`).subscribe({
      next: () => this.online.set(true),
      error: () => this.online.set(false),
    });
  }

  predict(flow: Flow) {
    return this.http.post<ServerPrediction>(`${this.baseUrl()}/predict`, flow);
  }

  probe(flow: Flow, feature: string, values: number[]) {
    return this.http.post<{ results: { value: number; probability: number }[] }>(`${this.baseUrl()}/probe`, {
      flow,
      feature,
      values,
    });
  }
}
