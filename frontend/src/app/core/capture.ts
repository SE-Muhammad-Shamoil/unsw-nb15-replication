import { InjectionToken, inject } from '@angular/core';
import { DataService } from './data.service';
import { RawFlow, portFor } from './flow';

/**
 * Where "This PC" flows come from. The real capture agent (Phase 3) implements this interface and is provided
 * through CAPTURE_SOURCE; until then the mock below stands in. `kind` decides the wording in the UI, so the app
 * never says it reads real traffic while the mock is plugged in.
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
      note: `Interface ${src.iface}. Flow metadata only, no packet contents, kept on this machine.`,
      barBold: 'Capturing network traffic on this PC',
      barRest: `(${src.iface}) for`,
      barTail: 'Metadata only. Nothing leaves this machine.',
      consentTitle: 'Capture traffic on this PC?',
      consent: [
        `Flowwatch will read connection metadata (addresses, ports, byte counts, timing) from interface ${src.iface}. Packet contents are not read. Nothing leaves this computer.`,
        'You can stop the capture at any time.',
      ],
    };
  }
  return {
    status: 'Capture preview',
    note: 'The capture agent is not installed, so this shows simulated flows. No network traffic is read.',
    barBold: 'Capture preview, simulated flows',
    barRest: '(no network traffic is read) for',
    barTail: 'Nothing leaves this machine.',
    consentTitle: 'Start the capture preview?',
    consent: [
      'The capture agent is not installed yet. This preview shows the capture screens with simulated flows. No network traffic is read and nothing leaves this computer.',
      'You can stop the preview at any time.',
    ],
  };
}
