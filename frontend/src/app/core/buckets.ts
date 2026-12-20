import { Verdict } from './verdict';

export interface FlowStamp {
  time: number;
  verdict: Verdict;
}
export interface Bucket {
  t: number;
  attack: number;
  review: number;
  normal: number;
}

/** Groups flows into `count` buckets of `span` ms ending at `now` (the last bucket is the newest). */
export function bucketize(flows: FlowStamp[], now: number, count = 30, span = 3000): Bucket[] {
  const out: Bucket[] = Array.from({ length: count }, (_, i) => ({ t: now - (count - 1 - i) * span, attack: 0, review: 0, normal: 0 }));
  for (const f of flows) {
    const i = count - 1 - Math.floor((now - f.time) / span);
    if (i >= 0 && i < count) out[i][f.verdict]++;
  }
  return out;
}
