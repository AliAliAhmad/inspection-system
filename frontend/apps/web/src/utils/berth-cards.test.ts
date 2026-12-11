import { describe, it, expect } from 'vitest';
import { berthSummary } from './berth-cards';

/** The berth cards show only what the board really knows (Ali, 2026-12-12). */
const days = [
  { id: 2, date: '2026-12-14',
    jobs_east: [{ estimated_hours: 4.5, assignments: [{}] }, { estimated_hours: 2, assignments: [] }],
    jobs_west: [{ estimated_hours: 3, assignments: [{}] }],
    jobs_both: [{ estimated_hours: 1, assignments: [{}] }, { estimated_hours: 9, job_type: 'inspection' }] },
  { id: 1, date: '2026-12-13', jobs_east: [], jobs_west: [], jobs_both: [] },
];

describe('berthSummary', () => {
  it('counts the berth own jobs plus the both ones, never inspections', () => {
    expect(berthSummary(days, 'east')).toMatchObject({ jobs: 3, hours: 7.5, noCrew: 1 });
    expect(berthSummary(days, 'west')).toMatchObject({ jobs: 2, hours: 4, noCrew: 0 });
  });

  it('no team rules means no bars at all, not a row of zeros', () => {
    expect(berthSummary(days, 'east', {}).bars).toBeNull();
  });

  it('one bar per day in date order, coloured by the worst crew', () => {
    const gauges = {
      '2': { east: [
        { team: 'pm' as const, men: 2, plannable: 12, full: 16, used: 6 },
        { team: 'spec' as const, men: 1, plannable: 6, full: 8, used: 9 },
      ] },
    };
    const bars = berthSummary(days, 'east', gauges).bars!;
    expect(bars.map((b) => b.date)).toEqual(['2026-12-13', '2026-12-14']);
    expect(bars[0]).toMatchObject({ level: 'room', percent: 0 });
    expect(bars[1].level).toBe('over');
    expect(bars[1].percent).toBe(83);
  });
});
