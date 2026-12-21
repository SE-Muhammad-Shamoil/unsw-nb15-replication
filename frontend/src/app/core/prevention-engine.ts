// Prevention policy engine (design section 3), TypeScript port of ml-service/prevention/engine.py.
// A deterministic, integer-only state machine. It replays public/model/prevention_cases.json and prevention_parity.json
// with decision logs identical to the Python engine (canonical JSON, same key order).
// D1 (policy-v2.1): every level-3 condition is computed only from the validated sub-stream of the source; a new block is decided
// only on a validated-flow event (invariant I9, spoof non-interference). D2: a gate withhold suggests verify_source, never a block.
// SAFETY: this engine only decides; it never applies anything anywhere.

import { Features, RecCfg, RecContext, RecFeatures, recommend } from './recommender';

export class ClockError extends Error {}

// ---------------------------------------------------------------------------------------------- addresses
export type Addr = { ver: 4 | 6; v: bigint };
export type Net = { ver: 4 | 6; net: bigint; bits: number };

export function isValidated(proto: string, tcprtt: number): boolean {
  return proto === 'tcp' && tcprtt > 0;
}

export function parseAddr(s: string): Addr | null {
  if (typeof s !== 'string') return null;
  if (s.includes('.') && !s.includes(':')) {
    const parts = s.split('.');
    if (parts.length !== 4) return null;
    let v = 0n;
    for (const p of parts) {
      if (!/^[0-9]{1,3}$/.test(p) || (p.length > 1 && p[0] === '0')) return null;
      const n = Number(p);
      if (n > 255) return null;
      v = (v << 8n) | BigInt(n);
    }
    return { ver: 4, v };
  }
  if (s.includes(':') && !s.includes('.')) {
    if (s.split('::').length - 1 > 1 || s.includes(':::')) return null;
    let groups: string[];
    if (s.includes('::')) {
      const [head, tail] = s.split('::');
      const hp = head ? head.split(':') : [];
      const tp = tail ? tail.split(':') : [];
      if (hp.length + tp.length > 7) return null;
      groups = [...hp, ...Array(8 - hp.length - tp.length).fill('0'), ...tp];
    } else {
      groups = s.split(':');
      if (groups.length !== 8) return null;
    }
    let v = 0n;
    for (const g of groups) {
      if (!/^[0-9a-fA-F]{1,4}$/.test(g)) return null;
      v = (v << 16n) | BigInt(parseInt(g, 16));
    }
    return { ver: 6, v };
  }
  return null;
}

export function prefixOf(s: string): string {
  const a = parseAddr(s);
  if (a === null) return s;
  if (a.ver === 4) {
    const o = (sh: bigint) => Number((a.v >> sh) & 255n);
    return `${o(24n)}.${o(16n)}.${o(8n)}.0/24`;
  }
  const g = [0n, 1n, 2n].map((i) => Number((a.v >> (16n * (7n - i))) & 0xffffn).toString(16));
  return `${g[0]}:${g[1]}:${g[2]}::/48`;
}

export function parseCidr(s: string): Net | null {
  let a: string;
  let n: number | null;
  if (s.includes('/')) {
    const k = s.indexOf('/');
    a = s.slice(0, k);
    const b = s.slice(k + 1);
    if (!/^[0-9]+$/.test(b)) return null;
    n = Number(b);
  } else {
    a = s;
    n = null;
  }
  const p = parseAddr(a);
  if (p === null) return null;
  const width = p.ver === 4 ? 32 : 128;
  if (n === null) n = width;
  if (n > width) return null;
  return { ver: p.ver, net: p.v >> BigInt(width - n), bits: n };
}

export function inCidr(addr: Addr | null, net: Net | null): boolean {
  if (addr === null || net === null || addr.ver !== net.ver) return false;
  const width = addr.ver === 4 ? 32 : 128;
  return addr.v >> BigInt(width - net.bits) === net.net;
}

const NEVER: Net[] = [
  '127.0.0.0/8', '169.254.0.0/16', '224.0.0.0/4', '255.255.255.255/32', '0.0.0.0/32',
  '::1/128', '::/128', 'fe80::/10', 'ff00::/8',
].map((c) => parseCidr(c) as Net);

