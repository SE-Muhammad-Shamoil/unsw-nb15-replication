import { Component, input } from '@angular/core';

export interface TimelineStep {
  time: string;
  title: string;
  desc: string;
  /** Completed steps have a filled dot, a waiting step a hollow one. */
  done: boolean;
}

@Component({
  selector: 'app-timeline',
  template: `
    <ol class="tl" [class.stagger]="stagger()">
      @for (s of steps(); track $index) {
        <li [class.done]="s.done" [style.--i]="$index">
          <span class="tt">{{ s.time }}</span><b>{{ s.title }}</b><span class="td">{{ s.desc }}</span>
        </li>
      }
    </ol>
  `,
})
export class Timeline {
  readonly steps = input.required<TimelineStep[]>();
  readonly stagger = input(false);
}
