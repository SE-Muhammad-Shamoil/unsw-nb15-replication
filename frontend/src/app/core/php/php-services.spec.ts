import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { API_BASE_URL } from '../env';
import { PhpAlerts } from './php-alerts';
import { PhpAuth } from './php-auth';
import { PhpPrevention } from './php-prevention';
import { SessionStore, apiInterceptor } from './session';

const API = 'http://api.test';
const analyst = { id: 1, username: 'analyst', name: 'Analyst', role: 'analyst' as const, initials: 'AN' };
const alert = (id: number, status = 'Open') => ({
  id, time: 1, verdict: 'attack', type: 'DoS', src: '198.51.100.1', dst: '203.0.113.1', port: 80, proto: 'tcp', service: '-', p: 0.9,
  sbytes: 1, dbytes: 1, dur: 1, status, assignee: null, top: [], history: [], notes: '',
});

function setup(): HttpTestingController {
  TestBed.resetTestingModule();
  TestBed.configureTestingModule({
    providers: [provideHttpClient(withInterceptors([apiInterceptor])), provideHttpClientTesting(), { provide: API_BASE_URL, useValue: API }],
  });
  return TestBed.inject(HttpTestingController);
}

describe('PhpAuth', () => {
  let http: HttpTestingController;
  beforeEach(() => (http = setup()));
  afterEach(() => http.verify());

  it('restores the session through /api/auth/me and a 401 means signed out', () => {
    const auth = TestBed.inject(PhpAuth);
    http.expectOne(`${API}/api/auth/me`).flush({ user: analyst, csrf_token: 'tok' });
    expect(auth.user()?.username).toBe('analyst');
    expect(auth.canAct()).toBe(true);
    expect(auth.ready()).toBe(true);
  });

  it('is signed out and ready after a 401 on startup', () => {
    const auth = TestBed.inject(PhpAuth);
    http.expectOne(`${API}/api/auth/me`).flush({ error: 'x' }, { status: 401, statusText: 'Unauthorized' });
    expect(auth.user()).toBeNull();
    expect(auth.ready()).toBe(true);
  });

  it('maps 401 and 429 on login to plain messages, and sends credentials', async () => {
    const auth = TestBed.inject(PhpAuth);
    http.expectOne(`${API}/api/auth/me`).flush({}, { status: 401, statusText: 'x' });
    const bad = auth.login('analyst', 'nope');
    const r = http.expectOne(`${API}/api/auth/login`);
    expect(r.request.withCredentials).toBe(true);
    r.flush({ error: 'bad' }, { status: 401, statusText: 'x' });
    await expect(bad).rejects.toThrow('The username or password is wrong.');
    const slow = auth.login('analyst', 'nope');
    http.expectOne(`${API}/api/auth/login`).flush({}, { status: 429, statusText: 'x', headers: { 'Retry-After': '120' } });
    await expect(slow).rejects.toThrow(/Wait 2 min/);
  });

  it('adds the CSRF header to mutating requests only and clears the session on 401', async () => {
    const auth = TestBed.inject(PhpAuth);
    http.expectOne(`${API}/api/auth/me`).flush({ user: analyst, csrf_token: 'tok' });
    const alerts = TestBed.inject(PhpAlerts);
    TestBed.tick();
    http.expectOne(`${API}/api/alerts?limit=200`).flush({ alerts: [alert(1)], open_count: 1 });
    alerts.setStatus(1, 'Confirmed', 'Analyst');
    const patch = http.expectOne(`${API}/api/alerts/1`);
    expect(patch.request.headers.get('X-CSRF-Token')).toBe('tok');
    patch.flush({}, { status: 401, statusText: 'x' });
    expect(auth.user()).toBeNull();
    http.match(() => true);
  });
});

describe('PhpAlerts', () => {
  let http: HttpTestingController;
  beforeEach(() => {
    http = setup();
    TestBed.inject(SessionStore).set(analyst, 'tok');
  });
  afterEach(() => http.verify());

  it('loads the list when signed in and updates optimistically, then rolls back on failure', () => {
    const api = TestBed.inject(PhpAlerts);
    TestBed.tick();
    http.expectOne(`${API}/api/alerts?limit=200`).flush({ alerts: [alert(7), alert(8)], open_count: 2 });
    expect(api.alerts().length).toBe(2);
    expect(api.openCount()).toBe(2);
    api.setStatus(7, 'Confirmed', 'Analyst');
    expect(api.alerts().find((a) => a.id === 7)!.status).toBe('Confirmed');
    expect(api.openCount()).toBe(1);
    http.expectOne({ method: 'PATCH', url: `${API}/api/alerts/7` }).flush({ error: 'x' }, { status: 500, statusText: 'x' });
    expect(api.alerts().find((a) => a.id === 7)!.status).toBe('Open');
    http.match(() => true);
  });

  it('fetches the detail for an alert once', () => {
    const api = TestBed.inject(PhpAlerts);
    TestBed.tick();
    http.expectOne(`${API}/api/alerts?limit=200`).flush({ alerts: [], open_count: 0 });
    expect(api.get(9)).toBeUndefined();
    http.expectOne(`${API}/api/alerts/9`).flush({ ...alert(9), history: [{ time: 1, title: 'Flow observed', desc: '' }] });
    expect(api.get(9)!.history.length).toBe(1);
  });
});

describe('PhpPrevention', () => {
  let http: HttpTestingController;
  beforeEach(() => {
    http = setup();
    TestBed.inject(SessionStore).set(analyst, 'tok');
  });
  afterEach(() => http.verify());

  function load(api: PhpPrevention): void {
    TestBed.tick();
    http.expectOne(`${API}/api/incidents`).flush({ incidents: [] });
    http.expectOne(`${API}/api/suggestions`).flush({ suggestions: [{ id: 3, src: '1.2.3.4', step: 'Block', reason: 'r', confidence: 0.9 }] });
    http.expectOne(`${API}/api/actions`).flush({ actions: [], enforcement: 'dry', connected: false });
    expect(api.connected).toBe(false);
    expect(api.waitingCount()).toBe(1);
  }

  it('approve moves the suggestion into actions at once and swaps in the server action', () => {
    const api = TestBed.inject(PhpPrevention);
    load(api);
    const temp = api.approve(3)!;
    expect(api.waitingCount()).toBe(0);
    expect(api.actions()[0].id).toBe(temp.id);
    http.expectOne({ method: 'POST', url: `${API}/api/suggestions/3/approve` }).flush({ id: 40, src: '1.2.3.4', action: 'Block', target: '1.2.3.4', status: 'Simulated', startedAt: Date.now(), ttlMs: 900000, undone: false });
    expect(api.actions()[0].id).toBe(40);
  });

  it('rolls back approve, dismiss and mode on server errors', () => {
    const api = TestBed.inject(PhpPrevention);
    load(api);
    api.dismiss(3);
    expect(api.waitingCount()).toBe(0);
    http.expectOne(`${API}/api/suggestions/3/dismiss`).flush({}, { status: 409, statusText: 'x' });
    expect(api.waitingCount()).toBe(1);
    api.setEnforcement('enforce');
    expect(api.enforcement()).toBe('enforce');
    http.expectOne({ method: 'PUT', url: `${API}/api/prevention/mode` }).flush({}, { status: 403, statusText: 'x' });
    expect(api.enforcement()).toBe('dry');
    http.match(() => true);
  });
});
