import { describe, it, expect } from 'vitest';
import { localDay, stepDay } from './day-step';

describe('Close the Day arrows', () => {
  it('goes back one day, across a month end', () => {
    expect(stepDay('2027-01-01', -1, '2027-01-05')).toBe('2026-12-31');
  });
  it('never goes past today', () => {
    expect(stepDay('2026-12-30', 1, '2026-12-30')).toBe('2026-12-30');
    expect(stepDay('2026-12-29', 1, '2026-12-30')).toBe('2026-12-30');
  });
  it('reads the device day, not UTC', () => {
    expect(localDay(new Date(2026, 11, 30, 0, 30))).toBe('2026-12-30');
  });
});
