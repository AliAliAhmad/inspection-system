/**
 * Day pills on the team-pool card (Ali, 2026-12-02, option B).
 *
 * One small box per plan day. What KIND of day it is comes from the roster;
 * how full it is comes from his planned hours. Standby is the roster's SD / SN:
 * the man works that shift like anyone else, the pill only turns purple.
 */
import { PLANNED_DAY_HOURS, SHIFT_HOURS } from './crew-hours';

export type PillKind = 'day' | 'night' | 'standby_day' | 'standby_night' | 'off' | 'leave';

export type PillRoster = {
  /** date -> 'day' | 'night' | 'off' | 'leave', from /roster/week `entries`. */
  shifts?: Record<string, string>;
  /** dates that are SD / SN, from /roster/week `standby`. */
  standby?: string[];
  leaveDates?: string[];
  offDates?: string[];
};

/** Leave beats everything; a day with no roster row counts as a normal day. */
export function pillKind(date: string, r: PillRoster): PillKind {
  if (r.leaveDates?.includes(date) || r.shifts?.[date] === 'leave') return 'leave';
  if (r.offDates?.includes(date) || r.shifts?.[date] === 'off') return 'off';
  const standby = !!r.standby?.includes(date);
  if (r.shifts?.[date] === 'night') return standby ? 'standby_night' : 'night';
  return standby ? 'standby_day' : 'day';
}

export const isWorking = (kind: PillKind) => kind !== 'off' && kind !== 'leave';
export const isNight = (kind: PillKind) => kind === 'night' || kind === 'standby_night';

const LETTERS_EN = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];
const LETTERS_AR = ['ح', 'ن', 'ث', 'ر', 'خ', 'ج', 'س'];

/** One letter for the weekday of an ISO date (read as a calendar day, no time zone). */
export function dayLetter(date: string, rtl: boolean): string {
  const [y, m, d] = date.split('-').map(Number);
  const weekday = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  return (rtl ? LETTERS_AR : LETTERS_EN)[weekday];
}

const LABELS: Record<PillKind, [string, string]> = {
  day: ['Day', 'نهاري'],
  night: ['Night', 'ليلي'],
  standby_day: ['Standby day', 'احتياط نهاري'],
  standby_night: ['Standby night', 'احتياط ليلي'],
  off: ['Off', 'راحة'],
  leave: ['Leave', 'إجازة'],
};

export const pillLabel = (kind: PillKind, rtl: boolean) => LABELS[kind][rtl ? 1 : 0];

/** Fill colour for the hours inside a working pill: green, orange past 6 h, red past a shift. */
export function fillColor(hours: number, kind: PillKind): string {
  if (isNight(kind)) return 'rgba(255,255,255,0.28)';
  if (hours > SHIFT_HOURS) return '#ffa39e';
  if (hours > PLANNED_DAY_HOURS) return '#ffd591';
  return kind === 'standby_day' ? '#d3adf7' : '#b7eb8f';
}
