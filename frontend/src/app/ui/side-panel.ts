import { Component, ElementRef, effect, input, output, viewChild } from '@angular/core';
import { ButtonDirective } from './button';

/** Right-hand drawer, 480px, over a scrim. Native <dialog>: Esc closes it, focus is trapped and returns to the opener. */
@Component({
  selector: 'app-side-panel',
  imports: [ButtonDirective],
  template: `
    <!-- eslint-disable-next-line @angular-eslint/template/click-events-have-key-events, @angular-eslint/template/interactive-supports-focus -->
    <dialog #d class="drawer" aria-labelledby="sp-title" (click)="scrim($event)" (cancel)="closed.emit()" (close)="onNativeClose()">
      <div class="pt">
        <h2 id="sp-title">{{ title() }}</h2>
        <span class="grow"></span>
        <kbd>Esc</kbd>
        <button appBtn small type="button" (click)="closed.emit()">Close</button>
      </div>
      <div class="dbody"><ng-content /></div>
    </dialog>
  `,
})
export class SidePanel {
  readonly open = input.required<boolean>();
  readonly title = input.required<string>();
  readonly closed = output<void>();
  private readonly d = viewChild.required<ElementRef<HTMLDialogElement>>('d');

  constructor() {
    effect(() => {
      const el = this.d().nativeElement;
      if (this.open() && !el.open) {
        if (typeof el.showModal === 'function') el.showModal();
        else el.setAttribute('open', '');
      } else if (!this.open() && el.open) {
        if (typeof el.close === 'function') el.close();
        else el.removeAttribute('open');
      }
    });
  }

  protected scrim(e: MouseEvent): void {
    if (e.target === this.d().nativeElement) this.closed.emit();
  }

  protected onNativeClose(): void {
    if (this.open()) this.closed.emit();
  }
}
