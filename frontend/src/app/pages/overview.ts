import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DataService } from '../core/data.service';
import { modelName, int, pct } from '../core/format';
import { reducedMotion } from '../core/motion';
import { ATTACK_TYPES } from '../core/verdict';
import { ButtonDirective } from '../ui/button';
import { Kpi, KpiStrip } from '../ui/kpi';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';

const STEPS = [
  { title: 'Capture', text: 'Read flow metadata: addresses, ports, byte counts and timing. No packet contents.' },
  { title: 'Score', text: 'The model gives each flow a probability of being an attack.' },
  { title: 'Explain', text: 'Each score shows which fields pushed it toward attack or normal.' },
  { title: 'Respond', text: 'Safe actions run as a dry run. Riskier steps wait for an analyst.' },
];

@Component({
  selector: 'app-overview',
  imports: [PageHeader, Panel, KpiStrip, Kpi, RouterLink, ButtonDirective],
  template: `
    <app-page-header crumb="Overview" title="Overview" description="What the system does, and the dataset and results behind it." />

    <app-kpi-strip label="Dataset and result">
      <app-kpi label="Training flows" [value]="int(d()?.train_rows)" delta="UNSW-NB15 official split" />
      <app-kpi label="Test flows" [value]="int(d()?.test_rows)" delta="UNSW-NB15 official split" />
      <app-kpi label="Classes" [value]="String(classes)" delta="9 attack types plus normal" />
      <app-kpi label="Headline result" [value]="headline().value" [delta]="headline().note" />
    </app-kpi-strip>

    <app-panel title="How a flow is handled">
      <div class="pipe" [class.go]="animate">
        <svg class="pipe-svg" viewBox="0 0 800 36" aria-hidden="true" preserveAspectRatio="xMidYMid meet">
          <line class="line" x1="100" y1="18" x2="700" y2="18" />
          @for (x of nodes; track x) { <circle class="node" [attr.cx]="x" cy="18" r="7" /> }
          <circle class="dot" cx="100" cy="18" r="4" />
        </svg>
        <ol class="steps4">
          @for (s of steps; track s.title) {
            <li><b>{{ s.title }}</b><span>{{ s.text }}</span></li>
          }
        </ol>
      </div>
    </app-panel>

    <div class="entry">
      <a appBtn="primary" routerLink="/live">Open Live traffic</a>
      <a appBtn routerLink="/try">Try a flow</a>
    </div>

    <section class="news" aria-labelledby="new-h">
      <h2 id="new-h">What is new compared with the base paper</h2>
      <ol>
        <li>Each flow gets a probability and a review band, so a flow the model cannot decide is held for a person and is not forced into attack or normal.</li>
        <li>Every verdict comes with the fields that pushed it, so an analyst can check the reason and not only the label.</li>
        <li>Responses are safe by default: they run as a dry run, expire on their own, and can be undone. Riskier steps are suggested to an analyst.</li>
      </ol>
    </section>
    <p class="muted small" style="margin-top: 32px">Research demo. Not a security product: do not rely on it to protect a network. Dataset: UNSW-NB15, free for academic use.</p>
  `,
})
export class OverviewPage {
  private readonly data = inject(DataService);
  protected readonly int = int;
  protected readonly String = String;
  protected readonly classes = ATTACK_TYPES.length + 1;
  protected readonly steps = STEPS;
  protected readonly nodes = [100, 300, 500, 700];
  protected readonly d = computed(() => this.data.results()?.dataset ?? null);
  /** The pipeline dot travels once on the first view of a session. */
  protected readonly animate = this.firstView();

  protected readonly headline = computed(() => {
    const row = this.data.results()?.baseline.find((b) => b.protocol === 'A' && b.model === 'xgboost');
    return row
      ? { value: pct(row.accuracy), note: `${modelName(row.model)} accuracy, official split, ${row.n_seeds} seeds` }
      : { value: '–', note: 'Not available' };
  });

  private firstView(): boolean {
    if (reducedMotion()) return false;
    try {
      if (sessionStorage.getItem('flowwatch.pipe')) return false;
      sessionStorage.setItem('flowwatch.pipe', '1');
    } catch {
      return false;
    }
    return true;
  }
}
