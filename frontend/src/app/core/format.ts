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
export const int = (x: number): string => x.toLocaleString('en-US');
export const FEATURE_HELP: Record<string, string> = {
  sttl: 'Time-to-live set by the sender (hops)',
  sbytes: 'Bytes sent by the source',
  dbytes: 'Bytes sent back',
  dur: 'Duration of the connection (seconds)',
  rate: 'Packets per second',
  spkts: 'Packets sent',
  dpkts: 'Packets received',
  proto: 'Protocol',
  service: 'Service ("-" means none)',
  state: 'Connection state',
};
