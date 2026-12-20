import { Component, computed, inject } from '@angular/core';
import { DataService, ImprovedRow, PerTypeRow, Study1Row, VsPaper } from '../core/data.service';
import { modelName, pct, pp } from '../core/format';
import { EmptyState } from '../ui/empty-state';
import { LineChart } from '../ui/line-chart';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';

const LO = 0.5;
const SPAN = 0.45;

@Component({
  selector: 'app-results',
  imports: [PageHeader, Panel, EmptyState, LineChart],
  template: `
    <app-page-header crumb="Research / Results" title="Results" description="Every number here is read from the result files. A dash means the file has no value for it." />

    @if (data.results(); as r) {
      <app-panel title="Baseline against the paper">
        <span panelLead class="legend"><i class="lg-brand"></i>Ours, mean<i class="lg-attack"></i>Paper</span>
        <span panelMeta class="muted small meta">accuracy, official split, line = 95% range</span>
        <div class="table-scroll">
          <table class="data">
            <thead><tr><th scope="col">Model</th><th scope="col" class="n">Paper</th><th scope="col">Ours</th><th scope="col" class="n">Ours, mean</th><th scope="col">Verdict</th></tr></thead>
            <tbody>
              @for (row of accuracy(); track row.model) {
                <tr [class.retracted]="row.retracted">
                  <th scope="row"><span [class.strike]="row.retracted">{{ name(row.model) }}</span></th>
                  <td class="n">{{ pct(row.paper) }}</td>
                  <td>
                    <span class="cbar" role="img" [attr.aria-label]="name(row.model) + ': ours ' + pct(row.ours_mean) + ', paper ' + pct(row.paper)">
                      <i [style.width.%]="pos(row.ours_mean)"></i>
                      @if (row.ours_lo != null && row.ours_hi != null && row.ours_hi > row.ours_lo) { <i class="whisk" [style.left.%]="pos(row.ours_lo)" [style.width.%]="pos(row.ours_hi) - pos(row.ours_lo)"></i> }
                      <i class="ref" [style.left.%]="pos(row.paper)"></i>
                    </span>
                  </td>
                  <td class="n"><span [class.strike]="row.retracted">{{ pct(row.ours_mean) }}</span></td>
                  <td>
                    @if (row.retracted) { <span class="tag review">Retracted, see note</span> }
                    @else { <span class="tag" [class.brand]="row.verdict === 'consistent'" [class.neutral]="row.verdict !== 'consistent'">{{ row.verdict === 'consistent' ? 'Matches' : 'Does not match' }}</span> }
                  </td>
                </tr>
              } @empty { <tr class="empty-row"><td colspan="5"><app-empty text="No baseline results in the file." /></td></tr> }
            </tbody>
          </table>
        </div>
        <p class="panel-note">Scale 50% to 95%. "Matches" means the paper's number is inside our range or within one percentage point. A model whose runs all give the same answer has a zero-width range; that is not extra precision.</p>
        @for (row of retractedNotes(); track row.model) { <p class="panel-note"><b>{{ name(row.model) }}:</b> {{ row.retracted }}</p> }
      </app-panel>

      <app-panel title="Improved pipeline against baseline">
        @if (improved(); as rows) {
          <div class="table-scroll">
            <table class="data">
              <thead><tr><th scope="col">Model</th><th scope="col">Metric</th><th scope="col" class="n">Baseline</th><th scope="col" class="n">Improved</th><th scope="col">Change</th></tr></thead>
              <tbody>
                @for (row of rows; track row.model + row.metric) {
                  <tr [class.retracted]="row.retracted">
                    <th scope="row"><span [class.strike]="row.retracted">{{ name(row.model) }}</span></th>
                    <td>{{ row.metric }}</td>
                    <td class="n">{{ pct(row.baseline) }}</td>
                    <td class="n"><span [class.strike]="row.retracted">{{ pct(row.improved) }}</span></td>
                    <td>
                      <span class="cbar delta" aria-hidden="true"><span class="mid"></span>
                        <i [class.pos]="row.improved >= row.baseline" [class.neg]="row.improved < row.baseline" [style.left.%]="deltaLeft(row)" [style.width.%]="deltaWidth(row)"></i>
                      </span>
                      {{ pp(row.improved - row.baseline) }}
                      @if (row.retracted) { <span class="tag review">Retracted, see note</span> }
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else { <app-empty text="No improved-pipeline results yet. They appear here once the detection experiments have been evaluated." /> }
      </app-panel>

      <app-panel title="Per attack type">
        <span panelMeta class="muted small meta">precision, recall, F1</span>
        @if (perType(); as rows) {
          <div class="table-scroll">
            <table class="data">
              <thead><tr><th scope="col">Type</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">F1</th></tr></thead>
              <tbody>
                @for (row of rows; track row.type) {
                  <tr>
                    <th scope="row">{{ row.type }}</th>
                    <td><span class="cbar"><i [style.width.%]="row.precision * 100"></i></span><span class="num">{{ pct(row.precision) }}</span></td>
                    <td><span class="cbar"><i [style.width.%]="row.recall * 100"></i></span><span class="num">{{ pct(row.recall) }}</span></td>
                    <td><span class="cbar"><i [style.width.%]="row.f1 * 100"></i></span><span class="num">{{ pct(row.f1) }}</span></td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        } @else { <app-empty text="No per-type results yet. They need the multi-class model." /> }
      </app-panel>

      <div class="charts" style="margin-bottom: 16px">
        <app-panel title="Calibration">
          <span panelMeta class="muted small meta">ECE {{ pct(r.calibration?.ece, 2) }}</span>
          @if (r.calibration) {
            <app-line-chart name="Reliability curve" [points]="calPoints()" xLabel="Predicted probability" yLabel="Observed attack rate" [diagonal]="true" />
          } @else { <app-empty text="No calibration results yet." /> }
        </app-panel>
        <app-panel title="False alarms against coverage">
          @if (r.coverage) {
            <app-line-chart name="False alarm against coverage" [points]="covPoints()" xLabel="Coverage" yLabel="False alarms" />
          } @else { <app-empty text="No review-band results yet." /> }
        </app-panel>
      </div>

      <app-panel title="False alarms by split">
        <span panelMeta class="muted small meta">
          @if (r.paper_abstract; as p) { the paper's abstract reports {{ pct(p.fpr, 0) }} for XGBoost and CatBoost }
        </span>
        <div class="table-scroll">
          <table class="data">
            <thead><tr><th scope="col">Model</th><th scope="col" class="n">Official split (A)</th><th scope="col" class="n">Fairer split (B)</th></tr></thead>
            <tbody>
              @for (m of models(); track m) {
                <tr><th scope="row">{{ name(m) }}</th><td class="n">{{ pct(fpr(m, 'A')) }}</td><td class="n">{{ pct(fpr(m, 'B')) }}</td></tr>
              }
            </tbody>
          </table>
        </div>
        <p class="panel-note">A false alarm is normal traffic flagged as an attack.</p>
      </app-panel>

      <app-panel title="Does the sttl claim hold?">
        @if (study1(); as rows) {
          <div class="table-scroll">
            <table class="data">
              <thead>
                <tr><th scope="col">Model</th><th scope="col">Split</th><th scope="col" class="n">Remove TTL features</th><th scope="col" class="n">Remove 3 random</th><th scope="col" class="n">Difference (95% range)</th><th scope="col">Verdict</th></tr>
              </thead>
              <tbody>
                @for (s of rows; track s.model + s.protocol) {
                  <tr [class.retracted]="s.retracted">
                    <th scope="row"><span [class.strike]="s.retracted">{{ name(s.model) }}</span></th>
                    <td>{{ s.protocol }}</td>
                    <td class="n">{{ pp(s.effect_ttl) }}</td>
                    <td class="n">{{ pp(s.effect_random) }}</td>
                    <td class="n">{{ pp(s.diff) }} @if (s.lo != null) { <span class="muted">[{{ pp(s.lo) }}, {{ pp(s.hi) }}]</span> }</td>
                    <td>@if (s.retracted) { <span class="tag review">Retracted, see note</span> } @else { {{ s.verdict }} }</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
          <p class="panel-note">Changes in accuracy, in percentage points. The paper names sttl as the most important feature; we check whether removing it hurts more than removing three random features.</p>
        } @else { <app-empty text="The main experiment has no analysed results yet." /> }
      </app-panel>

      @if (r.monitor; as mon) {
        <app-panel title="Response policy on sample traffic">
          <div class="table-scroll">
            <table class="data">
              <thead><tr><th scope="col">Policy</th><th scope="col" class="n">Bursts alerted</th><th scope="col" class="n">Flows to first block</th><th scope="col" class="n">Benign flows alerted</th><th scope="col" class="n">Benign hosts blocked</th></tr></thead>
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
          <p class="panel-note">Seeded streams of 800 flows with attack bursts. "Benign hosts blocked" counts normal hosts that one misclassified flow caused the simulated policy to block. The last row was designed after seeing the first two, so treat it as a hypothesis.</p>
        </app-panel>
      }
    } @else if (data.failed()) {
      <p class="muted" role="alert">The result data could not be loaded. Check your connection and reload.</p>
    } @else {
      <p class="muted" role="status">Loading results…</p>
    }
  `,
})
export class ResultsPage {
  protected readonly data = inject(DataService);
  protected readonly pct = pct;
  protected readonly pp = pp;
  protected readonly name = modelName;

