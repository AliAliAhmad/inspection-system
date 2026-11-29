/**
 * Hours per person per day on the plan, for the bars on the team-pool cards.
 *
 * Ali, 2026-11-30: "at each name i need a bar in the name card to show how many
 * hrs has in average in each day". He chose option B (average + one tiny bar per
 * day) and the average over his WORKING days: every plan day he is not off or
 * on leave, including days with 0 h, so an idle day pulls the average down
 * instead of hiding.
 *
 * A man's hours on a day = the estimated hours of every job he is on that day.
 * That is the job's clock time, the same figure each crew member spends.
 */

/** Planned hours that make a full, healthy day (Ali, 2026-11-25: 6 of 8). */
export const PLANNED_DAY_HOURS = 6;
/** One shift. Above this a man is booked for more than a day's work. */
export const SHIFT_HOURS = 8;

type DayLike = { date: string; jobs_east?: any[]; jobs_west?: any[]; jobs_both?: any[] };

/** {userId: {date: hours}} for the whole plan, in one pass. */
export function hoursByUserAndDate(days: DayLike[] | undefined): Record<number, Record<string, number>> {
  const out: Record<number, Record<string, number>> = {};
  for (const day of days || []) {
    const jobs = [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])];
    for (const job of jobs) {
      const hours = Number(job.estimated_hours) || 0;
      for (const a of job.assignments || []) {
        const byDate = (out[a.user_id] ||= {});
        byDate[day.date] = (byDate[day.date] || 0) + hours;
      }
    }
  }
  return out;
}

export type DayHours = { date: string; hours: number; working: boolean };

/** One entry per plan day, and the average over his working days (null if none). */
export function weekHours(
  planDates: string[],
  hoursByDate: Record<string, number> | undefined,
  leaveDates: string[] = [],
  offDates: string[] = [],
): { days: DayHours[]; average: number | null } {
  const away = new Set([...leaveDates, ...offDates]);
  const days = planDates.map((date) => ({
    date,
    hours: hoursByDate?.[date] || 0,
    working: !away.has(date),
  }));
  const working = days.filter((d) => d.working);
  const average = working.length
    ? working.reduce((sum, d) => sum + d.hours, 0) / working.length
    : null;
  return { days, average };
}

/** Green up to a planned day, orange up to a shift, red beyond. */
export function hoursColor(hours: number): string {
  if (hours > SHIFT_HOURS) return '#ff4d4f';
  if (hours > PLANNED_DAY_HOURS) return '#fa8c16';
  return '#52c41a';
}

/** Readable text colour on white for the same three bands (4.5:1). */
export function hoursTextColor(hours: number): string {
  if (hours > SHIFT_HOURS) return '#c41d1f';
  if (hours > PLANNED_DAY_HOURS) return '#ad5a00';
  return '#2f7a12';
}

export const fmtHours = (h: number) => String(Math.round(h * 10) / 10);
