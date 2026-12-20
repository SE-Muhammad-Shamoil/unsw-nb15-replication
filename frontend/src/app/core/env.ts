import { InjectionToken } from '@angular/core';
import { environment } from '../../environments/environment';

/**
 * True when the app is served from a public static host (the GitHub Pages build) and not from the local app.
 * Local capture and the server engine only make sense next to the local app.
 */
export const HOSTED_BUILD = new InjectionToken<boolean>('HOSTED_BUILD', {
  providedIn: 'root',
  factory: () => {
    const host = typeof location === 'undefined' ? 'localhost' : location.hostname;
    const local = host === 'localhost' || host === '127.0.0.1' || host === '[::1]' || host.endsWith('.localhost');
    return !local;
  },
});

/**
 * Decides whether sign-in, alerts and prevention use the real PHP API or the in-browser mocks.
 * Rules, in order:
 *  1. A build with a non-root `<base href>` (`ng build --base-href /unsw-nb15-replication/`) is the
 *     GitHub Pages build. There is no PHP there, so mocks.
 *  2. Otherwise `environment.usePhpBackend` decides (true by default, false for `--configuration pages`).
 */
export function usePhpBackend(): boolean {
  if (typeof document !== 'undefined') {
    try {
      const path = new URL(document.baseURI).pathname;
      if (path !== '/') return false;
    } catch {
      /* no document base: fall through */
    }
  }
  return environment.usePhpBackend;
}

/** Origin of the PHP API, no trailing slash. */
export function apiBaseUrl(): string {
  const set = environment.apiBaseUrl.trim().replace(/\/+$/, '');
  if (set) return set;
  const loc = typeof location === 'undefined' ? null : location;
  return `${loc?.protocol ?? 'http:'}//${loc?.hostname ?? 'localhost'}:8080`;
}

export const API_BASE_URL = new InjectionToken<string>('API_BASE_URL', { providedIn: 'root', factory: apiBaseUrl });
