import React from 'react';
import { Tooltip } from 'antd';
import { useTranslation } from 'react-i18next';
import type { DayGaugeRow } from '@inspection/shared';
import { gaugeHours, gaugeLook } from '../../utils/day-gauge';

/**
 * The crew "fuel gauge" under a day header (Ali, 2026-12-10): one thin line
 * per crew of this berth — booked man-hours against men x 6 h, the number
 * Generate fills to. Draws nothing when the server has no budget to show.
 */
export const DayGauge: React.FC<{ rows?: DayGaugeRow[] }> = ({ rows }) => {
  const { t } = useTranslation();
  if (!rows || rows.length === 0) return null;

  return (
    <div style={{ marginTop: 3, display: 'flex', flexDirection: 'column', gap: 2 }}>
      {rows.map((row) => {
        const look = gaugeLook(row);
        const tip = t(`day_gauge.tip_${look.level}`, {
          men: row.men, used: gaugeHours(row.used),
          plannable: gaugeHours(row.plannable), full: gaugeHours(row.full),
        });
        return (
          <Tooltip key={row.team} title={tip}>
            <div aria-label={tip} style={{ minWidth: 0 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 4, fontSize: 9, lineHeight: 1.2,
                            color: look.level === 'room' ? '#8c8c8c' : look.color,
                            fontWeight: look.level === 'room' ? 400 : 600, whiteSpace: 'nowrap' }}>
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', minWidth: 0 }}>
                  {t(`day_gauge.team_${row.team}`)}
                </span>
                <span dir="ltr" style={{ flexShrink: 0 }}>
                  {gaugeHours(row.used)} / {gaugeHours(row.plannable)} {t('day_gauge.h')}
                </span>
              </div>
              <div style={{ height: 3, borderRadius: 2, background: '#f0f0f0', overflow: 'hidden' }}>
                <div style={{ width: `${look.percent}%`, height: '100%', background: look.color }} />
              </div>
            </div>
          </Tooltip>
        );
      })}
    </div>
  );
};

export default DayGauge;
