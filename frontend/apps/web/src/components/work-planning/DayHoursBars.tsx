import React from 'react';
import { Tooltip } from 'antd';
import dayjs from 'dayjs';
import { fmtHours, hoursColor, hoursTextColor, SHIFT_HOURS, weekHours } from '../../utils/crew-hours';

/**
 * Option B on the team-pool card: one tiny bar per plan day (full = one 8 h
 * shift) and the average over his working days. Off / leave days are a grey
 * stub so the row of bars still lines up with the week.
 */
export const DayHoursBars: React.FC<{
  planDates: string[];
  hoursByDate?: Record<string, number>;
  leaveDates?: string[];
  offDates?: string[];
}> = ({ planDates, hoursByDate, leaveDates, offDates }) => {
  if (planDates.length === 0) return null;
  const { days, average } = weekHours(planDates, hoursByDate, leaveDates, offDates);

  const lines = days.map((d) => `${dayjs(d.date).format('ddd D')}: ${d.working ? `${fmtHours(d.hours)} h` : 'off'}`);
  const title = (
    <span style={{ whiteSpace: 'pre-line', fontSize: 11 }}>
      {lines.join('\n')}
      {average !== null && `\nAverage (${days.filter((d) => d.working).length} working days): ${fmtHours(average)} h`}
    </span>
  );

  return (
    <Tooltip title={title} placement="top">
      <span
        data-testid="day-hours-bars"
        role="img"
        aria-label={lines.join(', ')}
        style={{ display: 'inline-flex', alignItems: 'flex-end', gap: 4, flexShrink: 0 }}
      >
        <span style={{ display: 'inline-flex', alignItems: 'flex-end', gap: 1, height: 14 }}>
          {days.map((d) => (
            <span
              key={d.date}
              data-testid="day-bar"
              style={{ width: 5, height: 14, background: '#f0f0f0', borderRadius: 1,
                       display: 'inline-flex', alignItems: 'flex-end' }}
            >
              <span style={{
                width: 5, borderRadius: 1,
                height: d.working ? `${Math.min(100, (d.hours / SHIFT_HOURS) * 100)}%` : '100%',
                background: d.working ? hoursColor(d.hours) : '#d9d9d9',
                opacity: d.working ? 1 : 0.5,
              }} />
            </span>
          ))}
        </span>
        {average !== null && (
          <span data-testid="day-hours-average" style={{ fontSize: 10, fontWeight: 700, color: hoursTextColor(average), lineHeight: '14px' }}>
            {fmtHours(average)}h
          </span>
        )}
      </span>
    </Tooltip>
  );
};
