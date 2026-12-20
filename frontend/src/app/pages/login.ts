import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthApi } from '../core/auth';
import { ButtonDirective } from '../ui/button';

@Component({
  selector: 'app-login',
  imports: [FormsModule, ButtonDirective],
  template: `
    <div class="login">
      <section class="panel" aria-labelledby="login-h">
        <div class="brandrow">
          <svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><rect width="24" height="24" rx="6" /><path d="M6 8h9M6 12h12M6 16h6" /><circle cx="17" cy="16" r="2.2" /></svg>
          <h1 id="login-h">{{ auth.user() ? 'Signed in to Flowwatch' : 'Sign in to Flowwatch' }}</h1>
        </div>
        @if (auth.user(); as u) {
          <div style="padding: 14px 20px 20px; display: grid; gap: 14px">
            <p>Signed in as <b>{{ u.name }}</b>, {{ u.role }}.</p>
            <button appBtn type="button" (click)="auth.logout()">Sign out</button>
          </div>
        } @else {
          <form (ngSubmit)="submit()" novalidate>
            <div>
              <label class="lab" for="u">Username</label>
              <input id="u" class="input" name="username" autocomplete="username" [(ngModel)]="username" [attr.aria-invalid]="userError() ? 'true' : null" [attr.aria-describedby]="userError() ? 'u-err' : null" />
              @if (userError(); as e) { <div class="ferr" id="u-err">{{ e }}</div> }
            </div>
            <div>
              <label class="lab" for="p">Password</label>
              <input id="p" class="input" name="password" type="password" autocomplete="current-password" [(ngModel)]="password" [attr.aria-invalid]="passError() ? 'true' : null" [attr.aria-describedby]="passError() ? 'p-err' : null" />
              @if (passError(); as e) { <div class="ferr" id="p-err">{{ e }}</div> }
            </div>
            <button appBtn="primary" type="submit" [disabled]="busy()">Sign in</button>
            <p class="muted small">Two roles exist. A viewer can read everything. An analyst can also confirm, dismiss and undo.</p>
          </form>
        }
      </section>
    </div>
  `,
})
export class LoginPage {
  protected readonly auth = inject(AuthApi);
  private readonly router = inject(Router);
  protected username = '';
  protected password = '';
  protected readonly userError = signal('');
  protected readonly passError = signal('');
  protected readonly busy = signal(false);

  protected async submit(): Promise<void> {
    this.userError.set(this.username.trim() ? '' : 'Enter your username.');
    this.passError.set(this.password ? '' : 'Enter your password.');
    if (this.userError() || this.passError()) return;
    this.busy.set(true);
    try {
      await this.auth.login(this.username, this.password);
      await this.router.navigateByUrl('/');
    } catch (e) {
      this.passError.set((e as Error).message);
    } finally {
      this.busy.set(false);
    }
  }
}
