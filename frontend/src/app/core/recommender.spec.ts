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

  it('evidence table (D7 incident features) is monotone in score, strong share and validated flag', () => {
    const f = { N: 1, strong: 1, weak: 0, valid_strong: 1, S: 2, N_L: 1, strong_L: 0, weak_L: 0, valid_strong_L: 1, dst_L: 1, N_v: 1, N_vL: 1 };
    for (const k of [0, 1]) {
      for (const pm of [0, 100, 300, 600]) {
        let prev = -1;
        for (const sc of [0, 2, 4, 8, 16]) {
          const q = qIncident(cfg, { ...f, inc_S: sc, inc_strong_pm: pm, inc_valid: k });
          expect(q).toBeGreaterThanOrEqual(prev);
          prev = q;
        }
      }
    }
    // long-window counts do not move q any more
    expect(qIncident(cfg, { ...f, inc_S: 4, inc_strong_pm: 100, inc_valid: 0, strong_L: 500 })).toBe(qIncident(cfg, { ...f, inc_S: 4, inc_strong_pm: 100, inc_valid: 0 }));
  });

  it('verify_source only when the gate withheld; never together with a block suggestion for the gate', () => {
    const base = (recCases.cases as any[])[0].ctx as RecContext;
    const big = { ...cfg, recommender: { ...cfg.recommender, max_steps: 20 } } as RecCfg;
    const gate = recommend(big, { ...base, gate_withheld: true, withheld: false }).map((r) => r.step);
    expect(gate).toContain('verify_source');
    expect(gate).not.toContain('block_source');
    expect(recommend(big, { ...base, gate_withheld: false, withheld: true }).map((r) => r.step)).not.toContain('verify_source');
  });

  it('rubric covers every catalogue step for every kind', () => {
    const steps = (cfg.recommender.catalogue as any[]).map((c) => c.step);
    for (const k of Object.values((rubric as any).kinds)) {
      for (const s of steps) expect(s in (k as any) || s in (rubric as any).step_aliases).toBe(true);
    }
  });
});
