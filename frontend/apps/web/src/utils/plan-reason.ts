/**
 * "Why here?" for a job Generate placed (Ali, 2026-12-04 — Generation B).
 * The server stores codes (JSON) in `plan_reason`; this turns them into
 * translation keys + values, so the same reason reads in English or Arabic.
 */
export interface PlanReasonLine { key: string; values?: Record<string, string | number> }

export function planReasonLines(raw: string | null | undefined): PlanReasonLine[] {
  if (!raw) return [];
  let r: any;
  try { r = JSON.parse(raw); } catch { return []; }
  if (!r || typeof r !== 'object') return [];
  const lines: PlanReasonLine[] = [];
  // ⭐ Ali marked it must-do: the first reason, because it is the real one.
  if (r.must_do) lines.push({ key: 'why_here.must_do' });
  const over = Number(r.overdue_value);
  if (over > 0 && (r.overdue_unit === 'hours' || r.overdue_unit === 'days')) {
    lines.push({
      key: r.overdue_from_planner ? `why_here.overdue_${r.overdue_unit}_planner` : `why_here.overdue_${r.overdue_unit}`,
      values: { n: Math.round(over) },
    });
  }
  if (r.included_in) lines.push({ key: 'why_here.included_in', values: { pkg: r.included_in } });
  if (r.priority) lines.push({ key: 'why_here.priority', values: { priority: r.priority, score: r.score ?? 0 } });
  const crew = r.crew;
  if (crew && crew.how) {
    const men = Array.isArray(crew.men) && crew.men.length ? crew.men.join(', ') : '—';
    if (crew.how === 'rule') {
      lines.push({ key: 'why_here.crew_rule', values: {
        berth: crew.berth || '—', team: crew.team_type || '—', n: crew.team_number || 1, men } });
    } else if (crew.how === 'bundle') {
      lines.push({ key: 'why_here.crew_bundle', values: { men } });
    } else if (crew.how === 'score') {
      lines.push({ key: 'why_here.crew_score', values: { men } });
    } else {
      lines.push({ key: 'why_here.crew_none' });
    }
    if (crew.lead) lines.push({ key: 'why_here.lead', values: { lead: crew.lead } });
  }
  return lines;
}
