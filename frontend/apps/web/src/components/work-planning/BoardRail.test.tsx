import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { BoardRail, RailButton, useRail } from './BoardRail';

/** Header "B + C" (Ali, 2026-12-12): the tools sit in a rail; buttons know they are in it. */
const Probe: React.FC = () => <span>{useRail() ? 'in rail' : 'outside'}</span>;

describe('BoardRail', () => {
  it('tells the buttons inside it that they are in the rail', () => {
    render(<><Probe /><BoardRail label="Board tools"><Probe /></BoardRail></>);
    expect(screen.getByText('outside')).toBeTruthy();
    expect(screen.getByText('in rail')).toBeTruthy();
    expect(screen.getByRole('navigation', { name: 'Board tools' })).toBeTruthy();
  });

  it('a rail button says its count to a screen reader and clicks', () => {
    const click = vi.fn();
    render(<RailButton icon={<b>!</b>} label="PRM" count={5} onClick={click} />);
    const btn = screen.getByRole('button', { name: 'PRM: 5' });
    fireEvent.click(btn);
    expect(click).toHaveBeenCalledTimes(1);
    expect(btn.textContent).toContain('5');
  });

  it('no count, no badge', () => {
    render(<RailButton icon={<b>!</b>} label="Hints" />);
    expect(screen.getByRole('button', { name: 'Hints' }).textContent).toBe('!Hints');
  });
});
