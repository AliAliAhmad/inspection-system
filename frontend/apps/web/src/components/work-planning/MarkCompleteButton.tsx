import React, { useState } from 'react';
import { Button, Input, Modal, Tag, Typography, message } from 'antd';
import { CheckSquareOutlined } from '@ant-design/icons';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { parseWorkedHours, workPlanTrackingApi } from '@inspection/shared';

const { Text } = Typography;

interface HoursLog {
  actual_hours?: number | null;
  hours_source?: 'typed' | 'clock' | 'not_measured';
  clock_hours?: number | null;
}

/** "Real hours: 3 h, typed by Hassan (the clock said 0.01 h)" for a finished job. */
export const FinishedHours: React.FC<{ jobId: number }> = ({ jobId }) => {
  const { t } = useTranslation();
  const { data } = useQuery({
    queryKey: ['job-tracking', jobId],
    queryFn: () => workPlanTrackingApi.getJobTracking(jobId).then((r) => r.data),
  });
  if (!data) return null;
  const hours = data.tracking?.actual_hours;
  const log = data.logs.find((l) => l.event_type === 'completed');
  const said = (log?.event_data ?? {}) as HoursLog;
  if (hours == null) return <Text type="secondary">{t('mark_complete.not_measured')}</Text>;
  return (
    <Text>
      {t('mark_complete.real_hours', { hours })}
      {said.hours_source === 'typed' && ` ${t('mark_complete.typed_by', { name: log?.user?.full_name ?? '' })}`}
      {said.hours_source === 'typed' && said.clock_hours != null
        && ` ${t('mark_complete.clock_said', { hours: said.clock_hours })}`}
    </Text>
  );
};

/**
 * Mark Complete in Job Details. It asks for the REAL hours (Ali, 2027-01-01):
 * with nobody's Start it used to save the estimate as if it had been measured.
 * Empty = the worker's clock if he started, otherwise "not measured".
 */
export const MarkCompleteButton: React.FC<{
  jobId: number;
  done: boolean;
  hasDefect: boolean;
  onDone: () => void;
}> = ({ jobId, done, hasDefect, onDone }) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);

  if (done) {
    return (
      <div style={{ marginTop: 16, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
        <Tag color="success" style={{ fontSize: 13, padding: '4px 10px' }}>✓ {t('status.completed', 'Completed')}</Tag>
        <FinishedHours jobId={jobId} />
      </div>
    );
  }

  const hours = parseWorkedHours(text);
  const bad = text.trim() !== '' && hours === null;

  const press = () => {
    if (bad || busy) return;
    setBusy(true);
    workPlanTrackingApi.adminCompleteJob(jobId, {
      notes: 'Completed from work plan by admin',
      actual_hours: hours ?? undefined,
    })
      .then(() => {
        message.success(t('mark_complete.done'));
        queryClient.invalidateQueries({ queryKey: ['work-plans'] });
        queryClient.invalidateQueries({ queryKey: ['job-tracking', jobId] });
        setOpen(false);
        onDone();
      })
      .catch((err: any) => message.error(err?.response?.data?.message || t('mark_complete.failed')))
      .finally(() => setBusy(false));
  };

  return (
    <div style={{ marginTop: 16 }}>
      <Button type="primary" icon={<CheckSquareOutlined />} onClick={() => { setText(''); setOpen(true); }}>
        {t('mark_complete.button')}
      </Button>
      <Modal
        title={t('mark_complete.title')}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={press}
        okText={t('mark_complete.confirm')}
        cancelText={t('common.cancel', 'Cancel')}
        confirmLoading={busy}
        okButtonProps={{ disabled: bad }}
      >
        <label htmlFor="mark-complete-hours">{t('mark_complete.hours_label')}</label>
        <Input
          id="mark-complete-hours"
          style={{ marginTop: 6 }}
          inputMode="decimal"
          maxLength={5}
          placeholder="1.5"
          status={bad ? 'error' : undefined}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onPressEnter={press}
        />
        <div style={{ marginTop: 6 }}>
          <Text type={bad ? 'danger' : 'secondary'}>
            {t(bad ? 'mark_complete.bad_hours' : 'mark_complete.empty_help')}
          </Text>
        </div>
        {hasDefect && <div style={{ marginTop: 6 }}><Text type="secondary">{t('mark_complete.defect')}</Text></div>}
      </Modal>
    </div>
  );
};

export default MarkCompleteButton;