export function isBuiltinNever(s: string): boolean {
  const a = parseAddr(s);
  return a !== null && NEVER.some((n) => inCidr(a, n));
}

function overlaps(n: Net, t: Net): boolean {
  if (n.ver !== t.ver) return false;
  const width = t.ver === 4 ? 32 : 128;
  const bits = Math.min(n.bits, t.bits);
  const na = n.net << BigInt(width - n.bits);
  const ta = t.net << BigInt(width - t.bits);
  return na >> BigInt(width - bits) === ta >> BigInt(width - bits);
}

export function cidrOverlapsProtected(target: string, extra: string[]): boolean {
  const t = parseCidr(target);
  if (t === null) return false;
  const nets = [...NEVER, ...extra.map(parseCidr).filter((x): x is Net => x !== null)];
  return nets.some((n) => overlaps(n, t));
}

// ---------------------------------------------------------------------------------------------- config
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Json = any;

export interface PolicyConfig extends RecCfg {
  version: string;
  max_auto_level: number;
  band: { t_lo: number; t_hi: number };
  windows: { short_ms: number; long_ms: number };
  l1: { score_min: number };
  l2a: { score_min: number; flows_min: number; ratio_pct: number };
  l2b: { dst_min: number; ratio_pct: number };
  l3a: { strong_min: number; strong_floor: number; flows_min: number; ratio_pct: number };
  l3b: { strong_min: number; ratio_pct: number };
  l3_gate?: 'validated' | 'off' | 'v1';
  l3_gate_v1?: { l3a_valid_min?: number; l3b_valid_min?: number };
  ttl: { l1_ms: number; l2_ms: number; l2_total_cap_ms: number; l3_base_ms: number; l3_cap_ms: number; approved_default_ms: number; approved_max_ms: number };
  memory: { offence_ms: number; probation_ms: number };
  budget: { max_active_blocks: number; max_new_blocks_10min: number; max_blocks_per_prefix24_10min: number; window_ms: number };
  incident: { merge_gap_ms: number };
  hold: { undo_hold_ms: number };
  suggestions: { max_open_per_source: number; max_new_per_hour: number; hour_ms: number };
  criticality: Record<string, number>;
  protected: { engine_addresses: string[]; gateway: string[]; dns: string[]; allow_list: { entry: string }[] };
}

function isObj(x: Json): boolean {
  return x !== null && typeof x === 'object' && !Array.isArray(x);
}

function mergeKey(cfg: Json, key: string, val: Json): void {
  if (isObj(val) && isObj(cfg[key]) && key !== 'criticality') {
    for (const [k, v] of Object.entries(val)) mergeKey(cfg[key], k, v);
  } else {
    cfg[key] = JSON.parse(JSON.stringify(val));
  }
}

/** Deep-merge overrides into a copy of the base config (same rule as prevention/config.py). */
export function loadConfig(base: Json, overrides: Json = {}): PolicyConfig {
  const cfg = JSON.parse(JSON.stringify(base));
  for (const [k, v] of Object.entries(overrides)) mergeKey(cfg, k, v);
  return cfg as PolicyConfig;
}

