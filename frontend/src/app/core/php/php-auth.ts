import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, computed, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { AuthApi, User } from '../auth';
import { API_BASE_URL } from '../env';
import { SessionStore } from './session';

interface Session {
  user: User;
  csrf_token: string;
}

/** Sign-in against the PHP session API (HttpOnly cookie plus CSRF token). */
@Injectable({ providedIn: 'root' })
export class PhpAuth extends AuthApi {
  private readonly http = inject(HttpClient);
  private readonly base = inject(API_BASE_URL);
  private readonly session = inject(SessionStore);
  readonly user = this.session.user.asReadonly();
  readonly ready = this.session.ready.asReadonly();
  readonly canAct = computed(() => this.user()?.role === 'analyst');

  constructor() {
    super();
    this.restore();
  }

  /** Restores the session at startup. 401 means signed out. */
  private restore(): void {
    this.http.get<Session>(`${this.base}/api/auth/me`).subscribe({
      next: (s) => {
        this.session.set(s.user, s.csrf_token);
        this.session.ready.set(true);
      },
      error: () => this.session.ready.set(true),
    });
  }

  async login(username: string, password: string): Promise<User> {
    try {
      const s = await firstValueFrom(this.http.post<Session>(`${this.base}/api/auth/login`, { username: username.trim(), password }));
      this.session.set(s.user, s.csrf_token);
      this.session.ready.set(true);
      return s.user;
    } catch (e) {
      const status = e instanceof HttpErrorResponse ? e.status : -1;
      if (status === 401) throw new Error('The username or password is wrong.');
      if (status === 429) {
        const wait = Number((e as HttpErrorResponse).headers?.get('Retry-After'));
        throw new Error(`Too many failed attempts. Wait ${wait > 0 ? Math.ceil(wait / 60) + ' min' : 'a few minutes'} and try again.`);
      }
      if (status === 0) throw new Error('Cannot reach the server. Is the stack running?');
      throw new Error('Sign-in failed. Try again.');
    }
  }

  logout(): void {
    this.http.post(`${this.base}/api/auth/logout`, {}).subscribe({ error: () => undefined });
    this.session.clear();
  }
}
