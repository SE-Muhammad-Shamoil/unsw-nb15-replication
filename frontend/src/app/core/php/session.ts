import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { catchError, throwError } from 'rxjs';
import { ToastService } from '../../ui/toast';
import { User } from '../auth';
import { API_BASE_URL } from '../env';

/** Signed-in user and CSRF token as the PHP session reports them. Shared by the interceptor and PhpAuth. */
@Injectable({ providedIn: 'root' })
export class SessionStore {
  readonly user = signal<User | null>(null);
  /** False until the first GET /api/auth/me has answered (so pages do not flash "signed out"). */
  readonly ready = signal(false);
  csrf = '';

  set(user: User, csrf: string): void {
    this.csrf = csrf;
    this.user.set(user);
  }

  clear(): void {
    this.csrf = '';
    this.user.set(null);
  }
}

const MUTATING = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);
let lastToast = { text: '', at: 0 };

/** Plain-language text for an API failure, or '' when the caller shows its own message. */
export function apiErrorText(e: HttpErrorResponse): string {
  if (e.status === 429) {
    const wait = Number(e.headers?.get('Retry-After'));
    return `Too many requests. ${wait > 0 ? `Try again in ${wait} s.` : 'Wait a moment and try again.'}`;
  }
  if (e.status === 0) return 'Cannot reach the server. Is the stack running?';
  if (e.status === 403) return 'The server refused this action. Sign in again as an analyst.';
  if (e.status >= 500) return 'The server had a problem. Try again in a moment.';
  return '';
}

/**
 * For requests to the PHP API: sends the session cookie, adds X-CSRF-Token to state-changing requests,
 * turns 401 into the signed-out state and shows one toast per distinct failure (not repeated within 10 s).
 */
export const apiInterceptor: HttpInterceptorFn = (req, next) => {
  const base = inject(API_BASE_URL);
  if (!req.url.startsWith(base + '/api/')) return next(req);
  const session = inject(SessionStore);
  const toast = inject(ToastService);
  let r = req.clone({ withCredentials: true });
  if (MUTATING.has(req.method) && session.csrf) r = r.clone({ setHeaders: { 'X-CSRF-Token': session.csrf } });
  const path = req.url.slice(base.length);
  const quiet = path.startsWith('/api/auth/') || path.startsWith('/api/predict');
  return next(r).pipe(
    catchError((e: unknown) => {
      if (e instanceof HttpErrorResponse) {
        if (e.status === 401 && path !== '/api/auth/login') session.clear();
        const text = quiet ? '' : apiErrorText(e);
        if (text && (text !== lastToast.text || Date.now() - lastToast.at > 10_000)) {
          lastToast = { text, at: Date.now() };
          toast.show(text);
        }
      }
      return throwError(() => e);
    }),
  );
};
