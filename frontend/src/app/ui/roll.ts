import { Directive, ElementRef, effect, inject, input } from '@angular/core';
import { playOnce } from '../core/motion';

/** Sets the element text and rolls it up 7px with a fade when the value changes (not on first render). */
@Directive({ selector: '[appRoll]' })
export class RollDirective {
  readonly appRoll = input.required<string>();
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  private first = true;

  constructor() {
    effect(() => {
      const text = this.appRoll();
      const node = this.el.nativeElement;
      if (node.textContent === text) return;
      node.textContent = text;
      if (this.first) {
        this.first = false;
        return;
      }
      playOnce(node, [{ opacity: 0.2, transform: 'translateY(7px)' }, { opacity: 1, transform: 'none' }], 260);
    });
  }
}
