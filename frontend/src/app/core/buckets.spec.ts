import { describe, expect, it } from 'vitest';
import { bucketize } from './buckets';

describe('bucketize', () => {
  it('puts flows in 3 s buckets with the newest last and ignores old ones', () => {
    const now = 1_000_000;
    const b = bucketize(
      [
        { time: now - 100, verdict: 'attack' },
        { time: now - 2900, verdict: 'normal' },
        { time: now - 3100, verdict: 'review' },
        { time: now - 200_000, verdict: 'attack' },
      ],
      now,
    );
    expect(b).toHaveLength(30);
    expect(b[29]).toMatchObject({ attack: 1, normal: 1, review: 0 });
    expect(b[28]).toMatchObject({ review: 1 });
    expect(b.reduce((s, x) => s + x.attack + x.review + x.normal, 0)).toBe(3);
  });
});
