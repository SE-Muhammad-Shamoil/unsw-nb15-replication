/** Response policy interpreter. Reads the same policy.json as backend/monitor.py; both are tested on the same cases. */
export type Level = 'normal' | 'watch' | 'alert' | 'critical';
export const LEVELS: Level[] = ['normal', 'watch', 'alert', 'critical'];

export interface PolicyAction {
  id: string;
  text: string;
  auto: boolean;
}
export interface PolicySpec {
  version: string;
  dry_run: boolean;
  thresholds: { watch: number; alert: number; critical: number };
  burst: { window_s: number; min_alerts: number };
  block_minutes: number;
  actions: Record<Level, PolicyAction[]>;
  escalation_note: string;
}
export interface AppliedAction {
  id: string;
  text: string;
  status: 'applied (simulated)' | 'suggested';
}
export interface Decision {
  level: Level;
  actions: AppliedAction[];
  escalated: boolean;
}

export class PolicyEngine {
  private alerts = new Map<string, number[]>();

  constructor(readonly spec: PolicySpec) {}

  reset(): void {
    this.alerts.clear();
  }

  levelFor(p: number): Level {
    const t = this.spec.thresholds;
    if (p >= t.critical) return 'critical';
    if (p >= t.alert) return 'alert';
    if (p >= t.watch) return 'watch';
    return 'normal';
  }

  evaluate(source: string, p: number, now: number): Decision {
    let level = this.levelFor(p);
    let escalated = false;
    if (LEVELS.indexOf(level) >= LEVELS.indexOf('alert')) {
      const recent = (this.alerts.get(source) ?? []).filter((t) => now - t <= this.spec.burst.window_s);
      recent.push(now);
      this.alerts.set(source, recent);
      if (level === 'alert' && recent.length >= this.spec.burst.min_alerts) {
        level = 'critical';
        escalated = true;
      }
    }
    const actions = this.spec.actions[level].map((a) => ({
      id: a.id,
      text: a.text,
      status: (a.auto ? 'applied (simulated)' : 'suggested') as AppliedAction['status'],
    }));
    return { level, actions, escalated };
  }
}
