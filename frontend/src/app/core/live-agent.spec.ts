import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { describe, expect, it, vi } from 'vitest';
import { maskAddr, isLocalAddr } from './addr';
import { AgentService } from './agent.service';
import { AgentCaptureSource, AgentHttpError, AgentStatus, AgentTransport, MockCaptureSource, ScoredRecord, captureCopy, describeAgentError } from './capture';
import { HOSTED_BUILD } from './env';
import { LiveFlow } from './flow';
import { GROUP_MIN, groupFlows, groupTitle, isGroup } from './flow-groups';
import { EXCLUDED_FEATURES, LIVE_TIER, MODEL_FEATURE_COUNT, formatFeatureValue, tierOf } from './live-features';
import { MonitorService } from './monitor.service';
import { psi, shiftOf } from './shift';

const status = (over: Partial<AgentStatus> = {}): AgentStatus => ({
  agent: 'flowwatch-capture-agent', version: '0.1.0', state: 'standby', capturing: false, ifaces: [], ifaces_available: ['wlan0'],
  default_iface: 'wlan0', session: null, started: null, mode: 'live', server_ok: null, last_error: '', stopped_reason: '', deadman_s: 60,
  poll_age_s: 0, privileges: { cap_net_raw: true, euid: 1000 }, snaplen: 96, sent: 0, queue: 0,
  stats: { pkts_seen: 0, pkts_dropped: 0, flows_active: 0, flows_evicted: 0, partial_flows: 0, ipv6_pkts_skipped: 0, non_ip_skipped: 0, queue_dropped: 0, cpu_pct: 0, rss_mb: 0 },
  features: [], safety: '', ...over,
});

const rec = (id: number, over: Partial<ScoredRecord> = {}): ScoredRecord => ({
  id, seq_id: id, time: 1766250002, start: 1766250001, src: '192.168.1.23', dst: '142.250.180.14', sport: 51514, dport: 443, proto: 'tcp',
  direction: 'out', end_reason: 'fin', dur: 1.2, sbytes: 1500, dbytes: 9000, p_attack: 0.9, verdict: 'attack', band: { lo: 0.3, hi: 0.7 },
  type: null, type_p: 0, top: [{ feature: 'ct_src_ltm', contribution: 0.8, tier: 'approx' }, { feature: 'dur', contribution: 0.2, tier: 'measured' }],
  reliability: 'low', reliability_why: ['ood:ct_src_ltm', 'approx_top'], approx_used: ['state'], level: 'observe',
  features: { dur: 1.2, proto: 'tcp', state: 'FIN', ct_src_ltm: 9 }, ...over,
});

/** A scripted agent and service. */
class FakeNet implements AgentTransport {
  agent: AgentStatus | null = status();
  service: object | null = { enabled: true, model_version: 'live-proto-xgb-core21-b0', prototype: true, gate_l1: false, last_seq_id: 7, approx_features: ['state', 'ct_src_ltm'] };
  flows: ScoredRecord[] = [];
  startError: AgentHttpError | null = null;
  calls: string[] = [];

  async agentGet(path: string): Promise<unknown> {
    this.calls.push('GET agent ' + path);
    if (!this.agent) throw new TypeError('Failed to fetch');
    return this.agent;
  }

  async agentPost(path: string, body: unknown): Promise<unknown> {
    this.calls.push(`POST agent ${path} ${JSON.stringify(body)}`);
    if (!this.agent) throw new TypeError('Failed to fetch');
    if (path === '/start') {
      if (this.startError) throw this.startError;
      this.agent = status({ state: 'capturing', capturing: true, ifaces: ['wlan0'], started: 1766250000, session: 's' });
    }
    if (path === '/stop') this.agent = status({ stopped_reason: 'user' });
    return this.agent;
  }

