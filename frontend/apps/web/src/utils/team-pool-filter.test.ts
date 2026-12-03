import { describe, it, expect } from 'vitest';
import { matchesName, workingOn, dayChoices, matchesHomeBerth } from './team-pool-filter';

describe('team pool filters', () => {
  const ali = { full_name: 'Ali Kadhim Abbas Ahmed', full_name_ar: 'علي كاظم عباس', username: 'ali.k.a', role_id: 'SP001' };

  it('finds a man by any part of his name, short name, Arabic name or id', () => {
    for (const q of ['ali', 'KADHIM', 'ali.k.a.a', 'كاظم', 'sp001', '']) expect(matchesName(ali, q)).toBe(true);
    expect(matchesName(ali, 'omar')).toBe(false);
  });

  it('working = not on leave and not off that day', () => {
    expect(workingOn('2026-11-30', new Set(), new Set())).toBe(true);
    expect(workingOn('2026-11-30', new Set(['2026-11-30']), undefined)).toBe(false);
    expect(workingOn('2026-11-30', undefined, ['2026-11-30'])).toBe(false);
    expect(workingOn('2026-12-01', ['2026-11-30'], undefined)).toBe(true);
  });

  it('today and tomorrow are offered only inside the plan week', () => {
    const days = ['2026-11-29', '2026-11-30', '2026-12-05'];
    const c = dayChoices(days, '2026-12-05', '2026-12-06', (d) => d.slice(5),
                         { week: 'Whole week', today: 'Today', tomorrow: 'Tomorrow' });
    expect(c[0]).toEqual({ value: '', label: 'Whole week' });
    expect(c[1].disabled).toBe(false);
    expect(c[2].disabled).toBe(true);           // Sunday after the week: roster not loaded
    expect(c.slice(3).map((x) => x.value)).toEqual(days);
  });
});

describe('team pool East / West by home berth (2026-12-03)', () => {
  it('an East man shows under East only', () => {
    expect(matchesHomeBerth({ home_berth: 'east' }, 'east')).toBe(true);
    expect(matchesHomeBerth({ home_berth: 'east' }, 'west')).toBe(false);
  });
  it('both, or not set yet, shows under both buttons', () => {
    for (const u of [{ home_berth: 'both' }, { home_berth: null }, {}]) {
      expect(matchesHomeBerth(u, 'east')).toBe(true);
      expect(matchesHomeBerth(u, 'west')).toBe(true);
    }
  });
  it('All shows everyone', () => {
    expect(matchesHomeBerth({ home_berth: 'west' }, 'all')).toBe(true);
  });
});
