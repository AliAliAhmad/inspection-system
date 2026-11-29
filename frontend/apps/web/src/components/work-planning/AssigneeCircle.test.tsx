import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, act } from '@testing-library/react';
import { AssigneeCircle } from './AssigneeCircle';
import type { WorkPlanAssignment } from '@inspection/shared';

/**
 * Ali, 2026-11-29: "when i put the cursor an 'x' shown and when i press it, it
 * disassign it". Mouse: hover shows the x, click removes. iPad: first tap only
 * shows the x, second tap removes. And the circle lives inside a draggable job
 * row, so its clicks must never reach the row (that opens Job Details / drags).
 */

const A = {
  id: 7, user_id: 3, is_lead: false, work_plan_job_id: 1,
  user: { id: 3, full_name: 'Ali Kadhim Abbas Ahmed' },
} as unknown as WorkPlanAssignment;

/** jsdom's events carry no pointerType, so set it by hand. */
const pointer = (el: Element, type: string, pointerType: string) => {
  const ev = new MouseEvent(type, { bubbles: true, cancelable: true });
  Object.defineProperty(ev, 'pointerType', { value: pointerType });
  act(() => { el.dispatchEvent(ev); });
};

const setup = (removable = true) => {
  const onRemove = vi.fn();
  const onRowClick = vi.fn();
  const onRowPointerDown = vi.fn();
  const onRowMouseDown = vi.fn();
  const onRowTouchStart = vi.fn();
  render(
    <div onClick={onRowClick} onPointerDown={onRowPointerDown}
         onMouseDown={onRowMouseDown} onTouchStart={onRowTouchStart}>
      <AssigneeCircle assignment={A} onRemove={removable ? onRemove : undefined} />
    </div>,
  );
  return { el: screen.getByTestId('assignee-circle-7'), onRemove, onRowClick, onRowPointerDown,
           onRowMouseDown, onRowTouchStart };
};

describe('AssigneeCircle', () => {
  it('still shows the two letters', () => {
    const { el } = setup();
    expect(el.textContent).toBe('AK');
  });

  it('mouse: hover shows the x, a click removes him and does not open the job', () => {
    const { el, onRemove, onRowClick, onRowPointerDown } = setup();
    pointer(el, 'pointerover', 'mouse');
    pointer(el, 'pointerenter', 'mouse');
    expect(el.textContent).toContain('×');
    pointer(el, 'pointerdown', 'mouse');
    fireEvent.click(el);
    expect(onRemove).toHaveBeenCalledWith(A);
    expect(onRowClick).not.toHaveBeenCalled();
    expect(onRowPointerDown).not.toHaveBeenCalled(); // no drag of the job
  });

  it('touch: the first tap only shows the x, the second tap removes', () => {
    const { el, onRemove, onRowClick } = setup();
    pointer(el, 'pointerdown', 'touch');
    fireEvent.click(el);
    expect(onRemove).not.toHaveBeenCalled();
    expect(el.textContent).toContain('×');
    pointer(el, 'pointerdown', 'touch');
    fireEvent.click(el);
    expect(onRemove).toHaveBeenCalledTimes(1);
    expect(onRowClick).not.toHaveBeenCalled();
  });

  it('a press on the circle never starts dragging the job (Mouse + Touch sensors)', () => {
    const { el, onRowMouseDown, onRowTouchStart } = setup();
    fireEvent.mouseDown(el);
    fireEvent.touchStart(el);
    expect(onRowMouseDown).not.toHaveBeenCalled();
    expect(onRowTouchStart).not.toHaveBeenCalled();
  });

  it('touch: arming a second circle puts the first one away', () => {
    const B = { ...A, id: 8 } as WorkPlanAssignment;
    render(<div><AssigneeCircle assignment={A} onRemove={vi.fn()} />
                <AssigneeCircle assignment={B} onRemove={vi.fn()} /></div>);
    const a = screen.getByTestId('assignee-circle-7');
    const b = screen.getByTestId('assignee-circle-8');
    pointer(a, 'pointerdown', 'touch'); fireEvent.click(a);
    expect(a.textContent).toContain('×');
    pointer(b, 'pointerdown', 'touch'); fireEvent.click(b);
    expect(b.textContent).toContain('×');
    expect(a.textContent).not.toContain('×');
  });

  it('touch: tapping somewhere else puts the x away', () => {
    const { el, onRemove } = setup();
    pointer(el, 'pointerdown', 'touch');
    fireEvent.click(el);
    expect(el.textContent).toContain('×');
    pointer(document.body, 'pointerdown', 'touch');
    expect(el.textContent).not.toContain('×');
    expect(onRemove).not.toHaveBeenCalled();
  });

  it('without a remove action it is the plain circle and the row still gets clicks', () => {
    const { el, onRowPointerDown, onRowMouseDown } = setup(false);
    pointer(el, 'pointerenter', 'mouse');
    expect(el.textContent).not.toContain('×');
    pointer(el, 'pointerdown', 'mouse');
    fireEvent.click(el);
    fireEvent.mouseDown(el);
    // Dragging the job by its circle works as before.
    expect(onRowPointerDown).toHaveBeenCalled();
    expect(onRowMouseDown).toHaveBeenCalled();
  });
});
