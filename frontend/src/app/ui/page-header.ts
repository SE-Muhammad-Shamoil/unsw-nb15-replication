import { Component, input } from '@angular/core';

@Component({
  selector: 'app-page-header',
  template: `
    <header class="ph">
      <div>
        <p class="crumb">{{ crumb() }}</p>
        <h1>{{ title() }}</h1>
        @if (description()) { <p class="sub">{{ description() }}</p> }
      </div>
      <div class="acts"><ng-content /></div>
    </header>
  `,
  host: { style: 'display: block' },
})
export class PageHeader {
  readonly crumb = input.required<string>();
  readonly title = input.required<string>();
  readonly description = input('');
}
