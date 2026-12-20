import { Component, computed, input } from '@angular/core';
import { Band, DEFAULT_BAND, formatP } from '../core/verdict';

/** 10px track in three zones (normal, review, attack) with a marker. Zone edges come from `band`. */
@Component({
  selector: 'app-probability-meter',
  template: `
    <div role="img" [attr.aria-label]="'Attack probability ' + text() + '. Review band ' + lo() + ' to ' + hi() + ' percent.'">
      <div class="meter-track" aria-hidden="true">
        <span class="z z-n" [style.width.%]="lo()"></span>
        <span class="z z-r" [style.width.%]="hi() - lo()"></span>
        <span class="z z-a" [style.width.%]="100 - hi()"></span>
        <span class="meter-mark" [style.left.%]="p() * 100"></span>
      </div>
      <div class="meter-scale" aria-hidden="true">
        <span style="left: 0">0%</span><span [style.left.%]="lo()">{{ lo() }}%</span><span [style.left.%]="hi()">{{ hi() }}%</span><span style="left: 100%">100%</span>
      </div>
    </div>
  `,
})
export class ProbabilityMeter {
  readonly p = input.required<number>();
  readonly band = input<Band>(DEFAULT_BAND);
  protected readonly lo = computed(() => Math.round(this.band().low * 100));
  protected readonly hi = computed(() => Math.round(this.band().high * 100));
  protected readonly text = computed(() => formatP(this.p()));
}
