import { Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { describe, expect, it } from 'vitest';
import { FacetBars } from './facet-bars';
import { highlightJson } from './code-block';
import { SegmentedControl } from './segmented';
import { Tabs } from './tabs';
import { ATTACK_TYPES } from '../core/verdict';

@Component({
  imports: [SegmentedControl, Tabs],
  template: `
    <app-segmented label="Source" [options]="opts" [value]="v()" (changed)="v.set($event)" />
    <app-tabs prefix="t" [tabs]="tabs" [(value)]="tab" />
  `,
})
class Host {
  v = signal('a');
  tab = signal('x');
  opts = [{ value: 'a', label: 'A' }, { value: 'b', label: 'B', disabled: true }, { value: 'c', label: 'C' }];
  tabs = [{ id: 'x', label: 'X' }, { id: 'y', label: 'Y' }];
}

describe('ui primitives', () => {
  it('segmented control is a radiogroup, skips disabled options with the arrow keys and selects on click', async () => {
    const f = TestBed.createComponent(Host);
    await f.whenStable();
    const el = f.nativeElement as HTMLElement;
    expect(el.querySelector('[role=radiogroup]')).toBeTruthy();
    const radios = [...el.querySelectorAll<HTMLButtonElement>('[role=radio]')];
    expect(radios.map((r) => r.getAttribute('aria-checked'))).toEqual(['true', 'false', 'false']);
    expect(radios.map((r) => r.tabIndex)).toEqual([0, -1, -1]);
    radios[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    expect(document.activeElement).toBe(radios[2]);
    radios[2].click();
    await f.whenStable();
    expect(f.componentInstance.v()).toBe('c');
  });

  it('tabs use tablist semantics and arrow keys change the selected tab', async () => {
    const f = TestBed.createComponent(Host);
    await f.whenStable();
    const el = f.nativeElement as HTMLElement;
    const tabs = [...el.querySelectorAll<HTMLElement>('[role=tab]')];
    expect(el.querySelector('[role=tablist]')).toBeTruthy();
    expect(tabs[0].getAttribute('aria-controls')).toBe('t-panel-x');
    tabs[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    await f.whenStable();
    expect(f.componentInstance.tab()).toBe('y');
  });

  it('facet bars always list all nine attack types and mute empty rows', async () => {
    const f = TestBed.createComponent(FacetBars);
    f.componentRef.setInput('types', ATTACK_TYPES);
    f.componentRef.setInput('counts', { Exploits: 3, DoS: 1 });
    await f.whenStable();
    const rows = [...(f.nativeElement as HTMLElement).querySelectorAll('.brow')];
    expect(rows).toHaveLength(9);
    expect(rows.filter((r) => r.classList.contains('zero'))).toHaveLength(7);
    expect(rows[1].textContent).toContain('75%');
  });

  it('highlights JSON keys, strings, numbers and literals and escapes markup', () => {
    const html = highlightJson('{"a": "<b>", "n": 1.5, "ok": true, "x": null}');
    expect(html).toContain('<span class="j-k">"a"</span>');
    expect(html).toContain('<span class="j-s">"&lt;b&gt;"</span>');
    expect(html).toContain('<span class="j-n">1.5</span>');
    expect(html).toContain('<span class="j-l">true</span>');
    expect(html).toContain('<span class="j-l">null</span>');
  });
});
