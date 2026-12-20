import { Component, computed, input } from '@angular/core';

export interface Contribution {
  label: string;
  value: number;
  /** Computed by Flowwatch's own exporter, not measured exactly: drawn hatched. */
  approx?: boolean;
}

/** Diverging bars around a centre line: red pushes toward attack, green toward normal. */
@Component({
  selector: 'app-contribution-bars',
  template: `
    <div class="wrows" [class.stagger]="stagger()" role="list" aria-label="How each field pushed the score">
      @for (r of rows(); track r.label; let i = $index) {
        <div class="wrow" role="listitem" [style.--i]="i">
          <span>{{ r.label }}@if (r.approx) { <em class="apx" title="Approximated feature">approx.</em> }</span>
          <span class="wtrack" aria-hidden="true">
            <i class="wfill" [class.pos]="r.value >= 0" [class.neg]="r.value < 0" [class.hatch]="r.approx" [style.left.%]="r.left" [style.width.%]="r.width"></i>
          </span>
          <span class="wval">{{ r.value >= 0 ? '+' : '−' }}{{ abs(r.value).toFixed(2) }}</span>
        </div>
      }
    </div>
  `,
})
export class ContributionBars {
  readonly items = input.required<Contribution[]>();
  /** Bars grow in from zero with a 60ms stagger (detail panel). */
  readonly stagger = input(false);
  protected abs = Math.abs;
  protected readonly rows = computed(() => {
    const items = this.items();
    const mx = Math.max(0.8, ...items.map((i) => Math.abs(i.value)));
    return items.map((i) => {
      const w = Math.min(50, (Math.abs(i.value) / mx) * 50);
      return { ...i, width: w, left: i.value >= 0 ? 50 : 50 - w };
    });
  });
}
