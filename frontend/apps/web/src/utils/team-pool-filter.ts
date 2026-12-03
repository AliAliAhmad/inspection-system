/**
 * Team-pool filters (Ali, 2026-11-30): "filter for whom working in specific
 * day or tomorrow, also search on a name".
 *
 * WORKING = rostered to work that day: not on leave and not off. People with
 * no jobs yet are included, because finding a free man is the point.
 */
import { shortName } from './short-name';

/** NFC + lower case, so Arabic typed on two keyboards compares equal. */
const norm = (s: string | null | undefined) => (s || '').normalize('NFC').toLowerCase().trim();

/** Does this person match what was typed? Full name, Arabic name, short name, username, staff ids. */
export function matchesName(user: any, query: string): boolean {
  const q = norm(query);
  if (!q) return true;
  const fields = [user?.full_name, user?.full_name_ar, shortName(user?.full_name),
                  user?.username, user?.role_id, user?.sap_id, user?.employee_id];
  return fields.some((f) => norm(f == null ? '' : String(f)).includes(q));
}

/** Rostered to work on `date` (YYYY-MM-DD)? */
export function workingOn(
  date: string,
  leaveDates?: Set<string> | string[],
  offDates?: Set<string> | string[],
): boolean {
  const has = (s?: Set<string> | string[]) => !!s && (s instanceof Set ? s.has(date) : s.includes(date));
  return !has(leaveDates) && !has(offDates);
}

export type DayChoice = { value: string; label: string; disabled?: boolean };

/**
 * '' = whole week, then Today, Tomorrow, then every plan day.
 * Today / Tomorrow are disabled when they fall outside the plan's week: the
 * roster loaded for this board only covers that week, so the answer is unknown.
 */
export function dayChoices(planDates: string[], today: string, tomorrow: string,
                           fmt: (d: string) => string,
                           labels: { week: string; today: string; tomorrow: string }): DayChoice[] {
  const inWeek = new Set(planDates);
  return [
    { value: '', label: labels.week },
    { value: today, label: `${labels.today} (${fmt(today)})`, disabled: !inWeek.has(today) },
    { value: tomorrow, label: `${labels.tomorrow} (${fmt(tomorrow)})`, disabled: !inWeek.has(tomorrow) },
    ...planDates.map((d) => ({ value: d, label: fmt(d) })),
  ];
}

/**
 * Team pool East / West (Ali, 2026-12-03): by the man's HOME berth only, set on the
 * Users page. Empty (not set yet) or 'both' shows under both buttons, so nobody
 * vanishes before an admin fills it in. Jobs he is placed on do NOT count.
 */
export function matchesHomeBerth(user: any, berth: 'all' | 'east' | 'west'): boolean {
  if (berth === 'all') return true;
  const home = String(user?.home_berth || '').toLowerCase();
  return !home || home === 'both' || home === berth;
}
