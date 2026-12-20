import { Component, OnDestroy, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthApi } from '../core/auth';
import { hhmmss } from '../core/format';
import { Enforcement, Incident, PreventionApi, ResponseAction, Suggestion } from '../core/prevention';
import { reducedMotion } from '../core/motion';
import { formatP } from '../core/verdict';
import { ButtonDirective } from '../ui/button';
import { Dialog } from '../ui/dialog';
import { EmptyState } from '../ui/empty-state';
import { Kpi, KpiStrip } from '../ui/kpi';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';
import { ProbBar } from '../ui/prob-bar';
import { SegmentedControl } from '../ui/segmented';
import { Timeline, TimelineStep } from '../ui/timeline';
import { ToastService } from '../ui/toast';
import { VerdictTag } from '../ui/verdict-tag';

const left = (a: ResponseAction, now: number): number => Math.max(0, a.startedAt + a.ttlMs - now);
const clockText = (ms: number): string => `${Math.floor(ms / 60000)}:${String(Math.floor((ms % 60000) / 1000)).padStart(2, '0')}`;

@Component({
  selector: 'app-prevention',
  imports: [PageHeader, Panel, SegmentedControl, KpiStrip, Kpi, VerdictTag, ProbBar, Timeline, ButtonDirective, Dialog, EmptyState, RouterLink],
  template: `
    <app-page-header crumb="Monitor / Prevention" title="Prevention" description="What the system did on its own, and the next steps it suggests for you to approve.">
      <span class="status"><i aria-hidden="true"></i><span>{{ api.requiresSignIn ? 'From the server' : 'Sample traffic' }}</span></span>
      <span class="fl-label" id="enf-l">Enforcement</span>
      <app-segmented label="Enforcement" [options]="enforceOptions" [value]="api.enforcement()" (changed)="chooseMode($event)" />
    </app-page-header>

    @if (signedOut()) {
      <app-panel title="Prevention">
        <app-empty text="Sign in to view prevention."><a appBtn small routerLink="/login">Sign in</a></app-empty>
      </app-panel>
    } @else {
    @if (api.enforcement() === 'enforce') {
      <div class="enforce-strip" role="status">
        @if (api.connected) { Enforcing. Blocks are real and expire automatically. }
        @else { Enforce preview. Nothing is blocked, because the prevention engine is not connected yet. }
      </div>
    }

    <app-kpi-strip label="Prevention counters">
      <app-kpi label="Active responses" [value]="String(api.stats().active)" delta="Dry run unless enforcing" />
      <app-kpi label="Expiring in 5 min" tone="review" [value]="String(api.stats().expiring)" delta="Each one ends on its own" />
      <app-kpi label="Suggestions waiting" [value]="String(api.stats().waiting)" delta="Need an analyst" />
      <app-kpi label="Undone today" [value]="String(api.stats().undone)" delta="Every response can be undone" />
    </app-kpi-strip>

    <div style="margin-top: 16px" class="split wide">
      <app-panel title="Incidents">
        <span panelMeta class="muted small meta">grouped by source address</span>
        <ul class="lists">
          @for (i of api.incidents(); track i.src) {
            <li>
              <button class="inc" type="button" [attr.aria-pressed]="selected()?.src === i.src" (click)="selectedSrc.set(i.src)">
                <span><b class="num">{{ i.src }}</b></span>
                <app-verdict-tag [verdict]="i.verdict" />
                <span class="meta2">{{ i.verdict === 'review' ? i.type + '?' : i.type }} · {{ i.flows }} flows · last seen {{ ago(i) }}</span>
              </button>
            </li>
          }
        </ul>
      </app-panel>

      <div>
        @if (selected(); as inc) {
          <app-panel [title]="'Incident ' + inc.src">
            <div class="pt-body"><app-timeline [steps]="steps(inc)" /></div>
          </app-panel>

          <app-panel title="Automatic actions">
            <div class="table-scroll">
              <table class="data">
                <thead>
                  <tr><th scope="col">Action</th><th scope="col">Target</th><th scope="col">Status</th><th scope="col">Time left</th><th scope="col"><span class="sr-only">Undo</span></th></tr>
                </thead>
                <tbody>
                  @for (a of actionsFor(inc); track a.id) {
                    <tr [class.new]="a.id === fresh()">
                      <td>{{ a.action }}</td>
                      <td class="num">{{ a.target }}</td>
                      <td><span class="tag" [class.brand]="a.status === 'Active'" [class.neutral]="a.status !== 'Active'">{{ a.status }}</span></td>
                      <td>
                        @if (a.status === 'Simulated' || a.status === 'Active') {
                          <span class="num">{{ clock(a) }}</span>
                          <span class="ttl" aria-hidden="true"><i [style.width.%]="pctLeft(a)"></i></span>
                        } @else { <span class="muted">–</span> }
                      </td>
                      <td>
                        @if (auth.canAct() && (a.status === 'Simulated' || a.status === 'Active')) {
                          <button appBtn="ghost" small type="button" (click)="undo(a)">Undo</button>
                        }
                      </td>
                    </tr>
                  } @empty {
                    <tr class="empty-row"><td colspan="5"><app-empty text="No automatic actions for this source." /></td></tr>
                  }
                </tbody>
              </table>
            </div>
          </app-panel>

          <app-panel title="Suggested next steps">
            @for (s of suggestionsFor(inc); track s.id) {
              <div class="sug" [class.leaving]="leaving() === s.id">
                <div>
                  <b>{{ s.step }}</b>
                  <div class="why2">{{ s.reason }}</div>
                </div>
                <div class="conf"><app-prob-bar [p]="s.confidence" verdict="attack" />{{ formatP(s.confidence) }} confidence</div>
                @if (auth.canAct()) {
                  <div class="btns">
                    <button appBtn="primary" small type="button" (click)="approve(s)">Approve</button>
                    <button appBtn small type="button" (click)="api.dismiss(s.id)">Dismiss</button>
                  </div>
                }
              </div>
            } @empty {
              <app-empty text="No suggestions waiting for this source." />
            }
            @if (!auth.canAct()) { <p class="panel-note">Sign in as an analyst to approve, dismiss or undo.</p> }
          </app-panel>
        } @else {
          <app-panel title="Incident"><app-empty text="Select an incident to see what happened and what is suggested." /></app-panel>
        }
      </div>
    </div>

    }

    <app-dialog [open]="confirm()" title="Switch to Enforce?" id="enforce" (closed)="confirm.set(false)">
      @if (api.connected) {
        <p>Blocks and rate limits will be applied for real. Each one expires on its own, and you can undo any of them.</p>
      } @else {
        <p>This is a preview. The prevention engine is not connected, so nothing is blocked on any network. Approved steps will show as Active.</p>
      }
      <ng-container dialogActions>
        <button appBtn type="button" (click)="confirm.set(false)">Cancel</button>
        <button appBtn="danger" type="button" (click)="enforce()">Enforce</button>
      </ng-container>
    </app-dialog>
  `,
})
export class PreventionPage implements OnDestroy {
  protected readonly api = inject(PreventionApi);
  protected readonly auth = inject(AuthApi);
  private readonly toast = inject(ToastService);
  protected readonly String = String;
  protected readonly formatP = formatP;
  protected readonly enforceOptions = [
    { value: 'dry', label: 'Dry run' },
    { value: 'enforce', label: 'Enforce' },
  ];
  protected readonly selectedSrc = signal<string>('');
  protected readonly signedOut = computed(() => this.api.requiresSignIn && this.auth.ready() && !this.auth.user());
  protected readonly confirm = signal(false);
  protected readonly leaving = signal<number | null>(null);
  protected readonly fresh = signal<number | null>(null);
  private readonly timer = setInterval(() => this.api.tick(), 1000);

