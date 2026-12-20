export const EASE = 'cubic-bezier(.2, 0, 0, 1)';

export const reducedMotion = (): boolean =>
  typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Plays a short animation on an element unless the viewer asked for reduced motion. */
export function playOnce(el: Element, keyframes: Keyframe[], duration: number): void {
  if (reducedMotion() || typeof el.animate !== 'function') return;
  el.animate(keyframes, { duration, easing: EASE });
}
