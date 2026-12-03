import React from 'react';
import { Button, List, Modal, Tag, Typography } from 'antd';
import { useTranslation } from 'react-i18next';
import type { GenerationSummary } from '@inspection/shared';

const { Text } = Typography;

/**
 * What Generate could NOT do (Ali, 2026-12-04 — Generation idea A).
 * Two lists the server now sends with the result: jobs placed with no crew
 * (and why), and work that found no day and stays in the pool.
 */
const Headline: React.FC<{ summary: GenerationSummary }> = ({ summary }) => {
  const { t } = useTranslation();
  const crewless = summary.jobs_without_worker ?? summary.crewless_jobs?.length ?? 0;
  const parts: string[] = [];
  if (crewless > 0) parts.push(t('generation_gaps.headline_crewless', { count: crewless }));
  if (summary.unscheduled > 0) parts.push(t('generation_gaps.headline_unscheduled', { count: summary.unscheduled }));
  return <>{parts.join(' · ')} — {t('generation_gaps.see_list')}</>;
};

interface Props {
  open: boolean;
  summary: GenerationSummary;
  onClose: () => void;
  onOpenJob?: (jobId: number) => void;
}

const GenerationGapsModal: React.FC<Props> & { Headline: typeof Headline } = ({ open, summary, onClose, onOpenJob }) => {
  const { t } = useTranslation();
  const crewless = summary.crewless_jobs ?? [];
  const unscheduled = summary.unscheduled_items ?? [];
  const where = (date: string | null, berth: string | null) =>
    [date, berth ? t(`generation_gaps.berth_${berth}`, berth) : null].filter(Boolean).join(' · ');

  return (
    <Modal open={open} onCancel={onClose} footer={null} title={t('generation_gaps.title')} width={560}>
      {crewless.length > 0 && (
        <>
          <Text strong>{t('generation_gaps.crewless_title', { count: crewless.length })}</Text>
          <List size="small" dataSource={crewless} style={{ marginBottom: 16 }}
            renderItem={(j) => (
              <List.Item actions={onOpenJob ? [
                <Button key="fix" size="small" type="primary" onClick={() => onOpenJob(j.job_id)}>
                  {t('generation_gaps.fix')}
                </Button>] : []}>
                <List.Item.Meta
                  title={<>{j.equipment_name || '—'} <Text type="secondary" style={{ fontSize: 12 }}>{where(j.date, j.berth)}</Text></>}
                  description={<>
                    <Tag color="volcano">{t(`generation_gaps.reason_${j.reason}`)}</Tag>
                    <Text type="secondary" style={{ fontSize: 12 }}>{j.description}</Text>
                  </>}
                />
              </List.Item>
            )} />
        </>
      )}
      {unscheduled.length > 0 && (
        <>
          <Text strong>{t('generation_gaps.unscheduled_title', { count: unscheduled.length })}</Text>
          <List size="small" dataSource={unscheduled}
            renderItem={(u) => (
              <List.Item>
                <List.Item.Meta
                  title={<>{u.equipment_name || '—'} {u.order_number && (
                    <Text copyable={{ text: u.order_number }} type="secondary" style={{ fontSize: 12 }}>#{u.order_number}</Text>)}</>}
                  description={<>
                    <Tag color="gold">{t(`generation_gaps.reason_${u.reason || 'week_full'}`)}</Tag>
                    <Text type="secondary" style={{ fontSize: 12 }}>{u.estimated_hours} h · {u.description}</Text>
                  </>}
                />
              </List.Item>
            )} />
        </>
      )}
      {crewless.length === 0 && unscheduled.length === 0 && (
        <Text type="secondary">{t('generation_gaps.nothing')}</Text>
      )}
    </Modal>
  );
};
GenerationGapsModal.Headline = Headline;

export default GenerationGapsModal;
