import { Directive, ElementRef, OnDestroy, OnInit, inject, input, numberAttribute } from '@angular/core';

export const reducedMotion = (): boolean =>
  typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Fades and lifts an element in once, when it first scrolls into view. */
@Directive({ selector: '[appReveal]', standalone: true })
export class RevealDirective implements OnInit, OnDestroy {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly appReveal = input(0, { transform: (v: number | string) => numberAttribute(v, 0) });
  private io?: IntersectionObserver;

  ngOnInit(): void {
    const node = this.el.nativeElement;
    node.classList.add('reveal');
    const delay = this.appReveal() * 40;
    if (delay) node.style.transitionDelay = `${delay}ms`;
    if (reducedMotion() || typeof IntersectionObserver === 'undefined') {
      node.classList.add('in');
      return;
    }
    this.io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          node.classList.add('in');
          this.io?.disconnect();
        }
      },
      { threshold: 0.12 },
    );
    this.io.observe(node);
  }

  ngOnDestroy(): void {
    this.io?.disconnect();
  }
}

/** Counts a number up once when it first becomes visible (instant with reduced motion). */
@Directive({ selector: '[appCountUp]', standalone: true })
export class CountUpDirective implements OnInit, OnDestroy {
  private readonly el = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly appCountUp = input.required<number>();
  readonly decimals = input(0, { transform: numberAttribute });
  readonly suffix = input('');
  private io?: IntersectionObserver;
  private raf = 0;

  private show(v: number): void {
    this.el.nativeElement.textContent = v.toFixed(this.decimals()) + this.suffix();
  }

  ngOnInit(): void {
    const target = this.appCountUp();
    this.show(reducedMotion() ? target : 0);
    if (reducedMotion() || typeof IntersectionObserver === 'undefined') {
      this.show(target);
      return;
    }
    this.io = new IntersectionObserver((entries) => {
      if (!entries.some((e) => e.isIntersecting)) return;
      this.io?.disconnect();
      const start = performance.now();
      const step = (now: number) => {
        const t = Math.min(1, (now - start) / 600);
        this.show(target * (1 - Math.pow(1 - t, 3)));
        if (t < 1) this.raf = requestAnimationFrame(step);
      };
      this.raf = requestAnimationFrame(step);
    });
    this.io.observe(this.el.nativeElement);
  }

  ngOnDestroy(): void {
    this.io?.disconnect();
    cancelAnimationFrame(this.raf);
  }
}
