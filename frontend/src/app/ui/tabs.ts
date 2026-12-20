import { Component, ElementRef, input, model, viewChild } from '@angular/core';

export interface TabDef {
  id: string;
  label: string;
}

/** Small tablist for a panel title row. Panels belong to the consumer: ids are `${prefix}-tab-${id}` and `${prefix}-panel-${id}`. */
@Component({
  selector: 'app-tabs',
  template: `
    <span #list class="tabs" role="tablist" [attr.aria-label]="label()">
      @for (t of tabs(); track t.id) {
        <button
          type="button"
          role="tab"
          [id]="prefix() + '-tab-' + t.id"
          [attr.aria-selected]="t.id === value()"
          [attr.aria-controls]="prefix() + '-panel-' + t.id"
          [attr.tabindex]="t.id === value() ? 0 : -1"
          (click)="value.set(t.id)"
          (keydown)="key($event)"
        >{{ t.label }}</button>
      }
    </span>
  `,
})
export class Tabs {
  readonly tabs = input.required<TabDef[]>();
  readonly value = model.required<string>();
  readonly prefix = input.required<string>();
  readonly label = input('Views');
  private readonly list = viewChild.required<ElementRef<HTMLElement>>('list');

  protected key(e: KeyboardEvent): void {
    const ids = this.tabs().map((t) => t.id);
    const i = ids.indexOf(this.value());
    let n = i;
    if (e.key === 'ArrowRight') n = (i + 1) % ids.length;
    else if (e.key === 'ArrowLeft') n = (i - 1 + ids.length) % ids.length;
    else if (e.key === 'Home') n = 0;
    else if (e.key === 'End') n = ids.length - 1;
    else return;
    e.preventDefault();
    this.value.set(ids[n]);
    queueMicrotask(() => this.list().nativeElement.querySelectorAll<HTMLElement>('[role="tab"]')[n]?.focus());
  }
}
