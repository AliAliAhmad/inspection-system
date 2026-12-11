import type { DayGaugeRow } from '@inspection/shared';
import { gaugeLook, type GaugeLevel } from './day-gauge';

/**
 * The numbers on one berth card (Ali, 2026-12-12, header "B + C"). Pure.
 *
 * Only what the board REALLY knows, per berth: its jobs (the berth's own + the
 * 'both' ones, as the East/West count always did), their estimated hours, the
 * jobs with nobody on them, and each day's crew load from the day gauges.
 * Yard-wide lists (PRM, not available, new defects) stay on the rail: they are
 * matched by machine name, not by berth, so a per-berth count would be invented.
 */
type JobLite = { estimated_hours?: number | null; assignments?: unknown[] | null; job_type?: string };

export interface BerthDayInput {
  id: number;
  date: string;
  jobs_east?: JobLite[];
  jobs_west?: JobLite[];
  jobs_both?: JobLite[];
}

export interface BerthBar { date: string; level: GaugeLevel; percent: number }

export interface BerthSummary {
  jobs: number;
  hours: number;
  noCrew: number;
  /** null = no team rules, so no budget: nothing to draw (never a row of zeros). */
  bars: BerthBar[] | null;
}

const WORSE: Record<GaugeLevel, number> = { room: 0, full: 1, over: 2 };

export function berthSummary(
  days: BerthDayInput[],
  berth: 'east' | 'west',
  gauges?: Record<string, { east?: DayGaugeRow[]; west?: DayGaugeRow[] }> | null,
): BerthSummary {
  const sorted = [...days].sort((a, b) => a.date.localeCompare(b.date));
  let jobs = 0;
  let hours = 0;
  let noCrew = 0;
  for (const day of sorted) {
    const list = [...(berth === 'east' ? day.jobs_east || [] : day.jobs_west || []), ...(day.jobs_both || [])];
    for (const job of list) {
      if (job.job_type === 'inspection') continue;
      jobs += 1;
      hours += Number(job.estimated_hours) || 0;
      if (!(job.assignments || []).length) noCrew += 1;
    }
  }
  let any = false;
  const bars = sorted.map((day) => {
    const rows = gauges?.[String(day.id)]?.[berth] || [];
    if (rows.length) any = true;
    const level = rows.map((r) => gaugeLook(r).level)
      .reduce<GaugeLevel>((w, l) => (WORSE[l] > WORSE[w] ? l : w), 'room');
    const used = rows.reduce((s, r) => s + r.used, 0);
    const plannable = rows.reduce((s, r) => s + r.plannable, 0);
    const full = rows.reduce((s, r) => s + r.full, 0);
    return { date: day.date, level, percent: gaugeLook({ used, plannable, full }).percent };
  });
  return { jobs, hours: Math.round(hours * 10) / 10, noCrew, bars: any ? bars : null };
}
