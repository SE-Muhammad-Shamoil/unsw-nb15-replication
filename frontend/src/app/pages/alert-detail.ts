import { Component, computed, effect, inject, input, numberAttribute, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AlertStatus, AlertsApi } from '../core/alerts';
import { AuthApi } from '../core/auth';
import { duration, featureLabel, hhmmss, int } from '../core/format';
import { DEFAULT_BAND, formatP } from '../core/verdict';
import { ButtonDirective } from '../ui/button';
import { ContributionBars } from '../ui/contribution-bars';
import { EmptyState } from '../ui/empty-state';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';
import { ProbabilityMeter } from '../ui/probability-meter';
import { Timeline, TimelineStep } from '../ui/timeline';
import { ToastService } from '../ui/toast';
import { VerdictTag } from '../ui/verdict-tag';

@Component({
  selector: 'app-alert-detail',
  imports: [PageHeader, Panel, VerdictTag, ProbabilityMeter, ContributionBars, Timeline, ButtonDirective, EmptyState, RouterLink],
  template: `
    @if (alert(); as a) {
      <app-page-header [crumb]="'Monitor / Alerts / #' + a.id" [title]="'Alert #' + a.id" [description]="a.status + (a.assignee ? ', ' + a.assignee : '')">
        <a appBtn routerLink="/alerts">Back to alerts</a>
        @if (auth.canAct()) {
          <button appBtn="primary" type="button" [disabled]="a.status === 'Confirmed'" (click)="set('Confirmed')">Confirm attack</button>
          <button appBtn type="button" [disabled]="a.status === 'Dismissed'" (click)="set('Dismissed')">Dismiss as normal</button>
        }
      </app-page-header>
      @if (!auth.canAct()) { <p class="note-line" style="margin: 0 0 12px">Read only. Sign in as an analyst to confirm or dismiss.</p> }
      <div class="split wide">
        <app-panel title="Flow">
          <div class="pt-body">
            <div class="dhero">
              <app-verdict-tag [verdict]="a.verdict" [big]="true" />
              <span class="dtype">{{ a.verdict === 'review' ? a.type + '?' : a.type }}</span>
              <span class="dp num">{{ formatP(a.p, 1) }}<small>P(attack)</small></span>
            </div>
            <div style="margin-top: 14px"><app-probability-meter [p]="a.p" [band]="band" /></div>
            <h3 class="dsec">Connection</h3>
            <dl class="kv2">
              <div><dt>Source</dt><dd class="num">{{ a.src }}</dd></div>
              <div><dt>Destination</dt><dd class="num">{{ a.dst }}:{{ a.port }}</dd></div>
              <div><dt>Protocol</dt><dd>{{ a.proto.toUpperCase() }}{{ a.service !== '-' ? ', ' + a.service : '' }}</dd></div>
              <div><dt>Duration</dt><dd class="num">{{ dur(a.dur) }}</dd></div>
              <div><dt>Bytes sent</dt><dd class="num">{{ int(a.sbytes) }}</dd></div>
              <div><dt>Bytes returned</dt><dd class="num">{{ int(a.dbytes) }}</dd></div>
            </dl>
            <h3 class="dsec">Why the model scored it this way</h3>
            <app-contribution-bars [items]="why()" />
          </div>
        </app-panel>
        <div>
          <app-panel title="Analyst notes">
            <div class="pt-body">
              <label class="lab" for="notes">Notes on this alert</label>
              <textarea id="notes" class="input" [value]="draft()" [disabled]="!auth.canAct()" (input)="draft.set($any($event.target).value)"></textarea>
              <div class="dactions" style="border: 0; padding-top: 0">
                <button appBtn type="button" [disabled]="!auth.canAct() || draft() === a.notes" (click)="save()">Save note</button>
              </div>
            </div>
          </app-panel>
          <app-panel title="Status history">
            <div class="pt-body"><app-timeline [steps]="steps()" /></div>
          </app-panel>
        </div>
      </div>
    } @else {
      <app-page-header crumb="Monitor / Alerts" [title]="signedOut() ? 'Sign in to view' : 'Alert not found'" />
      <app-panel title="Alert">
        <app-empty [text]="signedOut() ? 'Sign in to view this alert.' : 'This alert does not exist.'"><a appBtn small routerLink="/alerts">Back to alerts</a></app-empty>
      </app-panel>
    }
  `,
})
export class AlertDetailPage {
  readonly id = input.required({ transform: numberAttribute });
  private readonly api = inject(AlertsApi);
  protected readonly auth = inject(AuthApi);
  private readonly toast = inject(ToastService);
  protected readonly formatP = formatP;
  protected readonly int = int;
  protected readonly dur = duration;
  protected readonly band = DEFAULT_BAND;
  protected readonly draft = signal('');

  protected readonly signedOut = computed(() => this.api.requiresSignIn && this.auth.ready() && !this.auth.user());
  protected readonly alert = computed(() => this.api.get(this.id()));
  protected readonly why = computed(() =>
    [...(this.alert()?.top ?? [])].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution)).map((t) => ({ label: featureLabel(t.feature), value: t.contribution })),
  );
  protected readonly steps = computed<TimelineStep[]>(() => {
    const a = this.alert();
    if (!a) return [];
    const steps: TimelineStep[] = a.history.map((h) => ({ time: hhmmss(h.time), title: h.title, desc: h.desc, done: true }));
    if (a.status === 'Open') steps.push({ time: 'now', title: 'Waiting for an analyst', desc: 'Confirm or dismiss this alert.', done: false });
    return steps;
  });

  constructor() {
    effect(() => this.draft.set(this.alert()?.notes ?? ''));
  }

  protected set(s: AlertStatus): void {
    this.api.setStatus(this.id(), s, this.auth.user()?.name ?? 'Analyst');
    this.toast.show(`Alert #${this.id()} marked ${s.toLowerCase()}.`);
  }

  protected save(): void {
    this.api.setNotes(this.id(), this.draft());
    this.toast.show('Note saved.');
  }
}
