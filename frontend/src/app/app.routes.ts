import { Routes } from '@angular/router';

const TITLE = 'Flowwatch';

export const routes: Routes = [
  { path: '', title: `Overview · ${TITLE}`, loadComponent: () => import('./pages/overview').then((m) => m.OverviewPage) },
  { path: 'try', title: `Try a flow · ${TITLE}`, loadComponent: () => import('./pages/try').then((m) => m.TryPage) },
  { path: 'live', title: `Live traffic · ${TITLE}`, loadComponent: () => import('./pages/live').then((m) => m.LivePage) },
  { path: 'prevention', title: `Prevention · ${TITLE}`, loadComponent: () => import('./pages/prevention').then((m) => m.PreventionPage) },
  { path: 'alerts', title: `Alerts · ${TITLE}`, loadComponent: () => import('./pages/alerts').then((m) => m.AlertsPage) },
  { path: 'alerts/:id', title: `Alert · ${TITLE}`, loadComponent: () => import('./pages/alert-detail').then((m) => m.AlertDetailPage) },
  { path: 'results', title: `Results · ${TITLE}`, loadComponent: () => import('./pages/results').then((m) => m.ResultsPage) },
  { path: 'method', title: `Method · ${TITLE}`, loadComponent: () => import('./pages/method').then((m) => m.MethodPage) },
  { path: 'login', title: `Sign in · ${TITLE}`, loadComponent: () => import('./pages/login').then((m) => m.LoginPage) },
  { path: '**', redirectTo: '' },
];
