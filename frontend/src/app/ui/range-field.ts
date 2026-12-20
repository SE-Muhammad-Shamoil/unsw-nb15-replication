import { Component, computed, input, output } from '@angular/core';

/** Label, value chip, slider and one line of help. Byte, rate and duration fields use a log scale. */
@Component({
  selector: 'app-range-field',
  template: `
    <div class="fld">
      <label [for]="id()"><span class="fld-name">{{ label() }}</span><output class="fv" [attr.for]="id()">{{ shown() }}</output></label>
      <input
        type="range"
        [id]="id()"
        [min]="log() ? 0 : min()"
        [max]="log() ? 100 : max()"
        [step]="log() ? 0.5 : step()"
        [value]="pos()"
        [attr.aria-valuetext]="shown()"
        (input)="onInput($any($event.target).value)"
      />
      <small class="fh">{{ help() }}</small>
    </div>
  `,
})
export class RangeField {
  readonly id = input.required<string>();
  readonly label = input.required<string>();
  readonly help = input('');
  readonly value = input.required<number>();
  readonly min = input(0);
  readonly max = input(100);
  readonly step = input(1);
  readonly log = input(false);
  readonly format = input<(v: number) => string>((v) => String(Math.round(v)));
  readonly changed = output<number>();

  protected readonly shown = computed(() => this.format()(this.value()));
  protected readonly pos = computed(() => {
    const v = Math.max(this.min(), Math.min(this.max(), this.value()));
    return this.log() ? (100 * Math.log(v / this.min())) / Math.log(this.max() / this.min()) : v;
  });

  protected onInput(raw: string): void {
    const s = Number(raw);
    this.changed.emit(this.log() ? this.min() * Math.pow(this.max() / this.min(), s / 100) : s);
  }
}
