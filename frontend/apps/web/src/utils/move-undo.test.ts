import { describe, it, expect } from 'vitest';
import { originalDays } from './move-undo';

const cache = { work_plans: [{ id: 1, days: [
  { id: 10, jobs_east: [{ id: 1 }], jobs_west: [{ id: 2 }], jobs_both: [] },
  { id: 11, jobs_east: [{ id: 3 }], jobs_west: [], jobs_both: [{ id: 4 }] },
] }] };

describe('undo a move', () => {
  it('groups the moved jobs by the day they came from', () => {
    expect(originalDays(cache, 1, [1, 2, 4])).toEqual({ 10: [1, 2], 11: [4] });
  });
  it('ignores jobs it cannot find and other plans', () => {
    expect(originalDays(cache, 1, [99])).toEqual({});
    expect(originalDays(cache, 2, [1])).toEqual({});
  });
});
