import { Component, computed, inject } from '@angular/core';
import { DataService, VsPaper } from '../core/data.service';
import { modelName, pct, pp } from '../core/format';
import { RevealDirective } from '../core/motion';

@Component({
  selector: 'app-results',
  imports: [RevealDirective],
  template: `
    <section class="hero">
      <h1 appReveal>Results</h1>
      <p appReveal="1">Our numbers next to the paper's, from repeated runs on the same data.</p>
    </section>

    @if (data.results(); as r) {
      <section appReveal>
        <h2>Accuracy: paper vs ours</h2>
        <p class="muted">
          Dot: our average over 5 runs. Line: 95% range. Red ring: the paper's number. Official test split.
        </p>
        <div class="dw" role="img" aria-label="Accuracy per model: paper versus our replication" [attr.aria-description]="chartSummary()">
          @for (row of accuracy(); track row.model) {
            <div class="dw-row">
              <span class="dw-name">{{ name(row.model) }}</span>
              <div class="dw-track">
                @if (row.ours_lo != null && row.ours_hi != null && row.ours_hi > row.ours_lo) {
                  <i class="dw-ci" [style.left.%]="pos(row.ours_lo)" [style.width.%]="pos(row.ours_hi) - pos(row.ours_lo)"></i>
                }
                <i class="dw-paper" [style.left.%]="pos(row.paper)"></i>
                <i class="dw-dot" [style.left.%]="pos(row.ours_mean)"></i>
              </div>
            </div>
          }
          <div class="dw-row dw-axis" aria-hidden="true">
            <span></span>
            <div class="dw-track">
              @for (t of ticks; track t) { <span class="dw-tick" [style.left.%]="pos(t)">{{ (t * 100).toFixed(0) }}%</span> }
            </div>
          </div>
        </div>
      </section>

      <section appReveal>
        <h2>Table</h2>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Replication table">
          <table>
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col" class="n">Paper accuracy</th>
                <th scope="col" class="n">Ours (95% range)</th>
                <th scope="col">Verdict</th>
                <th scope="col" class="n">Paper F1</th>
                <th scope="col" class="n">Ours F1</th>
              </tr>
            </thead>
            <tbody>
              @for (row of accuracy(); track row.model) {
                <tr>
                  <th scope="row">{{ name(row.model) }}</th>
                  <td class="n">{{ pct(row.paper) }}</td>
                  <td class="n">{{ pct(row.ours_mean) }} @if (row.ours_hi != null && row.ours_hi > row.ours_lo!) { <span class="muted">[{{ pct(row.ours_lo) }}, {{ pct(row.ours_hi) }}]</span> }</td>
                  <td><span class="pill" [class.ok]="row.verdict === 'consistent'" [class.bad]="row.verdict !== 'consistent'">{{ row.verdict === 'consistent' ? 'matches' : 'does not match' }}</span></td>
                  <td class="n">{{ pct(f1For(row.model)?.paper) }}</td>
                  <td class="n">{{ pct(f1For(row.model)?.ours_mean) }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
        <p class="small muted">
          "Matches" means the paper's number is inside our range or within one percentage point. A model whose runs all give
          the same answer (no randomness on the fixed official split) has a zero-width range; that is not extra precision.
        </p>
      </section>

      <section appReveal>
        <h2>False alarms</h2>
        <p>
          A false alarm is normal traffic flagged as an attack.
          @if (r.paper_abstract; as p) {
            The paper's abstract reports {{ pct(p.fpr, 0) }} for XGBoost and CatBoost.
          }
          On the official test split, our models flag far more; on the fairer split B the rate falls.
        </p>
        <div class="table-wrap" tabindex="0" role="region" aria-label="False alarm rates">
          <table>
            <thead>
              <tr>
                <th scope="col">Model</th>
                <th scope="col" class="n">Official split (A)</th>
                <th scope="col" class="n">Fairer split (B)</th>
              </tr>
            </thead>
            <tbody>
              @for (m of models(); track m) {
                <tr>
                  <th scope="row">{{ name(m) }}</th>
                  <td class="n">{{ pct(fpr(m, 'A')) }}</td>
                  <td class="n">{{ pct(fpr(m, 'B')) }}</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      </section>

      <section appReveal>
        <h2>Main study: does the "sttl" claim hold?</h2>
        <p>
          The paper names one feature, <code>sttl</code>, as the most important. We check two things: whether it ranks first,
          and whether removing it (with its two relatives) hurts more than removing three random features.
        </p>
        @if (study1(); as rows) {
          <div class="table-wrap" tabindex="0" role="region" aria-label="Main study results">
            <table>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">Split</th>
                  <th scope="col" class="n">Remove TTL features</th>
                  <th scope="col" class="n">Remove 3 random</th>
                  <th scope="col" class="n">Difference (95% range)</th>
                  <th scope="col">Verdict</th>
                </tr>
              </thead>
              <tbody>
                @for (s of rows; track s.model + s.protocol) {
                  <tr>
                    <th scope="row">{{ name(s.model) }}</th>
                    <td>{{ s.protocol }}</td>
                    <td class="n">{{ pp(s.effect_ttl) }}</td>
                    <td class="n">{{ pp(s.effect_random) }}</td>
                    <td class="n">{{ pp(s.diff) }} @if (s.lo != null) { <span class="muted">[{{ pp(s.lo) }}, {{ pp(s.hi) }}]</span> }</td>
                    <td>{{ s.verdict }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
          <p class="small muted">Changes in accuracy, in percentage points. 10 runs for Decision Tree and XGBoost.</p>
        } @else {
          <p class="notice">
            The main experiment is still running on Colab. Its numbers will appear here once it finishes and has been analysed.
          </p>
        }
      </section>
      @if (r.monitor; as mon) {
        <section appReveal>
          <h2>Live monitor on mock traffic</h2>
          <p>
            20 seeded streams of 800 flows each, with attack bursts. "Benign hosts blocked" counts normal hosts that a single
            misclassified flow caused the (simulated) policy to block.
          </p>
          <div class="table-wrap" tabindex="0" role="region" aria-label="Live monitor evaluation">
            <table>
              <thead>
                <tr>
                  <th scope="col">Policy</th>
                  <th scope="col" class="n">Bursts alerted</th>
                  <th scope="col" class="n">Flows to first block</th>
                  <th scope="col" class="n">Benign flows alerted</th>
                  <th scope="col" class="n">Benign hosts blocked</th>
                </tr>
              </thead>
              <tbody>
                @for (m of mon; track m.variant) {
                  <tr>
                    <th scope="row">{{ m.variant }}</th>
                    <td class="n">{{ m.bursts_alerted.toFixed(1) }} / {{ m.bursts.toFixed(1) }}</td>
                    <td class="n">{{ m.mean_flows_to_block.toFixed(2) }}</td>
                    <td class="n">{{ pct(m.normal_flow_alert_rate) }}</td>
                    <td class="n">{{ m.normal_sources_blocked.toFixed(2) }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
          <p class="small muted">The last row is an exploratory rule designed after seeing the first two; treat it as a hypothesis.</p>
        </section>
      }
    } @else if (data.failed()) {
      <p class="notice">The result data could not be loaded. Check your connection and reload.</p>
    } @else {
      <p class="muted" aria-live="polite">Loading results…</p>
    }
  `,
})
export class ResultsPage {
  protected readonly data = inject(DataService);
  protected readonly pct = pct;
  protected readonly pp = pp;
  protected readonly name = modelName;
    protected readonly ticks = [0.5, 0.6, 0.7, 0.8, 0.9];

  protected readonly accuracy = computed<VsPaper[]>(
    () => this.data.results()?.vs_paper.filter((r) => r.metric === 'accuracy') ?? [],
  );
  protected readonly models = computed(() => [...new Set(this.data.results()?.baseline.map((b) => b.model) ?? [])]);
  protected readonly study1 = computed(() => {
    const rows = this.data.results()?.gap.study1_summary?.filter((s) => s.metric === 'accuracy');
    return rows && rows.length ? rows : null;
  });

  protected pos = (v: number) => Math.min(100, Math.max(0, ((v - 0.5) / 0.45) * 100));
  protected f1For = (model: string) => this.data.results()?.vs_paper.find((r) => r.model === model && r.metric === 'f1');
  protected fpr = (model: string, protocol: 'A' | 'B') =>
    this.data.results()?.baseline.find((b) => b.model === model && b.protocol === protocol)?.fpr;
  protected chartSummary = () =>
    this.accuracy()
      .map((r) => `${modelName(r.model)}: paper ${pct(r.paper)}, ours ${pct(r.ours_mean)}`)
      .join('. ');
}
