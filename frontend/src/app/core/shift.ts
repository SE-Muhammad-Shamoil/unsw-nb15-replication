/**
 * Online domain-shift gauge: population stability index (PSI) of the last flows against the training reference
 * (`model/live_reference.json`: deciles of the UNSW normal training flows). Decision note section 5.2.
 * "Traffic here looks unlike the training data" when PSI > 0.25 on at least 5 features.
 */
export interface LiveReference {
  version: string;
  n_rows: number;
  numeric: Record<string, { p01: number; p99: number; deciles: number[] }>;
}

export const PSI_ALERT = 0.25;
export const PSI_FEATURES_ALERT = 5;
export const PSI_WINDOW = 500;
export const PSI_MIN_FLOWS = 30;
const EPS = 1e-4;

/**
 * PSI of `values` against a reference described by its 9 decile cut points (10 bins of 10 %). Cut points that tie
 * (very common: many flows have exactly 0 or 1 packet) are merged and the reference mass of the merged bin is
 * counted from the ties, so a feature that is constant in training is not flagged for being constant here.
 */
export function psi(values: number[], deciles: number[]): number {
  if (!values.length || !deciles.length) return 0;
  const n = deciles.length + 1; // number of reference bins
  const cuts: number[] = [];
  const mass: number[] = [];
  let prev = 0;
  for (let j = 0; j < deciles.length; j++) {
    const last = j === deciles.length - 1 || deciles[j + 1] !== deciles[j];
    if (last) {
      cuts.push(deciles[j]);
      mass.push((j + 1 - prev) / n);
      prev = j + 1;
    }
  }
  mass.push((n - prev) / n);
  const obs = new Array<number>(mass.length).fill(0);
  for (const v of values) {
    let k = 0;
    while (k < cuts.length && v > cuts[k]) k++;
    obs[k]++;
  }
  let total = 0;
  for (let k = 0; k < mass.length; k++) {
    const e = Math.max(mass[k], EPS);
    const a = Math.max(obs[k] / values.length, EPS);
    total += (a - e) * Math.log(a / e);
  }
  return total;
}

export interface ShiftResult {
  ready: boolean;
  flows: number;
  /** PSI per numeric feature. */
  perFeature: { feature: string; psi: number }[];
  over: number;
  shifted: boolean;
  /** Share of the window with reliability "low". */
  lowShare: number;
}

export function shiftOf(window: { features: Record<string, string | number>; reliability: string }[], ref: LiveReference | null): ShiftResult {
  const w = window.slice(0, PSI_WINDOW);
  const empty: ShiftResult = { ready: false, flows: w.length, perFeature: [], over: 0, shifted: false, lowShare: 0 };
  if (!ref || w.length < PSI_MIN_FLOWS) return empty;
  const per = Object.entries(ref.numeric).map(([feature, r]) => ({
    feature,
    psi: psi(w.map((f) => Number(f.features[feature] ?? 0)), r.deciles),
  }));
  per.sort((a, b) => b.psi - a.psi);
  const over = per.filter((p) => p.psi > PSI_ALERT).length;
  return { ready: true, flows: w.length, perFeature: per, over, shifted: over >= PSI_FEATURES_ALERT, lowShare: w.filter((f) => f.reliability === 'low').length / w.length };
}
