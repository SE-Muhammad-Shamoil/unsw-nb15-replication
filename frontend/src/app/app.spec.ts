import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { describe, expect, it } from 'vitest';
import { App } from './app';
import { routes } from './app.routes';

describe('App shell', () => {
  it('renders the grouped navigation, the brand and a hidden capture bar', async () => {
    TestBed.configureTestingModule({
      providers: [provideRouter(routes), provideHttpClient(), provideHttpClientTesting()],
    });
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const links = [...el.querySelectorAll('nav a')].map((a) => a.querySelector('span')?.textContent?.trim());
    expect(links).toEqual(['Overview', 'Live traffic', 'Alerts', 'Prevention', 'Try a flow', 'Results', 'Method']);
    expect(el.querySelector('.wsn')?.textContent).toBe('Flowwatch');
    const bar = el.querySelector('.capbar') as HTMLElement;
    expect(bar.classList.contains('on')).toBe(false);
    expect(bar.hasAttribute('inert')).toBe(true);
  });

  it('defines every page route with a "· Flowwatch" title', () => {
    const titled = routes.filter((r) => r.path !== '**');
    expect(titled.map((r) => r.path)).toEqual(['', 'try', 'live', 'prevention', 'alerts', 'alerts/:id', 'results', 'method', 'login']);
    for (const r of titled) expect(String(r.title)).toMatch(/ · Flowwatch$/);
  });
});
