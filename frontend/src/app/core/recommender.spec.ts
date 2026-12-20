import { describe, expect, it } from 'vitest';
import recCases from '../../../public/model/recommender_cases.json';
import policy from '../../../public/model/prevention_policy.json';
import rubric from '../../../public/model/recommender_rubric.json';
import { RecCfg, RecContext, qIncident, recommend } from './recommender';

/* eslint-disable @typescript-eslint/no-explicit-any */
describe('recommender (same cases as the Python recommender)', () => {
  const cfg = policy as unknown as RecCfg;

  it('has at least 30 shared cases and ranks identically', () => {
    expect(recCases.cases.length).toBeGreaterThanOrEqual(30);
    for (const c of recCases.cases as any[]) {
      expect(JSON.stringify(recommend(cfg, c.ctx as RecContext)), c.name).toBe(JSON.stringify(c.expected));
    }
  });

  it('evidence table is monotone in score and strong count', () => {
    const f = { N: 1, strong: 1, weak: 0, valid_strong: 1, S: 2, N_L: 1, strong_L: 0, weak_L: 0, valid_strong_L: 1, dst_L: 1 };
    let prev = -1;
    for (const s of [0, 1, 3, 6, 12]) {
      const q = qIncident(cfg, { ...f, strong_L: s, valid_strong_L: s });
      expect(q).toBeGreaterThanOrEqual(prev);
      prev = q;
    }
  });

  it('rubric covers every catalogue step for every kind', () => {
    const steps = (cfg.recommender.catalogue as any[]).map((c) => c.step);
    for (const k of Object.values((rubric as any).kinds)) {
      for (const s of steps) expect(s in (k as any) || s in (rubric as any).step_aliases).toBe(true);
    }
  });
});