  protected readonly accuracy = computed<VsPaper[]>(() => this.data.results()?.vs_paper.filter((r) => r.metric === 'accuracy') ?? []);
  protected readonly retractedNotes = computed(() => this.accuracy().filter((r) => r.retracted));
  protected readonly models = computed(() => [...new Set(this.data.results()?.baseline.map((b) => b.model) ?? [])]);
  protected readonly study1 = computed<Study1Row[] | null>(() => {
    const rows = this.data.results()?.gap.study1_summary?.filter((s) => s.metric === 'accuracy');
    return rows && rows.length ? rows : null;
  });
  protected readonly improved = computed<ImprovedRow[] | null>(() => this.data.results()?.improved?.length ? this.data.results()!.improved! : null);
  protected readonly perType = computed<PerTypeRow[] | null>(() => this.data.results()?.per_type?.length ? this.data.results()!.per_type! : null);
  protected readonly calPoints = computed(() => (this.data.results()?.calibration?.points ?? []).map((p) => ({ x: p.confidence, y: p.accuracy })));
  protected readonly covPoints = computed(() => (this.data.results()?.coverage?.points ?? []).map((p) => ({ x: p.coverage, y: p.false_alarm })));

  protected pos = (v: number): number => Math.min(100, Math.max(0, ((v - LO) / SPAN) * 100));
  protected fpr = (model: string, protocol: 'A' | 'B') => this.data.results()?.baseline.find((b) => b.model === model && b.protocol === protocol)?.fpr;
  protected deltaWidth = (r: ImprovedRow): number => Math.min(50, Math.abs(r.improved - r.baseline) * 500);
  protected deltaLeft = (r: ImprovedRow): number => (r.improved >= r.baseline ? 50 : 50 - this.deltaWidth(r));
}
