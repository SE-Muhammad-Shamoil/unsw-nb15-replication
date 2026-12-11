import { Routes } from '@angular/router';
import { HomePage } from './pages/home';
import { LivePage } from './pages/live';
import { MethodPage } from './pages/method';
import { ResultsPage } from './pages/results';
import { TryPage } from './pages/try';

export const routes: Routes = [
  { path: '', component: HomePage, title: 'Home · UNSW-NB15 replication' },
  { path: 'try', component: TryPage, title: 'Try it · UNSW-NB15 replication' },
  { path: 'live', component: LivePage, title: 'Live monitor · UNSW-NB15 replication' },
  { path: 'results', component: ResultsPage, title: 'Results · UNSW-NB15 replication' },
  { path: 'method', component: MethodPage, title: 'Method · UNSW-NB15 replication' },
  { path: '**', redirectTo: '' },
];
