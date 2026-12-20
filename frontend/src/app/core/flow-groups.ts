import { LiveFlow } from './flow';
import { Verdict } from './verdict';

/** Many one-packet flows from one source to one destination (a scan) shown as one expandable row. Display only. */
export interface FlowGroup {
  /** Stable while the group grows (id of its oldest flow). */
  key: string;
  flows: LiveFlow[];
  count: number;
  src: string;
  dst: string;
  /** Lowest and highest destination port, and how many distinct ports. */
  portMin: number;
  portMax: number;
  ports: number;
  /** Milliseconds between the oldest and the newest member. */
  spanMs: number;
  time: number;
  verdict: Verdict;
  pMax: number;
  lowReliability: number;
}

export const GROUP_MIN = 3;
export const GROUP_GAP_MS = 15000;

const RANK: Record<Verdict, number> = { normal: 0, review: 1, attack: 2 };

export function isGroup(x: LiveFlow | FlowGroup): x is FlowGroup {
  return 'flows' in x;
}

function makeGroup(m: LiveFlow[]): FlowGroup {
  const ports = new Set(m.map((f) => f.port));
  const oldest = m[m.length - 1];
  return {
    key: `g${oldest.id}`,
    flows: m,
    count: m.length,
    src: m[0].src,
    dst: m[0].dst,
    portMin: Math.min(...ports),
    portMax: Math.max(...ports),
    ports: ports.size,
    spanMs: m[0].time - oldest.time,
    time: m[0].time,
    verdict: m.reduce<Verdict>((v, f) => (RANK[f.verdict] > RANK[v] ? f.verdict : v), 'normal'),
    pMax: Math.max(...m.map((f) => f.p)),
    lowReliability: m.filter((f) => f.live?.reliability === 'low').length,
  };
}

/**
 * `flows` is newest first. Consecutive flows with the same source and destination, each within `gapMs` of the
 * previous one, form a group once there are at least `min` of them; the rest stay single rows. Counts stay per flow.
 */
export function groupFlows(flows: LiveFlow[], min = GROUP_MIN, gapMs = GROUP_GAP_MS): (LiveFlow | FlowGroup)[] {
  const out: (LiveFlow | FlowGroup)[] = [];
  let run: LiveFlow[] = [];
  const flush = (): void => {
    if (run.length >= min) out.push(makeGroup(run));
    else out.push(...run);
    run = [];
  };
  for (const f of flows) {
    const last = run[run.length - 1];
    if (last && last.src === f.src && last.dst === f.dst && last.time - f.time <= gapMs) run.push(f);
    else {
      flush();
      run = [f];
    }
  }
  flush();
  return out;
}

/** "212 flows 10.77.0.2 → 10.77.0.1, ports 1–1024, 4 s" */
export function groupTitle(g: FlowGroup, mask: (ip: string) => string): string {
  const ports = g.ports === 1 ? `port ${g.portMin}` : `ports ${g.portMin}–${g.portMax}`;
  const span = g.spanMs < 1000 ? '<1 s' : `${Math.round(g.spanMs / 1000)} s`;
  return `${g.count} flows ${mask(g.src)} → ${mask(g.dst)}, ${ports}, ${span}`;
}
