/**
 * What the Live model reads, and what it cannot read on a PC (docs/handoff/03_live_capture_DECISION.md section 1.2).
 * Tier: `measured` = the exporter reproduces the UNSW definition from packet headers and times;
 * `approx` = same intent, but Flowwatch's own exporter, not Argus (state map and the connection-tracking counters).
 */
export type Tier = 'measured' | 'approx';

export const LIVE_TIER: Record<string, Tier> = {
  dur: 'measured', proto: 'measured', state: 'approx', spkts: 'measured', dpkts: 'measured', sbytes: 'measured', dbytes: 'measured',
  rate: 'measured', sinpkt: 'measured', dinpkt: 'measured', tcprtt: 'measured', synack: 'measured', ackdat: 'measured',
  smean: 'measured', dmean: 'measured', ct_dst_ltm: 'approx', ct_src_dport_ltm: 'approx', ct_dst_sport_ltm: 'approx',
  ct_dst_src_ltm: 'approx', ct_src_ltm: 'approx', is_sm_ips_ports: 'measured',
};

/** Tier of a feature, preferring the service's list of approximated features when it sent one. */
export function tierOf(feature: string, approxFromService?: string[] | null): Tier {
  if (approxFromService) return approxFromService.includes(feature) ? 'approx' : 'measured';
  return LIVE_TIER[feature] ?? 'approx';
}

export interface Excluded {
  name: string;
  reason: string;
  group: 'payload' | 'window' | 'identifier' | 'artefact';
}

/** The 15 UNSW-NB15 features that are not measured on a PC, with the reason (never shown with a made-up value). */
export const EXCLUDED_FEATURES: Excluded[] = [
  { name: 'service', group: 'payload', reason: 'assigned by protocol analysis of the payload' },
  { name: 'trans_depth', group: 'payload', reason: 'needs HTTP parsing' },
  { name: 'response_body_len', group: 'payload', reason: 'needs HTTP parsing' },
  { name: 'is_ftp_login', group: 'payload', reason: 'needs FTP payload' },
  { name: 'ct_ftp_cmd', group: 'payload', reason: 'needs FTP payload' },
  { name: 'ct_flw_http_mthd', group: 'payload', reason: 'needs HTTP payload' },
  { name: 'ct_srv_src', group: 'payload', reason: 'counts by service, which is not measured' },
  { name: 'ct_srv_dst', group: 'payload', reason: 'counts by service, which is not measured' },
  { name: 'swin', group: 'window', reason: 'only 0 or 255 in the data: a copy of "is TCP"' },
  { name: 'dwin', group: 'window', reason: 'only 0 or 255 in the data: a copy of "is TCP"' },
  { name: 'stcpb', group: 'identifier', reason: 'random TCP sequence number, no behaviour' },
  { name: 'dtcpb', group: 'identifier', reason: 'random TCP sequence number, no behaviour' },
  { name: 'sttl', group: 'artefact', reason: 'a testbed artefact: this PC sends a different TTL than the 2015 testbed' },
  { name: 'dttl', group: 'artefact', reason: 'a testbed artefact, as sttl' },
  { name: 'ct_state_ttl', group: 'artefact', reason: 'built from TTL values' },
];

/** Six more features the exporter computes but that the current model does not use (approximate, unvalidated). */
export const UNUSED_APPROX = ['sload', 'dload', 'sloss', 'dloss', 'sjit', 'djit'];

export const MODEL_FEATURE_COUNT = 21;
export const UNSW_FEATURE_COUNT = 42;

/** A feature value as text for the flow drawer. */
export function formatFeatureValue(name: string, v: string | number | undefined): string {
  if (v === undefined) return '–';
  if (typeof v === 'string') return v;
  if (name === 'dur' || name === 'tcprtt' || name === 'synack' || name === 'ackdat') {
    return v === 0 ? '0' : v < 1 ? `${(v * 1000).toFixed(v < 0.01 ? 2 : 1)} ms` : `${v.toFixed(2)} s`;
  }
  if (name === 'sinpkt' || name === 'dinpkt') return `${v.toFixed(v < 10 ? 2 : 0)} ms`;
  return Number.isInteger(v) ? v.toLocaleString('en-US') : v.toPrecision(4);
}
