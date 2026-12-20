import { TestBed } from '@angular/core/testing';
import { describe, expect, it, beforeEach } from 'vitest';
import { AlertsApi } from './alerts';
import { AuthApi } from './auth';
import { PreventionApi } from './prevention';

describe('mock auth', () => {
  beforeEach(() => {
    sessionStorage.clear();
    TestBed.resetTestingModule();
  });

  it('an analyst can act and a viewer cannot', async () => {
    const auth = TestBed.inject(AuthApi);
    expect(auth.canAct()).toBe(false);
    await auth.login('viewer', 'x');
    expect(auth.canAct()).toBe(false);
    await auth.login('analyst', 'x');
    expect(auth.canAct()).toBe(true);
    auth.logout();
    expect(auth.user()).toBeNull();
  });

  it('rejects unknown users and empty passwords', async () => {
    const auth = TestBed.inject(AuthApi);
    await expect(auth.login('nobody', 'x')).rejects.toThrow();
    await expect(auth.login('analyst', '')).rejects.toThrow();
  });
});

describe('mock alerts', () => {
  it('sets status, records history and keeps the open count in step', () => {
    TestBed.resetTestingModule();
    const api = TestBed.inject(AlertsApi);
    const open = api.alerts().find((a) => a.status === 'Open')!;
    const before = api.openCount();
    api.setStatus(open.id, 'Confirmed', 'Tester');
    expect(api.get(open.id)!.status).toBe('Confirmed');
    expect(api.get(open.id)!.history.at(-1)!.title).toBe('Marked confirmed');
    expect(api.openCount()).toBe(before - 1);
  });
});

describe('mock prevention', () => {
  it('approving moves a suggestion into the actions, undo and redo toggle it', () => {
    TestBed.resetTestingModule();
    const api = TestBed.inject(PreventionApi);
    expect(api.connected).toBe(false);
    const s = api.suggestions()[0];
    const waiting = api.waitingCount();
    const a = api.approve(s.id)!;
    expect(api.waitingCount()).toBe(waiting - 1);
    expect(api.actions().find((x) => x.id === a.id)!.status).toBe('Simulated');
    api.undo(a.id);
    expect(api.actions().find((x) => x.id === a.id)!.status).toBe('Undone');
    expect(api.stats().undone).toBeGreaterThan(0);
    api.redo(a.id);
    expect(api.actions().find((x) => x.id === a.id)!.status).toBe('Simulated');
  });

  it('enforce mode makes approved actions Active', () => {
    TestBed.resetTestingModule();
    const api = TestBed.inject(PreventionApi);
    api.setEnforcement('enforce');
    const a = api.approve(api.suggestions()[0].id)!;
    expect(api.actions().find((x) => x.id === a.id)!.status).toBe('Active');
  });
});
