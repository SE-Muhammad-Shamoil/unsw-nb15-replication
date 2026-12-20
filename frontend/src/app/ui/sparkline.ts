import { Component, computed, input } from '@angular/core';

/** 28px trend line with a 10% area under it. Redrawn on every update, never tweened. */
@Component({
  selector: 'app-sparkline',
  template: `
    <svg class="ks" viewBox="0 0 120 28" preserveAspectRatio="none" aria-hidden="true">
      @if (path(); as d) {
        <path class="k-area" [attr.d]="d + ' L120 28 L0 28 Z'" />
        <path class="k-line" [attr.d]="d" />
      }
    </svg>
  `,
  host: { style: 'display: block' },
})
export class Sparkline {
  readonly values = input.required<number[]>();
  protected readonly path = computed(() => {
    const v = this.values();
    if (v.length < 2) return '';
    const mx = Math.max(2, ...v);
    return v.map((q, i) => `${i ? 'L' : 'M'}${((i / (v.length - 1)) * 120).toFixed(1)} ${(26 - (q / mx) * 24).toFixed(1)}`).join(' ');
  });
}
