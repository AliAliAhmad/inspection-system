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

/**
 * The green tags from mb51 (Ali, 2026-12-10, "build step 3"). 'issued' = the store
 * gave parts to this job; 'arrived' = every part is in (ME2L) and none given out
 * yet, so it can be planned. Waiting / check orders keep their own tag.
 */
export function partsBadge(data: PartsStatus | undefined, orderNumber?: string | null):
  { kind: 'issued' | 'arrived'; day: string | null; grey: boolean } | null {
  if (!data?.available || !orderNumber) return null;
  const key = String(orderNumber);
  const issued = data.issued_by_order?.[key];
  if (issued) return { kind: 'issued', day: issued, grey: !!data.mb51_stale };
  const order = data.by_order[key];
  if (order?.status !== 'clear' || order.parts.length === 0) return null;
  const days = order.parts.map((p) => p.arrived_on).filter((d): d is string => !!d).sort();
  return { kind: 'arrived', day: days.length ? days[days.length - 1] : null,
           grey: !!data.stale || (days.length > 0 && !!data.mb51_stale) };
}

export const PartsTag: React.FC<{ orderNumber?: string | null }> = ({ orderNumber }) => {
  const { t } = useTranslation();
  const { data } = usePartsStatus();
  const state = partsState(data, orderNumber);
  if (!state && data) {
    const badge = partsBadge(data, orderNumber);
    if (!badge) return null;
    const day = badge.day ? dayjs(badge.day).format('D MMM') : '';
    const issued = badge.kind === 'issued';
    const color = badge.grey ? '#8c8c8c' : '#389e0d';
    return (
      <Tooltip title={t(issued ? 'parts_tag.issued_tip' : 'parts_tag.arrived_tip', { date: day || '—' })
        + (badge.grey ? ` — ${t('parts_tag.stale', { date: day || '—' })}` : '')}>
        <span style={{ fontSize: 9, fontWeight: 800, whiteSpace: 'nowrap', flexShrink: 0,
          padding: '0 5px', borderRadius: 8, color: issued ? color : '#fff',
          background: issued ? 'transparent' : color, border: `1px solid ${color}` }}>
          📦 {t(issued ? 'parts_tag.issued' : 'parts_tag.arrived')}{day ? ` · ${day}` : ''}
        </span>
      </Tooltip>
    );
  }
  if (!state || !data) return null;
  const order = data.by_order[String(orderNumber)];
  const arrivedNote = order.parts.filter((p) => p.arrived_on && p.po)
    .map((p) => t('parts_tag.arrived_part', { po: p.po, date: dayjs(p.arrived_on!).format('D MMM') }))
    .join(', ');
  const refs = order.parts.filter((p) => p.state === 'requested' || p.state === 'ordered' || p.state === 'unknown')
    .map((p) => (p.po ? `PO ${p.po}` : `PR ${p.pr}`)).join(', ');
  const asOf = data.oldest_file_at ? dayjs(data.oldest_file_at).format('D MMM') : '—';
  const bg = data.stale ? '#bfbfbf' : state === 'waiting' ? '#d46b08' : '#8c8c8c';
  return (
    <Tooltip title={t(state === 'waiting' ? 'parts_tag.waiting_tip' : 'parts_tag.check_tip', { refs: refs || '—', date: asOf })
      + (arrivedNote ? ` · ${arrivedNote}` : '')
      + (data.stale ? ` — ${t('parts_tag.stale', { date: asOf })}` : '')}>
      <span style={{ fontSize: 9, fontWeight: 800, color: '#fff', background: bg,
        padding: '0 5px', borderRadius: 8, whiteSpace: 'nowrap', flexShrink: 0 }}>
        📦 {t(state === 'waiting' ? 'parts_tag.waiting' : 'parts_tag.check')} · {asOf}
      </span>
    </Tooltip>
  );
};
