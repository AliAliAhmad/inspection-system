import { describe, expect, it } from 'vitest';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

/**
 * Ali, 2027-01-01: Hassan was SN (standby night) on 1-4 Jan and the screens
 * showed a plain "N". The standby mark was added on 2026-12-02 but only two
 * screens were taught to read it. This guard reads every web and phone screen
 * that asks for the roster; each must read `standby`, or be listed below with
 * the reason it never shows a man's shift.
 */
const FRONTEND = join(__dirname, '..', '..', '..', '..');
const ROOTS = ['apps/web/src', 'apps/mobile/src'];

const SHOWS_NO_SHIFT: Record<string, string> = {
  'apps/web/src/components/work-planning/EmployeePool.tsx': 'reads the roster only to find who is on leave',
};

/** Reads the mark in code (`.standby` / `standby=`), not just the word in a comment. */
function readsStandby(source: string): boolean {
  const code = source.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
  return /\.standby\b|\bstandby\s*=/.test(code);
}

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (name === 'node_modules') return [];
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.tsx?$/.test(name) && !/\.test\./.test(name) ? [path] : [];
  });
}

describe('every roster screen knows SD / SN', () => {
  const rosterScreens = ROOTS.flatMap((root) => sourceFiles(join(FRONTEND, root)))
    .filter((path) => /rosterApi\.(getWeek|getDayAvailability)/.test(readFileSync(path, 'utf8')))
    .map((path) => relative(FRONTEND, path));

  it('finds the roster screens (the search itself works)', () => {
    expect(rosterScreens).toContain('apps/mobile/src/screens/admin/TeamRosterScreen.tsx');
  });

  it('each one reads the standby mark or is listed with a reason', () => {
    const blind = rosterScreens.filter((rel) =>
      !(rel in SHOWS_NO_SHIFT) && !readsStandby(readFileSync(join(FRONTEND, rel), 'utf8')));
    expect(blind).toEqual([]);
  });
});
