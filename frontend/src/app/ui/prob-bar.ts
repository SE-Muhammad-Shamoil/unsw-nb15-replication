import { Component, computed, input } from '@angular/core';
import { Verdict } from '../core/verdict';

/** 44 x 4px inline meter in the verdict colour. */
@Component({
  selector: 'app-prob-bar',
  template: `<span class="pbar" [class]="cls()" aria-hidden="true"><i [style.width.%]="p() * 100"></i></span>`,
})
export class ProbBar {
  readonly p = input.required<number>();
  readonly verdict = input<Verdict>('normal');
  protected readonly cls = computed(() => `pbar ${this.verdict()}`);
}
