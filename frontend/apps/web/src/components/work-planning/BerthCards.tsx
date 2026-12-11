import React, { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { workPlansApi, type DayGaugeRow } from '@inspection/shared';
import WeekSupervisorsButton from './WeekSupervisorsButton';
import { berthSummary, type BerthDayInput } from '../../utils/berth-cards';
import { shortName } from '../../utils/short-name';

type Berth = 'east' | 'west';

const LEVEL_COLOR = { room: '#12b76a', full: '#f79009', over: '#d92d20' } as const;
const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();

/**
 * East and West as two live cards (Ali, 2026-12-12, header "B + C"; "for the
 * hall banners i do use the engineers"). Each card: its jobs + hours, the jobs
 * with no crew, a small bar per day for the crews' load (from the day gauges;
 * hidden when there are no team rules), and the week's engineers — day for that
 * berth, and the night one. Tapping the card switches berth (it replaces the
 * East/West toggle); tapping the engineers opens the same picker as before.
 */
export const BerthCards: React.FC<{
  planId?: number;
  berth: string;
  onSelect: (b: Berth) => void;
  days: BerthDayInput[];
  gauges?: Record<string, { east?: DayGaugeRow[]; west?: DayGaugeRow[] }> | null;
  people: { id: number; full_name: string; role: string }[];
}> = ({ planId, berth, onSelect, days, gauges, people }) => {
  const { t } = useTranslation();
  // Same key as WeekSupervisorsButton: one request, shared.
  const { data: sup } = useQuery({
    queryKey: ['week-supervisors', planId],
    queryFn: () => workPlansApi.getWeekSupervisors(planId!).then((r) => r.data.supervisors),
    enabled: !!planId,
  });
  const summary = useMemo(() => ({
    east: berthSummary(days, 'east', gauges),
    west: berthSummary(days, 'west', gauges),
  }), [days, gauges]);

  const who = (slot: 'east' | 'west' | 'night', tone: string, caption: string) => {
    const name = sup?.[slot]?.name;
    return (
      <span style={{ display: 'flex', alignItems: 'center', gap: 6, whiteSpace: 'nowrap', fontSize: 12, lineHeight: '14px' }}>
        <span aria-hidden="true" style={{
          width: 22, height: 22, borderRadius: 11, background: name ? tone : '#d0d5dd', color: '#fff',
          fontSize: 9, fontWeight: 700, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
        }}>{name ? initials(name) : '?'}</span>
        <span style={{ fontWeight: 600, color: name ? '#101828' : '#667085' }}>{name ? shortName(name) : '—'}</span>
        <span style={{ fontSize: 10, color: '#475467' }}>{caption}</span>
      </span>
    );
  };

  const card = (b: Berth) => {
    const s = summary[b];
    const on = berth === b;
    return (
      <div key={b} style={{
        flex: '1 1 0', minWidth: 0, display: 'flex', alignItems: 'stretch', borderRadius: 12,
        border: on ? '2px solid #1677ff' : '1px solid #eaecf0',
        background: on ? 'linear-gradient(180deg,#f0f7ff,#fff)' : '#fff',
        boxShadow: on ? '0 4px 12px rgba(22,119,255,.15)' : 'none', overflow: 'hidden',
      }}>
        <button type="button" aria-pressed={on} onClick={() => onSelect(b)}
          aria-label={`${t(`berth_cards.${b}`)}: ${t('berth_cards.jobs_hours', { jobs: s.jobs, hours: s.hours })}`}
          style={{
            flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', gap: 12, padding: '6px 12px',
            border: 0, background: 'transparent', cursor: 'pointer', font: 'inherit', color: 'inherit', textAlign: 'start',
          }}>
          <span style={{ display: 'flex', flexDirection: 'column', gap: 1, flexShrink: 0 }}>
            <span style={{ fontSize: 10, fontWeight: 800, letterSpacing: '.08em', color: on ? '#1677ff' : '#475467' }}>
              {t(`berth_cards.${b}`)}
            </span>
            <span style={{ fontSize: 17, fontWeight: 800, whiteSpace: 'nowrap', lineHeight: '20px' }}>
              {s.jobs} <small style={{ fontSize: 12, fontWeight: 600, color: '#475467' }}>
                {t('berth_cards.jobs_hours_short', { hours: s.hours })}
              </small>
            </span>
            {/* Under the numbers, not at the far end: at 1024 px the far end sits under the engineers. */}
            {s.noCrew > 0 && (
              <span style={{ fontSize: 11, fontWeight: 700, color: '#b42318', whiteSpace: 'nowrap', lineHeight: '13px' }}>
                {t('berth_cards.no_crew', { count: s.noCrew })}
              </span>
            )}
          </span>
          {s.bars && (
            <span title={t('berth_cards.load')} style={{ display: 'flex', alignItems: 'flex-end', gap: 3, height: 28, flexShrink: 0 }}>
              {s.bars.map((bar) => (
                <span key={bar.date} style={{
                  width: 7, borderRadius: 2, background: LEVEL_COLOR[bar.level],
                  height: `${Math.max(3, Math.round((bar.percent / 100) * 24))}px`,
                }} />
              ))}
            </span>
          )}
        </button>
        {planId && (
          <WeekSupervisorsButton planId={planId} people={people} trigger={
            <button type="button" aria-label={t('berth_cards.change_engineers')} style={{
              display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 3, padding: '4px 12px',
              border: 0, borderInlineStart: '1px solid #eaecf0', background: 'transparent', cursor: 'pointer',
              font: 'inherit', flexShrink: 0,
            }}>
              {who(b, b === 'east' ? '#1677ff' : '#087443', t('berth_cards.day'))}
              {who('night', '#344054', t('berth_cards.night'))}
            </button>
          } />
        )}
      </div>
    );
  };

  return (
    <div role="group" aria-label={t('berth_cards.label')}
      style={{ display: 'flex', gap: 10, padding: '6px 12px 8px', flexShrink: 0, borderBottom: '1px solid #f0f0f0', background: '#fff' }}>
      {card('east')}
      {card('west')}
    </div>
  );
};

export default BerthCards;
