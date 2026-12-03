import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Badge, Tooltip, Typography } from 'antd';
import { CaretDownOutlined, CaretRightOutlined, SearchOutlined } from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi, type DayInspectionSummary, type DayInspections, type DayInspectionsBerth } from '@inspection/shared';
import { shortName } from '../../utils/short-name';

const { Text } = Typography;

const STATUS_COLORS: Record<string, string> = {
  unassigned: '#d9d9d9',
  assigned: '#1677ff',
  in_progress: '#faad14',
  completed: '#52c41a',
  mech_complete: '#faad14',
  elec_complete: '#faad14',
  both_complete: '#52c41a',
  assessment_pending: '#722ed1',
};

interface InspectionSummaryBarProps {
  date: string; // YYYY-MM-DD
  berth: 'east' | 'west';
  /** Range of the plan being viewed. Every day column asks for the SAME range,
   *  so React Query dedupes them into ONE request instead of one per day. */
  weekStart: string;
  weekEnd: string;
}

/**
 * One week of inspections, shared by every day column.
 *
 * All callers pass the same weekStart/weekEnd, so the query key is identical
 * across the seven columns and React Query issues a single request. This
 * replaced a per-day query that cost 7 round-trips on every planner load.
 */
function useWeekInspections(weekStart: string, weekEnd: string, berth: 'east' | 'west') {
  return useQuery({
    queryKey: ['week-inspections', weekStart, weekEnd, berth],
    queryFn: async (): Promise<Record<string, DayInspections>> => {
      const r = await workPlansApi.getWeekInspections(weekStart, weekEnd, berth);
      return (r.data.data || {}) as Record<string, DayInspections>;
    },
    enabled: !!weekStart && !!weekEnd,
    staleTime: 30_000,
    retry: 1,
  });
}

/** Inspections B (2026-12-04): nobody named on it yet. */
export const isUnassigned = (a: DayInspectionSummary) =>
  a.status === 'unassigned' || (!a.mechanical_inspector && !a.electrical_inspector);

/** Inspections A (2026-12-04): which machines are inspected on which day, both
 *  berths — the same two week queries the bars already make, so no extra request. */
export function useInspectedMachines(weekStart: string, weekEnd: string) {
  const east = useWeekInspections(weekStart, weekEnd, 'east');
  const west = useWeekInspections(weekStart, weekEnd, 'west');
  return useMemo(() => {
    const map = new Map<string, Set<string>>();
    for (const week of [east.data, west.data]) {
      for (const [date, day] of Object.entries(week || {})) {
        for (const b of ['east', 'west'] as const) {
          for (const a of (day as any)?.[b]?.assignments || []) {
            if (!map.has(date)) map.set(date, new Set());
            map.get(date)!.add(String(a.equipment_name || '').toUpperCase());
          }
        }
      }
    }
    return (date: string, machine?: string | null) =>
      !!machine && !!map.get(date)?.has(machine.toUpperCase());
  }, [east.data, west.data]);
}

