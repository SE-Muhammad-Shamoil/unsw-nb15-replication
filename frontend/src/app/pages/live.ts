import { Component, computed, inject, OnDestroy, OnInit } from '@angular/core';
import { DataService } from '../core/data.service';
import { pct } from '../core/format';
import { CountUpDirective, RevealDirective } from '../core/motion';
import { MonitorService } from '../core/monitor.service';
import { ServerService } from '../core/server.service';

@Component({
  selector: 'app-live',
  imports: [RevealDirective, CountUpDirective],
  template: `
    <section class="hero">
      <h1 appReveal>
        <span class="live-dot" [class.on]="mon.running()" aria-hidden="true"></span>
        <span class="grad">Live monitor</span>
      </h1>
      <p appReveal="1">
        Watches a stream of network connections, raises alerts, and shows what it would do about them and what a person
        should check. Press start to run the mock traffic.
      </p>
      <p class="notice" appReveal="2">
        <b>Simulation only.</b> Actions are recorded, never applied: no firewall or real network is touched. Traffic is made up
        from real dataset rows with invented addresses from the documentation ranges.
      </p>
    </section>

    @if (data.model() && data.policy()) {
      <section>
        <div class="row" role="group" aria-label="Monitor controls">
          <button type="button" class="btn primary" (click)="mon.running() ? mon.stop() : mon.start()">
            {{ mon.running() ? 'Pause' : 'Start traffic' }}
          </button>
          <button type="button" class="btn" (click)="mon.burst()" [disabled]="!mon.running()">Simulate an attack</button>
          <button type="button" class="btn" (click)="mon.reset()">Clear</button>
          <label class="inline" for="rate">Speed</label>
          <select id="rate" [value]="mon.rate()" (change)="mon.setRate(+$any($event.target).value)">
            <option value="1">1 / s</option>
            <option value="2">2 / s</option>
            <option value="4">4 / s</option>
            <option value="8">8 / s</option>
          </select>
          <label class="inline" for="eng">Engine</label>
          <select id="eng" [value]="mon.mode()" (change)="setMode($any($event.target).value)">
            <option value="browser">In this browser</option>
            <option value="server">Flask server</option>
          </select>
        </div>
        @if (mon.error()) { <p class="notice" role="alert" style="margin-top: var(--s-3)">{{ mon.error() }}</p> }
      </section>

      <section>
        <div class="grid">
          <div class="card tile glow"><div class="value" [class.bump]="mon.counts().total">{{ mon.counts().total }}</div><div class="label">flows seen</div></div>
          <div class="card tile glow"><div class="value">{{ mon.counts().watch }}</div><div class="label">on watch</div></div>
          <div class="card tile glow" [class.hot]="mon.counts().alert + mon.counts().critical > 0"><div class="value">{{ mon.counts().alert + mon.counts().critical }}</div><div class="label">alerts ({{ mon.counts().critical }} critical)</div></div>
          <div class="card tile glow"><div class="value">{{ mon.blockedList().length }}</div><div class="label">sources blocked (simulated)</div></div>
        </div>
        <div style="margin-top: var(--s-4)">
          <label>Threat level, average of the last 12 flows</label>
          <div class="gauge" role="img" [attr.aria-label]="'Threat level ' + pct(mon.threat())"><i [class.attack]="mon.threat() >= 0.5" [style.transform]="'scaleX(' + Math.max(mon.threat(), 0.004) + ')'"></i></div>
        </div>
      </section>

      <section class="two">
        <div>
          <h2>Traffic</h2>
          <div class="feed" role="log" aria-live="off" aria-label="Recent connections">
            @for (e of mon.events().slice(0, 40); track e.id) {
              <div class="ev" [class]="'ev lv-' + e.level">
                <span class="pill lvl">{{ e.level }}</span>
                <span class="mono">{{ e.source }}</span>
                <span class="num">{{ pct(e.probability, 0) }}</span>
                <span class="muted small">{{ e.truth || '' }}</span>
              </div>
            } @empty {
              <p class="muted">No traffic yet. Press "Start traffic".</p>
            }
          </div>
        </div>
        <div aria-live="polite">
          <h2>What the system does</h2>
          @if (mon.latestAlert(); as a) {
            <div class="card playbook" [class.lv-critical]="a.level === 'critical'">
              <div class="row" style="justify-content: space-between">
                <span class="pill" [class.bad]="true">{{ a.level }}</span>
                <span class="mono">{{ a.source }}</span>
                <span class="num">{{ pct(a.probability, 1) }}</span>
              </div>
              @if (a.escalated) { <p class="small" style="margin-top: var(--s-3)">{{ data.policy()!.escalation_note }}.</p> }
              <h3 style="margin-top: var(--s-4)">Actions</h3>
              <ul class="actions">
                @for (x of a.actions; track x.id) {
                  <li><span class="pill" [class.ok]="x.status !== 'suggested'">{{ x.status === 'suggested' ? 'suggested' : 'done (simulated)' }}</span> {{ x.text }}</li>
                }
              </ul>
              @if (a.top.length) {
                <h3>Why it was flagged</h3>
                <p class="small muted">Details that pushed the score up the most: {{ topNames(a) }}.</p>
              }
            </div>
          } @else {
            <p class="muted">Nothing needs attention yet. When an alert fires, the actions appear here.</p>
          }
          @if (mon.blockedList().length) {
            <h3 style="margin-top: var(--s-6)">Blocked sources (simulated)</h3>
            <div class="row">
              @for (b of mon.blockedList(); track b.source) {
                <span class="pill bad mono">{{ b.source }} · {{ b.left }}s</span>
              }
            </div>
          }
        </div>
      </section>
    } @else if (data.failed()) {
      <p class="notice">The model could not be loaded. Check your connection and reload.</p>
    } @else {
      <p class="muted" aria-live="polite">Loading the model…</p>
    }
  `,
})
export class LivePage implements OnInit, OnDestroy {
  protected readonly data = inject(DataService);
  protected readonly mon = inject(MonitorService);
  private readonly server = inject(ServerService);
  protected readonly pct = pct;
  protected readonly Math = Math;
  private clock: ReturnType<typeof setInterval> | null = null;

  ngOnInit(): void {
    this.clock = setInterval(() => this.mon.now.set(Date.now() / 1000), 1000);
  }

  ngOnDestroy(): void {
    if (this.clock) clearInterval(this.clock);
    this.mon.stop();
  }

  protected setMode(m: string): void {
    this.mon.stop();
    this.mon.mode.set(m === 'server' ? 'server' : 'browser');
    this.mon.error.set('');
    if (m === 'server') this.server.check();
  }

  protected topNames = (e: { top: { feature: string; contribution: number }[] }): string =>
    e.top.filter((t) => t.contribution > 0).map((t) => t.feature).join(', ') || e.top.map((t) => t.feature).join(', ');
}
