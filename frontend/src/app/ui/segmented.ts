import { ChangeDetectionStrategy, Component, ElementRef, afterNextRender, afterRenderEffect, input, output, viewChild } from '@angular/core';

export interface SegOption<T extends string = string> {
  value: T;
  label: string;
  disabled?: boolean;
  /** Selected state shows in the capture colour. */
  tone?: 'cap';
}

/** Radio-style segmented control with a sliding thumb. Arrow keys move focus; Enter or Space selects. */
@Component({
  selector: 'app-segmented',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span #group class="seg" role="radiogroup" [attr.aria-label]="label()" [class.cap-tone]="capTone()">
      <i class="thumb" aria-hidden="true"></i>
      @for (o of options(); track o.value; let i = $index) {
        <button
          type="button"
          role="radio"
          [class.cap]="o.tone === 'cap'"
          [attr.aria-checked]="o.value === value()"
          [attr.tabindex]="o.value === value() ? 0 : -1"
          [disabled]="o.disabled"
          (click)="changed.emit(o.value)"
          (keydown)="key($event, i)"
        >{{ o.label }}</button>
      }
    </span>
  `,
  host: { style: 'display: inline-block' },
})
export class SegmentedControl {
  readonly options = input.required<SegOption[]>();
  readonly value = input.required<string>();
  readonly label = input.required<string>();
  readonly changed = output<string>();
  private readonly group = viewChild.required<ElementRef<HTMLElement>>('group');
  private ro?: ResizeObserver;

  constructor() {
    afterNextRender(() => {
      const g = this.group().nativeElement;
      this.place();
      requestAnimationFrame(() => g.classList.add('ready'));
      if (typeof ResizeObserver !== 'undefined') {
        this.ro = new ResizeObserver(() => this.place());
        this.ro.observe(g);
      }
    });
    afterRenderEffect(() => {
      this.value();
      this.options();
      this.place();
    });
  }

  protected capTone(): boolean {
    return !!this.options().find((o) => o.value === this.value())?.tone;
  }

  private place(): void {
    const g = this.group().nativeElement;
    const b = g.querySelector<HTMLElement>('[aria-checked="true"]');
    if (!b) {
      g.style.setProperty('--w', '0px');
      return;
    }
    g.style.setProperty('--x', `${b.offsetLeft}px`);
    g.style.setProperty('--y', `${b.offsetTop}px`);
    g.style.setProperty('--w', `${b.offsetWidth}px`);
    g.style.setProperty('--h', `${b.offsetHeight}px`);
  }

  protected key(e: KeyboardEvent, i: number): void {
    const dir = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
    if (!dir) return;
    e.preventDefault();
    const btns = [...this.group().nativeElement.querySelectorAll<HTMLButtonElement>('button')];
    for (let k = 1; k <= btns.length; k++) {
      const next = btns[(i + dir * k + btns.length * k) % btns.length];
      if (!next.disabled) {
        next.focus();
        return;
      }
    }
  }
}
