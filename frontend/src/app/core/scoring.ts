/**
 * Browser scorer for the exported light model. Same logic as backend/scoring.py; both are tested
 * against backend/model/golden.json (probabilities produced by the original XGBoost library).
 */
export interface Tree {
  left: number[];
  right: number[];
  feature: number[];
  value: number[];
  weight: number[];
}

export interface ModelSpec {
  version: string;
  description: string;
  categorical: string[];
  categories: Record<string, string[]>;
  numeric: string[];
  scale: number[];
  min: number[];
  feature_names: string[];
  base_margin: number;
  trees: Tree[];
}

export type Flow = Record<string, string | number>;

export interface Contribution {
  feature: string;
  contribution: number;
}

const f32 = Math.fround;

export class LightModel {
  readonly version: string;
  readonly numeric: string[];
  readonly categorical: string[];
  readonly categories: Record<string, string[]>;
  private readonly trees: Tree[];
  private readonly origin: string[];
  private readonly catOffset: Record<string, number> = {};
  private readonly nCat: number;

  constructor(private readonly spec: ModelSpec) {
    this.version = spec.version;
    this.numeric = spec.numeric;
    this.categorical = spec.categorical;
    this.categories = spec.categories;
    this.trees = spec.trees.map((t) => ({ ...t, value: t.value.map(f32) }));
    let off = 0;
    for (const c of spec.categorical) {
      this.catOffset[c] = off;
      off += spec.categories[c].length;
    }
    this.nCat = off;
    this.origin = spec.feature_names.map((n) => {
      const rest = n.slice(n.indexOf('__') + 2);
      if (n.startsWith('num__')) return rest;
      return spec.categorical.find((c) => rest.startsWith(c + '_')) ?? rest;
    });
  }

  /** Smallest and largest raw value seen in training, recovered from the min-max scaler. */
  range(feature: string): [number, number] {
    const i = this.numeric.indexOf(feature);
    const lo = -this.spec.min[i] / this.spec.scale[i];
    return [lo, lo + 1 / this.spec.scale[i]];
  }

  vector(flow: Flow): number[] {
    const x = new Array<number>(this.spec.feature_names.length).fill(0);
    for (const c of this.categorical) {
      const k = this.categories[c].indexOf(String(flow[c]));
      if (k >= 0) x[this.catOffset[c] + k] = 1;
    }
    this.numeric.forEach((name, i) => {
      x[this.nCat + i] = f32(Number(flow[name]) * this.spec.scale[i] + this.spec.min[i]);
    });
    return x;
  }

  unknownCategories(flow: Flow): string[] {
    return this.categorical.filter((c) => !this.categories[c].includes(String(flow[c])));
  }

  margin(x: number[]): number {
    let total = this.spec.base_margin;
    for (const t of this.trees) {
      let node = 0;
      while (t.left[node] !== -1) {
        node = x[t.feature[node]] < t.value[node] ? t.left[node] : t.right[node];
      }
      total += t.value[node];
    }
    return total;
  }

  static sigmoid(m: number): number {
    return m >= 0 ? 1 / (1 + Math.exp(-m)) : Math.exp(m) / (1 + Math.exp(m));
  }

  predict(flow: Flow): number {
    return LightModel.sigmoid(this.margin(this.vector(flow)));
  }

  /** Path attribution in margin space: bias + sum(contributions) equals the margin exactly. */
  contributions(flow: Flow): { bias: number; contrib: Map<string, number> } {
    const x = this.vector(flow);
    let bias = this.spec.base_margin;
    const contrib = new Map<string, number>();
    for (const t of this.trees) {
      let node = 0;
      bias += t.weight[0];
      while (t.left[node] !== -1) {
        const next = x[t.feature[node]] < t.value[node] ? t.left[node] : t.right[node];
        const name = this.origin[t.feature[node]];
        contrib.set(name, (contrib.get(name) ?? 0) + (t.weight[next] - t.weight[node]));
        node = next;
      }
    }
    return { bias, contrib };
  }

  topContributions(flow: Flow, k = 5): Contribution[] {
    return [...this.contributions(flow).contrib.entries()]
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
      .slice(0, k)
      .map(([feature, contribution]) => ({ feature, contribution }));
  }
}
