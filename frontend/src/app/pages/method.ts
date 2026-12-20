import { Component, computed, inject, signal } from '@angular/core';
import { DataService } from '../core/data.service';
import { int, pct } from '../core/format';
import { PageHeader } from '../ui/page-header';
import { Panel } from '../ui/panel';

interface ArchNode {
  id: string;
  x: number;
  y: number;
  title: string;
  sub: string;
}

const NODES: ArchNode[] = [
  { id: 'agent', x: 20, y: 200, title: 'Capture agent', sub: 'on the PC' },
  { id: 'web', x: 20, y: 100, title: 'Angular app', sub: 'this site' },
  { id: 'php', x: 200, y: 100, title: 'PHP API', sub: 'sign-in, alerts' },
  { id: 'ml', x: 380, y: 20, title: 'Python ML service', sub: 'score, explain' },
  { id: 'db', x: 380, y: 100, title: 'SQLite', sub: 'alerts, actions' },
  { id: 'prev', x: 380, y: 200, title: 'Prevention engine', sub: 'safe actions' },
];

const STEPS = [
  { title: 'Capture', text: 'The capture agent reads flow metadata on the PC and posts each flow to /ingest.', nodes: ['agent', 'php'] },
  { title: 'Receive', text: 'The PHP API checks the request, signs people in and keeps alerts in SQLite.', nodes: ['php', 'db'] },
  { title: 'Score', text: 'The PHP API asks the Python ML service for a probability and the fields behind it.', nodes: ['php', 'ml'] },
  { title: 'Respond', text: 'The prevention engine applies safe actions as a dry run and suggests riskier steps.', nodes: ['prev', 'db'] },
  { title: 'Review', text: 'The Angular app shows alerts and responses. An analyst confirms, dismisses or undoes.', nodes: ['web', 'php'] },
];

@Component({
  selector: 'app-method',
  imports: [PageHeader, Panel],
  template: `
    <app-page-header crumb="Research / Method" title="Method" description="How the system is built, what was tested, and what was not done." />

    <app-panel title="Architecture">
      <div class="arch">
        <div class="svgwrap" tabindex="0" role="region" aria-label="Architecture diagram">
        <svg viewBox="0 0 540 280" role="img" aria-label="Architecture: the Angular app talks to the PHP API, which calls the Python ML service, SQLite and the prevention engine. The capture agent posts flows to the PHP API.">
          <defs><marker id="ah" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8z" fill="var(--muted)" /></marker></defs>
          <path class="aedge" d="M140 128h60" marker-end="url(#ah)" />
          <path class="aedge" d="M320 118l60-70" marker-end="url(#ah)" />
          <path class="aedge" d="M320 128h60" marker-end="url(#ah)" />
          <path class="aedge" d="M320 138l60 70" marker-end="url(#ah)" />
          <path class="aedge" d="M140 228h100v-72" marker-end="url(#ah)" />
          <text class="alabel" x="150" y="248">/ingest</text>
          <text class="alabel" x="146" y="120">HTTPS</text>
          @for (n of nodes; track n.id) {
            <g class="anode" [class.hl]="active().includes(n.id)">
              <rect [attr.x]="n.x" [attr.y]="n.y" width="120" height="56" rx="8" />
              <text [attr.x]="n.x + 12" [attr.y]="n.y + 24">{{ n.title }}</text>
              <text class="sub" [attr.x]="n.x + 12" [attr.y]="n.y + 42">{{ n.sub }}</text>
            </g>
          }
        </svg>
        </div>
        <ol class="numbered" aria-label="Steps">
          @for (s of steps; track s.title; let i = $index) {
            <li tabindex="0" [class.on]="step() === i" (mouseenter)="step.set(i)" (mouseleave)="step.set(-1)" (focus)="step.set(i)" (blur)="step.set(-1)">
              <b>{{ s.title }}</b><span>{{ s.text }}</span>
            </li>
          }
        </ol>
      </div>
    </app-panel>

    <app-panel title="The data">
      <div class="prose">
        @if (data.results(); as r) {
          <p>
            UNSW-NB15 describes network connections recorded in a lab. Each row is one connection with {{ r.dataset.features }} measurements, labelled
            normal or attack. The official split has {{ int(r.dataset.train_rows) }} training rows ({{ pct(r.dataset.train_attack_rate, 0) }} attacks) and
            {{ int(r.dataset.test_rows) }} test rows ({{ pct(r.dataset.test_attack_rate, 0) }} attacks).
          </p>
          <p>
            Many rows are exact repeats: {{ int(r.dataset.train_duplicate_rows) }} in training and {{ int(r.dataset.test_duplicate_rows) }} in the test set,
            and {{ int(r.dataset.test_rows_also_in_train) }} test rows also appear in the training set. That makes a naive test too easy.
          </p>
        } @else { <p class="muted">–</p> }
        <p class="muted small">
          Free for academic research; commercial use needs the authors' agreement. See the
          <a href="https://research.unsw.edu.au/projects/unsw-nb15-dataset">dataset page</a> for the required citations.
        </p>
      </div>
    </app-panel>

    <div class="charts">
      <app-panel title="Two ways of testing">
        <div class="prose">
          <p><b>A, the paper's way.</b> Train on the official training file, test on the official test file. The split never changes between repeats.</p>
          <p><b>B, a fairer way.</b> Pool both files, drop exact repeats, keep look-alike rows on one side, and make a new random split for every repeat.</p>
        </div>
      </app-panel>
      <app-panel title="Repeats and honesty rules">
        <div class="prose">
          <p>Every model is run with five different seeds. We show the average and a 95% range.</p>
          <p>Two models are only called different if the range of their paired difference excludes zero. A result from one run is a hint, never a finding. Results that changed after more runs are withdrawn in the open.</p>
        </div>
      </app-panel>
    </div>

    <app-panel title="What we did not do">
      <div class="prose">
        <p>We tested one dataset and one paper, with default model settings where the paper gave none. One related 2026 study was behind a paywall and could not be read, so we do not use its numbers.</p>
        <p class="muted small">
          Paper replicated:
          <a href="https://doi.org/10.3389/fcomp.2025.1520741">Mohale and Obagbuwa (2025), Frontiers in Computer Science</a>. Code and results:
          <a href="https://github.com/SE-Muhammad-Shamoil/unsw-nb15-replication">GitHub repository</a>.
        </p>
      </div>
    </app-panel>
  `,
})
export class MethodPage {
  protected readonly data = inject(DataService);
  protected readonly int = int;
  protected readonly pct = pct;
  protected readonly nodes = NODES;
  protected readonly steps = STEPS;
  protected readonly step = signal(-1);
  protected readonly active = computed(() => (this.step() >= 0 ? STEPS[this.step()].nodes : []));
}
