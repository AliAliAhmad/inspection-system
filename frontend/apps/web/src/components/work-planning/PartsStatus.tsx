/**
 * 📦 Parts on the job pool (Pool A, Ali 2026-12-04). One request for the whole
 * board. Shown only: nothing is held because of it. Grey when the parts files
 * are more than 3 days old, so nobody plans around old news.
 */
import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { Tooltip } from 'antd';
import dayjs from 'dayjs';
import { partsStatusApi, type PartsStatus } from '@inspection/shared';

export function usePartsStatus() {
  return useQuery({
    queryKey: ['parts-status'],
    queryFn: () => partsStatusApi.get().then((r) => r.data.data as PartsStatus),
    staleTime: 10 * 60 * 1000,
    retry: false,
  });
}

/** 'waiting' | 'check' | null for one order. */
export function partsState(data: PartsStatus | undefined, orderNumber?: string | null) {
  if (!data?.available || !orderNumber) return null;
  const s = data.by_order[String(orderNumber)]?.status;
  return s === 'waiting' || s === 'check' ? s : null;
}

export const PartsTag: React.FC<{ orderNumber?: string | null }> = ({ orderNumber }) => {
  const { t } = useTranslation();
  const { data } = usePartsStatus();
  const state = partsState(data, orderNumber);
  if (!state || !data) return null;
  const order = data.by_order[String(orderNumber)];
  const refs = order.parts.filter((p) => p.state === 'requested' || p.state === 'ordered' || p.state === 'unknown')
    .map((p) => (p.po ? `PO ${p.po}` : `PR ${p.pr}`)).join(', ');
  const asOf = data.oldest_file_at ? dayjs(data.oldest_file_at).format('D MMM') : '—';
  const bg = data.stale ? '#bfbfbf' : state === 'waiting' ? '#d46b08' : '#8c8c8c';
  return (
    <Tooltip title={t(state === 'waiting' ? 'parts_tag.waiting_tip' : 'parts_tag.check_tip', { refs: refs || '—', date: asOf })
      + (data.stale ? ` — ${t('parts_tag.stale', { date: asOf })}` : '')}>
      <span style={{ fontSize: 9, fontWeight: 800, color: '#fff', background: bg,
        padding: '0 5px', borderRadius: 8, whiteSpace: 'nowrap', flexShrink: 0 }}>
        📦 {t(state === 'waiting' ? 'parts_tag.waiting' : 'parts_tag.check')} · {asOf}
      </span>
    </Tooltip>
  );
};
