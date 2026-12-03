import { describe, it, expect } from 'vitest';
import { groupByMachine } from './pool-groups';

describe('pool grouped by machine', () => {
  it('one group per machine, in first-seen order, hours summed', () => {
    const jobs = [
      { id: 1, equipment: { id: 9, name: 'RS109' }, estimated_hours: 6 },
      { id: 2, equipment: { id: 4, name: 'TT024' }, estimated_hours: 2 },
      { id: 3, equipment: { id: 9, name: 'RS109' }, estimated_hours: 4.5 },
    ];
    const g = groupByMachine(jobs);
    expect(g.map((x) => [x.name, x.jobs.map((j) => j.id), x.hours])).toEqual([
      ['RS109', [1, 3], 10.5], ['TT024', [2], 2]]);
  });
  it('a defect finds its machine; a job with no machine stays alone', () => {
    const g = groupByMachine([
      { id: 5, defect: { equipment: { id: 9, name: 'RS109' } } },
      { id: 6, equipment: null }, { id: 7, equipment: null },
    ]);
    expect(g.map((x) => x.jobs.length)).toEqual([1, 1, 1]);
  });
});
