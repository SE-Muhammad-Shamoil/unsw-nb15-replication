import { Component, ElementRef, effect, input, output, viewChild } from '@angular/core';

/** Modal dialog on the native <dialog>: focus trap, Esc and focus return come from the browser. */
@Component({
  selector: 'app-dialog',
  template: `
    <dialog #d class="modal" [attr.aria-labelledby]="id() + '-t'" (cancel)="closed.emit()" (close)="onNativeClose()">
      <h3 [id]="id() + '-t'">{{ title() }}</h3>
      <ng-content />
      <div class="row"><ng-content select="[dialogActions]" /></div>
    </dialog>
  `,
})
export class Dialog {
  readonly open = input.required<boolean>();
  readonly title = input.required<string>();
  readonly id = input('dlg');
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

  protected onNativeClose(): void {
    if (this.open()) this.closed.emit();
  }
}
