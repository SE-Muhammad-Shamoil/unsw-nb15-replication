import { describe, expect, it } from 'vitest';
import { portFor, typeLabel } from './flow';

describe('flow helpers', () => {
  it('maps services to ports and is stable for unknown services', () => {
    expect(portFor('http', 1)).toBe(80);
    expect(portFor('dns', 9)).toBe(53);
    expect(portFor('-', 7)).toBe(portFor('-', 7));
    expect(portFor('-', 7)).toBeGreaterThanOrEqual(1024);
  });

  it('labels types by verdict: unknown types are not invented', () => {
    expect(typeLabel({ verdict: 'attack', type: 'DoS' })).toBe('DoS');
    expect(typeLabel({ verdict: 'attack', type: null })).toBe('Not classified');
    expect(typeLabel({ verdict: 'review', type: 'Exploits' })).toBe('Exploits?');
    expect(typeLabel({ verdict: 'review', type: null })).toBe('Unclear');
    expect(typeLabel({ verdict: 'normal', type: null })).toBe('Normal');
  });
});
