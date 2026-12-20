import { Level } from './policy';
import { Contribution, Flow } from './scoring';
import { Verdict } from './verdict';

/** A flow before it is scored: what a traffic source hands to the monitor. */
export interface RawFlow {
  flow: Flow;
  /** Recorded dataset label. Null for sources that have no ground truth (a live capture). */
  truth: string | null;
  src: string;
  dst: string;
  port: number;
  /** Position in the recorded sample, for the replay source. */
  row: number | null;
}

/** Extra facts about a flow scored by the Live model (capture agent source only). */
export interface LiveInfo {
  reliability: 'ok' | 'low';
  why: string[];
  approxUsed: string[];
  /** Feature values the model read (exactly the model's features). */
  features: Record<string, string | number>;
  tiers: Record<string, 'measured' | 'approx'>;
  direction: 'out' | 'in' | 'local';
  endReason: string;
  sport: number;
  /** Gate G-L1 not passed: verdicts are scores, nothing is raised. */
  observe: boolean;
  model: string;
  prototype: boolean;
}

/** A scored flow as the Live page shows it. */
export interface LiveFlow {
  id: number;
  time: number;
  src: string;
  dst: string;
  port: number;
  proto: string;
  service: string;
  sbytes: number;
  dbytes: number;
  dur: number;
  row: number | null;
  p: number;
  verdict: Verdict;
  /** Recorded dataset label, null when the source has none. */
  type: string | null;
  level: Level;
  escalated: boolean;
  actions: { id: string; text: string; status: string }[];
  top: Contribution[];
  /** Present for flows scored by the Live model from the capture agent. */
  live?: LiveInfo;
}

const SERVICE_PORT: Record<string, number> = {
  http: 80, https: 443, ssl: 443, dns: 53, ftp: 21, 'ftp-data': 20, smtp: 25, ssh: 22, pop3: 110, snmp: 161, irc: 6667, radius: 1812, dhcp: 67,
};

/** Destination port for a flow: from its service, else a stable pseudo-random high port. */
export function portFor(service: string, seed: number): number {
  return SERVICE_PORT[service] ?? 1024 + ((seed * 2654435761) >>> 0) % 40000;
}

export function typeLabel(f: Pick<LiveFlow, 'verdict' | 'type'>): string {
  if (f.verdict === 'attack') return f.type ?? 'Not classified';
  if (f.verdict === 'review') return f.type ? `${f.type}?` : 'Unclear';
  return 'Normal';
}
