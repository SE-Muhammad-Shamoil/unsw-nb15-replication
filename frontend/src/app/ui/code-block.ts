import { Component, computed, inject, input } from '@angular/core';
import { ButtonDirective } from './button';
import { ToastService } from './toast';

const esc = (s: string): string => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/** JSON highlighting: keys brand, strings green, numbers amber, true/false/null red. Exported for tests. */
export function highlightJson(json: string): string {
  return esc(json).replace(
    /("(?:[^"\\]|\\.)*")(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?/gi,
    (m, str, colon, lit) =>
      str ? (colon ? `<span class="j-k">${str}</span>${colon}` : `<span class="j-s">${str}</span>`) : lit ? `<span class="j-l">${m}</span>` : `<span class="j-n">${m}</span>`,
  );
}

function highlightShell(cmd: string): string {
  return esc(cmd)
    .replace(/^curl\b/, '<span class="j-l">curl</span>')
    .replace(/(&#39;|')([^']*)(&#39;|')/g, "<span class=\"j-s\">'$2'</span>");
}

@Component({
  selector: 'app-code-block',
  imports: [ButtonDirective],
  template: `
    <div class="codehead">
      <code>{{ header() }}</code>
      <span class="grow"></span>
      <button appBtn small type="button" (click)="copy()">Copy</button>
    </div>
    <pre class="codeblock" tabindex="0" [attr.aria-label]="header()"><code [innerHTML]="html()"></code></pre>
  `,
})
export class CodeBlock {
  readonly code = input.required<string>();
  readonly lang = input<'json' | 'shell'>('json');
  readonly header = input.required<string>();
  private readonly toast = inject(ToastService);
  protected readonly html = computed(() => (this.lang() === 'json' ? highlightJson(this.code()) : highlightShell(this.code())));

  protected copy(): void {
    navigator.clipboard?.writeText(this.code()).then(
      () => this.toast.show('Copied to the clipboard.'),
      () => this.toast.show('Could not copy. Select the text and copy it by hand.'),
    );
  }
}
