import type { DayGaugeRow } from '@inspection/shared';

export type GaugeLevel = 'room' | 'full' | 'over';

export interface GaugeLook {
  level: GaugeLevel;
  color: string;
  /** Bar fill, 0-100, measured against the 6 h-a-man budget. */
  percent: number;
}

const COLORS: Record<GaugeLevel, string> = { room: '#52c41a', full: '#fa8c16', over: '#ff4d4f' };

/**
 * How one crew's day looks on the board (Ali, 2026-12-10). Same ruler as
 * Generate: green while under men x 6 h, orange from there up to the full
 * shift (men x 8 h), red past it. Work booked on a crew with nobody working
 * that day is red, never an empty bar.
 */
export function gaugeLook(row: Pick<DayGaugeRow, 'used' | 'plannable' | 'full'>): GaugeLook {
  const { used, plannable, full } = row;
  let level: GaugeLevel = 'room';
  if (used > full + 1e-6) level = 'over';
  else if (used > 0 && used >= plannable - 1e-6) level = 'full';
  const percent = plannable > 0 ? Math.min(100, Math.round((used / plannable) * 100)) : used > 0 ? 100 : 0;
  return { level, color: COLORS[level], percent };
}

/** 9 -> "9", 4.5 -> "4.5", 13.499 -> "13.5". */
export function gaugeHours(hours: number): string {
  return String(Math.round(hours * 10) / 10);
}
