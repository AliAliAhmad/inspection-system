import { describe, expect, it } from 'vitest';
import {
  OPEN_GROUPS_KEY, isGroupOpen, loadOpenGroups, nightCount, saveOpenGroups, toggleGroup,
} from './team-pool-folds';

const memory = () => {
  const data: Record<string, string> = {};
  return { getItem: (k: string) => data[k] ?? null, setItem: (k: string, v: string) => { data[k] = v; }, data };
};

describe('team pool folds', () => {
  it('opens only the first group when nothing is saved', () => {
    expect(isGroupOpen('specMech', null, 'specMech', false)).toBe(true);
    expect(isGroupOpen('specElec', null, 'specMech', false)).toBe(false);
  });

  it('follows what was saved, even an empty list (Close all)', () => {
    expect(isGroupOpen('specElec', ['specElec'], 'specMech', false)).toBe(true);
    expect(isGroupOpen('specMech', [], 'specMech', false)).toBe(false);
  });

  it('opens every shown group while searching, so a match never hides', () => {
    expect(isGroupOpen('inspElec', [], 'specMech', true)).toBe(true);
  });

  it('remembers across a reload, and ignores a broken value', () => {
    const store = memory();
    expect(loadOpenGroups(store)).toBeNull();
    saveOpenGroups(store, ['specMech', 'maintenance']);
    expect(loadOpenGroups(store)).toEqual(['specMech', 'maintenance']);
    store.data[OPEN_GROUPS_KEY] = '{not json';
    expect(loadOpenGroups(store)).toBeNull();
    store.data[OPEN_GROUPS_KEY] = '"specMech"';
    expect(loadOpenGroups(store)).toBeNull();
  });

  it('toggles one group and leaves the others alone', () => {
    expect(toggleGroup('b', ['a'])).toEqual(['a', 'b']);
    expect(toggleGroup('a', ['a', 'b'])).toEqual(['b']);
  });

  it('counts men with at least one night on the plan days', () => {
    const roster = {
      1: { shifts: { '2026-12-01': 'night' } },
      2: { shifts: { '2026-12-01': 'day' } },
      3: { shifts: { '2026-11-20': 'night' } },
    };
    expect(nightCount([1, 2, 3, 4], ['2026-12-01', '2026-12-02'], roster)).toBe(1);
  });
});
