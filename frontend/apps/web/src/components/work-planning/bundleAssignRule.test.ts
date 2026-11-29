import { describe, it, expect } from 'vitest';
import type { WorkPlanJob } from '@inspection/shared';
import { defaultBundleJobIds } from './bundleAssignRule';

/**
 * Ali, 2026-11-29: a person dropped on a bundle goes on every PRM, but on the
 * other jobs only if they are his trade (or need both). No trade on his
 * profile -> every job, as before.
 */
const job = (id: number, job_type: string, extra: Record<string, unknown> = {}) =>
  ({ id, job_type, description: `job ${id}`, ...extra }) as unknown as WorkPlanJob;

const PRM_ELEC = job(1, 'pm', { work_center: 'ELEC' });       // a PRM of the other trade
const PRM = job(2, 'pm');                                     // a PRM with no trade
const DEF_ELEC = job(3, 'defect', { defect: { category: 'electrical' } });
const DEF_MECH = job(4, 'defect', { defect: { category: 'mechanical' } });
const COM_MECH = job(5, 'corrective', { work_center: 'MECH' });
const COM_ELEC = job(6, 'corrective', { work_center: 'ELEC' });
const COM_BOTH = job(7, 'corrective', { work_center: 'ELME' });
const BUNDLE = [PRM_ELEC, PRM, DEF_ELEC, DEF_MECH, COM_MECH, COM_ELEC, COM_BOTH];

describe('who gets which job when dropped on a bundle', () => {
  it('a mechanic: every PRM, plus mechanical and both-trade jobs', () => {
    expect(defaultBundleJobIds({ specialization: 'mechanical' }, BUNDLE)).toEqual([1, 2, 4, 5, 7]);
  });

  it('an electrician: every PRM, plus electrical and both-trade jobs', () => {
    expect(defaultBundleJobIds({ specialization: 'Electrical' }, BUNDLE)).toEqual([1, 2, 3, 6, 7]);
  });

  it('no trade on his profile: every job, as before', () => {
    expect(defaultBundleJobIds({ specialization: null }, BUNDLE)).toEqual([1, 2, 3, 4, 5, 6, 7]);
    expect(defaultBundleJobIds({}, BUNDLE)).toEqual([1, 2, 3, 4, 5, 6, 7]);
  });
});
