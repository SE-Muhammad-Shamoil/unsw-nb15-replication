import { Component, computed, input } from '@angular/core';
import { Band, DEFAULT_BAND, Verdict, verdictOf } from '../core/verdict';

const W = 320;
const H = 96;
const P = 4;
const N = 60;
const PLOT = W - 34;

/** Last 60 flows as a 5-flow moving average, with the review band shaded. Redrawn every update, no tween. */
@Component({
  selector: 'app-probability-chart',
  template: `
    <svg class="pchart" [attr.viewBox]="'0 0 ' + W + ' ' + H" role="img" aria-label="Attack probability over the last 60 flows, five-flow moving average">
      <rect class="sp-band" x="0" [attr.y]="y(band().high)" [attr.width]="plot" [attr.height]="y(band().low) - y(band().high)" />
      <line class="sp-th" x1="0" [attr.x2]="plot" [attr.y1]="y(band().high)" [attr.y2]="y(band().high)" />
      <line class="sp-th" x1="0" [attr.x2]="plot" [attr.y1]="y(band().low)" [attr.y2]="y(band().low)" />
      <line class="sp-axis" x1="0" [attr.x2]="plot" [attr.y1]="H - 4" [attr.y2]="H - 4" />
      <text class="sp-lbl" [attr.x]="plot + 4" [attr.y]="y(1) + 8">100%</text>
      <text class="sp-lbl" [attr.x]="plot + 4" [attr.y]="y(band().high) + 4">{{ pct(band().high) }}</text>
      <text class="sp-lbl" [attr.x]="plot + 4" [attr.y]="y(band().low) + 4">{{ pct(band().low) }}</text>
      <text class="sp-lbl" [attr.x]="plot + 4" [attr.y]="y(0) + 2">0</text>
      @if (line(); as l) {
        <path class="sp-line" [attr.d]="l.d" />
        <circle class="sp-dot" [attr.cx]="l.x" [attr.cy]="l.y" r="2.5" />
      }
    </svg>
  `,
})
export class ProbabilityChart {
  /** Probabilities, oldest first. */
  readonly values = input.required<number[]>();
  readonly band = input<Band>(DEFAULT_BAND);
  protected readonly W = W;
  protected readonly H = H;
  protected readonly plot = PLOT;
  protected y = (v: number): number => H - P - v * (H - 2 * P);
  protected pct = (v: number): string => `${Math.round(v * 100)}%`;

  /** Mean of the latest values, for the panel title. */
  readonly last = computed(() => {
    const a = this.averaged();
    return a.length ? a[a.length - 1] : null;
  });
  readonly lastVerdict = computed<Verdict | null>(() => (this.last() == null ? null : verdictOf(this.last()!, this.band())));

  private readonly averaged = computed(() => {
    const raw = this.values().slice(-(N + 4));
    return raw.map((_, i) => {
      const w = raw.slice(Math.max(0, i - 4), i + 1);
      return w.reduce((q, r) => q + r, 0) / w.length;
    }).slice(-N);
  });

  protected readonly line = computed(() => {
    const a = this.averaged();
    if (!a.length) return null;
    const off = N - a.length;
    const pts = a.map((v, i) => [((i + off) / (N - 1)) * PLOT, this.y(v)]);
    const last = pts[pts.length - 1];
    return { d: pts.map((q, i) => `${i ? 'L' : 'M'}${q[0].toFixed(1)} ${q[1].toFixed(1)}`).join(' '), x: last[0], y: last[1] };
  });
}
