import React, { useEffect, useState } from 'react';
import { Button, Checkbox, Space, Tag, Typography, message } from 'antd';
import { ArrowDownOutlined, ArrowUpOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi, type PlanAgentProvider, type PlanAgentProviderName } from '@inspection/shared';
import { PLAN_AGENT_SETTINGS_KEY } from './PlanModeToggle';

const { Text } = Typography;

type Row = { name: PlanAgentProviderName; on: boolean };

/** The stored order first (switched on), then every other AI (switched off). */
export function rowsFrom(order: PlanAgentProviderName[], all: PlanAgentProvider[]): Row[] {
  const rows: Row[] = order.map((name) => ({ name, on: true }));
  for (const p of all) if (!order.includes(p.name)) rows.push({ name: p.name, on: false });
  return rows;
}

/**
 * AI order (Ali, 2026-12-12: "ollama cloud models, gpt, gemini, claude"; he
 * chose to set the order himself). Which AIs the planner may use, first to
 * last. The server keeps the keys; this only shows whether each one is set.
 * Saving is for admins — the server decides and its reason is shown.
 */
export const AiOrderPanel: React.FC = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: PLAN_AGENT_SETTINGS_KEY,
    queryFn: () => workPlansApi.getAgentSettings().then((r) => r.data.data),
  });
  const providers = data?.providers || [];
  const [rows, setRows] = useState<Row[]>([]);

  // Seed only when the SERVER's order changes, so a refetch (window focus)
  // never wipes an order that is being edited and not saved yet.
  const serverOrder = (data?.provider_order || []).join(',');
  const hasProviders = !!data?.providers;
  useEffect(() => {
    if (data?.providers) setRows(rowsFrom(data.provider_order || [], data.providers));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serverOrder, hasProviders]);

  const save = useMutation({
    mutationFn: (order: PlanAgentProviderName[]) => workPlansApi.setAgentProviders(order),
    onSuccess: (res) => {
      message.success(t('ai_order.saved'));
      queryClient.setQueryData(PLAN_AGENT_SETTINGS_KEY, res.data.data);
    },
    onError: (err: any) =>
      message.error(err?.response?.data?.message || err?.response?.data?.error || t('ai_order.failed')),
  });

  if (!providers.length) return null;

  const move = (index: number, by: number) => {
    const next = [...rows];
    const [row] = next.splice(index, 1);
    next.splice(index + by, 0, row);
    setRows(next);
  };
  const toggle = (index: number) =>
    setRows(rows.map((r, i) => (i === index ? { ...r, on: !r.on } : r)));
  const chosen = rows.filter((r) => r.on).map((r) => r.name);

  return (
    <div style={{ marginTop: 24 }}>
      <Text strong>{t('ai_order.title')}</Text>
      <div><Text type="secondary" style={{ fontSize: 12 }}>{t('ai_order.help')}</Text></div>
      <ol style={{ listStyle: 'none', padding: 0, margin: '8px 0 0' }}>
        {rows.map((row, index) => {
          const info = providers.find((p) => p.name === row.name);
          const missing = !info?.ready;
          return (
            <li key={row.name} style={{
              display: 'flex', alignItems: 'center', gap: 8, padding: '6px 0',
              borderBottom: '1px solid #f0f0f0', opacity: row.on ? 1 : 0.55,
            }}>
              <Checkbox checked={row.on} onChange={() => toggle(index)} aria-label={`${t('ai_order.use')} ${info?.label}`} />
              <span style={{ fontWeight: 600, minWidth: 92 }}>{info?.label || row.name}</span>
              <span dir="ltr" style={{ fontSize: 11, color: '#475467', flex: 1, minWidth: 0,
                overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {info?.model || '—'}
              </span>
              <Tag color={missing ? 'default' : 'green'} style={{ marginInlineEnd: 0 }}>
                {!missing ? t('ai_order.ready') : row.name === 'ollama' && !info?.model
                  ? t('ai_order.no_model') : t('ai_order.no_key')}
              </Tag>
              <Space size={2}>
                <Button size="small" type="text" icon={<ArrowUpOutlined />} aria-label={t('ai_order.up')}
                  disabled={index === 0} onClick={() => move(index, -1)} />
                <Button size="small" type="text" icon={<ArrowDownOutlined />} aria-label={t('ai_order.down')}
                  disabled={index === rows.length - 1} onClick={() => move(index, 1)} />
              </Space>
            </li>
          );
        })}
      </ol>
      <Button size="small" type="primary" style={{ marginTop: 8 }} loading={save.isPending}
        disabled={!chosen.length} title={!chosen.length ? t('ai_order.need_one') : undefined}
        onClick={() => save.mutate(chosen)}>
        {t('ai_order.save')}
      </Button>
    </div>
  );
};

export default AiOrderPanel;
