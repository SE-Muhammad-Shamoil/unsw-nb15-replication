import { describe, expect, it } from 'vitest';
import cases from '../../../public/model/prevention_cases.json';
import parity from '../../../public/model/prevention_parity.json';
import policy from '../../../public/model/prevention_policy.json';
import {
  ClockError, PreventionEngine, canonicalJson, cidrOverlapsProtected, isBuiltinNever, isValidated, loadConfig, parseAddr, prefixOf, sha256Hex,
} from './prevention-engine';

/* eslint-disable @typescript-eslint/no-explicit-any */
function replay(engine: PreventionEngine, ops: any[]): any[] {
  return ops.map((o) => {
    try {
      switch (o.op) {
        case 'step': return engine.step(o.event);
        case 'approve': return engine.approve(o.id, o.analyst, o.ttl_ms, o.t);
        case 'undo': return engine.undo(o.id, o.analyst, o.t);
        case 'dismiss': return engine.dismiss(o.id, o.t);
        case 'advance': return engine.advance(o.t);
        default: throw new Error(o.op);
      }
    } catch (e) {
      if (e instanceof ClockError) return { error: 'ClockError' };
      throw e;
    }
  });
}

describe('PreventionEngine (same cases and digests as the Python engine)', () => {
  it('sha256 matches known vectors', () => {
    expect(sha256Hex('')).toBe('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855');
    expect(sha256Hex('abc')).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
    expect(sha256Hex('a'.repeat(1000))).toBe('41edece42d63e8d9bf515a9ba6932e1c20cbc9f5a5d134645adb5db1b9737ea3');
  });

  it('helpers agree with Python', () => {
    const h: any = (cases as any).helpers;
    for (const [p, r, out] of h.is_validated) expect(isValidated(p, r)).toBe(out);
    for (const [a, out] of h.prefix_of) expect(prefixOf(a)).toBe(out);
    for (const [a, out] of h.builtin_never) expect(isBuiltinNever(a)).toBe(out);
    for (const [a, out] of h.parse_ok) expect(parseAddr(a) !== null).toBe(out);
    for (const [t, out] of h.overlap) expect(cidrOverlapsProtected(t, ['198.51.100.1', '203.0.113.0/28'])).toBe(out);
  });

  it('has at least 80 shared cases', () => {
    expect(cases.cases.length).toBeGreaterThanOrEqual(80);
  });

  it('replays every shared case with identical decision records', () => {
    for (const c of cases.cases as any[]) {
      const engine = new PreventionEngine(loadConfig(policy, c.overrides));
      const got = replay(engine, c.ops);
      expect(got.length, c.name).toBe(c.expected.length);
      got.forEach((g, i) => {
        // canonical text also checks key order, not just values
        expect(canonicalJson(g), `${c.name} op ${i}`).toBe(canonicalJson(c.expected[i]));
      });
      const steps = got.filter((g) => 'features' in g);
      expect(sha256Hex(steps.map((d) => canonicalJson(d)).join('\n')), c.name).toBe(c.digest);
    }
  });

  it('reproduces the three 5,000-event parity digests exactly', () => {
    for (const s of (parity as any).streams) {
      const engine = new PreventionEngine(loadConfig(policy, s.overrides));
      for (const e of s.events) engine.step({ t: e[0], src: e[1], dst: e[2], p: e[3], validated: e[4], type: e[5] });
      expect(s.n).toBe(5000);
      expect(sha256Hex(engine.logText()), s.name).toBe(s.digest);
      expect(engine.suggestions.size).toBe(s.suggestions);
    }
  });

  it('rejects time going backwards', () => {
    const engine = new PreventionEngine(loadConfig(policy));
    engine.step({ t: 10, src: '198.51.100.5', dst: '203.0.113.1', p: 0.9 });
    expect(() => engine.step({ t: 9, src: '198.51.100.5', dst: '203.0.113.1', p: 0.9 })).toThrow(ClockError);
  });

  it('I9: injecting unvalidated flows never changes the automatic level-3 actions (seeded)', () => {
    const l3 = (e: PreventionEngine) =>
      e.log.flatMap((d) => d.actions.filter((a) => a.level === 3 && a.status === 'would_apply').map((a) => `${a.target}|${d.t}|${a.expires_at}`)).sort();
    let blocks = 0;
    for (let seed = 1; seed <= 150; seed++) {
      let x = seed * 2654435761 % 4294967296;
      const rnd = () => { x = (x * 1664525 + 1013904223) % 4294967296; return x / 4294967296; };
      const pick = <T>(a: T[]): T => a[Math.floor(rnd() * a.length)];
      const srcs = ['198.51.100.1', '198.51.100.2', '198.51.101.9', '198.51.102.9'];
      const base: any[] = [];
      let t = 0;
      for (let i = 0; i < 90; i++) {
        t += pick([0, 1, 50, 800, 3000, 20000, 200000]);
        base.push({ t, src: pick(srcs), dst: `203.0.113.${1 + Math.floor(rnd() * 5)}`, p: pick([0, 0.2, 0.5, 0.75, 0.99, 0.99]), validated: rnd() < 0.75 });
      }
      const inj: any[] = [];
      for (let i = 0; i < 150; i++) inj.push({ t: Math.floor(rnd() * (t + 1e6)), src: pick(srcs), dst: '203.0.113.9', p: pick([0.35, 0.8, 0.99]), validated: false });
      const mixed = [...base, ...inj].map((e, k) => ({ e, k })).sort((a, b) => a.e.t - b.e.t || a.k - b.k).map((o) => o.e);
      const e0 = new PreventionEngine(loadConfig(policy)), e1 = new PreventionEngine(loadConfig(policy));
      base.forEach((e) => e0.step(e));
      mixed.forEach((e) => e1.step(e));
      expect(l3(e1), `seed ${seed}`).toEqual(l3(e0));
      blocks += l3(e0).length;
    }
    expect(blocks).toBeGreaterThan(30);
  });

  it('a forged unvalidated flood gives a rate limit and verify_source, never a block', () => {
    const e = new PreventionEngine(loadConfig(policy));   // default cap 3: verify_source is exempt (D10)
    const ds = Array.from({ length: 7 }, (_, i) => e.step({ t: 1000 * i, src: '198.51.100.5', dst: '203.0.113.1', p: 0.9, validated: false }));
    expect(Math.max(...ds.map((d) => d.level_after))).toBe(2);
    const steps = ds.flatMap((d) => d.suggestions.map((s: any) => s.step));
    expect(steps).toContain('verify_source');
    expect(steps).not.toContain('block_source');
  });
});
