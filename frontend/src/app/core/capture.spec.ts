import { describe, expect, it } from 'vitest';
import { CaptureSource, MockCaptureSource, captureCopy } from './capture';

describe('capture preview', () => {
  const rows = [
    { flow: { service: 'http', proto: 'tcp' }, attack_cat: 'Normal', proba: 0.05 },
    { flow: { service: 'dns', proto: 'udp' }, attack_cat: 'DoS', proba: 0.97 },
  ];

  it('the mock source is labelled as a mock and never claims real capture', () => {
    const src = new MockCaptureSource(() => rows);
    const copy = captureCopy(src);
    expect(src.kind).toBe('mock');
    expect(copy.barBold).not.toMatch(/Capturing network traffic/);
    expect(copy.barRest).toMatch(/no network traffic is read/);
    expect(copy.consent.join(' ')).toMatch(/not installed/);
  });

  it('a real agent source gets the real wording', () => {
    const agent: CaptureSource = { kind: 'agent', iface: 'eth0', next: () => null };
    expect(captureCopy(agent).barBold).toBe('Capturing network traffic on this PC');
  });

  it('mock flows carry no recorded label and use local addresses', () => {
    const src = new MockCaptureSource(() => rows);
    for (let i = 0; i < 20; i++) {
      const f = src.next()!;
      expect(f.truth).toBeNull();
      expect(f.src.startsWith('192.168.')).toBe(true);
    }
    expect(new MockCaptureSource(() => []).next()).toBeNull();
  });
});
