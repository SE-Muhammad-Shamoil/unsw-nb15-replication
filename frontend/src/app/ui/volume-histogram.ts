import { Component, ElementRef, afterRenderEffect, computed, input, viewChild } from '@angular/core';
import { hhmmss } from '../core/format';
import { Bucket } from '../core/buckets';
import { playOnce } from '../core/motion';


const W = 600;
const H = 96;

/** 30 stacked bars, 3 seconds each. The newest bar grows from 40% height only when a flow arrived. */
@Component({
  selector: 'app-volume-histogram',
  template: `
    <div class="histwrap">
      <svg #svg class="hist" [attr.viewBox]="'0 0 ' + W + ' ' + H" preserveAspectRatio="none" role="img" aria-label="Flows per 3 seconds over the last 90 seconds, by verdict">
        <line class="h-grid" x1="0" [attr.x2]="W" [attr.y1]="gy(1)" [attr.y2]="gy(1)" />
        <line class="h-grid" x1="0" [attr.x2]="W" [attr.y1]="gy(2)" [attr.y2]="gy(2)" />
        @for (b of bars(); track b.i) {
          @if (b.n) {
            <g class="hb" [class.cur]="b.i === last">
              <title>{{ b.time }}: {{ b.attack }} attack, {{ b.review }} review, {{ b.normal }} normal</title>
              <rect class="h-hit" [attr.x]="b.x - 1.5" y="0" [attr.width]="bw" [attr.height]="H" />
              @for (r of b.rects; track r.k) { <rect [class]="'h-' + r.k" [attr.x]="b.x" [attr.y]="r.y" [attr.width]="bw - 3" [attr.height]="r.h" /> }
            </g>
          }
        }
        <line class="h-axis" x1="0" [attr.x2]="W" [attr.y1]="H" [attr.y2]="H" />
        <text class="h-max" x="2" y="10">{{ max() }}</text>
      </svg>
      <div class="haxis" aria-hidden="true"><span>−90 s</span><span>−60 s</span><span>−30 s</span><span>now</span></div>
    </div>
  `,
})
export class VolumeHistogram {
  readonly buckets = input.required<Bucket[]>();
  /** Changes whenever a flow arrives; the newest bar grows on each change. */
  readonly pulse = input(0);
  protected readonly W = W;
  protected readonly H = H;
  protected readonly last = 29;
  protected readonly bw = W / 30;
  private readonly svg = viewChild.required<ElementRef<SVGElement>>('svg');
  private lastPulse = -1;

  protected gy = (g: number): number => H - (g * (H - 6)) / 2;
  protected readonly max = computed(() => Math.max(6, ...this.buckets().map((b) => b.attack + b.review + b.normal)));

  protected readonly bars = computed(() => {
    const mx = this.max();
    const bw = this.bw;
    return this.buckets().map((c, i) => {
      let y = H;
      const rects: { k: string; y: number; h: number }[] = [];
      for (const k of ['normal', 'review', 'attack'] as const) {
        const h = (c[k] / mx) * (H - 6);
        if (h) {
          y -= h;
          rects.push({ k, y, h });
        }
      }
      return { i, x: i * bw + 1.5, n: c.attack + c.review + c.normal, attack: c.attack, review: c.review, normal: c.normal, time: hhmmss(c.t), rects };
    });
  });

  constructor() {
    afterRenderEffect(() => {
      const p = this.pulse();
      if (p === this.lastPulse) return;
      const first = this.lastPulse === -1;
      this.lastPulse = p;
      if (first) return;
      this.svg().nativeElement.querySelectorAll('.hb.cur rect:not(.h-hit)').forEach((r) => {
        (r as SVGElement).style.transformBox = 'fill-box';
        (r as SVGElement).style.transformOrigin = 'bottom';
        playOnce(r, [{ transform: 'scaleY(.4)' }, { transform: 'none' }], 240);
      });
    });
  }
}
