import { describe, it, expect } from 'vitest';
import { hoursVerdict } from './hours-verdict';

describe('planned vs real hours (Tasks C)', () => {
  it('more than 30% over is red, with the percentage', () => {
    expect(hoursVerdict(3, 4.5)).toEqual({ over: true, pct: 50 });
  });
  it('up to 30% over, or under, is fine', () => {
    expect(hoursVerdict(3, 3.9)).toEqual({ over: false, pct: 30 });
    expect(hoursVerdict(3, 2)).toEqual({ over: false, pct: -33 });
  });
  it('no real hours yet, or no plan, shows nothing', () => {
    expect(hoursVerdict(3, null)).toBeNull();
    expect(hoursVerdict(null, 2)).toBeNull();
    expect(hoursVerdict(0, 2)).toBeNull();
  });
});
