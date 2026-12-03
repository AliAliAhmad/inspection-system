/**
 * My plan B (Ali, 2026-12-04): from 18:00 the phone shows a "Tomorrow" card —
 * which machine, which berth, who he is with — so a crew can sort tools and
 * transport the night before.
 *
 * It does NOT switch the screen to tomorrow: at 19:00 a night man needs
 * TONIGHT's work, and the phone cannot tell reliably which shift he is on.
 */
/** YYYY-MM-DD in the DEVICE's timezone (never toISOString: that is UTC). */
function localDate(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export const TOMORROW_FROM_HOUR = 18;

export interface TomorrowJob { machine: string; berth: string | null; crew: string[]; lead: string | null }
export interface TomorrowPreview { date: string; jobs: TomorrowJob[] }

export function tomorrowPreview(days: { date: string; jobs: any[] }[], now: Date): TomorrowPreview | null {
  if (now.getHours() < TOMORROW_FROM_HOUR) return null;
  const t = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const date = localDate(t);
  const day = days.find((d) => d.date === date);
  if (!day || !day.jobs?.length) return null;
  return {
    date,
    jobs: day.jobs.map((j: any) => {
      const people = (j.assignments || []) as any[];
      const lead = people.find((a) => a.is_lead)?.user?.full_name ?? null;
      return {
        machine: j.equipment?.name || j.description || '—',
        berth: j.berth ?? null,
        crew: people.map((a) => a.user?.full_name).filter(Boolean),
        lead,
      };
    }),
  };
}
