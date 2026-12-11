/**
 * 👁 This week's supervisors (Ali, 2026-12-04): "one supervisor per berth for day,
 * the night is one for both, and it is changeable, and the supervisors are the
 * engineers". Set per week; a new week starts with last week's three (server).
 * Generate and Auto crew give every job without a supervisor the one for its berth.
 */
import React from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Popover, Select, Space, Typography, message } from 'antd';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { workPlansApi } from '@inspection/shared';
import { shortName } from '../../utils/short-name';

type Slot = 'east' | 'west' | 'night';

interface Props {
  planId: number;
  /** Engineers and admins the planner may choose from. */
  people: { id: number; full_name: string; role: string }[];
  /** A different thing to click (the berth cards' engineers, 2026-12-12). Same popover. */
  trigger?: React.ReactNode;
}

const WeekSupervisorsButton: React.FC<Props> = ({ planId, people, trigger }) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const key = ['week-supervisors', planId];
  const { data } = useQuery({
    queryKey: key,
    queryFn: () => workPlansApi.getWeekSupervisors(planId).then((r) => r.data.supervisors),
  });
  const save = useMutation({
    mutationFn: (body: Partial<Record<Slot, number | null>>) =>
      workPlansApi.setWeekSupervisors(planId, body).then((r) => r.data.supervisors),
    onSuccess: (sup) => queryClient.setQueryData(key, sup),
    onError: (err: any) => message.error(err?.response?.data?.message || t('week_supervisors.save_failed')),
  });

  const options = people
    .filter((p) => p.role === 'engineer' || p.role === 'admin')
    .map((p) => ({ value: p.id, label: p.full_name }));

  const label = (slot: Slot) => (data?.[slot] ? shortName(data[slot]!.name) : '—');

  const content = (
    <Space direction="vertical" size={8} style={{ width: 260 }}>
      {(['east', 'west', 'night'] as Slot[]).map((slot) => (
        <div key={slot}>
          <Typography.Text type="secondary" style={{ fontSize: 11 }}>
            {t(`week_supervisors.${slot}`)}
          </Typography.Text>
          <Select
            allowClear
            showSearch
            optionFilterProp="label"
            style={{ width: '100%' }}
            placeholder={t('week_supervisors.none')}
            value={data?.[slot]?.id}
            options={options}
            loading={save.isPending}
            onChange={(value) => save.mutate({ [slot]: value ?? null })}
          />
        </div>
      ))}
      <Typography.Text type="secondary" style={{ fontSize: 10 }}>
        {t('week_supervisors.hint')}
      </Typography.Text>
    </Space>
  );

  return (
    <Popover trigger="click" placement="bottom" title={t('week_supervisors.title')} content={content}>
      {trigger ?? (
      <Button size="small" style={{ fontSize: 11, color: '#722ed1', borderColor: '#d3adf7' }}>
        👁 {t('week_supervisors.east_short')}: {label('east')} · {t('week_supervisors.west_short')}: {label('west')}
      </Button>
      )}
    </Popover>
  );
};

export default WeekSupervisorsButton;
