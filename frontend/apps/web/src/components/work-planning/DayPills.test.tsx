import React from 'react';
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { DayPills } from './DayPills';

const WEEK = ['2026-01-04', '2026-01-05', '2026-01-06', '2026-01-07', '2026-01-08', '2026-01-09'];

describe('DayPills', () => {
  it('draws one pill per plan day, in the roster kind of each day', () => {
    render(
      <DayPills
        planDates={WEEK}
        roster={{
          shifts: { '2026-01-04': 'day', '2026-01-05': 'night', '2026-01-06': 'day', '2026-01-07': 'night' },
          standby: ['2026-01-06', '2026-01-07'],
          offDates: ['2026-01-08'],
          leaveDates: ['2026-01-09'],
        }}
        hoursByDate={{ '2026-01-04': 4, '2026-01-06': 6 }}
      />,
    );
    const kinds = screen.getAllByTestId('day-pill').map((p) => p.getAttribute('data-kind'));
    expect(kinds).toEqual(['day', 'night', 'standby_day', 'standby_night', 'off', 'leave']);
    // Average over the 4 working days only: (4 + 0 + 6 + 0) / 4 = 2.5
    expect(screen.getByTestId('day-pills-average').textContent).toBe('2.5h');
  });

  it('a standby pill says SN / SD, not just a moon (Hassan, 1-4 Jan 2027)', () => {
    render(
      <DayPills
        planDates={['2026-01-05', '2026-01-06', '2026-01-07']}
        roster={{ shifts: { '2026-01-05': 'night', '2026-01-06': 'night', '2026-01-07': 'day' },
                  standby: ['2026-01-06', '2026-01-07'] }}
      />,
    );
    const marks = screen.getAllByTestId('day-pill').map((p) => p.textContent);
    expect(marks).toEqual(['🌙', 'SN', 'SD']);
  });

  it('says it in Arabic too', () => {
    render(<DayPills planDates={['2026-01-06']} roster={{ shifts: { '2026-01-06': 'day' }, standby: ['2026-01-06'] }} rtl />);
    expect(screen.getByTestId('day-pill').getAttribute('aria-label')).toContain('احتياط نهاري');
  });
});
