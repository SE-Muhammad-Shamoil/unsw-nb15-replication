import { Component, computed, input } from '@angular/core';
import { VERDICT_WORD, Verdict } from '../core/verdict';

/** Attack / Review / Normal as a tinted 4px rectangle. The word is always shown, never colour alone. */
@Component({
  selector: 'app-verdict-tag',
  template: `<span class="tag" [class]="cls()">{{ word() }}</span>`,
})
export class VerdictTag {
  readonly verdict = input.required<Verdict>();
  readonly big = input(false);
  /** Drawn as an outline instead of filled: the verdict is shown but the model marks it as low reliability. */
  readonly outlined = input(false);
  protected readonly word = computed(() => VERDICT_WORD[this.verdict()]);
  protected readonly cls = computed(() => `tag ${this.verdict()}${this.big() ? ' big' : ''}${this.outlined() ? ' outlined' : ''}`);
}