  protected readonly selected = computed<Incident | undefined>(() => this.api.incidents().find((i) => i.src === this.selectedSrc()) ?? this.api.incidents()[0]);

  protected actionsFor = (i: Incident): ResponseAction[] => this.api.actions().filter((a) => a.src === i.src);
  protected suggestionsFor = (i: Incident): Suggestion[] => this.api.suggestions().filter((s) => s.src === i.src);
  protected clock = (a: ResponseAction): string => clockText(left(a, this.api.now()));
  protected pctLeft = (a: ResponseAction): number => (left(a, this.api.now()) / a.ttlMs) * 100;
  protected ago(i: Incident): string {
    const s = Math.max(0, Math.round((this.api.now() - i.lastSeen) / 1000));
    return s < 90 ? `${s} s ago` : `${Math.round(s / 60)} min ago`;
  }

  protected steps(i: Incident): TimelineStep[] {
    return i.timeline.map((t, idx) => ({ time: idx === i.timeline.length - 1 ? 'now' : hhmmss(t.time), title: t.title, desc: t.desc, done: idx < i.timeline.length - 1 }));
  }

  protected chooseMode(v: string): void {
    if (v === 'enforce' && this.api.enforcement() !== 'enforce') this.confirm.set(true);
    else this.api.setEnforcement(v as Enforcement);
  }

  protected enforce(): void {
    this.api.setEnforcement('enforce');
    this.confirm.set(false);
  }

  protected approve(s: Suggestion): void {
    const run = () => {
      const a = this.api.approve(s.id);
      this.leaving.set(null);
      if (a) {
        this.fresh.set(a.id);
        setTimeout(() => this.fresh.set(null), 1600);
      }
    };
    if (reducedMotion()) {
      run();
      return;
    }
    this.leaving.set(s.id);
    setTimeout(run, 200);
  }

  protected undo(a: ResponseAction): void {
    this.api.undo(a.id);
    this.toast.show(`${a.action} on ${a.target} undone.`, { label: 'Redo', run: () => this.api.redo(a.id) });
  }

  ngOnDestroy(): void {
    clearInterval(this.timer);
  }
}
