import React, { useState } from 'react';
import { Button, InputNumber, Space, Table, Tag, Typography, message } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi, type FleetType } from '@inspection/shared';

const { Text } = Typography;

/**
 * Fleet rules (AI planner step 5, 2026-12-11): per machine type, the minimum
 * that must stay working and how important it is. Ali: "AI works them out" —
 * the AI proposes, he corrects here; once a person saves a row it is final for
 * the AI. Saving is for admins; the server decides and its reason is shown.
 */
export const FleetRulesPanel: React.FC = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [edits, setEdits] = useState<Record<string, { min?: number | null; rank?: number | null }>>({});

  const { data: rows, isLoading } = useQuery({
    queryKey: ['work-plans', 'agent-fleet'],
    queryFn: () => workPlansApi.getFleet().then((r) => r.data.data),
  });

  const save = useMutation({
    mutationFn: (vars: { type: string; min: number | null; rank: number | null }) =>
      workPlansApi.setFleetRule(vars.type, { min_available: vars.min, importance_rank: vars.rank }),
    onSuccess: (_data, vars) => {
      message.success(t('fleet_rules.saved', { type: vars.type }));
      setEdits((e) => { const next = { ...e }; delete next[vars.type]; return next; });
      queryClient.invalidateQueries({ queryKey: ['work-plans', 'agent-fleet'] });
    },
    onError: (err: any) =>
      message.error(err?.response?.data?.message || err?.response?.data?.error || t('fleet_rules.failed')),
  });

  const value = (row: FleetType, field: 'min' | 'rank') => {
    const edit = edits[row.equipment_type];
    if (edit && field in edit) return edit[field] ?? null;
    return field === 'min' ? row.rule?.min_available ?? null : row.rule?.importance_rank ?? null;
  };

  return (
    <div style={{ marginTop: 24 }}>
      <Text strong>{t('fleet_rules.title')}</Text>
      <div><Text type="secondary" style={{ fontSize: 12 }}>{t('fleet_rules.help')}</Text></div>
      <Table<FleetType>
        size="small"
        style={{ marginTop: 8 }}
        loading={isLoading}
        rowKey="equipment_type"
        pagination={false}
        dataSource={rows || []}
        locale={{ emptyText: t('fleet_rules.empty') }}
        columns={[
          { title: t('fleet_rules.type'), dataIndex: 'equipment_type', width: 70 },
          {
            title: t('fleet_rules.fleet'),
            render: (_, row) => (
              <span dir="ltr">
                {row.total}{row.down_now != null ? ` · ${t('fleet_rules.down', { count: row.down_now })}` : ''}{row.unknown ? ` · ${t('fleet_rules.unknown', { count: row.unknown })}` : ''}
              </span>
            ),
          },
          {
            title: t('fleet_rules.minimum'),
            render: (_, row) => (
              <InputNumber size="small" min={0} max={row.total} style={{ width: 64 }} value={value(row, 'min')}
                onChange={(v) => setEdits((e) => ({ ...e, [row.equipment_type]: { ...e[row.equipment_type], min: v } }))} />
            ),
          },
          {
            title: t('fleet_rules.rank'),
            render: (_, row) => (
              <InputNumber size="small" min={1} max={99} style={{ width: 56 }} value={value(row, 'rank')}
                onChange={(v) => setEdits((e) => ({ ...e, [row.equipment_type]: { ...e[row.equipment_type], rank: v } }))} />
            ),
          },
          {
            title: '',
            render: (_, row) => (
              <Space size={4}>
                {row.rule && (
                  <Tag color={row.rule.source === 'human' ? 'blue' : 'purple'} style={{ margin: 0 }}
                       title={row.rule.note || undefined}>
                    {t(row.rule.source === 'human' ? 'fleet_rules.by_person' : 'fleet_rules.by_ai')}
                  </Tag>
                )}
                {edits[row.equipment_type] && (
                  <Button size="small" type="primary" loading={save.isPending}
                    onClick={() => save.mutate({ type: row.equipment_type, min: value(row, 'min'), rank: value(row, 'rank') })}>
                    {t('fleet_rules.save')}
                  </Button>
                )}
              </Space>
            ),
          },
        ]}
      />
    </div>
  );
};

export default FleetRulesPanel;
