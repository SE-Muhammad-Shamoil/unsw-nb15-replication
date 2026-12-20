import { InjectionToken, computed, inject, signal } from '@angular/core';
import { DataService } from './data.service';
import { RawFlow, portFor } from './flow';

/**
 * Where "This PC" flows come from. `AgentCaptureSource` (below) talks to the local capture agent; `MockCaptureSource`
 * is the simulated preview shown when no agent is running. `kind` decides the wording in the UI, so the app never
 * says it reads real traffic while the mock is plugged in. MonitorService picks the agent when it is reachable.
 */
export interface CaptureSource {
  readonly kind: 'mock' | 'agent';
  readonly iface: string;
  next(): RawFlow | null;
}

export class MockCaptureSource implements CaptureSource {
  readonly kind = 'mock' as const;
  readonly iface = 'wlan0';
  private seed = 20261220;

  constructor(private readonly rows: () => { flow: RawFlow['flow']; attack_cat: string; proba?: number }[]) {}

  private rand(): number {
    this.seed = (this.seed + 0x6d2b79f5) | 0;
    let t = Math.imul(this.seed ^ (this.seed >>> 15), 1 | this.seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }

  next(): RawFlow | null {
    const rows = this.rows();
    if (!rows.length) return null;
    const attack = this.rand() < 0.14;
    // Mostly clear-cut flows, with the occasional borderline one, as a real network would give.
    const clear = this.rand() < 0.88;
    let pool = rows.filter((r) => (r.attack_cat !== 'Normal') === attack && (!clear || r.proba == null || (attack ? r.proba > 0.7 : r.proba < 0.3)));
    if (!pool.length) pool = rows.filter((r) => (r.attack_cat !== 'Normal') === attack);
    const row = pool[Math.floor(this.rand() * pool.length)];
    const local = ['192.168.1.23', '192.168.1.40'];
    const out = ['142.250.180.14', '151.101.1.69', '192.168.1.1'];
    const src = attack ? '192.168.1.40' : local[Math.floor(this.rand() * local.length)];
    const dst = attack ? '192.168.1.23' : out[Math.floor(this.rand() * out.length)];
    return { flow: row.flow, truth: null, src, dst, port: portFor(String(row.flow['service']), Math.floor(this.rand() * 1e6)), row: null };
  }
}


// ------------------------------------------------------------------------------------------------ agent
export interface AgentStats {
  pkts_seen: number;
  pkts_dropped: number;
  flows_active: number;
  flows_evicted: number;
  partial_flows: number;
  ipv6_pkts_skipped: number;
  non_ip_skipped: number;
  queue_dropped: number;
  cpu_pct: number;
  rss_mb: number;
  self_skipped?: number;
  parse_errors?: number;
}

/** `GET http://127.0.0.1:5055/status` (capture-agent/flowagent.py). */
export interface AgentStatus {
  agent: string;
  version: string;
  state: 'standby' | 'capturing';
  capturing: boolean;
  ifaces: string[];
  ifaces_available: string[];
  default_iface: string | null;
  session: string | null;
  started: number | null;
  mode: string;
  server_ok: boolean | null;
  last_error: string;
  stopped_reason: string;
  deadman_s: number;
  poll_age_s: number;
  privileges: { cap_net_raw: boolean; euid: number };
  snaplen: number;
  sent: number;
  queue: number;
  stats: AgentStats;
  features: string[];
  safety: string;
}

/** `GET /live/status` of the service (through the gateway). */
export interface LiveServiceStatus {
  enabled: boolean;
  model_version?: string;
  prototype?: boolean;
  gate_l1?: boolean;
  flows?: number;
  last_seq_id?: number;
  agent_last_seen?: number | null;
  features?: string[];
  approx_features?: string[];
  band?: { lo: number; hi: number; placeholder?: boolean };
}

/** One scored record from `GET /live/flows` (ml-service/live.py). */
export interface ScoredRecord {
  id: number;
  seq_id: number;
  time: number;
  start: number;
  src: string;
  dst: string;
  sport: number;
  dport: number;
  proto: string;
  direction: 'out' | 'in' | 'local';
  end_reason: string;
  dur: number;
  sbytes: number;
  dbytes: number;
  p_attack: number;
  verdict: 'normal' | 'review' | 'attack';
  band: { lo: number; hi: number };
  type: string | null;
  type_p: number;
  top: { feature: string; contribution: number; tier: 'measured' | 'approx' }[];
  reliability: 'ok' | 'low';
  reliability_why: string[];
  approx_used: string[];
  level: string;
  features: Record<string, string | number>;
}

/** What the source needs from the network. Failures reject with an AgentHttpError (or a TypeError when unreachable). */
export interface AgentTransport {
  agentGet(path: string): Promise<unknown>;
  agentPost(path: string, body: unknown): Promise<unknown>;
  serviceGet(path: string): Promise<unknown>;
}

export class AgentHttpError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly detail = '',
  ) {
    super(code);
  }
}

const START_ERRORS: Record<string, string> = {
  missing_cap_net_raw: 'The agent was started without the net_raw capability. Stop it and start it with ./scripts/live-agent.sh.',
  already_capturing: 'The agent is already capturing.',
  iface_not_allowed: 'That interface is not one the agent was started with.',
  unsupported_link: 'That interface type cannot be captured (only Ethernet-like interfaces).',
  no_interface: 'The agent has no capture interface. Start it with --iface NAME.',
  capture_failed: 'The agent could not open the interface.',
  bad_origin: 'The agent does not accept requests from this address. Open the app at http://localhost:4200.',
  bad_host: 'The agent does not accept requests from this address. Open the app at http://localhost:4200.',
};

