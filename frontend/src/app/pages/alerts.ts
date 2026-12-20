import { Component, computed, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { AlertItem, AlertStatus, AlertsApi } from '../core/alerts';
import { AuthApi } from '../core/auth';
import { hhmmss } from '../core/format';
import { ATTACK_TYPES, VERDICT_WORD, formatP } from '../core/verdict';
import { ButtonDirective } from '../ui/button';
import { EmptyState } from '../ui/empty-state';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';
import { ProbBar } from '../ui/prob-bar';
import { SegmentedControl } from '../ui/segmented';
import { VerdictTag } from '../ui/verdict-tag';

const RANGES = [
  { value: '15', label: '15 min', ms: 15 * 60_000 },
  { value: '60', label: '1 h', ms: 3600_000 },
  { value: '1440', label: '24 h', ms: 24 * 3600_000 },
];

@Component({
  selector: 'app-alerts',
  imports: [PageHeader, Panel, SegmentedControl, VerdictTag, ProbBar, EmptyState, ButtonDirective, RouterLink],
  template: `
    <app-page-header crumb="Monitor / Alerts" title="Alerts" description="Attacks and unclear flows that need a decision.">
      <span class="status"><i aria-hidden="true"></i><span>{{ api.requiresSignIn ? 'From the server' : 'Sample traffic' }}</span></span>
    </app-page-header>

    @if (signedOut()) {
      <app-panel title="Alerts">
        <app-empty text="Sign in to view alerts."><a appBtn small routerLink="/login">Sign in</a></app-empty>
      </app-panel>
    } @else {

    <div class="filters">
      <span class="fl-label" id="st-l">Status</span>
      <app-segmented label="Status" [options]="statusOptions" [value]="status()" (changed)="status.set($any($event))" />
      <label class="fl-label" for="type-f">Type</label>
      <select id="type-f" (change)="type.set($any($event.target).value)" [value]="type()">
        <option value="">All types</option>
        @for (t of types; track t) { <option [value]="t">{{ t }}</option> }
      </select>
      <span class="fl-label" id="rg-l">Time range</span>
      <app-segmented label="Time range" [options]="rangeOptions" [value]="range()" (changed)="range.set($event)" />
    </div>

    <app-panel title="Alerts">
      <span panelMeta class="muted small count">{{ rows().length }} shown</span>
      <div class="tscroll">
        <table class="flows">
          <thead>
            <tr>
              <th class="c-time" scope="col">Time</th>
              <th scope="col">Verdict</th>
              <th scope="col">Type</th>
              <th class="c-src" scope="col">Source</th>
              <th class="c-dst" scope="col">Destination</th>
              <th class="c-p" scope="col">P(attack)</th>
              <th scope="col">Status</th>
              <th scope="col" class="c-src">Assignee</th>
            </tr>
          </thead>
          <tbody>
            @for (a of rows(); track a.id) {
              <tr class="row" (click)="go(a)">
                <td class="c-time num">{{ time(a) }}</td>
                <td>
                  <a class="rowbtn" [routerLink]="['/alerts', a.id]" [attr.aria-label]="label(a)" (click)="$event.stopPropagation()"><app-verdict-tag [verdict]="a.verdict" /></a>
                </td>
                <td class="c-type">{{ a.verdict === 'review' ? a.type + '?' : a.type }}</td>
                <td class="c-src num">{{ a.src }}</td>
                <td class="c-dst num">{{ a.dst }}:{{ a.port }}</td>
                <td class="c-p num"><app-prob-bar [p]="a.p" [verdict]="a.verdict" />{{ formatP(a.p) }}</td>
                <td>{{ a.status }}</td>
                <td class="c-src">{{ a.assignee ?? '–' }}</td>
              </tr>
            } @empty {
              <tr class="empty-row">
                <td colspan="8">
                  <app-empty text="No alerts match these filters.">
                    <button appBtn small type="button" (click)="clear()">Clear filters</button>
                  </app-empty>
                </td>
              </tr>
            }
          </tbody>
        </table>
      </div>
    </app-panel>
    }
  `,
})
export class AlertsPage {
  protected readonly api = inject(AlertsApi);
  private readonly auth = inject(AuthApi);
  protected readonly signedOut = computed(() => this.api.requiresSignIn && this.auth.ready() && !this.auth.user());
  private readonly router = inject(Router);
  protected readonly formatP = formatP;
  protected readonly types = ATTACK_TYPES;
  protected readonly status = signal<'all' | AlertStatus>('all');
  protected readonly type = signal('');
  protected readonly range = signal('1440');
  protected readonly statusOptions = [
    { value: 'all', label: 'All' },
    { value: 'Open', label: 'Open' },
    { value: 'Confirmed', label: 'Confirmed' },
    { value: 'Dismissed', label: 'Dismissed' },
  ];
  protected readonly rangeOptions = RANGES.map(({ value, label }) => ({ value, label }));

  protected readonly rows = computed(() => {
    const ms = RANGES.find((r) => r.value === this.range())!.ms;
    const since = Date.now() - ms;
    return this.api
      .alerts()
      .filter((a) => a.time >= since && (this.status() === 'all' || a.status === this.status()) && (!this.type() || a.type === this.type()));
  });

  protected time = (a: AlertItem): string => hhmmss(a.time);
  protected label = (a: AlertItem): string => `${VERDICT_WORD[a.verdict]}, ${a.type}, from ${a.src}, ${Math.round(a.p * 100)} percent, ${a.status}. Open alert ${a.id}.`;
  protected go(a: AlertItem): void {
    void this.router.navigate(['/alerts', a.id]);
  }
  protected clear(): void {
    this.status.set('all');
    this.type.set('');
    this.range.set('1440');
  }
}
