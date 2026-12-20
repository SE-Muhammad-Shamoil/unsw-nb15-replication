import { Component, Injectable, inject, signal } from '@angular/core';
import { ButtonDirective } from './button';

export interface ToastItem {
  id: number;
  message: string;
  action?: { label: string; run: () => void };
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  readonly items = signal<ToastItem[]>([]);
  private n = 0;

  show(message: string, action?: ToastItem['action'], ms = 4000): void {
    const id = ++this.n;
    this.items.update((l) => [...l, { id, message, action }]);
    setTimeout(() => this.dismiss(id), ms);
  }

  dismiss(id: number): void {
    this.items.update((l) => l.filter((t) => t.id !== id));
  }
}

/** Bottom-left toasts in one polite live region. */
@Component({
  selector: 'app-toasts',
  imports: [ButtonDirective],
  template: `
    <div class="toasts" role="status" aria-live="polite">
      @for (t of svc.items(); track t.id) {
        <div class="toast">
          <span>{{ t.message }}</span>
          @if (t.action; as a) {
            <button appBtn small type="button" (click)="a.run(); svc.dismiss(t.id)">{{ a.label }}</button>
          }
        </div>
      }
    </div>
  `,
})
export class Toasts {
  protected readonly svc = inject(ToastService);
}