  async serviceGet(path: string): Promise<unknown> {
    this.calls.push('GET service ' + path);
    if (!this.service) throw new TypeError('Failed to fetch');
    if (path.startsWith('/live/flows')) {
      const since = Number(path.split('=')[1]);
      return { flows: this.flows.filter((f) => f.seq_id > since), last_seq_id: this.flows.at(-1)?.seq_id ?? 0 };
    }
    return this.service;
  }
}

describe('AgentCaptureSource', () => {
  it('is kind agent, not reachable until the agent answers, and follows /status exactly', async () => {
    const net = new FakeNet();
    const src = new AgentCaptureSource(net);
    expect(src.kind).toBe('agent');
    expect(src.reachable()).toBe(false);
    await src.refresh();
    expect(src.reachable()).toBe(true);
    expect(src.capturing()).toBe(false);
    expect(src.iface).toBe('wlan0');
    net.agent = status({ state: 'capturing', capturing: true, ifaces: ['wlan0'] }); // started from a terminal, not by this page
    await src.refresh();
    expect(src.capturing()).toBe(true);
    net.agent = null;
    await src.refresh();
    expect(src.reachable()).toBe(false);
    expect(src.capturing()).toBe(false);
  });

  it('start asks for the default interface and reflects the answer; stop clears it', async () => {
    const net = new FakeNet();
    const src = new AgentCaptureSource(net);
    await src.refresh();
    await src.start();
    expect(net.calls).toContain('POST agent /start {"ifaces":["wlan0"]}');
    expect(src.capturing()).toBe(true);
    await src.stop();
    expect(src.capturing()).toBe(false);
  });

  it('a refused start rejects with a plain-language reason', async () => {
    const net = new FakeNet();
    net.startError = new AgentHttpError(403, 'missing_cap_net_raw');
    const src = new AgentCaptureSource(net);
    await src.refresh();
    await expect(src.start()).rejects.toBeInstanceOf(AgentHttpError);
    expect(describeAgentError(net.startError)).toMatch(/live-agent\.sh/);
    expect(describeAgentError(new TypeError('x'))).toMatch(/Cannot reach/);
  });

  it('pull returns only records newer than the cursor set by attach', async () => {
    const net = new FakeNet();
    net.flows = [rec(5), rec(6), rec(7), rec(8), rec(9)];
    const src = new AgentCaptureSource(net);
    await src.attach(); // last_seq_id 7
    expect((await src.pull()).map((r) => r.seq_id)).toEqual([8, 9]);
    expect(await src.pull()).toEqual([]);
    net.flows.push(rec(10));
    expect((await src.pull()).map((r) => r.seq_id)).toEqual([10]);
  });

  it('pull reports a switched-off service', async () => {
    const net = new FakeNet();
    net.serviceGet = async () => {
      throw new AgentHttpError(403, 'live_disabled');
    };
    const src = new AgentCaptureSource(net);
    expect(await src.pull()).toEqual([]);
    expect(src.pullError()).toBe('live_disabled');
  });

  it('never produces flows through next(): scored records come from the service', () => {
    expect(new AgentCaptureSource(new FakeNet()).next()).toBeNull();
  });
});

describe('capture copy', () => {
  it('names the interface the agent reported and states what is and is not read', () => {
    const net = new FakeNet();
    const src = new AgentCaptureSource(net);
    src.status.set(status({ ifaces: ['wlp1s0'] }));
    const c = captureCopy(src);
    expect(c.consent.join(' ')).toContain('wlp1s0');
    expect(c.consent.join(' ')).toMatch(/first 96 bytes/);
    expect(c.consent.join(' ')).toMatch(/never looks at, stores or sends packet contents/);
    expect(c.consent.join(' ')).toMatch(/IPv6 traffic is not scored/);
    expect(c.barBold).toBe('Capturing network traffic on this PC');
  });

  it('the mock keeps its simulated wording', () => {
    const c = captureCopy(new MockCaptureSource(() => []));
    expect(c.barBold).toBe('Capture preview, simulated flows');
    expect(c.consentTitle).toBe('Start the capture preview?');
  });
});

