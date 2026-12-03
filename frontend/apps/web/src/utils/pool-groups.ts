/**
 * Pool C (Ali, 2026-12-04): one row per machine in the job pool. A machine
 * with 4 open orders was 4 cards; grouped, it is one row that opens to show
 * them. Order is kept: a group sits where its first (most urgent) order was.
 */
export interface PoolGroup<T> { key: string; name: string; jobs: T[]; hours: number }

export function groupByMachine<T extends { equipment?: { id?: number; name?: string } | null;
  defect?: { equipment?: { id?: number; name?: string } | null } | null; estimated_hours?: number | null; id?: number }>(
  jobs: T[],
): PoolGroup<T>[] {
  const groups: PoolGroup<T>[] = [];
  const byKey = new Map<string, PoolGroup<T>>();
  for (const job of jobs) {
    const eq = job.equipment || job.defect?.equipment || null;
    const key = eq?.id != null ? `eq-${eq.id}` : `job-${job.id}`;
    let g = byKey.get(key);
    if (!g) {
      g = { key, name: eq?.name || '—', jobs: [], hours: 0 };
      byKey.set(key, g);
      groups.push(g);
    }
    g.jobs.push(job);
    g.hours += Number(job.estimated_hours) || 0;
  }
  return groups;
}
