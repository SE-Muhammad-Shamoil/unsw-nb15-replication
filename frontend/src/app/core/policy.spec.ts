import { describe, expect, it } from 'vitest';
import cases from '../../../public/model/policy_cases.json';
import policy from '../../../public/model/policy.json';
import { PolicyEngine, PolicySpec } from './policy';

describe('PolicyEngine (same cases as the Python engine)', () => {
  it('replays the shared cases identically', () => {
    const engine = new PolicyEngine(policy as unknown as PolicySpec);
    for (const c of cases.cases) {
      const d = engine.evaluate(c.source, c.p, c.t);
      expect([d.level, d.escalated, d.actions.map((a) => a.id)]).toEqual([c.level, c.escalated, c.action_ids]);
    }
  });

  it('only records actions: nothing is applied for real', () => {
    const engine = new PolicyEngine(policy as unknown as PolicySpec);
    expect(engine.spec.dry_run).toBe(true);
    const d = engine.evaluate('198.51.100.9', 0.99, 0);
    expect(d.actions.find((a) => a.id === 'block')?.status).toBe('applied (simulated)');
    expect(d.actions.find((a) => a.id === 'isolate')?.status).toBe('suggested');
  });
});
