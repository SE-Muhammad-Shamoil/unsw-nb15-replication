import { Component, input } from '@angular/core';
import { RollDirective } from './roll';
import { Sparkline } from './sparkline';

/** One panel split into cells by hairlines. */
@Component({
  selector: 'app-kpi-strip',
  template: `<section class="panel kpis" [attr.aria-label]="label()"><ng-content /></section>`,
  host: { style: 'display: block' },
})
export class KpiStrip {
  readonly label = input('Counters');
}

@Component({
  selector: 'app-kpi',
  imports: [RollDirective, Sparkline],
  template: `
    <span class="kl">{{ label() }}</span>
    <b class="kv num" [appRoll]="value()"></b>
    @if (series(); as s) { <app-sparkline [values]="s" /> }
    @if (delta()) { <span class="kd">{{ delta() }}</span> }
    <ng-content />
  `,
  host: { class: 'kpi', '[class.atk]': "tone() === 'attack'", '[class.rev]': "tone() === 'review'" },
})
export class Kpi {
  readonly label = input.required<string>();
  readonly value = input.required<string>();
  readonly series = input<number[] | null>(null);
  readonly delta = input('');
  readonly tone = input<'attack' | 'review' | ''>('');
}
