import { Component, input } from '@angular/core';

/** Title row (title, optional legend or meta on the right) and a body. */
@Component({
  selector: 'app-panel',
  template: `
    <section class="panel" [attr.aria-labelledby]="titleId()">
      <div class="pt">
        <h2 [id]="titleId()">{{ title() }}</h2>
        <ng-content select="[panelLead]" />
        <span class="grow"></span>
        <ng-content select="[panelMeta]" />
      </div>
      <ng-content />
    </section>
  `,
  host: { style: 'display: block; min-width: 0' },
})
export class Panel {
  readonly title = input.required<string>();
  protected titleId(): string {
    return 'pt-' + this.title().toLowerCase().replace(/[^a-z0-9]+/g, '-');
  }
}
