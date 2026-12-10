import React from 'react';
import { Modal, Segmented, Tag, Tooltip, message } from 'antd';
import { RobotOutlined, UserOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi } from '@inspection/shared';
import { planModeView, type PlanMode } from '../../utils/plan-mode';

export const PLAN_AGENT_SETTINGS_KEY = ['work-plans', 'agent-settings'];

/** The standing Manual / AI setting, shared by the switch and the board. */
export function usePlanAgentSettings() {
  return useQuery({
    queryKey: PLAN_AGENT_SETTINGS_KEY,
    queryFn: () => workPlansApi.getAgentSettings().then((r) => r.data.data),
    staleTime: 60000,
    refetchOnWindowFocus: false,
  });
}

/**
 * Manual | AI (Ali, 2026-12-10: "a button that i make manul or ai"). A standing
 * switch, not a per-week one. Only an admin may flip it — the server decides
 * and its reason is shown as it is. Going to AI asks first, because from then
 * on a machine plans, publishes and moves the week by itself.
 */
export const PlanModeToggle: React.FC = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { data: settings } = usePlanAgentSettings();
  const view = planModeView(settings);

  const mutation = useMutation({
    mutationFn: (mode: PlanMode) => workPlansApi.setAgentMode(mode).then((r) => r.data.data),
    onSuccess: (data) => {
      queryClient.setQueryData(PLAN_AGENT_SETTINGS_KEY, data);
      message.success(t(data.mode === 'ai' ? 'plan_agent.now_ai' : 'plan_agent.now_manual'));
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.message || err?.response?.data?.error || t('plan_agent.switch_failed'));
    },
  });

  const choose = (mode: PlanMode) => {
    if (mode === view.value) return;
    if (mode === 'manual') { mutation.mutate('manual'); return; }
    Modal.confirm({
      title: t('plan_agent.confirm_title'),
      content: t('plan_agent.confirm_body'),
      okText: t('plan_agent.confirm_ok'),
      cancelText: t('common.cancel', 'Cancel'),
      onOk: () => mutation.mutate('ai'),
    });
  };

  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
      <Tooltip title={view.serverOff ? t('plan_agent.server_off') : t('plan_agent.tooltip')}>
        <Segmented
          size="small"
          value={view.value}
          disabled={mutation.isPending || !settings}
          onChange={(val) => choose(val as PlanMode)}
          options={[
            { value: 'manual', label: <span><UserOutlined /> {t('plan_agent.manual')}</span> },
            { value: 'ai', disabled: view.serverOff && view.value !== 'ai',
              label: <span><RobotOutlined /> {t('plan_agent.ai')}</span> },
          ]}
        />
      </Tooltip>
      {view.aiRunning && <Tag color="purple" style={{ margin: 0 }}>{t('plan_agent.banner')}</Tag>}
      {view.overruled && <Tag color="red" style={{ margin: 0 }}>{t('plan_agent.overruled')}</Tag>}
    </span>
  );
};

export default PlanModeToggle;
