import { describe, it, expect } from 'vitest';
import { tomorrowPreview } from './tomorrow-preview';

const days = [
  { date: '2026-12-08', jobs: [{ equipment: { name: 'RS109' }, berth: 'east',
      assignments: [{ is_lead: true, user: { full_name: 'Ali Kadhim' } }, { is_lead: false, user: { full_name: 'Zaid' } }] }] },
  { date: '2026-12-09', jobs: [] },
];

describe('tomorrow card on the phone (My plan B)', () => {
  it('from 18:00 it shows tomorrow: machine, berth, crew, lead', () => {
    const p = tomorrowPreview(days, new Date(2026, 11, 7, 18, 30));
    expect(p).toEqual({ date: '2026-12-08', jobs: [{ machine: 'RS109', berth: 'east',
      crew: ['Ali Kadhim', 'Zaid'], lead: 'Ali Kadhim' }] });
  });
  it('before 18:00 nothing', () => {
    expect(tomorrowPreview(days, new Date(2026, 11, 7, 17, 59))).toBeNull();
  });
  it('no work tomorrow, or tomorrow not in this plan -> nothing', () => {
    expect(tomorrowPreview(days, new Date(2026, 11, 8, 20, 0))).toBeNull();
    expect(tomorrowPreview(days, new Date(2026, 11, 20, 20, 0))).toBeNull();
  });
});
