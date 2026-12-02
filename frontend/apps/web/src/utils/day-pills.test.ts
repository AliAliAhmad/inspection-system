import { describe, expect, it } from 'vitest';
import { dayLetter, fillColor, pillKind } from './day-pills';

const MON = '2026-01-05';

describe('pillKind', () => {
  it('reads every roster code, standby included', () => {
    const r = {
      shifts: { a: 'day', b: 'night', c: 'day', d: 'night', e: 'off', f: 'leave' },
      standby: ['c', 'd'],
    };
    expect(['a', 'b', 'c', 'd', 'e', 'f'].map((d) => pillKind(d, r))).toEqual(
      ['day', 'night', 'standby_day', 'standby_night', 'off', 'leave'],
    );
  });

  it('a day with no roster row is a normal day', () => {
    expect(pillKind(MON, {})).toBe('day');
  });

  it('approved leave beats a standby mark', () => {
    expect(pillKind(MON, { shifts: { [MON]: 'day' }, standby: [MON], leaveDates: [MON] })).toBe('leave');
  });
});

describe('dayLetter', () => {
  it('names the weekday in English and Arabic', () => {
    expect(dayLetter(MON, false)).toBe('M');
    expect(dayLetter(MON, true)).toBe('ن');
    expect(dayLetter('2026-01-04', true)).toBe('ح'); // Sunday
  });
});

describe('fillColor', () => {
  it('warns past a planned day and past a shift', () => {
    expect(fillColor(4, 'day')).toBe('#b7eb8f');
    expect(fillColor(7, 'day')).toBe('#ffd591');
    expect(fillColor(9, 'standby_day')).toBe('#ffa39e');
  });
});
