import { Component, computed, input } from '@angular/core';

/** All attack types in a fixed order. Zero rows are muted. Width animates (400ms). */
@Component({
  selector: 'app-facet-bars',
  template: `
    <div class="brows" role="list" aria-label="Flagged flows by attack type">
      @for (r of rows(); track r.name) {
        <div class="brow" role="listitem" [class.zero]="!r.count">
          <span>{{ r.name }}</span>
          <span class="btrack"><i class="bfill" [style.width.%]="r.width"></i></span>
          <span class="bcount">{{ r.count }}</span>
          <span class="bpct">{{ r.share }}</span>
        </div>
      }
    </div>
  `,
})
export class FacetBars {
  readonly types = input.required<readonly string[]>();
  readonly counts = input.required<Record<string, number>>();
  protected readonly rows = computed(() => {
    const c = this.counts();
    const max = Math.max(1, ...this.types().map((t) => c[t] ?? 0));
    const total = this.types().reduce((s, t) => s + (c[t] ?? 0), 0);
    return this.types().map((name) => {
      const count = c[name] ?? 0;
      return { name, count, width: (count / max) * 100, share: total && count ? `${Math.round((count / total) * 100)}%` : '' };
    });
  });
}
