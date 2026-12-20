import { Component, input } from '@angular/core';

export interface TypeShare {
  name: string;
  p: number;
}

@Component({
  selector: 'app-type-distribution',
  template: `
    @for (t of items(); track t.name) {
      <div class="trow">
        <span>{{ t.name }}</span>
        <span class="ttrack"><i class="tfill" [style.width.%]="t.p * 100"></i></span>
        <span class="tpct">{{ Math.round(t.p * 100) }}%</span>
      </div>
    }
  `,
})
export class TypeDistribution {
  readonly items = input.required<TypeShare[]>();
  protected readonly Math = Math;
}
