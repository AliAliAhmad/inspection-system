import type { PoolFreshness } from '@inspection/shared';

/** The server stores UTC without a zone suffix; show it in Baghdad time. */
export function shortBaghdadTime(iso: string | null | undefined, rtl = false): string {
  if (!iso) return '?';
  const hasZone = /[zZ]|[+-]\d\d:?\d\d$/.test(iso);
  const date = new Date(hasZone ? iso : `${iso}Z`);
  if (Number.isNaN(date.getTime())) return '?';
  return new Intl.DateTimeFormat(rtl ? 'ar-IQ' : 'en-GB', {
    timeZone: 'Asia/Baghdad', day: 'numeric', month: 'short',
    hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date);
}

/**
 * The grey line under the pool header (Ali, 2026-12-01): which SAP file the
 * pool is running on. Null when there is nothing to say (never rebuilt).
 */
export function poolSourceLine(f: PoolFreshness | null | undefined, rtl = false): string | null {
  if (!f || !f.rebuilt_at) return null;
  const iw39 = shortBaghdadTime(f.iw39_file_at, rtl);
  if (f.backlog?.used) {
    const backlog = shortBaghdadTime(f.backlog.backlog_file_at, rtl);
    return rtl
      ? `محدّث من Backlog بتاريخ ${backlog} · آخر IW39 بتاريخ ${iw39}`
      : `Updated from Backlog ${backlog} · IW39 from ${iw39}`;
  }
  return rtl ? `من IW39 بتاريخ ${iw39}` : `From IW39 ${iw39}`;
}