describe('trust tiers', () => {
  it('has exactly the 21 model features, six of them approximated', () => {
    expect(Object.keys(LIVE_TIER)).toHaveLength(MODEL_FEATURE_COUNT);
    expect(Object.entries(LIVE_TIER).filter(([, t]) => t === 'approx').map(([k]) => k).sort()).toEqual(
      ['ct_dst_ltm', 'ct_dst_sport_ltm', 'ct_dst_src_ltm', 'ct_src_dport_ltm', 'ct_src_ltm', 'state'],
    );
  });

  it('prefers the service list and defaults unknown features to approximated', () => {
    expect(tierOf('dur')).toBe('measured');
    expect(tierOf('dur', ['dur'])).toBe('approx');
    expect(tierOf('new_feature')).toBe('approx');
  });

  it('lists the 15 features a PC cannot measure, each with a reason, and none of them is a model feature', () => {
    expect(EXCLUDED_FEATURES).toHaveLength(15);
    expect(EXCLUDED_FEATURES.every((e) => e.reason.length > 5 && !(e.name in LIVE_TIER))).toBe(true);
    expect(EXCLUDED_FEATURES.map((e) => e.name)).toContain('sttl');
  });

  it('formats values', () => {
    expect(formatFeatureValue('dur', 0.021)).toBe('21.0 ms');
    expect(formatFeatureValue('proto', 'tcp')).toBe('tcp');
    expect(formatFeatureValue('spkts', 12000)).toBe('12,000');
  });
});

describe('addresses', () => {
  it('masks remote addresses to a /24 and leaves local ones', () => {
    expect(maskAddr('142.250.180.14', false)).toBe('142.250.180.x');
    expect(maskAddr('142.250.180.14', true)).toBe('142.250.180.14');
    for (const ip of ['192.168.1.23', '10.77.0.2', '172.20.1.1', '127.0.0.1', '169.254.3.4']) expect(maskAddr(ip, false)).toBe(ip);
    expect(isLocalAddr('172.32.0.1')).toBe(false);
    expect(maskAddr('not-an-ip', false)).toBe('not-an-ip');
  });
});

const lf = (id: number, src: string, dst: string, port: number, time: number, over: Partial<LiveFlow> = {}): LiveFlow => ({
  id, time, src, dst, port, proto: 'tcp', service: '-', sbytes: 0, dbytes: 0, dur: 0, row: null, p: 0.9, verdict: 'attack', type: null,
  level: 'normal', escalated: false, actions: [], top: [], ...over,
});

describe('grouped scan rows', () => {
  it('turns a run of flows between the same pair into one group with a readable title', () => {
    const flows: LiveFlow[] = [];
    for (let i = 0; i < 212; i++) flows.push(lf(1000 - i, '10.77.0.2', '10.77.0.1', 1024 - i, 4000 - i * 18));
    const out = groupFlows(flows);
    expect(out).toHaveLength(1);
    const g = out[0];
    expect(isGroup(g)).toBe(true);
    if (!isGroup(g)) return;
    expect(g.count).toBe(212);
    expect(g.portMin).toBe(813);
    expect(groupTitle(g, (x) => x)).toMatch(/^212 flows 10\.77\.0\.2 → 10\.77\.0\.1, ports 813–1024, \d+ s$/);
  });

  it('keeps short runs, different pairs and long gaps as separate rows, and counts stay per flow', () => {
    const a = (id: number, t: number) => lf(id, '10.77.0.2', '10.77.0.1', id, t);
    expect(groupFlows([a(3, 3000), a(2, 2000)])).toHaveLength(2); // below GROUP_MIN
    expect(GROUP_MIN).toBe(3);
    const mixed = [a(5, 5000), a(4, 4000), a(3, 3000), lf(9, '10.77.0.9', '10.77.0.1', 1, 2500), a(2, 2000), a(1, 1000)];
    const out = groupFlows(mixed);
    expect(out.map((x) => (isGroup(x) ? x.count : 1))).toEqual([3, 1, 1, 1]);
    expect(groupFlows([a(3, 100000), a(2, 50000), a(1, 1000)])).toHaveLength(3); // gaps over 15 s
    const g = groupFlows([a(3, 3000), a(2, 2000), a(1, 1000)]);
    expect(g.flatMap((x) => (isGroup(x) ? x.flows : [x]))).toHaveLength(3);
  });

  it('a group takes the worst verdict and counts low-reliability members', () => {
    const live = { reliability: 'low' } as NonNullable<LiveFlow['live']>;
    const g = groupFlows([
      lf(3, 'a', 'b', 1, 3000, { verdict: 'review', p: 0.5, live }),
      lf(2, 'a', 'b', 2, 2000, { verdict: 'attack', p: 0.95 }),
      lf(1, 'a', 'b', 3, 1000, { verdict: 'review', p: 0.4, live }),
    ])[0];
    expect(isGroup(g) && g.verdict).toBe('attack');
    expect(isGroup(g) && g.lowReliability).toBe(2);
    expect(isGroup(g) && g.pMax).toBe(0.95);
  });
});

