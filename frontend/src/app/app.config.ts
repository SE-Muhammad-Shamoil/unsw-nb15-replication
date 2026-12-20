import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideRouter, withHashLocation, withComponentInputBinding } from '@angular/router';
import { routes } from './app.routes';
import { AlertsApi } from './core/alerts';
import { AuthApi } from './core/auth';
import { usePhpBackend } from './core/env';
import { PhpAlerts } from './core/php/php-alerts';
import { PhpAuth } from './core/php/php-auth';
import { PhpPrevention } from './core/php/php-prevention';
import { apiInterceptor } from './core/php/session';
import { PreventionApi } from './core/prevention';

// Real PHP API for the local stack (default build, compose `web` image); mocks for the GitHub Pages build.
// The rule is in core/env.ts (usePhpBackend).
const backend = usePhpBackend()
  ? [
      { provide: AuthApi, useExisting: PhpAuth },
      { provide: AlertsApi, useExisting: PhpAlerts },
      { provide: PreventionApi, useExisting: PhpPrevention },
    ]
  : [];

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideHttpClient(withInterceptors([apiInterceptor])),
    ...backend,
    // hash routing keeps deep links working on a static host such as GitHub Pages
    provideRouter(routes, withHashLocation(), withComponentInputBinding()),
  ],
};
