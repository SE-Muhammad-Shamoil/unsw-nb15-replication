import { describe, expect, it } from 'vitest';
import { buildPresets } from './data.service';

describe('buildPresets', () => {
  const row = (cat: string, proba: number) => ({ flow: { sbytes: proba }, attack_cat: cat, proba });
  const rows = [row('Normal', 0.02), row('Reconnaissance', 0.9), row('DoS', 0.99), row('Exploits', 0.95), row('Fuzzers', 0.8), row('Normal', 0.52)];

  it('gives five recorded categories and the most uncertain recorded flow as "Unclear one"', () => {
    const p = buildPresets(rows);
    expect(p.map((x) => x.label)).toEqual(['Normal traffic', 'Reconnaissance', 'DoS', 'Exploits', 'Fuzzers', 'Unclear one']);
    expect(p.at(-1)!.flow['sbytes']).toBe(0.52);
  });

  it('skips categories that are missing from the sample', () => {
    expect(buildPresets([row('Normal', 0.1)]).map((x) => x.label)).toEqual(['Normal traffic', 'Unclear one']);
  });
});
