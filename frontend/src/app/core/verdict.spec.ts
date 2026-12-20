import { describe, expect, it } from 'vitest';
import { ATTACK_TYPES, DEFAULT_BAND, bandOf, formatP, verdictOf } from './verdict';

describe('verdicts', () => {
  it('maps probability to attack, review and normal using the band', () => {
    expect(verdictOf(0.05)).toBe('normal');
    expect(verdictOf(0.3)).toBe('review');
    expect(verdictOf(0.69)).toBe('review');
    expect(verdictOf(0.7)).toBe('attack');
    expect(verdictOf(0.6, { low: 0.2, high: 0.5 })).toBe('attack');
  });

  it('prefers a band from the model response and falls back to the default', () => {
    expect(bandOf([0.2, 0.8])).toEqual({ low: 0.2, high: 0.8 });
    expect(bandOf({ low: 0.4, high: 0.9 })).toEqual({ low: 0.4, high: 0.9 });
    expect(bandOf(undefined)).toEqual(DEFAULT_BAND);
    expect(bandOf(['a', 'b'])).toEqual(DEFAULT_BAND);
  });

  it('never prints 100% or 0%', () => {
    expect(formatP(1)).toBe('>99%');
    expect(formatP(0.9999)).toBe('>99%');
    expect(formatP(0)).toBe('<1%');
    expect(formatP(0.5)).toBe('50%');
    expect(formatP(0.99995, 1)).toBe('>99.9%');
    expect(formatP(null)).toBe('–');
  });

  it('lists the nine attack types in a fixed order', () => {
    expect(ATTACK_TYPES).toHaveLength(9);
    expect(ATTACK_TYPES[0]).toBe('Generic');
  });
});
