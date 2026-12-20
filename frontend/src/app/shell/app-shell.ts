import { Component, OnDestroy, computed, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { captureCopy } from '../core/capture';
import { AlertsApi } from '../core/alerts';
import { AuthApi } from '../core/auth';
import { mmss } from '../core/format';
import { MonitorService } from '../core/monitor.service';
import { PreventionApi } from '../core/prevention';
import { ThemeService } from '../core/theme.service';
import { ButtonDirective } from '../ui/button';
import { Toasts } from '../ui/toast';

interface NavItem {
  to: string;
  label: string;
  icon: string;
  exact?: boolean;
  count?: () => number;
}

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, ButtonDirective, Toasts],
  template: `
    <a class="skip" href="#main" (click)="$event.preventDefault(); main.focus()">Skip to content</a>
    <div class="capbar" [class.on]="capturing()" [attr.inert]="capturing() ? null : ''" [attr.aria-hidden]="capturing() ? null : 'true'" role="status">
      <span class="recdot" aria-hidden="true"></span>
      <span>
        <b>{{ copy().barBold }}</b> {{ copy().barRest }} <b class="num">{{ elapsed() }}</b>. {{ copy().barTail }}
      </span>
      <button appBtn small class="onred" type="button" (click)="stop()">Stop capture</button>
    </div>
    <div class="app" [class.capturing]="capturing()">
      <aside class="side">
        <a class="ws" routerLink="/" aria-label="Flowwatch, overview">
          <svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><rect width="24" height="24" rx="6" /><path d="M6 8h9M6 12h12M6 16h6" /><circle cx="17" cy="16" r="2.2" /></svg>
          <div><span class="wsn">Flowwatch</span><span class="wss">UNSW-NB15 testbed</span></div>
        </a>
        <nav aria-label="Main">
          @for (g of groups; track g.name) {
            @if (g.name) { <p class="ng">{{ g.name }}</p> }
            @for (n of g.items; track n.to) {
              <a [routerLink]="n.to" routerLinkActive="active" [routerLinkActiveOptions]="{ exact: !!n.exact }" #rla="routerLinkActive" [attr.aria-current]="rla.isActive ? 'page' : null">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path [attr.d]="n.icon" /></svg>
                <span>{{ n.label }}</span>
                @if (n.count && n.count() > 0) { <em>{{ n.count() }}</em> }
              </a>
            }
          }
        </nav>
        <div class="me">
          <span class="av" aria-hidden="true">{{ auth.user()?.initials ?? '?' }}</span>
          <div>
            <a class="mn" routerLink="/login">{{ auth.user()?.name ?? 'Sign in' }}</a>
            <span class="mr">{{ auth.user() ? (auth.user()!.role === 'analyst' ? 'Analyst' : 'Viewer') : 'Read only' }}</span>
          </div>
          <button
            appBtn small
            class="side-btn"
            type="button"
            (click)="theme.toggle()"
            [attr.aria-label]="theme.theme() === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              @if (theme.theme() === 'dark') { <path d="M12 4V2M12 22v-2M4 12H2M22 12h-2M5.6 5.6 4.2 4.2M19.8 19.8l-1.4-1.4M5.6 18.4l-1.4 1.4M19.8 4.2l-1.4 1.4M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10z" /> }
              @else { <path d="M21 12.8A8.5 8.5 0 1 1 11.2 3a6.6 6.6 0 0 0 9.8 9.8z" /> }
            </svg>
          </button>
        </div>
      </aside>
      <main id="main" #main tabindex="-1" class="main">
        <router-outlet />
      </main>
    </div>
    <app-toasts />
  `,
})
export class AppShell implements OnDestroy {
  protected readonly theme = inject(ThemeService);
  protected readonly auth = inject(AuthApi);
  private readonly monitor = inject(MonitorService);
  private readonly alerts = inject(AlertsApi);
  private readonly prevention = inject(PreventionApi);
  private readonly clock = signal(Date.now());
  private readonly timer = setInterval(() => this.clock.set(Date.now()), 1000);

  protected readonly capturing = computed(() => this.monitor.source() === 'pc');
  protected readonly copy = computed(() => captureCopy(this.monitor.captureSource));
  protected readonly elapsed = computed(() => {
    const since = this.monitor.captureSince();
    return since ? mmss(Math.max(0, Math.floor((this.clock() - since) / 1000))) : '00:00';
  });

  protected readonly groups: { name: string; items: NavItem[] }[] = [
    { name: '', items: [{ to: '/', label: 'Overview', exact: true, icon: 'M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z' }] },
    {
      name: 'Monitor',
      items: [
        { to: '/live', label: 'Live traffic', icon: 'M3 12h4l3-7 4 14 3-7h4' },
        { to: '/alerts', label: 'Alerts', icon: 'M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 0 0 4 0', count: () => this.alerts.openCount() },
        { to: '/prevention', label: 'Prevention', icon: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z M9 12l2 2 4-4', count: () => this.prevention.waitingCount() },
      ],
    },
    { name: 'Investigate', items: [{ to: '/try', label: 'Try a flow', icon: 'M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2.2h12.4a1.5 1.5 0 0 0 1.3-2.2L14 9V3M7 15h10' }] },
    {
      name: 'Research',
      items: [
        { to: '/results', label: 'Results', icon: 'M4 20V10M10 20V4M16 20v-7M2 20h20' },
        { to: '/method', label: 'Method', icon: 'M4 5h7a3 3 0 0 1 3 3v12a2 2 0 0 0-2-2H4zM20 5h-6' },
      ],
    },
  ];

  protected stop(): void {
    this.monitor.setSource('sample');
  }

  ngOnDestroy(): void {
    clearInterval(this.timer);
  }
}
