// Recommender (design section 4), TypeScript port of ml-service/prevention/recommender.py.
// Integer arithmetic only: confidence is permille, expected cost is in thousandths of a cost unit.
// Parity is tested on public/model/recommender_cases.json and (through the engine) on prevention_cases.json.

export interface CatalogueItem {
  step: string;
  text: string;
  c_a: number;
  c_a_unknown_type?: number;
  c_a_times_crit?: boolean;
  c_b: number;
  approval: boolean;
}

export interface EvidenceTable {
  fitted: boolean;
  score_edges: number[];
  strong_pm_edges: number[];
  q_permille: number[][][];
}

export interface RecommenderConfig {
  max_steps: number;
  dismiss_q_permille: number;
  undo_q_permille: number;
  type_check_service: string[];
  type_isolate: string[];
  crit_mult_a: string[];
  crit_mult_b: string[];
  catalogue: CatalogueItem[];
  evidence_table: EvidenceTable;
}

export interface Features {
  N: number;
  strong: number;
  weak: number;
  valid_strong: number;
  S: number;
  N_L: number;
  strong_L: number;
  weak_L: number;
  valid_strong_L: number;
  dst_L: number;
  N_v: number;
  N_vL: number;
}

/** Window features plus the D7 incident-level evidence features. */
export interface RecFeatures extends Features {
  inc_S: number;
  inc_strong_pm: number;
  inc_valid: number;
}

export interface RecContext {
  level: number;
  type: string | null;
  crit: number;
  features: RecFeatures;
  has_l3: boolean;
  auto_active: boolean;
  subnet_sources: number;
  withheld: boolean;
  gate_withheld: boolean;
}

export interface Recommendation {
  step: string;
  text: string;
  reason: string;
  confidence_permille: number;
  expected_cost_milli: number;
  wrong_cost_milli: number;
  requires_approval: boolean;
}

const A_TERM_STEPS = ['dismiss', 'undo_auto'];

function bucket(edges: number[], x: number): number {
  let i = 0;
  edges.forEach((e, k) => {
    if (x >= e) i = k;
  });
  return i;
}

export interface RecCfg {
  weights: { strong: number; weak: number };
  windows: { short_ms: number };
  recommender: RecommenderConfig;
}

export function evidenceCell(cfg: RecCfg, f: RecFeatures): [number, number, number] {
  const tab = cfg.recommender.evidence_table;
  return [bucket(tab.score_edges, f.inc_S), bucket(tab.strong_pm_edges, f.inc_strong_pm), f.inc_valid ? 1 : 0];
}

export function qIncident(cfg: RecCfg, f: RecFeatures): number {
  const [i, j, k] = evidenceCell(cfg, f);
  return cfg.recommender.evidence_table.q_permille[i][j][k];
}

function reasonText(cfg: RecCfg, ctx: RecContext): string {
  const f = ctx.features;
  const shortS = Math.floor(cfg.windows.short_ms / 1000);
  let s =
    `${f.strong} strong and ${f.weak} weak alerts in ${shortS} s from this source, ` +
    `${f.valid_strong} strong with completed handshakes; ${f.strong_L} strong in the last hour ` +
    `across ${f.dst_L} targets; target criticality ${ctx.crit}`;
  if (ctx.type) s += `; likely type ${ctx.type}`;
  return s;
}

export function recommend(cfg: RecCfg, ctx: RecContext): Recommendation[] {
  const rc = cfg.recommender;
  const f = ctx.features;
  const typ = ctx.type;
  const q = qIncident(cfg, f);
  const onlyWeak = f.strong_L === 0;
  const out: (Recommendation & { _i: number })[] = [];
  rc.catalogue.forEach((c, idx) => {
    const step = c.step;
    let ok: boolean;
    switch (step) {
      case 'investigate': ok = true; break;
      case 'preserve_evidence': ok = ctx.level >= 1; break;
      case 'check_service': ok = typ === null || rc.type_check_service.includes(typ); break;
      case 'upstream': ok = typ === 'DoS' && ctx.level >= 2; break;
      case 'extend_block': ok = ctx.has_l3 && f.valid_strong_L >= 3; break;
      case 'block_source': ok = ctx.withheld; break;
      case 'verify_source': ok = !!ctx.gate_withheld; break;
      case 'block_subnet': ok = ctx.subnet_sources >= 3; break;
      case 'isolate_host': ok = ctx.crit >= 2 && typ !== null && rc.type_isolate.includes(typ) && f.valid_strong >= 3; break;
      case 'dismiss': ok = q < rc.dismiss_q_permille || onlyWeak; break;
      case 'undo_auto': ok = ctx.auto_active && q < rc.undo_q_permille; break;
      default: ok = false;
    }
    if (!ok) return;
    let cA = c.c_a;
    let cB = c.c_b;
    if (step === 'check_service' && typ === null) cA = c.c_a_unknown_type as number;
    if (rc.crit_mult_a.includes(step) || c.c_a_times_crit) cA *= ctx.crit;
    if (rc.crit_mult_b.includes(step)) cB *= ctx.crit;
    const ec = q * cA + (1000 - q) * cB;
    const wrong = A_TERM_STEPS.includes(step) ? q * cA : (1000 - q) * cB;
    out.push({
      step, text: c.text, reason: reasonText(cfg, ctx), confidence_permille: q, expected_cost_milli: ec,
      wrong_cost_milli: wrong, requires_approval: !!c.approval, _i: idx,
    });
  });
  out.sort((a, b) => a.expected_cost_milli - b.expected_cost_milli || a._i - b._i);
  return out.slice(0, rc.max_steps).map((r) => {
    const { _i, ...rest } = r;
    void _i;
    return rest;
  });
}
