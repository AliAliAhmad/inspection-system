import React, { useState } from 'react';
import { Alert, Button, Space, message } from 'antd';
import { useTranslation } from 'react-i18next';
import { approvalsApi } from '@inspection/shared';
import type { CrewChangeRequest } from '@inspection/shared';

/**
 * Crew C (Ali, 2026-12-04): a supervisor's waiting crew-change request, shown
 * in Job Details with Approve / Refuse — the same server action the Approvals
 * page uses (approvals bulk-action, type crew_change), so the rules are one.
 */
export const CrewRequestBanner: React.FC<{
  requests: CrewChangeRequest[];
  onDone: () => void;
}> = ({ requests, onDone }) => {
  const { t } = useTranslation();
  const [busy, setBusy] = useState<number | null>(null);
  if (!requests.length) return null;

  const act = async (req: CrewChangeRequest, action: 'approve' | 'reject') => {
    setBusy(req.id);
    try {
      const res: any = await approvalsApi.bulkAction({ items: [{ type: 'crew_change', id: req.id }], action } as any);
      const failed = res?.data?.data?.results?.find?.((r: any) => r.success === false)
        || res?.data?.results?.find?.((r: any) => r.success === false);
      if (failed) message.error(failed.error || t('crew_request.failed'));
      else message.success(t(action === 'approve' ? 'crew_request.approved' : 'crew_request.refused'));
      onDone();
    } catch (e: any) {
      message.error(e?.response?.data?.message || t('crew_request.failed'));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Space direction="vertical" style={{ width: '100%', marginBottom: 16 }}>
      {requests.map((r) => (
        <Alert key={r.id} type="warning" showIcon
          message={t('crew_request.title', { name: r.requested_by?.name || '—' })}
          description={<>
            {r.remove_user && <div>− {t('crew_request.take_off', { name: r.remove_user.name })}</div>}
            {r.add_user && <div>+ {t('crew_request.put_on', { name: r.add_user.name })}</div>}
            {r.reason && <div style={{ color: '#595959' }}>“{r.reason}”</div>}
            <Space style={{ marginTop: 8 }}>
              <Button size="small" type="primary" loading={busy === r.id} onClick={() => act(r, 'approve')}>
                {t('crew_request.approve')}
              </Button>
              <Button size="small" danger loading={busy === r.id} onClick={() => act(r, 'reject')}>
                {t('crew_request.refuse')}
              </Button>
            </Space>
          </>} />
      ))}
    </Space>
  );
};

export default CrewRequestBanner;
