import { Component, computed, input } from '@angular/core';
import { EXCLUDED_FEATURES, MODEL_FEATURE_COUNT, Tier, UNSW_FEATURE_COUNT, UNUSED_APPROX, formatFeatureValue } from '../core/live-features';
import { featureLabel } from '../core/format';

/** One chip per feature value the Live model read, marked Measured or Approximated, plus what a PC cannot measure. */
@Component({
  selector: 'app-feature-chips',
  template: `
    <ul class="fchips" aria-label="Feature values the model read">
      @for (r of rows(); track r.name) {
        <li>
          <span class="fn">{{ r.label }}</span>
          <span class="fv num">{{ r.value }}</span>
          <span class="chip" [class.apx]="r.tier === 'approx'" [attr.title]="r.tier === 'approx' ? approxHint : 'Reproduced from packet headers and times with the dataset definition'">{{ r.tier === 'approx' ? 'Approximated' : 'Measured' }}</span>
        </li>
      }
    </ul>
    <details class="notmeasured">
      <summary>{{ excluded.length }} UNSW features are not measured on a PC</summary>
      <p class="muted small">The model uses {{ used }} of the {{ total }} dataset features. No feature is ever shown with an invented value.</p>
      <dl class="exc">
        @for (e of excluded; track e.name) {
          <div><dt>{{ e.name }}</dt><dd>{{ e.reason }}</dd></div>
        }
      </dl>
      <p class="muted small">Computed by the exporter but not used by the current model: {{ unused }}.</p>
    </details>
  `,
})
export class FeatureChips {
  readonly features = input.required<Record<string, string | number>>();
  readonly tiers = input.required<Record<string, Tier>>();
  protected readonly excluded = EXCLUDED_FEATURES;
  protected readonly used = MODEL_FEATURE_COUNT;
  protected readonly total = UNSW_FEATURE_COUNT;
  protected readonly unused = UNUSED_APPROX.join(', ');
  protected readonly approxHint = "Computed by Flowwatch's own exporter, not by Argus. Agreement with a reference tool on lab traffic: not yet measured.";
  protected readonly rows = computed(() =>
    Object.entries(this.features()).map(([name, v]) => ({ name, label: featureLabel(name), value: formatFeatureValue(name, v), tier: this.tiers()[name] ?? 'approx' })),
  );
}
