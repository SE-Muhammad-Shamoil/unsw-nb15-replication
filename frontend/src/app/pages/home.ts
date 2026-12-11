import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DataService } from '../core/data.service';
import { int } from '../core/format';
import { CountUpDirective, RevealDirective } from '../core/motion';

@Component({
  selector: 'app-home',
  imports: [RouterLink, RevealDirective, CountUpDirective],
  template: `
    <section class="hero">
      <h1 appReveal>Does a published intrusion-detection result hold up?</h1>
      <p appReveal="1">
        We re-ran the experiments of a 2025 paper on network attack detection, repeated each one five times,
        and tested it on a fairer split. Then we built a small detector you can try in your browser.
      </p>
      <div class="row" appReveal="2">
        <a class="btn primary" routerLink="/try">Try the detector</a>
        <a class="btn" routerLink="/results">See the results</a>
      </div>
    </section>

    @if (data.results(); as r) {
      <section aria-label="Headline numbers">
        <div class="grid">
          <div class="card tile" appReveal="0">
            <div class="value">
              <span [appCountUp]="matching().ok"></span><span class="muted"> / {{ matching().total }}</span>
            </div>
            <div class="label">models whose accuracy matches the paper's (official test split)</div>
          </div>
          <div class="card tile" appReveal="1">
            <div class="value"><span [appCountUp]="falseAlarm()" [decimals]="0" suffix="%"></span></div>
            <div class="label">
              of normal traffic flagged as an attack by XGBoost on the official test split
              @if (r.paper_abstract; as p) {
                (the paper's abstract reports {{ (p.fpr * 100).toFixed(0) }}%)
              }
            </div>
          </div>
          <div class="card tile" appReveal="2">
            <div class="value"><span [appCountUp]="dupShare()" suffix="%"></span></div>
            <div class="label">of the {{ int(r.dataset.train_rows) }} training rows are exact repeats of another row</div>
          </div>
        </div>
      </section>
    } @else if (data.failed()) {
      <p class="notice">The result data could not be loaded. Check your connection and reload.</p>
    } @else {
      <p class="muted" aria-live="polite">Loading results…</p>
    }

    <section>
      <h2 appReveal>What is inside</h2>
      <div class="grid">
        <a class="card" routerLink="/try" appReveal="0">
          <h3>Try it</h3>
          <p class="muted">Pick a network connection, see whether the model calls it normal or an attack, and why.</p>
        </a>
        <a class="card" routerLink="/results" appReveal="1">
          <h3>Results</h3>
          <p class="muted">Our numbers next to the paper's, with confidence ranges from repeated runs.</p>
        </a>
        <a class="card" routerLink="/method" appReveal="2">
          <h3>Method</h3>
          <p class="muted">How we tested, what we did not do, and where the data comes from.</p>
        </a>
      </div>
    </section>
  `,
})
export class HomePage {
  protected readonly data = inject(DataService);
  protected readonly int = int;

  protected readonly matching = computed(() => {
    const rows = this.data.results()?.vs_paper.filter((r) => r.metric === 'accuracy') ?? [];
    return { ok: rows.filter((r) => r.verdict === 'consistent').length, total: rows.length };
  });
  protected readonly falseAlarm = computed(() => {
    const row = this.data.results()?.baseline.find((b) => b.protocol === 'A' && b.model === 'xgboost');
    return row ? row.fpr * 100 : 0;
  });
  protected readonly dupShare = computed(() => {
    const d = this.data.results()?.dataset;
    return d ? (d.train_duplicate_rows / d.train_rows) * 100 : 0;
  });
}
