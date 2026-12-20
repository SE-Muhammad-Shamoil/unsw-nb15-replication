import { Component, input } from '@angular/core';

/** A muted sentence and at most one action. */
@Component({
  selector: 'app-empty',
  template: `<div class="empty"><span>{{ text() }}</span><ng-content /></div>`,
})
export class EmptyState {
  readonly text = input.required<string>();
}
