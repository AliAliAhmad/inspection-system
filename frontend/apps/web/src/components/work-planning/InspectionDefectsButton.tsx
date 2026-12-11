import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { SearchOutlined } from '@ant-design/icons';
import { RailButton, useRail } from './BoardRail';
import { Badge, Button, List, Modal, Tag, Typography } from 'antd';
import { workPlansApi } from '@inspection/shared';

const { Text } = Typography;
const SEV: Record<string, string> = { critical: 'red', high: 'volcano', medium: 'gold', low: 'default' };

/**
 * Inspections C (Ali, 2026-12-04): "N new defects from yesterday's inspections"
 * in the berth bar, so findings get planned fast. They already sit in the
 * pool's Defect tab; this makes them impossible to miss. Planners only.
 */
export const InspectionDefectsButton: React.FC = () => {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const { data, isError } = useQuery({
    queryKey: ['inspection-defects-new'],
    queryFn: () => workPlansApi.getNewInspectionDefects().then((r) => r.data),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });
  const rows = data?.data || [];
  const rail = useRail();
  if (isError || rows.length === 0) return null;
  return (
    <>
      {rail ? (
        <RailButton icon={<SearchOutlined />} label={t('board_rail.defects')} count={rows.length} tone="amber"
          onClick={() => setOpen(true)} />
      ) : (
      <Badge count={rows.length} size="small" offset={[-4, 2]}>
        <Button size="small" onClick={() => setOpen(true)}>🔍 {t('insp_more.new_defects')}</Button>
      </Badge>
      )}
      <Modal open={open} onCancel={() => setOpen(false)} footer={null} width={520}
        title={t('insp_more.new_defects_title', { count: rows.length })}>
        <Text type="secondary" style={{ fontSize: 12 }}>{t('insp_more.new_defects_help')}</Text>
        <List size="small" dataSource={rows} renderItem={(d) => (
          <List.Item>
            <List.Item.Meta
              title={<>{d.equipment_name || '—'} <Tag color={SEV[d.severity] || 'default'}>{d.severity}</Tag></>}
              description={d.description} />
          </List.Item>
        )} />
      </Modal>
    </>
  );
};

export default InspectionDefectsButton;
