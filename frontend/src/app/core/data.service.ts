import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Flow, LightModel, ModelSpec } from './scoring';
import { PolicySpec } from './policy';

export interface VsPaper {
  model: string;
  metric: string;
  paper: number;
  ours_mean: number;
  ours_lo: number | null;
  ours_hi: number | null;
  verdict: string;
  /** Set when a result was withdrawn: shown struck through with this note. */
  retracted?: string;
}
export interface BaselineRow {
  protocol: 'A' | 'B';
  model: string;
  n_seeds: number;
  accuracy: number;
  accuracy_lo: number | null;
  accuracy_hi: number | null;
  f1: number;
  fpr: number;
  fpr_lo: number | null;
  fpr_hi: number | null;
}
export interface Study1Row {
  protocol: string;
  model: string;
  metric: string;
  n_seeds: number;
  effect_ttl: number;
  effect_random: number;
  diff: number;
  lo: number | null;
  hi: number | null;
  sttl_rank1_share: number;
  verdict: string;
  retracted?: string;
}
/** Optional sections written by the Paper 1 pipeline. Absent until those results exist. */
export interface ImprovedRow {
  model: string;
  metric: string;
  baseline: number;
  improved: number;
  lo: number | null;
  hi: number | null;
  retracted?: string;
}
export interface PerTypeRow {
  type: string;
  precision: number;
  recall: number;
  f1: number;
}
export interface Results {
  generated: string;
  dataset: {
    train_rows: number;
    test_rows: number;
    features: number;
    train_attack_rate: number;
    test_attack_rate: number;
    train_duplicate_rows: number;
    test_duplicate_rows: number;
    test_rows_also_in_train: number;
  };
  paper_abstract: { accuracy: number; fpr: number; fnr: number; models: string[] } | null;
  vs_paper: VsPaper[];
  baseline: BaselineRow[];
  gap: { study1_summary: Study1Row[] | null; study2_summary: unknown[] | null };
  gap_runs_done: number;
  improved?: ImprovedRow[] | null;
  per_type?: PerTypeRow[] | null;
  calibration?: { ece: number; points: { confidence: number; accuracy: number; n: number }[] } | null;
  coverage?: { points: { coverage: number; false_alarm: number }[] } | null;
  monitor:
    | { variant: string; bursts: number; bursts_alerted: number; mean_flows_to_block: number; normal_flow_alert_rate: number; normal_sources_blocked: number }[]
    | null;
}
export interface Preset {
  label: string;
  truth: string;
  flow: Flow;
}

const PRESET_CATEGORIES = ['Normal', 'Reconnaissance', 'DoS', 'Exploits', 'Fuzzers'];

/** Five recorded flows by category, plus the recorded flow the model is least sure about. */
export function buildPresets(rows: { flow: Flow; attack_cat: string; proba?: number }[]): Preset[] {
  const out: Preset[] = PRESET_CATEGORIES.flatMap((cat) => {
    const row = rows.find((r) => r.attack_cat === cat);
    return row ? [{ label: cat === 'Normal' ? 'Normal traffic' : cat, truth: cat, flow: row.flow }] : [];
  });
  const withP = rows.filter((r) => r.proba != null);
  if (withP.length) {
    const unclear = withP.reduce((a, b) => (Math.abs(b.proba! - 0.5) < Math.abs(a.proba! - 0.5) ? b : a));
    out.push({ label: 'Unclear one', truth: unclear.attack_cat, flow: unclear.flow });
  }
  return out;
}

@Injectable({ providedIn: 'root' })
export class DataService {
  private readonly http = inject(HttpClient);
  readonly results = signal<Results | null>(null);
  readonly model = signal<LightModel | null>(null);
  readonly presets = signal<Preset[]>([]);
  readonly golden = signal<{ flow: Flow; attack_cat: string; proba?: number }[]>([]);
  readonly policy = signal<PolicySpec | null>(null);
  readonly failed = signal(false);
  readonly ready = computed(() => this.results() !== null && this.model() !== null);

  constructor() {
    this.http.get<Results>('data/results.json').subscribe({
      next: (r) => this.results.set(r),
      error: () => this.failed.set(true),
    });
    this.http.get<ModelSpec>('model/light_model.json').subscribe({
      next: (m) => this.model.set(new LightModel(m)),
      error: () => this.failed.set(true),
    });
    this.http.get<{ rows: { flow: Flow; attack_cat: string; proba?: number }[] }>('model/golden.json').subscribe({
      next: (g) => {
        this.golden.set(g.rows);
        this.presets.set(buildPresets(g.rows));
      },
      error: () => this.failed.set(true),
    });
    this.http.get<PolicySpec>('model/policy.json').subscribe({ next: (p) => this.policy.set(p), error: () => this.failed.set(true) });
  }
}
