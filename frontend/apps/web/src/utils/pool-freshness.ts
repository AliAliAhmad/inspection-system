import type { PoolFreshness, RosterFreshness } from '@inspection/shared';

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
 * Option B (2026-12-10): says when the Backlog IS the order list, and when the
 * 80% guard refused it.
 */
export function poolSourceLine(f: PoolFreshness | null | undefined, rtl = false): string | null {
  if (!f || !f.rebuilt_at) return null;
  const iw39 = shortBaghdadTime(f.iw39_file_at, rtl);
  if (f.backlog?.used) {
    const b = f.backlog;
    const backlog = shortBaghdadTime(b.backlog_file_at, rtl);
    let line: string;
    if (b.mode === 'source') {
      line = rtl
        ? `قائمة الأوامر من Backlog بتاريخ ${backlog} · آخر IW39 بتاريخ ${iw39}`
        : `Order list from Backlog ${backlog} · IW39 from ${iw39}`;
    } else {
      line = rtl
        ? `محدّث من Backlog بتاريخ ${backlog} · آخر IW39 بتاريخ ${iw39}`
        : `Updated from Backlog ${backlog} · IW39 from ${iw39}`;
    }
    if (b.iw49?.used) {
      const ops = shortBaghdadTime(b.iw49.file_at, rtl);
      line += rtl ? ` · العمليات من Backlog IW49 بتاريخ ${ops}` : ` · operations from Backlog IW49 ${ops}`;
    }
    if (b.warning && b.guard) {
      const { covered, pool_orders: pool } = b.guard;
      line += rtl
        ? ` · ⚠ Backlog فيه ${covered} من ${pool} أمر فقط، بقيت القائمة القديمة`
        : ` · ⚠ Backlog lists only ${covered} of ${pool} orders, old list kept`;
    }
    return line;
  }
  return rtl ? `من IW39 بتاريخ ${iw39}` : `From IW39 ${iw39}`;
}

/**
 * The grey line under the team pool header (Ali, 2027-01-01): when the courier's
 * roster last changed and which day it reaches; orange when it runs out within a week. `t` is i18next's, words in
 * roster_code.*. Null while the answer has not come.
 */
export function rosterSourceLine(
  r: RosterFreshness | null | undefined,
  t: (key: string, vars?: Record<string, string>) => string,
  rtl = false,
): { text: string; warn: boolean } | null {
  if (!r) return null;
  if (!r.available) return { text: t('roster_code.never'), warn: true };
  let text = t('roster_code.roster_from', { when: shortBaghdadTime(r.received_at, rtl) });
  if (r.covers_to) {
    const [y, m, d] = r.covers_to.split('-').map(Number);
    const day = new Intl.DateTimeFormat(rtl ? 'ar-IQ' : 'en-GB',
      { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, d)));
    text += ` · ${t('roster_code.covers_to', { day })}`;
  }
  if (r.ends_soon) text += ` · ${t('roster_code.ends_soon')}`;
  return { text, warn: r.ends_soon };
}
