/**
 * Undo after a move (Ali, 2026-12-04 — Jobs on a day idea B).
 * Before a move, remember which day each job was on, grouped by that day, so
 * one Undo puts every job back with one request per original day.
 */
export function originalDays(cache: any, planId: number, jobIds: number[]): Record<number, number[]> {
  const ids = new Set(jobIds);
  const out: Record<number, number[]> = {};
  const plan = (cache?.work_plans || []).find((p: any) => p.id === planId);
  for (const day of plan?.days || []) {
    for (const key of ['jobs_east', 'jobs_west', 'jobs_both']) {
      for (const job of day[key] || []) {
        if (ids.has(job.id) && !Object.values(out).some((l) => l.includes(job.id))) {
          (out[day.id] ||= []).push(job.id);
        }
      }
    }
  }
  return out;
}