export function canonicalJson(x: Json): string {
  return JSON.stringify(x).replace(/[\u007f-\uffff]/g, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
}

const K256 = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
  0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
  0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
  0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

/** Pure SHA-256 (hex) of a string's UTF-8 bytes; avoids depending on crypto.subtle (not present in every test or hosting context). */
export function sha256Hex(text: string): string {
  const bytes = new TextEncoder().encode(text);
  const l = bytes.length;
  const padded = new Uint8Array(((l + 9 + 63) >> 6) << 6);
  padded.set(bytes);
  padded[l] = 0x80;
  const dv = new DataView(padded.buffer);
  dv.setUint32(padded.length - 8, Math.floor((l * 8) / 0x100000000));
  dv.setUint32(padded.length - 4, (l * 8) >>> 0);
  const h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const w = new Array<number>(64);
  const rotr = (x: number, n: number) => (x >>> n) | (x << (32 - n));
  for (let off = 0; off < padded.length; off += 64) {
    for (let i = 0; i < 16; i++) w[i] = dv.getUint32(off + i * 4);
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, hh] = h;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const t1 = (hh + S1 + ch + K256[i] + w[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) >>> 0;
      hh = g; g = f; f = e; e = (d + t1) >>> 0; d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    h[0] = (h[0] + a) >>> 0; h[1] = (h[1] + b) >>> 0; h[2] = (h[2] + c) >>> 0; h[3] = (h[3] + d) >>> 0;
    h[4] = (h[4] + e) >>> 0; h[5] = (h[5] + f) >>> 0; h[6] = (h[6] + g) >>> 0; h[7] = (h[7] + hh) >>> 0;
  }
  return h.map((x) => x.toString(16).padStart(8, '0')).join('');
}

// ---------------------------------------------------------------------------------------------- types
export interface PreventionEvent {
  t: number;
  src: string;
  dst: string;
  p: number;
  validated?: boolean;
  type?: string | null;
  type_conf?: number | null;
}

export interface ActionRecord {
  id: string;
  kind: string;
  level: number;
  target: string;
  ttl_ms: number;
  expires_at: number;
  status: string;
}

export interface Decision {
  t: number;
  src: string;
  grade: string;
  level_before: number;
  level_after: number;
  actions: ActionRecord[];
  suggestions: Json[];
  reasons: string[];
  features: Features;
  breaker: boolean;
}

interface Act {
  id: string; n: number; kind: string; level: number; target: string; ttl_ms: number; expires_at: number;
  start: number; auto: boolean; chain: number; src: string | null;
}

const L3_KIND: Record<number, string> = { 1: 'prioritise', 2: 'rate_limit', 3: 'temp_block', 4: 'extended_block' };
const NONE = 0, WEAK = 1, STRONG = 2;

class SrcState {
  t: number[] = []; g: number[] = []; v: number[] = []; d: string[] = [];
  lh = 0; sh = 0;
  N = 0; st = 0; wk = 0; vs = 0; NL = 0; stL = 0; wkL = 0; vsL = 0; nv = 0; nvL = 0;
  dstc = new Map<string, number>();
  acts: Act[] = [];
  offences: number[] = [];
  probationUntil = -1;
  holdUntil = -1;
  inc: Json = null;
  incLast = -1;
  incFlags = new Set<string>();
}

function rec(a: Act, status: string): ActionRecord {
  return { id: a.id, kind: a.kind, level: a.level, target: a.target, ttl_ms: a.ttl_ms, expires_at: a.expires_at, status };
}

function dedupe(xs: string[]): string[] {
  return Array.from(new Set(xs));
}

export class PreventionEngine {
  readonly cfg: PolicyConfig;
  lastT: number | null = null;
  srcs = new Map<string, SrcState>();
  active = new Map<string, Act>();
  suggestions = new Map<string, Json>();
  incidents: Json[] = [];
  audit: Json[] = [];
  log: Decision[] = [];
  private nAct = 0; private nSug = 0; private nInc = 0;
  private blockLog: [number, string][] = [];
  private l2Seen = new Map<string, Map<string, number>>();
  private sugTimes: number[] = [];
  private protCache = new Map<string, number>();
  private extraNever: string[];
  private neverNets: Net[];
  private allowNets: Net[];
  private gateMode: string; private v1A: number; private v1B: number;
  private tLo: number; private tHi: number; private wS: number; private wW: number; private short: number; private long: number;

  constructor(cfg: PolicyConfig) {
    this.cfg = cfg;
    this.gateMode = cfg.l3_gate ?? 'validated';
    this.v1A = cfg.l3_gate_v1?.l3a_valid_min ?? 2;
    this.v1B = cfg.l3_gate_v1?.l3b_valid_min ?? 4;
    this.tLo = cfg.band.t_lo; this.tHi = cfg.band.t_hi;
    this.wS = cfg.weights.strong; this.wW = cfg.weights.weak;
    this.short = cfg.windows.short_ms; this.long = cfg.windows.long_ms;
    const pr = cfg.protected;
    this.extraNever = [...pr.engine_addresses, ...pr.gateway, ...pr.dns];
    this.neverNets = this.extraNever.map(parseCidr).filter((x): x is Net => x !== null);
    this.allowNets = pr.allow_list.map((e) => parseCidr(e.entry)).filter((x): x is Net => x !== null);
  }

  protectedKind(src: string): number {
    let k = this.protCache.get(src);
    if (k === undefined) {
      const a = parseAddr(src);
      k = 0;
      if (a !== null) {
        if (isBuiltinNever(src) || this.neverNets.some((n) => inCidr(a, n))) k = 2;
        else if (this.allowNets.some((n) => inCidr(a, n))) k = 1;
      }
      this.protCache.set(src, k);
    }
    return k;
  }

  private src(s: string): SrcState {
    let o = this.srcs.get(s);
    if (!o) { o = new SrcState(); this.srcs.set(s, o); }
    return o;
  }

  private level(S: SrcState): number {
    let m = 0;
    for (const a of S.acts) if (a.level > m) m = a.level;
    return m;
  }

  levelOf(src: string): number {
    const S = this.srcs.get(src);
    return S ? this.level(S) : 0;
  }

  blockExpiry(src: string): number | null {
    const S = this.srcs.get(src);
    if (!S) return null;
    const e = S.acts.filter((a) => a.level >= 3).map((a) => a.expires_at);
    return e.length ? Math.max(...e) : null;
  }

  private newAction(S: SrcState | null, level: number, kind: string, target: string, t: number, ttl: number, auto: boolean, chain?: number): Act {
    this.nAct += 1;
    const a: Act = { id: `a${this.nAct}`, n: this.nAct, kind, level, target, ttl_ms: ttl, expires_at: t + ttl, start: t, auto,
      chain: chain === undefined ? t : chain, src: S !== null ? target : null };
    this.active.set(a.id, a);
    if (S !== null) S.acts.push(a);
    return a;
  }

  private drop(a: Act, S: SrcState | null): void {
    this.active.delete(a.id);
    if (S !== null) {
      const i = S.acts.indexOf(a);
      if (i >= 0) S.acts.splice(i, 1);
    }
  }

  private expire(t: number, out: ActionRecord[]): void {
    if (this.active.size === 0) return;
    const due = [...this.active.values()].filter((a) => a.expires_at <= t);
    if (!due.length) return;
    due.sort((a, b) => a.expires_at - b.expires_at || a.n - b.n);
    const mem = this.cfg.memory;
    for (const a of due) {
      const S = a.src !== null ? this.srcs.get(a.src) ?? null : null;
      this.drop(a, S);
      out.push(rec(a, 'expired'));
      if (S !== null && a.level === 3 && a.auto) {
        S.offences.push(a.expires_at);
        S.probationUntil = Math.max(S.probationUntil, a.expires_at + mem.probation_ms);
      }
    }
  }

  private add(S: SrcState, t: number, g: number, v: number, d: string): void {
    S.t.push(t); S.g.push(g); S.v.push(v); S.d.push(d);
    S.N += 1; S.NL += 1;
    if (v) { S.nv += 1; S.nvL += 1; }
    if (g) S.dstc.set(d, (S.dstc.get(d) ?? 0) + 1);
    if (g === STRONG) { S.st += 1; S.stL += 1; S.vs += v; S.vsL += v; }
    else if (g === WEAK) { S.wk += 1; S.wkL += 1; }
    const limS = t - this.short, limL = t - this.long;
    while (S.sh < S.t.length && S.t[S.sh] <= limS) {
      const i = S.sh;
      S.N -= 1;
      if (S.v[i]) S.nv -= 1;
      if (S.g[i] === STRONG) { S.st -= 1; S.vs -= S.v[i]; }
      else if (S.g[i] === WEAK) S.wk -= 1;
      S.sh += 1;
    }
    while (S.lh < S.t.length && S.t[S.lh] <= limL) {
      const i = S.lh;
      S.NL -= 1;
      if (S.v[i]) S.nvL -= 1;
      if (S.g[i]) {
        const c = (S.dstc.get(S.d[i]) as number) - 1;
        if (c) S.dstc.set(S.d[i], c); else S.dstc.delete(S.d[i]);
      }
      if (S.g[i] === STRONG) { S.stL -= 1; S.vsL -= S.v[i]; }
      else if (S.g[i] === WEAK) S.wkL -= 1;
      S.lh += 1;
    }
    if (S.lh > 512 && S.lh * 2 > S.t.length) {
      const n = S.lh;
      S.t = S.t.slice(n); S.g = S.g.slice(n); S.v = S.v.slice(n); S.d = S.d.slice(n);
      S.sh -= n; S.lh = 0;
    }
  }

  step(ev: PreventionEvent): Decision {
    const t = ev.t;
    if (this.lastT !== null && t < this.lastT) throw new ClockError(`event time ${t} < last time ${this.lastT}`);
    this.lastT = t;
    const c = this.cfg;
    const src = ev.src, dst = ev.dst;
    const S = this.src(src);
    const levelBefore = this.level(S);
    const acts: ActionRecord[] = [];
    this.expire(t, acts);
    const mem = c.memory;
    if (S.offences.length && S.offences[0] <= t - mem.offence_ms) S.offences = S.offences.filter((o) => o > t - mem.offence_ms);
    const p = ev.p;
    const grade = p >= this.tHi ? STRONG : p >= this.tLo ? WEAK : NONE;
    const valid = ev.validated ? 1 : 0;
    this.add(S, t, grade, valid, dst);
    const typ = ev.type ?? null;

    let cap = c.max_auto_level;
    const pk = this.protectedKind(src);
    const hold = t < S.holdUntil;
    if (pk) cap = Math.min(cap, 1);
    if (hold) cap = Math.min(cap, 1);

    const N = S.N, st = S.st, wk = S.wk, vs = S.vs, nv = S.nv;
    const NL = S.NL, stL = S.stL, wkL = S.wkL, vsL = S.vsL, nvL = S.nvL, dstL = S.dstc.size;
    const score = this.wS * st + this.wW * wk;
    const features: Features = { N, strong: st, weak: wk, valid_strong: vs, S: score, N_L: NL, strong_L: stL, weak_L: wkL, valid_strong_L: vsL, dst_L: dstL, N_v: nv, N_vL: nvL };

    const mode = this.gateMode;
    let cmAll = 1, cmVal = 1;
    if (st) {
      for (let i = S.sh; i < S.t.length; i++) {
        if (S.g[i] === STRONG) {
          const cc = c.criticality[S.d[i]] ?? 1;
          if (cc > cmAll) cmAll = cc;
          if (S.v[i] && cc > cmVal) cmVal = cc;
        }
      }
    }
    const l3a = c.l3a, l3b = c.l3b;
    const probation = t < S.probationUntil;
    const kEff = (cm: number): number => {
      const k = Math.max(l3a.strong_floor, l3a.strong_min - (cm - 1));
      return probation ? Math.max(l3a.strong_floor, Math.floor((k + 1) / 2)) : k;
    };
    const reasons: string[] = [];
    const critMax = mode === 'validated' ? cmVal : cmAll;
    const sCnt = mode === 'validated' ? vs : st;
    const k0 = Math.max(l3a.strong_floor, l3a.strong_min - (critMax - 1));
    const smin = kEff(critMax);
    if (k0 !== l3a.strong_min && sCnt) reasons.push('CRIT_MODULATED');
    if (smin !== k0 && sCnt) reasons.push('PROBATION');

    const cand: Record<number, string[]> = { 1: [], 2: [], 3: [] };
    if (score >= c.l1.score_min) cand[1].push('L1_SCORE');
    const l2a = c.l2a, l2b = c.l2b;
    if (score >= l2a.score_min && N >= l2a.flows_min && 100 * (st + wk) >= l2a.ratio_pct * N) cand[2].push('L2_RATIO');
    if (dstL >= l2b.dst_min && 100 * (stL + wkL) >= l2b.ratio_pct * NL) cand[2].push('L2_FANOUT');
    const ruleA = (n: number, s_: number, k: number): boolean => s_ >= k && n >= l3a.flows_min && 100 * s_ >= l3a.ratio_pct * n;
    const ruleB = (n: number, s_: number): boolean => s_ >= l3b.strong_min && 100 * s_ >= l3b.ratio_pct * n;
    let gateFail = false;
    if (mode === 'validated') {
      const aVal = ruleA(nv, vs, smin), bVal = ruleB(nvL, vsL);
      if (valid) {
        if (aVal) cand[3].push('L3_BURST');
        if (bVal) cand[3].push('L3_SLOW');
      }
      if (!(aVal || bVal)) gateFail = ruleA(N, st, kEff(cmAll)) || ruleB(NL, stL);
    } else if (mode === 'off') {
      if (ruleA(N, st, smin)) cand[3].push('L3_BURST');
      if (ruleB(NL, stL)) cand[3].push('L3_SLOW');
    } else {
      const aCnt = ruleA(N, st, smin), bCnt = ruleB(NL, stL);
      const pa = aCnt && vs >= this.v1A, pb = bCnt && vsL >= this.v1B;
      if (pa) cand[3].push('L3_BURST');
      if (pb) cand[3].push('L3_SLOW');
      gateFail = (aCnt || bCnt) && !(pa || pb);
    }
    let req = cand[3].length ? 3 : cand[2].length ? 2 : cand[1].length ? 1 : 0;
    if (req) reasons.push(...cand[req]);
    if (gateFail) { req = Math.max(req, 2); reasons.push('GATE_UNVALIDATED'); }
    const flags: string[] = [];
    if (gateFail) flags.push('gate');

    let eff = Math.min(req, cap);
    if (req > cap) {
      reasons.push(pk ? 'PROTECTED' : hold ? 'ANALYST_HOLD' : 'MAX_AUTO_LEVEL');
      flags.push('cap');
    }

    let breaker = false;
    const cur = this.level(S);
    const bg = c.budget;
    if (eff === 3 && cur < 3) {
      const lim = t - bg.window_ms;
      if (this.blockLog.length && this.blockLog[0][0] <= lim) this.blockLog = this.blockLog.filter((b) => b[0] > lim);
      const pref = prefixOf(src);
      let nActive = 0;
      for (const a of this.active.values()) if (a.level === 3 && a.auto) nActive += 1;
      if (nActive >= bg.max_active_blocks) { reasons.push('BREAKER_ACTIVE'); breaker = true; }
      if (this.blockLog.length >= bg.max_new_blocks_10min) { reasons.push('BREAKER_RATE'); breaker = true; }
      if (this.blockLog.filter((b) => b[1] === pref).length >= bg.max_blocks_per_prefix24_10min) { reasons.push('BREAKER_PREFIX'); breaker = true; }
      if (breaker) { eff = 2; flags.push('breaker'); }
    }

    let rose = false;
    const tc = c.ttl;
    if (eff > cur) {
      for (const a of [...S.acts]) {
        if (a.level < eff) { this.drop(a, S); acts.push(rec(a, 'superseded')); }
      }
      let ttl: number;
      if (eff === 1) ttl = tc.l1_ms;
      else if (eff === 2) ttl = tc.l2_ms;
      else {
        const base = tc.l3_base_ms;
        ttl = base;
        for (let i = 0; i < S.offences.length; i++) ttl = Math.min(tc.l3_cap_ms, ttl * 2);
        ttl = Math.min(tc.l3_cap_ms, ttl);
        if (ttl > base) reasons.push('REPEAT_OFFENDER_TTL');
      }
      const a = this.newAction(S, eff, L3_KIND[eff], src, t, ttl, true, t);
      if (eff === 3) this.blockLog.push([t, prefixOf(src)]);
      acts.push(rec(a, 'would_apply'));
      rose = true;
    } else if (eff === cur && (eff === 1 || eff === 2)) {
      const a = S.acts.find((x) => x.level === eff) as Act;
      const newExp = eff === 1 ? t + tc.l1_ms : Math.min(t + tc.l2_ms, a.chain + tc.l2_total_cap_ms);
      if (newExp > a.expires_at) {
        a.expires_at = newExp;
        a.ttl_ms = newExp - t;
        acts.push(rec(a, 'would_apply'));
      }
    }
    const levelAfter = this.level(S);

    const blockWithheld = cand[3].length > 0 && eff < 3;

    let opened = false;
    const gap = c.incident.merge_gap_ms;
    if (req >= 1 && (S.inc === null || t - S.incLast > gap)) {
      this.nInc += 1;
      S.inc = { id: `i${this.nInc}`, src, start: t, last: t, max_level: 0, rec: null, n_flagged: 0, peak_S: score, n: N, n_strong: st, n_v: nv, n_vs: vs };
      S.incFlags = new Set();
      this.incidents.push(S.inc);
      opened = true;
    }
    if (S.inc !== null && (opened || (grade && t - S.incLast <= gap))) {
      S.incLast = t;
      S.inc.last = t;
      if (grade) S.inc.n_flagged += 1;
    }
    if (S.inc !== null && t - S.incLast <= gap) {
      if (!opened) {
        const inc = S.inc;
        inc.n += 1;
        if (grade === STRONG) inc.n_strong += 1;
        if (valid) { inc.n_v += 1; if (grade === STRONG) inc.n_vs += 1; }
        if (score > inc.peak_S) inc.peak_S = score;
      }
      if (levelAfter > S.inc.max_level) S.inc.max_level = levelAfter;
    }
    if (eff >= 2) {
      const pref = prefixOf(src);
      let m = this.l2Seen.get(pref);
      if (!m) { m = new Map(); this.l2Seen.set(pref, m); }
      m.set(src, t);
    }

    let sugOut: Json[] = [];
    const trig: string[] = [];
    if (opened) trig.push('open');
    if (rose && eff >= 1 && !opened) trig.push('rise');
    for (const f of flags) {
      if (S.inc !== null && !S.incFlags.has(f)) { S.incFlags.add(f); trig.push(f); }
    }
    if (trig.length && S.inc !== null) sugOut = this.suggest(S, src, dst, t, features, critMax, typ, levelAfter, blockWithheld, gateFail);

    const dec: Decision = {
      t, src, grade: ['none', 'weak', 'strong'][grade], level_before: levelBefore, level_after: levelAfter, actions: acts,
      suggestions: sugOut, reasons: dedupe(reasons), features, breaker,
    };
    this.log.push(dec);
    return dec;
  }

  private suggest(S: SrcState, src: string, dst: string, t: number, features: Features, critMax: number, typ: string | null, level: number, withheld: boolean, gateWithheld: boolean): Json[] {
    const c = this.cfg;
    const pref = prefixOf(src);
    const seen = this.l2Seen.get(pref);
    let subnetSources = 0;
    if (seen) for (const tt of seen.values()) if (t - tt <= c.budget.window_ms) subnetSources += 1;
    const inc = S.inc;
    const feats: RecFeatures = {
      ...features, inc_S: inc.peak_S,
      inc_strong_pm: inc.n ? Math.floor((1000 * inc.n_strong) / inc.n) : 0,
      inc_valid: inc.n_vs >= 1 && 2 * inc.n_vs >= inc.n_v ? 1 : 0,
    };
    const ctx: RecContext = {
      level, type: typ, crit: critMax, features: feats,
      has_l3: S.acts.some((a) => a.level === 3) || S.offences.length > 0,
      auto_active: S.acts.some((a) => a.level >= 2 && a.auto),
      subnet_sources: subnetSources, withheld, gate_withheld: gateWithheld,
    };
    const ranked = recommend(c, ctx);
    S.inc.rec = { t, ctx, ranked };
    const sc = c.suggestions;
    const out: Json[] = [];
    const lim = t - sc.hour_ms;
    if (this.sugTimes.length && this.sugTimes[0] <= lim) this.sugTimes = this.sugTimes.filter((x) => x > lim);
    for (const r of ranked) {
      let nOpen = 0;
      for (const s of this.suggestions.values()) if (s.src === src && s.status === 'suggested') nOpen += 1;
      if (this.sugTimes.length >= sc.max_new_per_hour) break;
      if (nOpen >= sc.max_open_per_source && r.step !== 'block_source' && r.step !== 'verify_source') continue;
      let dup = false;
      for (const s of this.suggestions.values()) if (s.src === src && s.step === r.step && s.status === 'suggested') dup = true;
      if (dup) continue;
      this.nSug += 1;
      const target = r.step === 'block_subnet' ? pref : r.step === 'isolate_host' ? dst : src;
      const s = {
        id: `s${this.nSug}`, step: r.step, text: r.text, reason: r.reason, confidence_permille: r.confidence_permille,
        expected_cost_milli: r.expected_cost_milli, wrong_cost_milli: r.wrong_cost_milli, requires_approval: r.requires_approval,
        target, status: 'suggested', src, incident: S.inc.id, t,
      };
      this.suggestions.set(s.id, s);
      this.sugTimes.push(t);
      out.push({
        id: s.id, step: s.step, text: s.text, reason: s.reason, confidence_permille: s.confidence_permille,
        expected_cost_milli: s.expected_cost_milli, wrong_cost_milli: s.wrong_cost_milli, requires_approval: s.requires_approval,
        target: s.target, status: s.status,
      });
    }
    return out;
  }

  // ---------------------------------------------------------------- analyst operations
  private clock(t: number): ActionRecord[] {
    if (this.lastT !== null && t < this.lastT) throw new ClockError(`time ${t} < last time ${this.lastT}`);
    this.lastT = t;
    const out: ActionRecord[] = [];
    this.expire(t, out);
    return out;
  }

  advance(t: number): Json {
    return { op: 'advance', t, actions: this.clock(t) };
  }

  private allowOverlap(target: string): boolean {
    const t = parseCidr(target);
    return t !== null && this.allowNets.some((n) => overlaps(n, t));
  }

  approve(suggestionId: string, analyst: string, ttlMs: number | null, t: number): Json {
    const acts = this.clock(t);
    const s = this.suggestions.get(suggestionId);
    const res: Json = { op: 'approve', t, id: suggestionId, ok: false, error: null, actions: acts };
    if (!s || s.status !== 'suggested') { res.error = 'UNKNOWN_OR_CLOSED_SUGGESTION'; return res; }
    const step: string = s.step;
    const ac = this.cfg.ttl;
    const ttl = Math.min(ttlMs !== null ? ttlMs : ac.approved_default_ms, ac.approved_max_ms);
    if (ttl <= 0) { res.error = 'BAD_TTL'; return res; }
    let created: Act | null = null;
    if (['extend_block', 'block_source', 'block_subnet', 'isolate_host'].includes(step)) {
      const bad = step === 'block_subnet'
        ? cidrOverlapsProtected(s.target, this.extraNever) || this.allowOverlap(s.target)
        : this.protectedKind(s.target) > 0;
      if (bad) { res.error = 'PROTECTED_TARGET'; return res; }
      if (step === 'extend_block' || step === 'block_source') {
        const S = this.src(s.src);
        for (const a of [...S.acts]) {
          if (a.level < 4) { this.drop(a, S); acts.push(rec(a, 'superseded')); }
        }
        created = this.newAction(S, 4, 'extended_block', s.target, t, ttl, false);
      } else if (step === 'block_subnet') created = this.newAction(null, 5, 'block_subnet', s.target, t, ttl, false);
      else created = this.newAction(null, 5, 'isolate_host', s.target, t, ttl, false);
      acts.push(rec(created, 'would_apply'));
    }
    s.status = 'approved';
    this.audit.push({ t, op: 'approve', analyst, id: suggestionId, step, action: created ? created.id : null });
    res.ok = true;
    res.action = created ? rec(created, 'approved') : null;
    return res;
  }

  undo(actionId: string, analyst: string, t: number): Json {
    const acts = this.clock(t);
    const res: Json = { op: 'undo', t, id: actionId, ok: false, error: null, actions: acts };
    const a = this.active.get(actionId);
    if (!a) { res.error = 'UNKNOWN_ACTION'; return res; }
    const S = a.src !== null ? this.srcs.get(a.src) ?? null : null;
    this.drop(a, S);
    acts.push(rec(a, 'undone'));
    if (S !== null) S.holdUntil = Math.max(S.holdUntil, t + this.cfg.hold.undo_hold_ms);
    this.audit.push({ t, op: 'undo', analyst, id: actionId });
    res.ok = true;
    return res;
  }

  dismiss(suggestionId: string, t: number): Json {
    const acts = this.clock(t);
    const res: Json = { op: 'dismiss', t, id: suggestionId, ok: false, error: null, actions: acts };
    const s = this.suggestions.get(suggestionId);
    if (!s || s.status !== 'suggested') res.error = 'UNKNOWN_OR_CLOSED_SUGGESTION';
    else { s.status = 'dismissed'; res.ok = true; }
    return res;
  }

  logText(): string {
    return this.log.map((d) => canonicalJson(d)).join('\n');
  }
}
