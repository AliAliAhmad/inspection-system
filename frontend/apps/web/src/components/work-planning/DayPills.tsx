import React from 'react';
import { Tooltip } from 'antd';
import dayjs from 'dayjs';
import { fmtHours, hoursTextColor, SHIFT_HOURS, weekHours } from '../../utils/crew-hours';
import {
  dayLetter, fillColor, isNight, isWorking, pillKind, pillLabel,
  type PillKind, type PillRoster,
} from '../../utils/day-pills';

/**
 * Option B on the team-pool card: one box per plan day. The box's colour is
 * the kind of day (day, night, standby, off, leave); the fill rising inside it
 * is his planned hours (full = one 8 h shift). Replaces the old status dots and
 * hours bars, which drew the same week twice.
 */
const STYLE: Record<PillKind, React.CSSProperties> = {
  day: { background: '#fff', borderColor: '#d9d9d9', color: '#595959' },
  night: { background: '#1d2b53', borderColor: '#1d2b53', color: '#fff' },
  standby_day: { background: '#f9f0ff', borderColor: '#9254de', color: '#531dab' },
  standby_night: { background: '#391085', borderColor: '#9254de', color: '#fff',
                   boxShadow: '0 0 0 2px #d3adf7' },
  off: { background: 'repeating-linear-gradient(45deg,#f0f0f0 0 3px,#fafafa 3px 6px)',
         borderColor: '#e8e8e8', color: '#bfbfbf' },
  leave: { background: '#fff1f0', borderColor: '#ffa39e', color: '#cf1322' },
};

export const DayPills: React.FC<{
  planDates: string[];
  roster: PillRoster;
  hoursByDate?: Record<string, number>;
  rtl?: boolean;
}> = ({ planDates, roster, hoursByDate, rtl = false }) => {
  if (planDates.length === 0) return null;
  const kinds = planDates.map((date) => pillKind(date, roster));
  const away = planDates.filter((_, i) => !isWorking(kinds[i]));
  // The average counts only his working days, as on 2026-11-30.
  const { average } = weekHours(planDates, hoursByDate, away, []);

  return (
    <span
      data-testid="day-pills"
      style={{ display: 'inline-flex', alignItems: 'center', gap: 3, flexShrink: 0 }}
    >
      {planDates.map((date, i) => {
        const kind = kinds[i];
        const hours = hoursByDate?.[date] || 0;
        const working = isWorking(kind);
        const label = `${dayjs(date).format('ddd D')}: ${pillLabel(kind, rtl)}${working ? ` · ${fmtHours(hours)} h` : ''}`;
        // Standby pills carry the sheet's own code (Ali, 2027-01-01: an SN pill showed
        // only 🌙, like a plain night, and the two colours are too close to tell apart).
        const mark = kind === 'leave' ? '✕' : kind === 'standby_night' ? 'SN'
          : kind === 'standby_day' ? 'SD' : isNight(kind) ? '🌙' : dayLetter(date, rtl);
        return (
          <Tooltip key={date} title={label} placement="top">
            <span
              data-testid="day-pill"
              data-kind={kind}
              aria-label={label}
              style={{
                position: 'relative', width: 18, height: 20, borderRadius: 4,
                border: '1px solid', overflow: 'hidden', flexShrink: 0,
                display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                fontSize: isNight(kind) || kind === 'standby_day' ? 9 : 10, fontWeight: 700, lineHeight: 1,
                ...STYLE[kind],
              }}
            >
              {working && hours > 0 && (
                <span style={{
                  position: 'absolute', left: 0, right: 0, bottom: 0,
                  height: `${Math.min(100, (hours / SHIFT_HOURS) * 100)}%`,
                  background: fillColor(hours, kind),
                }} />
              )}
              <span style={{ position: 'relative' }}>{mark}</span>
            </span>
          </Tooltip>
        );
      })}
      {average !== null && (
        <span data-testid="day-pills-average" style={{ fontSize: 10, fontWeight: 700, color: hoursTextColor(average), marginInlineStart: 2 }}>
          {fmtHours(average)}h
        </span>
      )}
    </span>
  );
};
