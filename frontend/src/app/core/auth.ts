import { Injectable, Signal, computed, inject, signal } from '@angular/core';

export type Role = 'viewer' | 'analyst';
export interface User {
  name: string;
  username: string;
  role: Role;
  initials: string;
}

/** Sign-in contract. PhpAuth (core/php) talks to the PHP session API; MockAuth is used by the hosted build. */
@Injectable({ providedIn: 'root', useFactory: () => inject(MockAuth) })
export abstract class AuthApi {
  abstract readonly user: Signal<User | null>;
  /** Analysts can confirm, dismiss and undo. Viewers and signed-out visitors are read only. */
  abstract readonly canAct: Signal<boolean>;
  /** False until the stored session has been checked (the PHP version asks the server once at startup). */
  abstract readonly ready: Signal<boolean>;
  abstract login(username: string, password: string): Promise<User>;
  abstract logout(): void;
}

const MOCK_USERS: Record<string, User> = {
  analyst: { name: 'M. Shamoil', username: 'analyst', role: 'analyst', initials: 'MS' },
  viewer: { name: 'Guest viewer', username: 'viewer', role: 'viewer', initials: 'GV' },
};

/** MOCK. Accepts the two sample accounts with any non-empty password. Replace with the PHP session API. */
@Injectable({ providedIn: 'root' })
export class MockAuth extends AuthApi {
  private readonly current = signal<User | null>(this.restore());
  readonly user = this.current.asReadonly();
  readonly ready = signal(true).asReadonly();
  readonly canAct = computed(() => this.current()?.role === 'analyst');

  private restore(): User | null {
    try {
      const name = sessionStorage.getItem('flowwatch.user');
      return name ? (MOCK_USERS[name] ?? null) : null;
    } catch {
      return null;
    }
  }

  async login(username: string, password: string): Promise<User> {
    const u = MOCK_USERS[username.trim().toLowerCase()];
    if (!u || !password) throw new Error('The username or password is wrong.');
    this.current.set(u);
    try {
      sessionStorage.setItem('flowwatch.user', u.username);
    } catch {
      /* session only */
    }
    return u;
  }

  logout(): void {
    this.current.set(null);
    try {
      sessionStorage.removeItem('flowwatch.user');
    } catch {
      /* session only */
    }
  }
}
