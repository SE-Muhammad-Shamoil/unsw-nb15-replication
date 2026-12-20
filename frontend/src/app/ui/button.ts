import { Directive, booleanAttribute, input } from '@angular/core';

/** Button styling for <button> and <a>: default, primary, danger or ghost; 32px tall, 28px when small. */
@Directive({
  selector: '[appBtn]',
  host: {
    class: 'btn',
    '[class.primary]': "appBtn() === 'primary'",
    '[class.danger]': "appBtn() === 'danger'",
    '[class.ghost]': "appBtn() === 'ghost'",
    '[class.small]': 'small()',
  },
})
export class ButtonDirective {
  readonly appBtn = input<'default' | 'primary' | 'danger' | 'ghost' | ''>('default');
  readonly small = input(false, { transform: booleanAttribute });
}
