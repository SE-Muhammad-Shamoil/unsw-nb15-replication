import { Component, inject } from '@angular/core';
import { DataService } from '../core/data.service';
import { int, pct } from '../core/format';
import { RevealDirective } from '../core/motion';

@Component({
  selector: 'app-method',
  imports: [RevealDirective],
  template: `
    <section class="hero">
      <h1 appReveal>Method</h1>
      <p appReveal="1">What we tested, how, and what we did not do.</p>
    </section>

    <section appReveal>
      <h2>The data</h2>
      @if (data.results(); as r) {
        <p>
          UNSW-NB15 describes network connections recorded in a lab. Each row is one connection with
          {{ r.dataset.features }} measurements, labelled normal or attack. The official split has
          {{ int(r.dataset.train_rows) }} training rows ({{ pct(r.dataset.train_attack_rate, 0) }} attacks) and
          {{ int(r.dataset.test_rows) }} test rows ({{ pct(r.dataset.test_attack_rate, 0) }} attacks).
        </p>
        <p>
          Many rows are exact repeats: {{ int(r.dataset.train_duplicate_rows) }} in training and
          {{ int(r.dataset.test_duplicate_rows) }} in the test set, and {{ int(r.dataset.test_rows_also_in_train) }}
          test rows also appear in the training set. That makes a naive test too easy.
        </p>
      }
      <p class="small muted">
        Free for academic research; commercial use needs the authors' agreement. See the
        <a href="https://research.unsw.edu.au/projects/unsw-nb15-dataset">dataset page</a> for the required citations.
      </p>
    </section>

    <section appReveal>
      <h2>Two ways of testing</h2>
      <div class="grid">
        <div class="card">
          <h3>A · the paper's way</h3>
          <p class="muted">Train on the official training file, test on the official test file. The split never changes between repeats.</p>
        </div>
        <div class="card">
          <h3>B · a fairer way</h3>
          <p class="muted">
            Pool both files, drop exact repeats, keep look-alike rows on one side, and make a new random split for every repeat.
          </p>
        </div>
      </div>
    </section>

    <section appReveal>
      <h2>Repeats and honesty rules</h2>
      <ul>
        <li>Every model is run with five different seeds; we show the average and a 95% range.</li>
        <li>Two models are only called different if the range of their paired difference excludes zero.</li>
        <li>The main experiment was written down before it was run, with a luck check (removing random features instead).</li>
        <li>A result from one run is a hint, never a finding. Results that changed after more runs are withdrawn in the open.</li>
      </ul>
    </section>

    <section appReveal>
      <h2>This demo</h2>
      <p>
        The small model on the Try page is a shallow XGBoost, a lighter cousin of the paper's models. It runs entirely in your
        browser, so it works offline once the page has loaded. The optional server engine calls a small Flask API.
        Both were checked against 200 outputs from the original library.
      </p>
    </section>

    <section appReveal>
      <h2>What we did not do</h2>
      <ul>
        <li>We tested one dataset and one paper, with default model settings where the paper gave none.</li>
        <li>One related 2026 study was behind a paywall and could not be read; we do not use its numbers.</li>
        <li>This is a research demo, not a security product.</li>
      </ul>
      <p class="small muted">
        Paper replicated:
        <a href="https://doi.org/10.3389/fcomp.2025.1520741">Mohale and Obagbuwa (2025), Frontiers in Computer Science</a>.
        Code and results:
        <a href="https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication">GitHub repository</a>.
      </p>
    </section>
  `,
})
export class MethodPage {
  protected readonly data = inject(DataService);
  protected readonly int = int;
  protected readonly pct = pct;
}
