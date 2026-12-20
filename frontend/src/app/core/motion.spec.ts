import { afterEach, describe, expect, it, vi } from 'vitest';
import { playOnce, reducedMotion } from './motion';

const mockMedia = (reduce: boolean) =>
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: reduce && q.includes('reduce'), media: q, addEventListener: () => undefined, removeEventListener: () => undefined }));

describe('reduced motion', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('reports the media query', () => {
    mockMedia(true);
    expect(reducedMotion()).toBe(true);
    mockMedia(false);
    expect(reducedMotion()).toBe(false);
  });

  it('playOnce plays nothing when the viewer asked for reduced motion', () => {
    const el = document.createElement('div');
    const animate = vi.fn();
    (el as unknown as { animate: unknown }).animate = animate;
    mockMedia(true);
    playOnce(el, [{ opacity: 0 }, { opacity: 1 }], 200);
    expect(animate).not.toHaveBeenCalled();
    mockMedia(false);
    playOnce(el, [{ opacity: 0 }, { opacity: 1 }], 200);
    expect(animate).toHaveBeenCalledOnce();
  });
});
