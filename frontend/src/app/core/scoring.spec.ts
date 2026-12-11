import { describe, expect, it } from 'vitest';
import golden from '../../../public/model/golden.json';
import spec from '../../../public/model/light_model.json';
import { Flow, LightModel, ModelSpec } from './scoring';

const model = new LightModel(spec as unknown as ModelSpec);
const rows = (golden as { rows: { flow: Flow; proba: number }[] }).rows;

describe('LightModel (TypeScript scorer)', () => {
  it('matches the original library on every golden row', () => {
    expect(rows.length).toBeGreaterThanOrEqual(150);
    const worst = Math.max(...rows.map((r) => Math.abs(model.predict(r.flow) - r.proba)));
    expect(worst).toBeLessThan(1e-5);
  });

  it('contributions add up to the margin', () => {
    for (const r of rows.slice(0, 25)) {
      const { bias, contrib } = model.contributions(r.flow);
      const sum = [...contrib.values()].reduce((a, b) => a + b, 0);
      expect(Math.abs(bias + sum - model.margin(model.vector(r.flow)))).toBeLessThan(1e-4);
    }
  });

  it('flags unknown categories and still scores', () => {
    const flow = { ...rows[0].flow, proto: 'made-up' };
    expect(model.unknownCategories(flow)).toEqual(['proto']);
    expect(model.predict(flow)).toBeGreaterThanOrEqual(0);
  });

  it('recovers a plausible numeric range for sttl', () => {
    const [lo, hi] = model.range('sttl');
    expect(lo).toBeGreaterThanOrEqual(0);
    expect(hi).toBeLessThanOrEqual(255);
    expect(hi).toBeGreaterThan(lo);
  });
});
