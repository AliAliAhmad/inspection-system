import { describe, it, expect } from 'vitest';
import { planReasonLines } from './plan-reason';

describe('why here (Generation B)', () => {
  it('reads overdue from the planner list, priority and the rule crew', () => {
    const raw = JSON.stringify({ score: 100, priority: 'urgent', overdue_value: 91.2, overdue_unit: 'hours',
      overdue_from_planner: true, crew: { how: 'rule', berth: 'west', team_type: 'regular_pm',
        team_number: 1, lead: 'Ali Kadhim', men: ['Ali Kadhim', 'Zaid'] } });
    const keys = planReasonLines(raw).map(l => l.key);
    expect(keys).toEqual(['why_here.overdue_hours_planner', 'why_here.priority',
      'why_here.crew_rule', 'why_here.lead']);
    expect(planReasonLines(raw)[0].values).toEqual({ n: 91 });
  });
  it('a job with no crew says so', () => {
    expect(planReasonLines(JSON.stringify({ priority: 'normal', crew: { how: 'none' } })).map(l => l.key))
      .toContain('why_here.crew_none');
  });
  it('nothing or broken text gives no lines, never a crash', () => {
    expect(planReasonLines(null)).toEqual([]);
    expect(planReasonLines('{oops')).toEqual([]);
  });
});

describe('⭐ must-do reason (2026-12-04)', () => {
  it('comes first when Ali marked the job', () => {
    const lines = planReasonLines(JSON.stringify({ must_do: true, priority: 'normal', score: 10 }));
    expect(lines[0]).toEqual({ key: 'why_here.must_do' });
  });
});
