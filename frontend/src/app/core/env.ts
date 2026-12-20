import { InjectionToken } from '@angular/core';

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
