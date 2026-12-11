import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { MedicineBoxOutlined } from '@ant-design/icons';
import { RailButton, useRail } from './BoardRail';
import { Button, Empty, List, Modal, Typography } from 'antd';
import { workPlansApi } from '@inspection/shared';

const { Text } = Typography;
type Row = { job_id: number; date: string; equipment_name: string | null; description: string };

/**
 * Admin B (Ali, 2026-12-04): "Check this week" — duplicate jobs, jobs on days
 * already over that nobody started, and jobs with nobody on them. Read-only;
 * each row opens the job so a person decides.
 */
export const WeekHealthButton: React.FC<{ planId: number; onOpenJob: (jobId: number) => void }> = ({ planId, onOpenJob }) => {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const rail = useRail();
  const [data, setData] = useState<{ duplicates: { order_number: string; jobs: Row[] }[];
    past_unstarted: Row[]; crewless: Row[] } | null>(null);

  const check = async () => {
    setOpen(true); setLoading(true);
    try { setData((await workPlansApi.getWeekHealth(planId)).data.data); } finally { setLoading(false); }
  };
  const rows = (title: string, items: Row[]) => items.length > 0 && (
    <>
      <Text strong>{title}</Text>
      <List size="small" dataSource={items} style={{ marginBottom: 12 }} renderItem={(r) => (
        <List.Item actions={[<Button key="o" size="small" onClick={() => { setOpen(false); onOpenJob(r.job_id); }}>
          {t('week_health.open')}</Button>]}>
          <Text style={{ fontSize: 12 }}>{r.date} · {r.equipment_name || '—'} · {r.description}</Text>
        </List.Item>
      )} />
    </>
  );
  const total = data ? data.duplicates.length + data.past_unstarted.length + data.crewless.length : 0;
  return (
    <>
      {rail
        ? <RailButton icon={<MedicineBoxOutlined />} label={t('board_rail.check')} onClick={check} />
        : <Button size="small" onClick={check}>🩺 {t('week_health.button')}</Button>}
      <Modal open={open} onCancel={() => setOpen(false)} footer={null} width={600}
        title={t('week_health.title')} confirmLoading={loading}>
        {data && total === 0 && <Empty description={t('week_health.all_good')} />}
        {data && rows(t('week_health.duplicates', { count: data.duplicates.length }),
          data.duplicates.flatMap((d) => d.jobs.map((j) => ({ ...j, description: `#${d.order_number} · ${j.description}` }))))}
        {data && rows(t('week_health.past_unstarted', { count: data.past_unstarted.length }), data.past_unstarted)}
        {data && rows(t('week_health.crewless', { count: data.crewless.length }), data.crewless)}
      </Modal>
    </>
  );
};

export default WeekHealthButton;