describe('PSI and the shift gauge', () => {
  const deciles = [1, 2, 3, 4, 5, 6, 7, 8, 9]; // values 0..10 roughly uniform

  it('is near zero when the window looks like the reference and large when it does not', () => {
    const same = Array.from({ length: 1000 }, (_, i) => (i % 100) / 10);
    expect(psi(same, deciles)).toBeLessThan(0.02);
    expect(psi(new Array(200).fill(50), deciles)).toBeGreaterThan(1);
  });

  it('merges tied deciles so a feature that is constant in training is not flagged for being constant', () => {
    const tied = [0, 0, 0, 0, 0, 0, 0, 0, 5]; // 80 % zeros in training
    const ok = [...new Array(80).fill(0), ...new Array(10).fill(3), ...new Array(10).fill(9)];
    expect(psi(ok, tied)).toBeLessThan(0.05);
    expect(psi(new Array(100).fill(9), tied)).toBeGreaterThan(1);
  });

  it('flags the traffic only when at least five features have drifted, and waits for enough flows', () => {
    const ref = { version: 't', n_rows: 1, numeric: Object.fromEntries(['a', 'b', 'c', 'd', 'e', 'f'].map((n) => [n, { p01: 0, p99: 10, deciles }])) };
    const mk = (n: number, f: Record<string, number>) => Array.from({ length: n }, () => ({ features: f, reliability: 'ok' }));
    expect(shiftOf(mk(10, {}), ref).ready).toBe(false);
    const far = { a: 99, b: 99, c: 99, d: 99, e: 99, f: 99 };
    const r = shiftOf(mk(100, far), ref);
    expect(r.ready && r.shifted && r.over).toBe(6);
    const mixed = Array.from({ length: 100 }, (_, i) => ({ features: { ...far, e: (i % 100) / 10, f: (i % 100) / 10 }, reliability: 'ok' }));
    const four = shiftOf(mixed, ref);
    expect(four.over).toBe(4);
    expect(four.shifted).toBe(false);
    expect(shiftOf(mk(100, far), null).ready).toBe(false);
  });
});

