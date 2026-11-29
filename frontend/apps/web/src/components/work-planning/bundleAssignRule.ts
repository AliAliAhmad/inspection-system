import type { WorkPlanJob } from '@inspection/shared';

/**
 * Who gets which job when a person is dropped on a whole BUNDLE (one machine's
 * jobs on one day).
 *
 * Ali, 2026-11-29: "when i assign someone in the bundle, why it goes over all
 * the bundle, not if mechanical goes to the mechanical job". His rule:
 *  - a PRM (preventive maintenance) job: EVERYONE dropped on the bundle;
 *  - every other job (defect, COM, ACD...): only his trade, or a job that
 *    needs both trades;
 *  - a person whose profile names no trade: every job, as before.
 * This decides ASSIGNMENT only. Where a job sits on the board is untouched
 * ("please do not distribute the job in the day by trade").
 *
 * The pop-up starts from this and the planner may tick or untick any job.
 * The trade helpers live here so the bundle's MECH/ELEC boxes and this rule
 * read a job's trade the same way.
 */

/** Pull team category (mech / elec) from the assignment user.specialization */
export const teamCategoryOf = (user: any): 'mech' | 'elec' | 'other' => {
  const spec = (user?.specialization || '').toLowerCase();
  if (spec.includes('mech')) return 'mech';
  if (spec.includes('elec')) return 'elec';
  return 'other';
};

export const isAcServiceJob = (job: WorkPlanJob): boolean => {
  const desc = (job.description || '').toUpperCase();
  return ` ${desc} `.includes(' AC ') || desc.includes('AC SYSTEM');
};

/** Decide which sub-team a job belongs to (mech / elec / both)
 *  Priority order:
 *  1. job.work_center field (ELEC, MECH, ELME)
 *  2. AC PM detection (always elec only)
 *  3. defect.category for inspection defects
 *  4. PM with no other signal → both teams
 */
export const subTeamForJob = (job: WorkPlanJob): 'mech' | 'elec' | 'both' => {
  // 1. Explicit work_center wins
  const wc = ((job as any).work_center || '').toUpperCase();
  if (wc === 'ELEC') return 'elec';
  if (wc === 'MECH') return 'mech';
  if (wc === 'ELME') return 'both';

  // 2. AC service is always electrical only
  if (job.job_type === 'pm' && isAcServiceJob(job)) return 'elec';

  // 3. Defect from inspection uses defect.category
  if (job.job_type === 'defect') {
    const cat = (job as any).defect?.category;
    if (cat === 'electrical') return 'elec';
    return 'mech';
  }

  // 4. Regular PM with no signal → both teams work on it in parallel
  return 'both';
};

/** Is this a PRM, which every crew member dropped on the bundle joins? */
export const isPrmJob = (job: WorkPlanJob): boolean => job.job_type === 'pm';

/** The jobs ticked when the pop-up opens. */
export const defaultBundleJobIds = (user: any, jobs: WorkPlanJob[]): number[] => {
  const trade = teamCategoryOf(user);
  return jobs
    .filter((job) => {
      if (trade === 'other' || isPrmJob(job)) return true;
      const team = subTeamForJob(job);
      return team === 'both' || team === trade;
    })
    .map((job) => job.id);
};
