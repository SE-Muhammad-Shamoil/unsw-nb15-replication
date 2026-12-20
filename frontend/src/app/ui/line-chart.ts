import { Component, computed, input } from '@angular/core';

export interface XY {
  x: number;
  y: number;
}

const W = 360;
const H = 240;
const L = 40;
const B = 34;
const T = 10;
const R = 12;

/** Hand-written x/y chart on a 0 to 1 scale, with an optional reference diagonal. Used for calibration and coverage. */
@Component({
  selector: 'app-line-chart',
  template: `
    <svg class="linechart" [attr.viewBox]="'0 0 ' + W + ' ' + H" role="img" [attr.aria-label]="summary()">
      @for (t of ticks; track t) {
        <line class="h-grid" [attr.x1]="L" [attr.x2]="W - R" [attr.y1]="py(t)" [attr.y2]="py(t)" />
        <text class="sp-lbl" [attr.x]="L - 6" [attr.y]="py(t) + 3" text-anchor="end">{{ t * 100 }}%</text>
        <text class="sp-lbl" [attr.x]="px(t)" [attr.y]="H - B + 14" text-anchor="middle">{{ t * 100 }}%</text>
      }
      <line class="h-axis" [attr.x1]="L" [attr.x2]="W - R" [attr.y1]="H - B" [attr.y2]="H - B" />
      <line class="h-axis" [attr.x1]="L" [attr.x2]="L" [attr.y1]="T" [attr.y2]="H - B" />
      @if (diagonal()) { <line class="sp-th" [attr.x1]="px(0)" [attr.y1]="py(0)" [attr.x2]="px(1)" [attr.y2]="py(1)" /> }
      @if (path()) {
        <path class="sp-line" [attr.d]="path()" />
        @for (p of points(); track $index) { <circle class="sp-dot" [attr.cx]="px(p.x)" [attr.cy]="py(p.y)" r="3" /> }
      }
      <text class="sp-lbl" [attr.x]="(L + W - R) / 2" [attr.y]="H - 4" text-anchor="middle">{{ xLabel() }}</text>
      <text class="sp-lbl" x="10" [attr.y]="(T + H - B) / 2" text-anchor="middle" [attr.transform]="'rotate(-90 10 ' + (T + H - B) / 2 + ')'">{{ yLabel() }}</text>
    </svg>
  `,
})
export class LineChart {
  readonly points = input.required<XY[]>();
  readonly xLabel = input.required<string>();
  readonly yLabel = input.required<string>();
  readonly diagonal = input(false);
  readonly name = input.required<string>();
  protected readonly W = W;
  protected readonly H = H;
  protected readonly L = L;
  protected readonly R = R;
  protected readonly B = B;
  protected readonly T = T;
  protected readonly ticks = [0, 0.25, 0.5, 0.75, 1];
  protected px = (v: number): number => L + v * (W - L - R);
  protected py = (v: number): number => H - B - v * (H - B - T);
  protected readonly path = computed(() => this.points().map((p, i) => `${i ? 'L' : 'M'}${this.px(p.x).toFixed(1)} ${this.py(p.y).toFixed(1)}`).join(' '));
  protected readonly summary = computed(() => `${this.name()}: ${this.points().length} points. ${this.xLabel()} against ${this.yLabel()}.`);
}
