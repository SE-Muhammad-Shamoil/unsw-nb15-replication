/** Verdicts, the review band and probability formatting shared by every page. */
export type Verdict = 'attack' | 'review' | 'normal';

export interface Band {
  low: number;
  high: number;
}

/**
 * Band edges until the multi-class model (Paper 1) returns its own `band` with each prediction.
 * Replace by reading `band` from the model or server response; `bandOf()` already prefers a response value.
 */
export const DEFAULT_BAND: Band = { low: 0.3, high: 0.7 };

export const VERDICT_WORD: Record<Verdict, string> = { attack: 'Attack', review: 'Review', normal: 'Normal' };
export const VERDICT_HERO: Record<Verdict, string> = { attack: 'Attack', review: 'Needs review', normal: 'Normal' };

/** The nine UNSW-NB15 attack types, in the fixed order used by every list. */
export const ATTACK_TYPES = [
  'Generic',
  'Exploits',
  'Fuzzers',
  'DoS',
  'Reconnaissance',
  'Analysis',
  'Backdoor',
  'Shellcode',
  'Worms',
] as const;

export function verdictOf(p: number, band: Band = DEFAULT_BAND): Verdict {
  return p >= band.high ? 'attack' : p >= band.low ? 'review' : 'normal';
}

/** Takes a band from a model or server response when it has one. */
export function bandOf(raw: unknown): Band {
  if (Array.isArray(raw) && raw.length === 2 && raw.every((x) => typeof x === 'number')) {
    return { low: raw[0], high: raw[1] };
  }
  if (raw && typeof raw === 'object' && 'low' in raw && 'high' in raw) {
    const b = raw as Band;
    if (typeof b.low === 'number' && typeof b.high === 'number') return { low: b.low, high: b.high };
  }
  return DEFAULT_BAND;
}

/** Probability as text. Never "100%" or "0%": shows >99% and <1% instead. */
export function formatP(p: number | null | undefined, digits = 0): string {
  if (p == null || Number.isNaN(p)) return '–';
  if (p > 0.995 && digits === 0) return '>99%';
  if (p < 0.005 && digits === 0) return '<1%';
  if (digits > 0) {
    if (p > 0.9995) return '>99.9%';
    if (p < 0.0005) return '<0.1%';
  }
  return `${(p * 100).toFixed(digits)}%`;
}
