import React, { useState } from 'react';
import { Card, Switch, Typography, message } from 'antd';
import { useTranslation } from 'react-i18next';
import { workPlansApi } from '@inspection/shared';
import type { WorkPlanJob } from '@inspection/shared';
import { planReasonLines } from '../../utils/plan-reason';

const { Text } = Typography;

/**
 * Job Details: "Why here?" (Generation B) + the 🔒 lock (Generation C).
 * Ali, 2026-12-04. The lock shows on every job, generated or hand-placed:
 * it fences the job off from Generate / Re-generate / Reject.
 */
export const JobWhyHere: React.FC<{
  job: WorkPlanJob;
  planId?: number;
  onLockedChange?: (locked: boolean) => void;
}> = ({ job, planId, onLockedChange }) => {
  const { t } = useTranslation();
  const [saving, setSaving] = useState(false);
  const lines = planReasonLines(job.plan_reason);

  const toggle = async (locked: boolean) => {
    if (!planId) return;
    setSaving(true);
    try {
      await workPlansApi.lockJob(planId, job.id, locked);
      onLockedChange?.(locked);
      message.success(t(locked ? 'why_here.locked_done' : 'why_here.unlocked_done'));
    } catch (e: any) {
      message.error(e?.response?.data?.message || t('why_here.lock_failed'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card size="small" style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
        <Text strong>{job.is_generated ? t('why_here.title') : t('why_here.title_hand')}</Text>
        {planId && (
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <Text type="secondary" style={{ fontSize: 12 }}>🔒 {t('why_here.lock')}</Text>
            <Switch size="small" checked={!!job.locked} loading={saving} onChange={toggle}
              aria-label={t('why_here.lock')} />
          </span>
        )}
      </div>
      {job.is_generated ? (
        lines.length > 0 ? (
          <ul style={{ margin: '6px 0 0', paddingInlineStart: 18 }}>
            {lines.map((l, i) => (
              <li key={i}><Text style={{ fontSize: 12 }}>{String(t(l.key, l.values as any))}</Text></li>
            ))}
          </ul>
        ) : <Text type="secondary" style={{ fontSize: 12 }}>{t('why_here.no_reason')}</Text>
      ) : (
        <Text type="secondary" style={{ fontSize: 12 }}>{t('why_here.hand_placed')}</Text>
      )}
      {job.locked && (
        <div><Text type="secondary" style={{ fontSize: 11 }}>{t('why_here.lock_help')}</Text></div>
      )}
    </Card>
  );
};

export default JobWhyHere;
