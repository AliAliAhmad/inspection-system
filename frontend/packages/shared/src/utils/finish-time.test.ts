import { describe, it, expect } from 'vitest';
import { durationParts, finishCheck, parseHours, parseWorkedHours } from './finish-time';

describe('hours typed by a person', () => {
  it('reads a dot, a comma and Arabic digits', () => {
    expect(['2', '1.5', ' 1,5 ', '٢', '١٫٥', '۲', '.5', '2.'].map(parseHours))
      .toEqual([2, 1.5, 1.5, 2, 1.5, 2, 0.5, 2]);
  });
  it('never guesses', () => {
    expect(['', ' ', '2h', 'abc', '-1', '1.2.3', 'NaN', 'Infinity'].map(parseHours))
      .toEqual(Array(8).fill(null));
  });
  it('real hours are above 0 and up to 99', () => {
    expect(['0', '0.001', '100', '99', '0.5'].map(parseWorkedHours)).toEqual([null, null, null, 99, 0.5]);
  });
});

describe('finishing a job', () => {
  const at = (hms: string) => `2027-01-01T${hms}Z`;
  const now = (hms: string) => new Date(at(hms));

  it('job 19514: finished 22 seconds after Start must be confirmed', () => {
    expect(finishCheck({ started_at: at('08:18:30') }, now('08:18:52')))
      .toEqual({ seconds: 22, stillPaused: false, mustConfirm: true });
  });
  it('job 19513: still on pause — the pause is not counted, and it asks', () => {
    expect(finishCheck({ started_at: at('08:05:57'), paused_at: at('08:07:09') }, now('08:27:29')))
      .toEqual({ seconds: 72, stillPaused: true, mustConfirm: true });
  });
  it('asks when still on pause even after hours of work', () => {
    expect(finishCheck({ started_at: at('08:00:00'), paused_at: at('11:00:00') }, now('15:00:00')).mustConfirm)
      .toBe(true);
  });
  it('job 19526: four hours finish in one tap', () => {
    expect(finishCheck({ started_at: at('11:13:10') }, now('15:10:08')).mustConfirm).toBe(false);
  });
  it('the line is exactly five minutes, earlier pauses taken off', () => {
    expect(finishCheck({ started_at: at('08:00:00') }, now('08:04:59')).mustConfirm).toBe(true);
    expect(finishCheck({ started_at: at('08:00:00') }, now('08:05:00')).mustConfirm).toBe(false);
    expect(finishCheck({ started_at: at('08:00:00'), total_paused_minutes: 30 }, now('08:33:00')))
      .toEqual({ seconds: 180, stillPaused: false, mustConfirm: true });
  });
  it('asks when there is no clock at all', () => {
    expect(finishCheck(null, now('08:00:00')).mustConfirm).toBe(true);
  });
  it('shows time a person can read', () => {
    expect(durationParts(22)).toEqual({ h: 0, m: 0, s: 22 });
    expect(durationParts(72)).toEqual({ h: 0, m: 1, s: 0 });
    expect(durationParts(3.95 * 3600)).toEqual({ h: 3, m: 57, s: 0 });
    expect(durationParts(3599)).toEqual({ h: 1, m: 0, s: 0 });
  });
});
