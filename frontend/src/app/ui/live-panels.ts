import { Component, computed, input, output } from '@angular/core';
import { START_COMMAND } from '../core/agent.service';
import { AgentStatus, LiveServiceStatus } from '../core/capture';
import { featureLabel, int } from '../core/format';
import { MODEL_FEATURE_COUNT, UNSW_FEATURE_COUNT } from '../core/live-features';
import { PSI_ALERT, PSI_FEATURES_ALERT, ShiftResult } from '../core/shift';

/** State of the capture agent: not running, standby, capturing, with its own counters. */
@Component({
  selector: 'app-agent-panel',
  template: `
    @if (status(); as s) {
      <p class="agline">
        <span class="dot" [class.on]="s.capturing" aria-hidden="true"></span>
        <b>{{ s.capturing ? 'Capturing on ' + s.ifaces.join(', ') : 'Agent running, standby' }}</b>
        @if (s.mode !== 'live') { <span class="tag neutral">Replay of a recorded pcap, not a real capture</span> }
        <span class="muted small">version {{ s.version }}, {{ s.capturing ? 'reads' : 'will read' }} the first {{ s.snaplen }} bytes of IPv4 packets</span>
      </p>
      @if (!s.capturing) { <p class="muted small">Standby: no network socket is open and nothing is captured until you accept in the dialog.</p> }
      <dl class="kv2 agkv">
        <div><dt>Packets seen</dt><dd class="num">{{ n(s.stats.pkts_seen) }}</dd></div>
        <div><dt>Flows active</dt><dd class="num">{{ n(s.stats.flows_active) }}</dd></div>
        <div><dt>IPv6 not scored</dt><dd class="num">{{ n(s.stats.ipv6_pkts_skipped) }}</dd></div>
        <div><dt>Other non-IPv4</dt><dd class="num">{{ n(s.stats.non_ip_skipped) }}</dd></div>
        <div><dt>CPU, memory</dt><dd class="num">{{ s.stats.cpu_pct }}%, {{ s.stats.rss_mb }} MB</dd></div>
        <div><dt>Capability</dt><dd>{{ s.privileges.cap_net_raw ? 'net_raw only' : 'none (cannot capture)' }}</dd></div>
      </dl>
      @if (overload() > 0) { <p class="ferr" role="status">Overloaded: {{ overload() }}% of packets not measured.</p> }
      @if (s.stats.queue_dropped > 0) { <p class="ferr" role="status">{{ n(s.stats.queue_dropped) }} flow records dropped because the queue was full.</p> }
      @if (s.last_error) { <p class="ferr" role="status">Sending to the service: {{ s.last_error }}</p> }
      @if (disabled()) {
        <p class="ferr" role="alert">The service has live capture switched off. Start the stack with <code>./start.sh --live</code> (or set LIVE_ENABLED=1) and try again.</p>
      }
      @if (s.capturing) { <p class="muted small">It stops by itself if this page is not open for {{ s.deadman_s }} seconds.</p> }
    } @else {
      <p class="agline"><span class="dot" aria-hidden="true"></span><b>Capture agent not running</b></p>
      <p class="muted small">Live capture needs a small program running on this computer. Start it in a terminal (it asks for sudo once, to give it the net_raw capability only):</p>
      <p class="cmdline"><code>{{ cmd }}</code><button type="button" class="btn small" (click)="copied.emit(cmd)">Copy</button></p>
      <p class="muted small">It starts in standby: nothing is captured until you accept here. Without it, "This PC" shows a clearly labelled simulated preview.</p>
    }
  `,
})
export class AgentPanel {
  readonly status = input<AgentStatus | null>(null);
  readonly service = input<LiveServiceStatus | null>(null);
  readonly pullError = input('');
  readonly copied = output<string>();
  protected readonly cmd = START_COMMAND;
  protected readonly n = int;
  protected readonly disabled = computed(() => this.pullError() === 'live_disabled' || this.service()?.enabled === false);
  protected readonly overload = computed(() => {
    const st = this.status()?.stats;
    if (!st || !st.pkts_seen) return 0;
    return Math.round((st.pkts_dropped / st.pkts_seen) * 100);
  });
}

/** Which model scores this traffic, how much of UNSW it reads, and what it may and may not claim. */
@Component({
  selector: 'app-live-strip',
  template: `
    <div class="lstrip" role="group" aria-label="Live model">
      <span class="lm"><b>Live model</b> <code>{{ service()?.model_version ?? 'unknown' }}</code>
        @if (service()?.prototype) { <span class="tag neutral">Prototype model</span> }
      </span>
      <span>Reads {{ used }} of {{ total }} UNSW features, some approximated</span>
      <span>Benign alert rate on this laptop: <b>not measured yet</b></span>
      @if (service()?.band?.placeholder) { <span>Review band is a placeholder, not calibrated on this traffic</span> }
    </div>
    @if (service()?.gate_l1 !== true) {
      <p class="observe"><b>Observe-only.</b> Verdicts are shown as scores. Alerts are not raised and nothing feeds the response layer. The model was fitted on 2015 testbed traffic, so no accuracy claim is made for this PC.</p>
    }
  `,
})
export class LiveStrip {
  readonly service = input<LiveServiceStatus | null>(null);
  protected readonly used = MODEL_FEATURE_COUNT;
  protected readonly total = UNSW_FEATURE_COUNT;
}

/** Online PSI of the last flows against the training reference. */
@Component({
  selector: 'app-shift-gauge',
  template: `
    @if (r().ready) {
      <div class="gauge" role="img" [attr.aria-label]="r().over + ' of ' + r().perFeature.length + ' features drifted from the training data'">
        <span class="gtrack"><i class="gfill" [class.hot]="r().shifted" [style.width.%]="fill()"></i><i class="gmark" [style.left.%]="mark()"></i></span>
      </div>
      <p class="gsay"><b>{{ r().shifted ? 'Traffic here looks unlike the training data' : 'Traffic is close to the training data' }}</b></p>
      <p class="muted small">{{ r().over }} of {{ r().perFeature.length }} features have PSI above {{ alert }} (flagged from {{ need }}). Last {{ r().flows }} flows. {{ low() }}% have low reliability.</p>
      <ul class="gtop">
        @for (f of top(); track f.feature) { <li><span>{{ label(f.feature) }}</span><span class="num">{{ f.psi.toFixed(2) }}</span></li> }
      </ul>
    } @else {
      <p class="muted small cap-note">Collecting flows to compare with the training data ({{ r().flows }} so far, needs 30).</p>
    }
  `,
})
export class ShiftGauge {
  readonly r = input.required<ShiftResult>();
  protected readonly alert = PSI_ALERT;
  protected readonly need = PSI_FEATURES_ALERT;
  protected readonly label = featureLabel;
  protected readonly fill = computed(() => Math.min(100, (this.r().over / Math.max(1, this.r().perFeature.length)) * 100));
  protected readonly mark = computed(() => (PSI_FEATURES_ALERT / Math.max(1, this.r().perFeature.length)) * 100);
  protected readonly low = computed(() => Math.round(this.r().lowShare * 100));
  protected readonly top = computed(() => this.r().perFeature.slice(0, 3));
}