export function describeAgentError(e: unknown): string {
  if (e instanceof AgentHttpError) return (START_ERRORS[e.code] ?? `The agent refused: ${e.code}.`) + (e.detail && !START_ERRORS[e.code] ? ` ${e.detail}` : '');
  return 'Cannot reach the capture agent on this computer.';
}

/**
 * The local capture agent as a CaptureSource (`kind: 'agent'`). Flows do not come from `next()`: the agent posts them
 * to the service, which scores them with the Live model, and `pull()` fetches the scored records. State is whatever
 * the agent last reported, so the capture bar can never claim more or less than the agent is doing.
 */
export class AgentCaptureSource implements CaptureSource {
  readonly kind = 'agent' as const;
  readonly status = signal<AgentStatus | null>(null);
  readonly service = signal<LiveServiceStatus | null>(null);
  readonly reachable = computed(() => this.status() !== null);
  readonly capturing = computed(() => this.status()?.capturing === true);
  readonly pullError = signal('');
  private cursor = 0;

  constructor(private readonly net: AgentTransport) {}

  get iface(): string {
    const s = this.status();
    return s?.ifaces[0] ?? s?.default_iface ?? 'the default interface';
  }

  next(): RawFlow | null {
    return null;
  }

  /** Poll the agent and the service. An unreachable agent is `status() === null`, not an error. */
  async refresh(): Promise<void> {
    try {
      this.status.set((await this.net.agentGet('/status')) as AgentStatus);
    } catch {
      this.status.set(null);
    }
    try {
      this.service.set((await this.net.serviceGet('/live/status')) as LiveServiceStatus);
    } catch {
      this.service.set(null);
    }
  }

  /** Ask the agent to open its capture socket(s). Resolves with the new status; rejects with an AgentHttpError. */
  async start(): Promise<AgentStatus> {
    const s = (await this.net.agentPost('/start', { ifaces: [this.status()?.default_iface].filter(Boolean) })) as AgentStatus;
    this.status.set(s);
    return s;
  }

  async stop(): Promise<void> {
    try {
      this.status.set((await this.net.agentPost('/stop', {})) as AgentStatus);
    } catch {
      /* the next poll shows the truth */
    }
  }

  /** From now on only records newer than the service's current newest are returned. */
  async attach(): Promise<void> {
    try {
      const st = (await this.net.serviceGet('/live/status')) as LiveServiceStatus;
      this.service.set(st);
      this.cursor = st.last_seq_id ?? 0;
    } catch {
      this.cursor = 0;
    }
  }

  async pull(): Promise<ScoredRecord[]> {
    try {
      const r = (await this.net.serviceGet(`/live/flows?since=${this.cursor}`)) as { flows: ScoredRecord[]; last_seq_id?: number };
      this.pullError.set('');
      for (const f of r.flows) this.cursor = Math.max(this.cursor, f.seq_id);
      return r.flows;
    } catch (e) {
      this.pullError.set(e instanceof AgentHttpError && e.code === 'live_disabled' ? 'live_disabled' : 'unreachable');
      return [];
    }
  }
}

/** The simulated preview source (used when no agent is reachable). */
export const CAPTURE_SOURCE = new InjectionToken<CaptureSource>('CAPTURE_SOURCE', {
  providedIn: 'root',
  factory: () => {
    const data = inject(DataService);
    return new MockCaptureSource(() => data.golden());
  },
});

export interface CaptureCopy {
  status: string;
  note: string;
  barBold: string;
  barRest: string;
  barTail: string;
  consentTitle: string;
  consent: string[];
}

export function captureCopy(src: CaptureSource): CaptureCopy {
  if (src.kind === 'agent') {
    return {
      status: 'Capturing',
      note: `Interface ${src.iface}. Connection metadata only: no packet contents, nothing leaves this machine, nothing written to disk.`,
      barBold: 'Capturing network traffic on this PC',
      barRest: `(${src.iface}) for`,
      barTail: 'Metadata only. Nothing leaves this machine.',
      consentTitle: 'Capture traffic on this PC?',
      consent: [
        `Flowwatch will read connection metadata (addresses, ports, protocol, packet and byte counts, timing, TCP flags) from interface ${src.iface}. It reads only the first 96 bytes of each packet, uses only the headers, and never looks at, stores or sends packet contents.`,
        'Nothing leaves this computer. Records are held in memory, not written to disk, and are discarded when you stop. IPv6 traffic is not scored.',
        'Capture stops when you press Stop, close the agent, or leave the page for a minute. Nothing is blocked: the response layer only shows what it would do.',
      ],
    };
  }
  return {
    status: 'Capture preview',
    note: 'The capture agent is not running, so this shows simulated flows. No network traffic is read.',
    barBold: 'Capture preview, simulated flows',
    barRest: '(no network traffic is read) for',
    barTail: 'Nothing leaves this machine.',
    consentTitle: 'Start the capture preview?',
    consent: [
      'The capture agent is not running. This preview shows the capture screens with simulated flows. No network traffic is read and nothing leaves this computer.',
      'You can stop the preview at any time.',
    ],
  };
}
