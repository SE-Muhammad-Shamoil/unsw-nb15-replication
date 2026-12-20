export const MODEL_NAMES: Record<string, string> = {
  decision_tree: 'Decision Tree',
  gaussian_nb: 'Naive Bayes',
  xgboost: 'XGBoost',
  catboost: 'CatBoost',
  mlp: 'Neural network (MLP)',
};
export const modelName = (m: string): string => MODEL_NAMES[m] ?? m;
export const pct = (x: number | null | undefined, d = 1): string => (x == null ? '–' : `${(x * 100).toFixed(d)}%`);
export const pp = (x: number | null | undefined, d = 2): string =>
  x == null ? '–' : `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(d)} pp`;
export const int = (x: number | null | undefined): string => (x == null ? '–' : x.toLocaleString('en-US'));
export const hhmmss = (ms: number): string => new Date(ms).toTimeString().slice(0, 8);
export const mmss = (s: number): string => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
export const bytes = (b: number): string => (b < 1000 ? `${Math.round(b)} B` : `${(b / 1000).toFixed(b < 10000 ? 1 : 0)} kB`);
export const duration = (s: number): string =>
  s < 1 ? `${(s * 1000).toFixed(s < 0.01 ? 2 : 0)} ms` : `${s.toFixed(2)} s`;

export const FEATURE_HELP: Record<string, string> = {
  dur: 'How long the connection lasted',
  sbytes: 'Bytes sent by the source',
  dbytes: 'Bytes sent back by the target',
  rate: 'How fast packets arrived',
  sttl: 'Time-to-live set by the sender',
  ct_state_ttl: 'Recent connections with the same state and TTL',
  ct_srv_dst: 'Recent connections to the same service and host',
  proto: 'Protocol',
  service: 'Service ("-" means none)',
  state: 'Connection state',
};

export const FEATURE_LABEL: Record<string, string> = {
  dur: 'Duration',
  sbytes: 'Bytes sent',
  dbytes: 'Bytes returned',
  rate: 'Packets per second',
  sttl: 'Source TTL',
  dttl: 'Destination TTL',
  ct_state_ttl: 'State + TTL count',
  ct_srv_dst: 'Same-service count',
  ct_srv_src: 'Same-service from source',
  smean: 'Mean packet size sent',
  dmean: 'Mean packet size returned',
  spkts: 'Packets sent',
  dpkts: 'Packets returned',
  sload: 'Send load',
  dload: 'Return load',
  proto: 'Protocol',
  service: 'Service',
  state: 'Connection state',
  ct_dst_src_ltm: 'Same source and host count',
  ct_src_dport_ltm: 'Same source and port count',
  ct_dst_sport_ltm: 'Same host and source port count',
  ct_dst_ltm: 'Same host count',
  ct_src_ltm: 'Same source count',
  ct_flw_http_mthd: 'HTTP method count',
  ct_ftp_cmd: 'FTP command count',
  is_ftp_login: 'FTP login',
  is_sm_ips_ports: 'Same address and port',
  sloss: 'Packets lost, sent',
  dloss: 'Packets lost, returned',
  sinpkt: 'Send packet gap',
  dinpkt: 'Return packet gap',
  sjit: 'Send jitter',
  djit: 'Return jitter',
  swin: 'Send TCP window',
  dwin: 'Return TCP window',
  stcpb: 'Send TCP base number',
  dtcpb: 'Return TCP base number',
  tcprtt: 'TCP round trip',
  synack: 'SYN to ACK time',
  ackdat: 'ACK to data time',
  trans_depth: 'HTTP depth',
  response_body_len: 'HTTP body size',
};
export const featureLabel = (f: string): string => FEATURE_LABEL[f] ?? f;

/** Plain-language phrase for a feature pushing toward attack (true) or toward normal (false). */
export function featureReason(f: string, towardAttack: boolean): string {
  const nice: Record<string, [string, string]> = {
    dur: ['the connection length was unusual', 'the connection lasted a normal time'],
    sbytes: ['the sender pushed an unusual amount of data', 'the sender sent an ordinary amount of data'],
    dbytes: ['the target sent back an unusual amount', 'the target answered with ordinary data'],
    rate: ['packets arrived very fast', 'the packet rate was ordinary'],
    sttl: ['the sender TTL looks like a crafted packet', 'the sender TTL looks like an ordinary host'],
    ct_state_ttl: ['the connection state pattern is unusual', 'the connection state pattern is common'],
    ct_srv_dst: ['the same service was hit many times in a row', 'few repeated hits on the same service'],
  };
  const pair = nice[f];
  if (pair) return towardAttack ? pair[0] : pair[1];
  return towardAttack ? `${featureLabel(f).toLowerCase()} looks unusual` : `${featureLabel(f).toLowerCase()} looks ordinary`;
}