export default function InspectionSummaryBar({ date, berth, weekStart, weekEnd }: InspectionSummaryBarProps) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);

  const { data: week, isLoading, isError } = useWeekInspections(weekStart, weekEnd, berth);
  const inspections: DayInspections | undefined = week?.[date];

  const berthData: DayInspectionsBerth | undefined = inspections?.[berth];
  const count = berthData?.count ?? 0;
  const assignments: DayInspectionSummary[] = berthData?.assignments ?? [];
  const unassigned = assignments.filter(isUnassigned).length;
  const navigate = useNavigate();

  if (isLoading || isError || count === 0) return null;

  return (
    <div style={{ marginTop: 4, flexShrink: 0 }}>
      {/* Compact summary bar — works in narrow columns */}
      <div
        onClick={() => setExpanded(!expanded)}
        style={{
          display: 'flex',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: 4,
          padding: '4px 6px',
          backgroundColor: '#f0f5ff',
          borderRadius: 4,
          cursor: 'pointer',
          border: '1px solid #d6e4ff',
          minHeight: 24,
        }}
      >
        <span style={{ fontSize: 10, color: '#1677ff' }}>
          {expanded ? <CaretDownOutlined /> : <CaretRightOutlined />}
        </span>
        <SearchOutlined style={{ color: '#1677ff', fontSize: 11 }} />
        <Text strong style={{ color: '#1677ff', fontSize: 11, whiteSpace: 'nowrap' }}>
          {count} {t('work_plan.inspections', 'Inspections')}
        </Text>
        {unassigned > 0 && (
          <Text style={{ color: '#cf1322', fontSize: 11, fontWeight: 700, whiteSpace: 'nowrap' }}>
            · {t('insp_more.not_assigned', { count: unassigned })}
          </Text>
        )}
      </div>

      {/* Expanded grid */}
      {expanded && (
        <div style={{ marginTop: 6 }}>
          {assignments.map((a, idx) => (
            <InspectionCard key={idx} assignment={a} />
          ))}
          {unassigned > 0 && (
            <a onClick={() => navigate('/admin/assignments')} style={{ fontSize: 11, color: '#cf1322' }}>
              {t('insp_more.assign_link')} →
            </a>
          )}
        </div>
      )}
    </div>
  );
}

/** Small badge showing the inspection count — shares the same week query, so it
 *  adds no extra request. */
export function InspectionCountBadge({
  date,
  berth,
  weekStart,
  weekEnd,
  style,
}: {
  date: string;
  berth: 'east' | 'west';
  weekStart: string;
  weekEnd: string;
  style?: React.CSSProperties;
}) {
  const { data } = useWeekInspections(weekStart, weekEnd, berth);
  const count = data?.[date]?.[berth]?.count ?? 0;
  const open = (data?.[date]?.[berth]?.assignments || []).filter(isUnassigned).length;
  if (count === 0) return null;
  return (
    <Tooltip title={`${count} inspection${count !== 1 ? 's' : ''} scheduled${open ? ` · ${open} not assigned` : ''}`}>
      <span style={{ fontSize: 9, color: open ? '#cf1322' : '#1677ff', fontWeight: 600, whiteSpace: 'nowrap', ...style }}>
        <SearchOutlined style={{ fontSize: 8, marginRight: 2 }} />{count}
      </span>
    </Tooltip>
  );
}

function InspectionCard({ assignment }: { assignment: DayInspectionSummary }) {
  const statusColor = STATUS_COLORS[assignment.status] ?? '#d9d9d9';

  return (
    <div
      style={{
        padding: '4px 6px',
        marginBottom: 3,
        borderLeft: `3px solid ${statusColor}`,
        backgroundColor: '#fafafa',
        borderRadius: 3,
        fontSize: 11,
      }}
    >
      {/* Equipment name with status dot */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 2 }}>
        <Tooltip title={assignment.status.replace(/_/g, ' ')}>
          <Badge color={statusColor} />
        </Tooltip>
        <Text strong style={{ fontSize: 11, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {assignment.equipment_name}
        </Text>
      </div>

      {/* Serial */}
      {assignment.equipment_serial && (
        <div style={{ color: '#8c8c8c', fontSize: 10, marginLeft: 14 }}>
          {assignment.equipment_serial}
        </div>
      )}

      {/* Inspectors — compact */}
      <div style={{ color: '#595959', fontSize: 10, marginLeft: 14 }}>
        {assignment.mechanical_inspector && <span>M: {shortName(assignment.mechanical_inspector)} </span>}
        {assignment.electrical_inspector && <span>E: {shortName(assignment.electrical_inspector)} </span>}
        {assignment.engineer && <span style={{ color: '#1677ff' }}>Eng: {shortName(assignment.engineer)}</span>}
        {!assignment.mechanical_inspector && !assignment.electrical_inspector && (
          <span style={{ color: '#ff4d4f' }}>Not Assigned</span>
        )}
      </div>
    </div>
  );
}
