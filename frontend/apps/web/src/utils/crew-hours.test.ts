import { describe, it, expect } from 'vitest';
import { hoursByUserAndDate, weekHours, hoursColor } from './crew-hours';

/** Ali, 2026-11-30: option B, average over his WORKING days (0 h days count). */
const DAYS = [
  { date: '2026-11-29', jobs_east: [
      { estimated_hours: 18, assignments: [{ user_id: 1 }, { user_id: 2 }] },
      { estimated_hours: 1.5, assignments: [{ user_id: 1 }] }],
    jobs_west: [], jobs_both: [] },
  { date: '2026-11-30', jobs_east: [], jobs_west: [
      { estimated_hours: 2, assignments: [{ user_id: 1 }] }], jobs_both: [] },
  { date: '2026-12-01', jobs_east: [], jobs_west: [], jobs_both: [
      { estimated_hours: '6', assignments: [{ user_id: 2 }] }] },
];
const DATES = DAYS.map((d) => d.date);

describe('crew hours', () => {
  it('adds up the hours of every job a man is on, per day, across berths', () => {
    expect(hoursByUserAndDate(DAYS)).toEqual({
      1: { '2026-11-29': 19.5, '2026-11-30': 2 },
      2: { '2026-11-29': 18, '2026-12-01': 6 },
    });
  });

  it('averages over his working days, an idle working day included', () => {
    const map = hoursByUserAndDate(DAYS);
    const { days, average } = weekHours(DATES, map[1]);
    expect(days.map((d) => d.hours)).toEqual([19.5, 2, 0]);
    expect(average).toBeCloseTo(21.5 / 3);
  });

  it('a day off or on leave is left out of the average', () => {
    const map = hoursByUserAndDate(DAYS);
    const { days, average } = weekHours(DATES, map[1], ['2026-12-01']);
    expect(days[2].working).toBe(false);
    expect(average).toBeCloseTo(21.5 / 2);
    expect(weekHours(DATES, map[2], [], DATES).average).toBeNull();
  });

  it('green to a planned day, orange to a shift, red beyond', () => {
    expect([6, 6.5, 8, 8.5].map(hoursColor)).toEqual(['#52c41a', '#fa8c16', '#fa8c16', '#ff4d4f']);
  });
});
