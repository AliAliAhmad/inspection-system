import React, { useState } from 'react';
import {
  Alert, Button, Card, DatePicker, Empty, Input, InputNumber, Modal, Segmented, Select, Space,
  Spin, Tag, Typography, message,
} from 'antd';
import { CheckOutlined, CloseOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import dayjs, { type Dayjs } from 'dayjs';
import { workPlansApi, type DayCloseJob, type DayCloseTruth } from '@inspection/shared';

const { Title, Text } = Typography;

const TRUTH_COLOR: Record<DayCloseTruth, string> = {
  done: 'green', partly: 'gold', not_done: 'red', no_report: 'default',
};

type Berth = 'all' | 'east' | 'west';

/**
 * Close the day (AI planner step 3, 2026-12-11). One person answers for each
 * job of the day: Done, or Not done + reason + hours left. The crews do not
 * press Start / Finish (561 of 566 jobs "not started" in production), so this
 * is how the app — and the AI planner's morning check — learns what happened.
 *
 * The server decides who sees and may close what: a planner everything, a
 * supervisor his own jobs and his week's. Its refusals are shown as they are.
 */
const DayClosePage: React.FC = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [date, setDate] = useState<Dayjs>(dayjs());
  const [berth, setBerth] = useState<Berth>('all');
  const [asking, setAsking] = useState<DayCloseJob | null>(null);
  const [reason, setReason] = useState<string | undefined>();
  const [hoursLeft, setHoursLeft] = useState<number | null>(null);
  const [notes, setNotes] = useState('');

  const dateStr = date.format('YYYY-MM-DD');
  const queryKey = ['work-plans', 'day-close', dateStr, berth];
  const { data, isLoading, isError } = useQuery({
    queryKey,
    queryFn: () => workPlansApi.getDayClose(dateStr, berth === 'all' ? undefined : berth).then((r) => r.data.data),
  });

  const close = useMutation({
    mutationFn: (vars: { jobId: number; body: Parameters<typeof workPlansApi.closeDayJob>[1] }) =>
      workPlansApi.closeDayJob(vars.jobId, vars.body),
    onSuccess: () => {
      message.success(t('day_close.saved'));
      setAsking(null);
      queryClient.invalidateQueries({ queryKey: ['work-plans', 'day-close'] });
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.message || err?.response?.data?.error || t('day_close.failed'));
    },
  });

  const openNotDone = (job: DayCloseJob) => {
    setAsking(job);
    setReason(undefined);
    setHoursLeft(job.estimated_hours ?? null);
    setNotes('');
  };

  const jobs = data?.jobs || [];
  const counts = data?.counts || {};

  return (
    <div style={{ maxWidth: 860, margin: '0 auto', padding: 12 }}>
      <Title level={4} style={{ marginBottom: 4 }}>{t('day_close.title')}</Title>
      <Text type="secondary">{t('day_close.subtitle')}</Text>

      <Space wrap style={{ margin: '12px 0' }}>
        <DatePicker value={date} allowClear={false} onChange={(value) => value && setDate(value)}
                    disabledDate={(d) => d.isAfter(dayjs(), 'day')} />
        <Segmented
          value={berth}
          onChange={(value) => setBerth(value as Berth)}
          options={[
            { value: 'all', label: t('day_close.all_berths') },
            { value: 'east', label: t('day_close.east') },
            { value: 'west', label: t('day_close.west') },
          ]}
        />
        {(['no_report', 'done', 'partly', 'not_done'] as DayCloseTruth[]).map((truth) =>
          counts[truth] ? (
            <Tag key={truth} color={TRUTH_COLOR[truth]} style={{ margin: 0 }}>
              {t(`day_close.truth_${truth}`)}: {counts[truth]}
            </Tag>
          ) : null)}
      </Space>

      {isLoading && <div style={{ textAlign: 'center', padding: 40 }}><Spin /></div>}
      {isError && <Alert type="error" showIcon message={t('day_close.load_failed')} />}
      {data && !data.available && <Alert type="info" showIcon message={t('day_close.no_week')} />}
      {data?.available && jobs.length === 0 && (
        <Empty description={t('day_close.nothing')} image={Empty.PRESENTED_IMAGE_SIMPLE} />
      )}

      {jobs.map((job) => (
        <Card key={job.job_id} size="small" style={{ marginBottom: 8 }} styles={{ body: { padding: 12 } }}>
          <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start', flexWrap: 'wrap' }}>
            <div style={{ flex: '1 1 260px', minWidth: 0 }}>
              <Space size={6} wrap>
                <Text strong>{job.machine || t('day_close.no_machine')}</Text>
                <Tag color={TRUTH_COLOR[job.truth]} style={{ margin: 0 }}>{t(`day_close.truth_${job.truth}`)}</Tag>
                {job.source === 'sap' && <Tag style={{ margin: 0 }}>{t('day_close.by_sap')}</Tag>}
                {job.source === 'worker' && <Tag style={{ margin: 0 }}>{t('day_close.timer_running')}</Tag>}
              </Space>
              <div style={{ fontSize: 13 }}>{job.description}</div>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {job.sap_order_number ? `#${job.sap_order_number} · ` : ''}
                {job.estimated_hours != null ? `${job.estimated_hours} ${t('day_close.h')} · ` : ''}
                {job.crew.length ? job.crew.join(', ') : t('day_close.no_crew')}
              </Text>
              {job.reason && job.reason !== 'still_running' && (
                <div style={{ fontSize: 12, color: '#cf1322' }}>
                  {t(`day_close.reason_${job.reason}`)}
                  {job.remaining_hours != null ? ` · ${t('day_close.hours_left', { hours: job.remaining_hours })}` : ''}
                </div>
              )}
            </div>
            {job.can_close && !data?.is_future && (
              <Space>
                <Button type="primary" icon={<CheckOutlined />} loading={close.isPending}
                        onClick={() => close.mutate({ jobId: job.job_id, body: { outcome: 'done' } })}>
                  {t('day_close.done')}
                </Button>
                <Button danger icon={<CloseOutlined />} onClick={() => openNotDone(job)}>
                  {t('day_close.not_done')}
                </Button>
              </Space>
            )}
          </div>
        </Card>
      ))}

      <Modal
        open={!!asking}
        title={t('day_close.why_title', { machine: asking?.machine || '' })}
        okText={t('day_close.save')}
        cancelText={t('common.cancel', 'Cancel')}
        okButtonProps={{ disabled: !reason, loading: close.isPending }}
        onCancel={() => setAsking(null)}
        onOk={() => asking && reason && close.mutate({
          jobId: asking.job_id,
          body: { outcome: 'not_done', reason, remaining_hours: hoursLeft, notes: notes.normalize('NFC').trim() || undefined },
        })}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <Select
            value={reason}
            onChange={setReason}
            placeholder={t('day_close.pick_reason')}
            options={(data?.reasons || []).map((r) => ({ value: r, label: t(`day_close.reason_${r}`) }))}
          />
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>{t('day_close.hours_left_label')}</Text>
            <InputNumber min={0} max={99} step={0.5} value={hoursLeft} onChange={setHoursLeft} style={{ width: '100%' }} />
          </div>
          <Input.TextArea rows={2} maxLength={500} value={notes} onChange={(e) => setNotes(e.target.value)}
                          placeholder={t('day_close.notes')} />
        </div>
      </Modal>
    </div>
  );
};

export default DayClosePage;
