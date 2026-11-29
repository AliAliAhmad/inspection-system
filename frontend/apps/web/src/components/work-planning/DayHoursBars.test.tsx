import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { DayHoursBars } from './DayHoursBars';

describe('DayHoursBars', () => {
  it('one bar per plan day and the average over working days', () => {
    render(<DayHoursBars
      planDates={['2026-11-29', '2026-11-30', '2026-12-04']}
      hoursByDate={{ '2026-11-29': 19.5, '2026-11-30': 2 }}
      offDates={['2026-12-04']} />);
    expect(screen.getAllByTestId('day-bar')).toHaveLength(3);
    expect(screen.getByTestId('day-hours-average').textContent).toBe('10.8h');
    expect(screen.getByRole('img').getAttribute('aria-label')).toContain('Fri 4: off');
  });

  it('nobody working shows bars but no average', () => {
    render(<DayHoursBars planDates={['2026-11-29']} offDates={['2026-11-29']} />);
    expect(screen.queryByTestId('day-hours-average')).toBeNull();
  });
});
