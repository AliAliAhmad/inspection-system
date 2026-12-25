import React, { useState } from 'react';
import { Button, Drawer, Empty, Popconfirm, Space, Tag, Typography, message } from 'antd';
import { RobotOutlined, UndoOutlined, ThunderboltOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi, type PlanAgentRun } from '@inspection/shared';
import { shortBaghdadTime } from '../../utils/pool-freshness';
import { FleetRulesPanel } from './FleetRulesPanel';
import { AiOrderPanel } from './AiOrderPanel';

const { Text } = Typography;

const STATUS_COLOR: Record<PlanAgentRun['status'], string> = {
  running: 'processing', done: 'green', failed: 'red', undone: 'default', skipped: 'gold',
};

/**
 * The AI planner's panel (Ali, 2026-12-10): plan the week on screen now, read
 * what the agent did and why, and undo its newest run. Shown only while the
 * board is on AI. Changing anything here is for admins — the server decides
 * and its reason is shown as it is.
 */
export const AgentRunsButton: React.FC<{ planId?: number; weekStart: string }> = ({ planId, weekStart }) => {
  const { t, i18n } = useTranslation();
  const rtl = i18n.language === 'ar';
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [waiting, setWaiting] = useState(false);

  const { data: runs } = useQuery({
    queryKey: ['work-plans', 'agent-runs', planId],
    queryFn: () => workPlansApi.getAgentRuns(planId!).then((r) => r.data.data),
    enabled: !!planId && (open || waiting),
    // While the agent works, look again every few seconds.
    refetchInterval: (query) => {
      const busy = waiting || (query.state.data || []).some((r) => r.status === 'running');
      return busy ? 3000 : false;
    },
  });

  React.useEffect(() => {
    if (!waiting || !runs?.length) return;
    if (runs[0].status !== 'running') {
      setWaiting(false);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    }
  }, [runs, waiting, queryClient]);

  const fail = (err: any) =>
    message.error(err?.response?.data?.message || err?.response?.data?.error || t('plan_agent.action_failed'));

  const runNow = useMutation({
    mutationFn: () => workPlansApi.runAgentNow(weekStart).then((r) => r.data.data),
    onSuccess: () => {
      setWaiting(true);
      message.info(t('plan_agent.run_started'));
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: fail,
  });

  const undo = useMutation({
    mutationFn: (runId: number) => workPlansApi.undoAgentRun(runId).then((r) => r.data.data),
    onSuccess: (data) => {
      message.success(t('plan_agent.undone', { count: data.removed }));
      if (data.kept_started.length) {
        message.warning(t('plan_agent.kept_started', { count: data.kept_started.length }));
      }
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: fail,
  });

  const newestDone = (runs || []).find((r) => r.status === 'done');

  return (
    <>
      <Button size="small" icon={<RobotOutlined />} onClick={() => setOpen(true)}>
        {t('plan_agent.panel')}
      </Button>
      <Drawer title={t('plan_agent.panel_title')} open={open} onClose={() => setOpen(false)} width={460}>
        <Popconfirm
          title={t('plan_agent.run_confirm')}
          okText={t('plan_agent.run_now')}
          cancelText={t('common.cancel', 'Cancel')}
          onConfirm={() => runNow.mutate()}
        >
          <Button type="primary" icon={<ThunderboltOutlined />} loading={runNow.isPending || waiting} block>
            {t('plan_agent.run_now')}
          </Button>
        </Popconfirm>

        <div style={{ marginTop: 16 }}>
          {!runs?.length ? (
            <Empty description={t('plan_agent.no_runs')} image={Empty.PRESENTED_IMAGE_SIMPLE} />
          ) : runs.map((run) => (
            <div key={run.id} style={{ borderBottom: '1px solid #f0f0f0', padding: '10px 0' }}>
              <Space size={6} wrap>
                <Tag color={STATUS_COLOR[run.status]} style={{ margin: 0 }}>{t(`plan_agent.status_${run.status}`)}</Tag>
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {t(`plan_agent.kind_${run.kind}`)} · {shortBaghdadTime(run.started_at, rtl)}
                </Text>
              </Space>
              {run.report && (
                <div style={{ whiteSpace: 'pre-line', marginTop: 6, fontSize: 13 }}>{run.report}</div>
              )}
              {newestDone?.id === run.id && (
                <Popconfirm
                  title={t('plan_agent.undo_confirm')}
                  okText={t('plan_agent.undo')}
                  cancelText={t('common.cancel', 'Cancel')}
                  onConfirm={() => undo.mutate(run.id)}
                >
                  <Button size="small" danger icon={<UndoOutlined />} loading={undo.isPending} style={{ marginTop: 8 }}>
                    {t('plan_agent.undo')}
                  </Button>
                </Popconfirm>
              )}
            </div>
          ))}
        </div>
        <AiOrderPanel />
        <FleetRulesPanel />
      </Drawer>
    </>
  );
};

export default AgentRunsButton;