describe('MonitorService with the agent', () => {
  function setup(net: FakeNet, hosted = false) {
    TestBed.resetTestingModule();
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting(), { provide: HOSTED_BUILD, useValue: hosted }] });
    const agent = TestBed.inject(AgentService);
    // replace the network of the real source with the scripted one
    const src = new AgentCaptureSource(net);
    (agent as unknown as { source: AgentCaptureSource }).source = src;
    (agent as unknown as { enabled: boolean }).enabled = !hosted;
    return { agent, src, monitor: TestBed.inject(MonitorService) };
  }

  it('uses the mock preview when no agent answers, and the agent when it does', async () => {
    const net = new FakeNet();
    net.agent = null;
    const { src, monitor } = setup(net);
    await src.refresh();
    expect(monitor.captureSource().kind).toBe('mock');
    expect(await monitor.startPc()).toBe('');
    expect(monitor.pcMode()).toBe('mock');
    expect(monitor.usingAgent()).toBe(false);
    expect(monitor.capturing()).toBe(true); // the labelled preview
    await monitor.stopCapture();
    expect(monitor.source()).toBe('sample');
    expect(monitor.capturing()).toBe(false);

    net.agent = status();
    await src.refresh();
    expect(monitor.captureSource().kind).toBe('agent');
  });

  it('starting through the agent follows its state: bar on only while the agent says capturing', async () => {
    const net = new FakeNet();
    const { src, monitor } = setup(net);
    await src.refresh();
    expect(monitor.capturing()).toBe(false);
    expect(await monitor.startPc()).toBe('');
    expect(net.calls.some((c) => c.startsWith('POST agent /start'))).toBe(true);
    expect(monitor.usingAgent()).toBe(true);
    expect(monitor.capturing()).toBe(true);
    expect(monitor.captureStartedAt()).toBe(1766250000 * 1000);
    // the agent stops on its own (dead-man switch): the next poll turns the bar off
    net.agent = status({ stopped_reason: 'deadman: no UI poll for 60 s' });
    await src.refresh();
    expect(monitor.capturing()).toBe(false);
    await Promise.resolve();
    TestBed.tick();
    expect(monitor.source()).toBe('sample');
    expect(monitor.error()).toMatch(/capture agent stopped/);
  });

  it('shows the bar when the agent is capturing even though this page did not start it', async () => {
    const net = new FakeNet();
    net.agent = status({ state: 'capturing', capturing: true, ifaces: ['wlan0'], started: 1766250000 });
    const { src, monitor } = setup(net);
    await src.refresh();
    expect(monitor.source()).toBe('sample');
    expect(monitor.capturing()).toBe(true);
    await monitor.stopCapture();
    expect(net.calls.some((c) => c.startsWith('POST agent /stop'))).toBe(true);
  });

  it('a refused start leaves the source alone and returns the reason', async () => {
    const net = new FakeNet();
    net.startError = new AgentHttpError(403, 'missing_cap_net_raw');
    const { src, monitor } = setup(net);
    await src.refresh();
    expect(await monitor.startPc()).toMatch(/net_raw/);
    expect(monitor.source()).toBe('sample');
  });

  it('is disabled in the hosted build: no request is ever made to this computer', async () => {
    const net = new FakeNet();
    const { agent } = setup(net, true);
    const release = agent.watch();
    await agent.refreshNow();
    release();
    expect(agent.enabled).toBe(false);
    expect(net.calls).toEqual([]);
  });

  it('scored records become flows: Live-model fields kept, counted per flow, low reliability counted separately', async () => {
    vi.useFakeTimers();
    try {
      const net = new FakeNet();
      net.flows = [rec(8), rec(9, { verdict: 'review', p_attack: 0.5, reliability: 'ok', reliability_why: [] }), rec(10, { verdict: 'normal', p_attack: 0.1, reliability: 'ok' })];
      const { src, monitor } = setup(net);
      await src.refresh();
      await monitor.startPc();
      await (monitor as unknown as { pullAgent(): Promise<void> }).pullAgent();
      const flows = monitor.flows();
      expect(flows).toHaveLength(3);
      expect(monitor.totals()).toMatchObject({ flows: 3, attacks: 1, review: 1, normal: 1, responses: 0 });
      expect(monitor.lowReliability()).toEqual({ attack: 1, review: 0 });
      const top = flows.find((f) => f.id === 8)!;
      expect(top.live?.tiers['ct_src_ltm']).toBe('approx');
      expect(top.live?.observe).toBe(true);
      expect(top.service).toBe('-');
      expect(top.level).toBe('normal');
    } finally {
      vi.useRealTimers();
    }
  });
});
