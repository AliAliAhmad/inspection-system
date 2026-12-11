import React, { useState, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { Card, Tag, Button, Space, Input, Select, Empty, Spin, Badge, Popconfirm, Tabs, Tooltip, Avatar, Dropdown, type MenuProps } from 'antd';
import {
  PlusOutlined,
  UploadOutlined,
  DeleteOutlined,
  SearchOutlined,
  ToolOutlined,
  BugOutlined,
  ClockCircleOutlined,
  WarningOutlined,
  LeftOutlined,
  RightOutlined,
} from '@ant-design/icons';
import { useDraggable, useDroppable } from '@dnd-kit/core';
import { CSS } from '@dnd-kit/utilities';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { workPlansApi, poolFreshnessApi, type AvailablePMJob, type AvailableDefectJob, type SAPWorkOrder } from '@inspection/shared';
import { getOverdueInfo, isJobOverdue, getOverdueHeat, computeOverdueMax, type OverdueMax } from '../../utils/overdue';
import { PrmOverdueTag } from './PrmOverdue';
import { EqtAvailabilityTag, useEqtAvailability } from './EqtAvailability';
import { PartsTag, usePartsStatus, partsState } from './PartsStatus';
import { machineCode } from './PrmOverdue';
import { groupByMachine } from '../../utils/pool-groups';
import { useLanguage } from '../../providers/LanguageProvider';
import { sapOrderNumber } from '../../utils/sap-order-number';
import { poolSourceLine } from '../../utils/pool-freshness';
import { MustDoContext, useMustDo, isMustDo, mustDoTarget } from '../../utils/must-do';

// Priority order for sorting
const PRIORITY_ORDER: Record<string, number> = {
  urgent: 0,
  high: 1,
  normal: 2,
  low: 3,
};

// Cycle hours for sorting (descending)
const HOURS_CYCLES = [4000, 3000, 2000, 1500, 1000, 500, 250];

/** True for the placeholder the app mints when a hand-typed job goes back to
 *  the pool. The server decides (`is_manual_order()` in app/utils/manual_jobs.py)
 *  and sends `is_manual` on each pool order. */
export const isHandTypedOrder = (job: any): boolean => job?.is_manual === true;

/** The Started / Not started filter (Ali, 2026-12-01: "a function for the REL
 *  order status in the job pool").
 *
 *  Reads `started`, which the SERVER decides (`has_started()` in
 *  app/models/sap_work_order.py): SAP says REL without CNF, OR the app saw a
 *  worker press Start. The same rule as the orange STARTED tag on the card, so
 *  the filter and the tag can never disagree. A job with no flag (an app
 *  defect) counts as not started. */
export type StartFilter = 'all' | 'started' | 'not_started';
export const matchesStartFilter = (job: any, filter: StartFilter): boolean => {
  if (filter === 'all') return true;
  const started = job?.started === true;
  return filter === 'started' ? started : !started;
};

// A defect carries a SEVERITY; the pool filters on PRIORITY. Same idea, two
// vocabularies, and nothing was translating between them.
/**
 * Defects tab Mech / Elec buttons (Ali, 2026-12-03: "fix the defect gap").
 * SAP work centre first (MECH / ELEC / ELME), then the defect's own category.
 * A defect with NO trade at all shows under BOTH buttons: it used to vanish
 * under both and appear only under All, so a planner looking at one trade
 * never saw it.
 */
export type TradeFilter = 'all' | 'mechanical' | 'electrical';
export const matchesTradeFilter = (d: any, filter: TradeFilter): boolean => {
  if (filter === 'all') return true;
  const wc = (d?.work_center || '').toUpperCase();
  const cat = (d?.defect?.category || d?.category || '').toLowerCase();
  const mech = wc === 'MECH' || wc === 'ELME' || cat === 'mechanical';
  const elec = wc === 'ELEC' || wc === 'ELME' || cat === 'electrical';
  if (!mech && !elec) return true;
  return filter === 'mechanical' ? mech : elec;
};

export const SEVERITY_TO_PRIORITY: Record<string, string> = {
  critical: 'urgent',
  high: 'high',
  medium: 'normal',
  low: 'low',
};

// Calendar cycles for sorting (ascending)
const CALENDAR_ORDER: Record<string, number> = {
  '3-weeks': 1,
  'monthly': 2,
  'quarterly': 3,
  '6-months': 4,
  'yearly': 5,
};

interface DraggableJobItemProps {
  job: any;
  jobType: string;
  onClick?: () => void;
  days?: { id: number; date: string; day_name: string }[];
  onQuickSchedule?: (job: any, jobType: string, dayId: number) => void;
  overdueMax?: OverdueMax;
}

/** Did this order land in the pool in the last few days?
 *
 * Reads created_at, which the API already sends — SAPWorkOrder.to_dict has
 * carried it all along, so this needs no backend change and no migration.
 *
 * Three days, not one: the courier does not deliver every night (Aug 28, then
 * Aug 31, then Sep 1), so a one-day window would leave the planner with nothing
 * marked on most mornings and no way to tell that from "nothing arrived".
 */
const NEW_ARRIVAL_DAYS = 3;

function isNewlyArrived(job: any): boolean {
  const raw = job?.created_at;
  if (!raw) return false;
  const added = new Date(raw).getTime();
  if (Number.isNaN(added)) return false;
  return Date.now() - added < NEW_ARRIVAL_DAYS * 24 * 60 * 60 * 1000;
}

const DraggableJobItemInner: React.FC<DraggableJobItemProps> = ({ job, jobType, onClick, days = [], onQuickSchedule, overdueMax }) => {
  const { isRTL } = useLanguage();
  const { t } = useTranslation();
  const mustDo = useMustDo();
  const id = `pool-${jobType}-${job.id || job.equipment?.id || job.defect?.id || job.assignment?.id}`;

  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id,
    data: {
      type: 'pool-job',
      job,
      jobType,
    },
  });

  const style: React.CSSProperties = {
    transform: CSS.Translate.toString(transform),
    opacity: isDragging ? 0.5 : 1,
    cursor: 'grab',
  };

  const overdue = getOverdueInfo(job);
  const isOverdue = overdue.isOverdue;
  const heat = getOverdueHeat(job, overdueMax);
  const priority = job.priority || 'normal';

  // Equipment name (never serial number)
  const equipmentName = job.equipment?.name || job.defect?.equipment?.name || 'Unknown Equipment';

  // Description — strip equipment name prefix if the backend concatenated them, fall back to job type label
  const jobTypeLabel = jobType === 'inspection' ? 'Inspection' : jobType === 'defect' ? 'Defect' : jobType === 'corrective' ? 'Corrective' : 'PM';
  const rawDesc = job.description || job.defect?.description || job.assignment?.description || '';
  const description = rawDesc && equipmentName !== 'Unknown Equipment' && rawDesc.startsWith(equipmentName)
    ? rawDesc.slice(equipmentName.length).replace(/^[\s\-_.]+/, '').trim() || jobTypeLabel
    : rawDesc || jobTypeLabel;

  // Get cycle info for PRM
  const cycleLabel = job.cycle?.display_label || job.maintenance_base || '';

  // Priority colors
  const priorityColors: Record<string, string> = {
    urgent: '#ff4d4f',
    high: '#fa8c16',
    normal: '#1890ff',
    low: '#8c8c8c',
  };

  // Context menu for quick scheduling
  const contextMenuItems: MenuProps['items'] = days.length > 0 && onQuickSchedule ? [
    {
      key: 'schedule-header',
      label: <span style={{ fontWeight: 600, color: '#8c8c8c' }}>Quick Schedule to:</span>,
      disabled: true,
    },
    { type: 'divider' },
    ...days.map(day => ({
      key: `day-${day.id}`,
      label: `${day.day_name} (${day.date.slice(5)})`,
      onClick: () => onQuickSchedule(job, jobType, day.id),
    })),
  ] : [];

  // Card option 2, "late block" (Ali, 2026-12-12; mockup Cards board). The old
  // first line held up to 8 things — star, name, STARTED, NEW, overdue, PRM,
  // availability, parts — none allowed to shrink, so the name became "R…" and
  // the tags ran past the card. Now: how late it is in a block on the side, the
  // name alone on its line, and every status on a row of its own that WRAPS.
  // Nothing is dropped: the same tags (planner's PRM number, availability,
  // parts with their stale grey) just get room.
  const lateBlock = isOverdue
    ? { bg: heat.badgeBg, fg: heat.badgeText, big: `${heat.isWorst ? '🔥' : ''}${overdue.amount}`,
        small: t(overdue.shortUnit === 'h' ? 'pool_card.hours_late' : 'pool_card.days_late') }
    : isNewlyArrived(job)
      ? { bg: '#e6f4ff', fg: '#0958d9', big: t('pool_card.new'), small: t('pool_card.today') }
      : { bg: '#f5f5f5', fg: priorityColors[priority] === '#8c8c8c' ? '#595959' : priorityColors[priority] || '#1677ff',
          big: priority.charAt(0).toUpperCase(), small: String(t(`pool_card.p_${priority}`, { defaultValue: priority })) };

  const cardContent = (
    <div
      onClick={onClick}
      style={{
        marginBottom: 6,
        display: 'flex',
        backgroundColor: isDragging ? '#f0f5ff' : heat.active ? heat.cardTint : '#fff',
        border: `1px solid ${heat.active ? heat.border : '#eaecf0'}`,
        borderRadius: 8,
        overflow: 'hidden',
        cursor: 'grab',
        userSelect: 'none',
        minHeight: 72,
      }}
    >
      {/* How late — the one number that decides which job goes first. */}
      <div aria-hidden="true" style={{
        width: 54, flexShrink: 0, background: lateBlock.bg, color: lateBlock.fg,
        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 1, padding: '0 2px',
      }}>
        <span style={{ fontSize: 18, fontWeight: 800, lineHeight: '20px', letterSpacing: '-0.02em', whiteSpace: 'nowrap',
          direction: 'ltr' }}>{lateBlock.big}</span>
        <span style={{ fontSize: 9, fontWeight: 700, lineHeight: '11px', textAlign: 'center' }}>{lateBlock.small}</span>
      </div>
      <div style={{ flex: 1, minWidth: 0, padding: '5px 8px', display: 'flex', flexDirection: 'column', gap: 2 }}>
        {/* Line 1: the machine, alone, + the ⭐ */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          {/* dir="auto": an English name in the Arabic board was cut at its START
              ("… Reach Stacker"), hiding the code RS109 (seen in the browser, 2026-12-12). */}
          <div dir="auto" style={{
            fontWeight: 700, fontSize: 15, flex: 1, minWidth: 0, textAlign: 'start',
            overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: '#262626',
          }}>
            {equipmentName}
          </div>
        {mustDo && mustDoTarget(job) && (
          // ⭐ must-do (Ali, 2026-12-04). The pointer/mouse/touch stops keep a tap
          // from starting a drag — the board listens to Mouse + Touch sensors.
          <Tooltip title={t(mustDo.isMustDo(job) ? 'must_do.unstar' : 'must_do.star')}>
            <span
              role="button"
              aria-pressed={mustDo.isMustDo(job)}
              aria-label={t(mustDo.isMustDo(job) ? 'must_do.unstar' : 'must_do.star')}
              onPointerDown={(e) => e.stopPropagation()}
              onMouseDown={(e) => e.stopPropagation()}
              onTouchStart={(e) => e.stopPropagation()}
              onClick={(e) => { e.stopPropagation(); mustDo.toggle(job); }}
              style={{
                cursor: 'pointer', fontSize: 15, lineHeight: 1, flexShrink: 0,
                color: mustDo.isMustDo(job) ? '#faad14' : '#bfbfbf',
              }}
            >
              {mustDo.isMustDo(job) ? '★' : '☆'}
            </span>
          </Tooltip>
        )}
        </div>
        {/* Line 2: what to do */}
        {description && (
          <div dir="auto" style={{ fontSize: 12, color: '#262626', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', textAlign: 'start' }}>
            {description}
          </div>
        )}
        {/* Line 3: the quiet facts — SAP order, package, trade */}
        <div style={{ display: 'flex', gap: 4, alignItems: 'center', minWidth: 0, flexWrap: 'nowrap', overflow: 'hidden' }}>
          {sapOrderNumber(job) && (
            <span title={`SAP ${sapOrderNumber(job)}`} style={{ fontSize: 11, color: '#595959', fontFamily: 'monospace',
              direction: 'ltr', whiteSpace: 'nowrap', flexShrink: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>
              #{sapOrderNumber(job)}
            </span>
          )}
          {/* Priority word when the block shows lateness or NEW instead (review, 2026-12-12):
              an urgent NEW defect must not read as only "NEW". */}
          {(isOverdue || isNewlyArrived(job)) && (priority === 'urgent' || priority === 'high') && (
            <Tag color={priority === 'urgent' ? 'error' : 'warning'}
              style={{ fontSize: 9, margin: 0, padding: '0 4px', lineHeight: '16px', flexShrink: 0, fontWeight: 700 }}>
              {String(t(`pool_card.p_${priority}`, { defaultValue: priority }))}
            </Tag>
          )}
          {cycleLabel && (
            <Tag color="blue" style={{ fontSize: 9, margin: 0, padding: '0 4px', lineHeight: '16px', flexShrink: 0 }}>
              {cycleLabel}
            </Tag>
          )}
        {/* Trade badge — show for defects */}
        {(() => {
          const wc = (job.work_center || '').toUpperCase();
          const cat = (job.defect?.category || job.category || '').toLowerCase();
          const trade = wc === 'ELEC' ? 'electrical' : wc === 'MECH' ? 'mechanical' : wc === 'ELME' ? 'both' : cat || null;
          if (trade === 'mechanical') return <Tag color="blue" style={{ fontSize: 9, margin: 0, padding: '0 4px', lineHeight: '16px' }}>⚙️ Mech</Tag>;
          if (trade === 'electrical') return <Tag color="orange" style={{ fontSize: 9, margin: 0, padding: '0 4px', lineHeight: '16px' }}>⚡ Elec</Tag>;
          if (trade === 'both') return <Tag color="purple" style={{ fontSize: 9, margin: 0, padding: '0 4px', lineHeight: '16px' }}>⚙️⚡</Tag>;
          return null;
        })()}
        </div>
        {/* Line 4: status — its own row, and it WRAPS, so nothing sits on anything */}
        <div style={{ display: 'flex', gap: 3, alignItems: 'center', flexWrap: 'wrap' }}>
          {job?.started && (
            // "Started" comes from the BACKEND (REL without CNF, or a worker pressed Start).
            <span style={{ fontSize: 9, fontWeight: 800, color: '#fff', background: '#d46b08',
              padding: '0 5px', borderRadius: 8, whiteSpace: 'nowrap', lineHeight: '16px' }}>
              {isRTL ? 'بدأ' : 'STARTED'}
            </span>
          )}
          {isOverdue && isNewlyArrived(job) && (
            // Late AND new: the block shows how late; "NEW" still says it arrived last night.
            <span style={{ fontSize: 9, fontWeight: 800, color: '#fff', background: '#1677ff',
              padding: '0 5px', borderRadius: 8, whiteSpace: 'nowrap', lineHeight: '16px' }}>
              {t('pool_card.new')}
            </span>
          )}
          {isHandTypedOrder(job) && (
            <Tag color="default" style={{ fontSize: 9, margin: 0, padding: '0 4px', lineHeight: '16px' }}>✎ by hand</Tag>
          )}
          {/* The planner's number, beside the app's own (Ali, 2026-11-25). */}
          <PrmOverdueTag equipmentName={equipmentName} />
          <EqtAvailabilityTag equipmentName={equipmentName} />
          <PartsTag orderNumber={job.order_number} />
        </div>
      </div>
    </div>
  );

  return (
    <div ref={setNodeRef} style={style} {...listeners} {...attributes}>
      {contextMenuItems.length > 0 ? (
        <Dropdown menu={{ items: contextMenuItems }} trigger={['contextMenu']}>
          {cardContent}
        </Dropdown>
      ) : (
        cardContent
      )}
    </div>
  );
};

const DraggableJobItem = React.memo(DraggableJobItemInner);

interface JobsPoolProps {
  berth?: string;
  planId?: number;
  days?: { id: number; date: string; day_name: string }[];
  onAddJob?: () => void;
  onImportSAP?: () => void;
  onDownloadTemplate?: () => void;
  onJobClick?: (job: any, jobType: string) => void;
  onClearPool?: () => Promise<void>;
  onQuickSchedule?: (job: any, jobType: string, dayId: number) => void;
  /** When true, renders inline (no fixed positioning) to fit inside a parent panel */
  embedded?: boolean;
}

export const JobsPool: React.FC<JobsPoolProps> = ({
  berth,
  planId,
  days = [],
  onAddJob,
  onImportSAP,
  onJobClick,
  onClearPool,
  onQuickSchedule,
  embedded = false,
}) => {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [activeTab, setActiveTab] = useState<'prm' | 'defect'>('prm');
  const [prmSubTab, setPrmSubTab] = useState<'hourly' | 'calendar'>('hourly');
  const [searchText, setSearchText] = useState<string>('');
  const [equipmentFilter, setEquipmentFilter] = useState<string>('');
  const [equipmentTypeFilter, setEquipmentTypeFilter] = useState<string>('');
  const [priorityFilter, setPriorityFilter] = useState<string>('all');
  const [startFilter, setStartFilter] = useState<StartFilter>('all');
  // Foldable filters, remembered by the browser (Ali, 2026-12-04). Open by default.
  const [filtersOpen, setFiltersOpen] = useState<boolean>(() => {
    try { return localStorage.getItem('wp.pool.filtersOpen') !== '0'; } catch { return true; }
  });
  const toggleFiltersOpen = () => setFiltersOpen((open) => {
    try { localStorage.setItem('wp.pool.filtersOpen', open ? '0' : '1'); } catch { /* private mode */ }
    return !open;
  });
  const { isRTL } = useLanguage();
  const [tradeFilter, setTradeFilter] = useState<TradeFilter>('all');
  // Pool B (2026-12-04): only work a crew can really do — parts here, machine available.
  const { t } = useTranslation();
  const [readyOnly, setReadyOnly] = useState(false);
  // ⭐ must-do (Ali, 2026-12-04): saved on the week, Generate places them first.
  const [mustDoOnly, setMustDoOnly] = useState(false);
  const activeFilterCount = [equipmentFilter, equipmentTypeFilter].filter(Boolean).length
    + (priorityFilter !== 'all' ? 1 : 0) + (startFilter !== 'all' ? 1 : 0)
    + (readyOnly ? 1 : 0) + (mustDoOnly ? 1 : 0);
  const queryClient = useQueryClient();
  const mustDoKey = ['work-plan-must-do', planId];
  const { data: mustDoData } = useQuery({
    queryKey: mustDoKey,
    queryFn: () => workPlansApi.getMustDo(planId!).then(r => r.data),
    enabled: !!planId,
  });
  const mustDoMutation = useMutation({
    mutationFn: ({ job, on }: { job: any; on: boolean }) => {
      const target = mustDoTarget(job)!;
      return (on ? workPlansApi.addMustDo(planId!, target) : workPlansApi.removeMustDo(planId!, target))
        .then(r => r.data);
    },
    onSuccess: (data) => queryClient.setQueryData(mustDoKey, data),
  });
  const mustDoApi = useMemo(() => ({
    isMustDo: (job: any) => isMustDo(job, mustDoData),
    toggle: (job: any) => {
      if (!planId || !mustDoTarget(job)) return;
      mustDoMutation.mutate({ job, on: !isMustDo(job, mustDoData) });
    },
  }), [mustDoData, planId, mustDoMutation]);
  // Pool C (2026-12-04): OFF until the planner turns it on; the browser remembers.
  const [groupMachines, setGroupMachines] = useState<boolean>(() => {
    try { return window.localStorage.getItem('wp.pool.groupByMachine') === '1'; } catch { return false; }
  });
  const [openMachines, setOpenMachines] = useState<Set<string>>(new Set());
  const toggleGroupMachines = () => {
    const next = !groupMachines;
    setGroupMachines(next);
    try { window.localStorage.setItem('wp.pool.groupByMachine', next ? '1' : '0'); } catch { /* private mode */ }
  };
  const { data: partsData } = usePartsStatus();
  const { stopped: stoppedMachines, data: eqtData } = useEqtAvailability();
  /** Why a job is not ready now, or null. Old files never hide anything. */
  const notReady = (job: any): boolean => {
    const waiting = !partsData?.stale && partsState(partsData, job.order_number) === 'waiting';
    const code = machineCode(job.equipment?.name || job.defect?.equipment?.name);
    const stoppedNow = !eqtData?.is_stale && !!code && stoppedMachines.has(code);
    return waiting || stoppedNow;
  };

  // Droppable zone — accepts calendar jobs dragged back to remove them from the plan
  const { setNodeRef: setPoolDropRef, isOver: isPoolOver } = useDroppable({
    id: 'job-pool-drop',
    data: { type: 'pool' },
  });

  // Fetch available jobs including SAP orders from pool
  const { data: availableJobs, isLoading } = useQuery({
    queryKey: ['available-jobs', berth, planId],
    queryFn: () => workPlansApi.getAvailableJobs({ berth, plan_id: planId }).then(r => r.data),
    staleTime: 30000, // Cache for 30 seconds to prevent excessive refetches
    refetchOnWindowFocus: false,
  });

  // Which SAP file the pool is running on — IW39, or a newer Backlog.XLSX laid
  // over it (Ali, 2026-12-01). Changes at most once per rebuild.
  const { data: freshness } = useQuery({
    queryKey: ['pool-freshness'],
    queryFn: () => poolFreshnessApi.get().then(r => r.data.data),
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
  });
  const sourceLine = poolSourceLine(freshness, isRTL);

  // Get unique equipment list for filter
  const equipmentList = useMemo(() => {
    if (!availableJobs) return [];
    const equipmentMap = new Map<string, { id: number; name: string }>();

    [...(availableJobs.sap_orders || []), ...(availableJobs.defect_jobs || [])].forEach((job: any) => {
      const eq = job.equipment;
      if (eq && eq.id) {
        equipmentMap.set(eq.id.toString(), {
          id: eq.id,
          name: eq.name || eq.serial_number || `Equipment ${eq.id}`
        });
      }
    });

    // Sorted, like the equipment-type list beside it. Insertion order is
    // whatever the pool happened to be sorted by, which is unscannable once
    // there are more than a handful of machines.
    return Array.from(equipmentMap.values())
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [availableJobs]);

  // Get unique equipment types for filter
  const equipmentTypeList = useMemo(() => {
    if (!availableJobs) return [];
    const types = new Set<string>();
    [...(availableJobs.sap_orders || []), ...(availableJobs.defect_jobs || [])].forEach((job: any) => {
      const eqType = job.equipment?.equipment_type;
      if (eqType) types.add(eqType);
    });
    return Array.from(types).sort();
  }, [availableJobs]);

  // Filter and sort jobs
  const { prmJobs, defectJobs, prmAllCount, hourlyCount, calendarCount, hiddenNotReady } = useMemo(() => {
    if (!availableJobs) return { prmJobs: [], defectJobs: [], prmAllCount: 0,
                                 hourlyCount: 0, calendarCount: 0 };

    const sapOrders = availableJobs.sap_orders || [];
    const defects = availableJobs.defect_jobs || [];
    // The app's OWN inspections are not shown here — they live in
    // InspectionSummaryBar. That is not the same thing as a SAP order whose
    // MaintActivityType is INS, which ACTIVITY_TO_JOB_TYPE maps to
    // job_type='inspection'. Those are real planned maintenance work and they
    // arrive in sap_orders, so they belong in a tab. They had none: PRM matched
    // pm|corrective and Defect matched defect, and an INS order fell between
    // them — stored in the pool, drawn nowhere. Found 2026-09-03.

    // Filter function
    let hiddenNotReady = 0;
    const filterJob = (job: any) => {
      if (readyOnly && notReady(job)) {
        hiddenNotReady += 1;
        return false;
      }
      if (mustDoOnly && !isMustDo(job, mustDoData)) return false;
      // Text search filter
      if (searchText) {
        const search = searchText.toLowerCase();
        const equipName = (job.equipment?.name || '').toLowerCase();
        const equipSerial = (job.equipment?.serial_number || '').toLowerCase();
        const description = (job.description || job.defect?.description || '').toLowerCase();
        const orderNum = (job.order_number || '').toLowerCase();
        if (!equipName.includes(search) && !equipSerial.includes(search) &&
            !description.includes(search) && !orderNum.includes(search)) {
          return false;
        }
      }
      // Equipment filter
      if (equipmentFilter && job.equipment?.id?.toString() !== equipmentFilter) {
        return false;
      }
      // Equipment type filter
      if (equipmentTypeFilter && job.equipment?.equipment_type !== equipmentTypeFilter) {
        return false;
      }
      // Priority filter
      if (priorityFilter !== 'all' && job.priority !== priorityFilter) {
        return false;
      }
      // Started (SAP REL) filter
      if (!matchesStartFilter(job, startFilter)) {
        return false;
      }
      return true;
    };

    // PRM Jobs - from SAP orders with job_type === 'pm' (corrective jobs returned to
    // the pool live here too, since they're manual non-defect maintenance work).
    // 'inspection' is here for the same reason: SAP INS orders are planned
    // maintenance, not the app's own inspection assignments.
    let prm = sapOrders
      .filter((j: SAPWorkOrder) => j.job_type === 'pm' || j.job_type === 'corrective'
                                   || j.job_type === 'inspection')
      .filter(filterJob);

    // Sort PRM jobs
    prm = prm.sort((a: SAPWorkOrder, b: SAPWorkOrder) => {
      // Overdue first
      const aOverdue = isJobOverdue(a) ? 1 : 0;
      const bOverdue = isJobOverdue(b) ? 1 : 0;
      if (bOverdue !== aOverdue) return bOverdue - aOverdue;

      // Then by cycle type
      const aIsHourly = a.maintenance_base === 'running_hours';
      const bIsHourly = b.maintenance_base === 'running_hours';

      if (prmSubTab === 'hourly') {
        // Show hourly cycles, sorted descending by hours
        if (aIsHourly && !bIsHourly) return -1;
        if (!aIsHourly && bIsHourly) return 1;
        if (aIsHourly && bIsHourly) {
          const aHours = a.cycle?.hours_value || 0;
          const bHours = b.cycle?.hours_value || 0;
          return bHours - aHours; // Descending
        }
      } else {
        // Show calendar cycles, sorted ascending
        if (!aIsHourly && bIsHourly) return -1;
        if (aIsHourly && !bIsHourly) return 1;
        if (!aIsHourly && !bIsHourly) {
          const aOrder = CALENDAR_ORDER[a.cycle?.name || ''] || 99;
          const bOrder = CALENDAR_ORDER[b.cycle?.name || ''] || 99;
          return aOrder - bOrder; // Ascending
        }
      }

      return 0;
    });

    // Split PRM by sub-tab, keeping BOTH sides.
    //
    // The headline "Jobs Pool N" used to be counted after this filter, so it
    // changed when the planner flipped between Hourly and Calendar — 5 one
    // moment, 7 the next, with nothing added. A total that moves when you
    // change your view is the definition of untrustworthy.
    //
    // The catch-all on the calendar side is deliberate: a job with no
    // maintenance_base at all must appear SOMEWHERE rather than be invisible.
    const prmHourly = prm.filter(
      (j: SAPWorkOrder) => j.maintenance_base === 'running_hours');
    const prmCalendar = prm.filter(
      (j: SAPWorkOrder) => j.maintenance_base !== 'running_hours');
    const prmAll = prm;
    prm = prmSubTab === 'hourly' ? prmHourly : prmCalendar;

    // Defect Jobs - from SAP orders with job_type === 'defect' + defect_jobs
    let defect = [
      ...sapOrders.filter((j: SAPWorkOrder) => j.job_type === 'defect'),
      ...defects.map((d: AvailableDefectJob) => ({
        ...d,
        equipment: d.equipment,
        description: d.defect?.description,
        // From the defect's own severity, NOT a hard-coded 'normal'.
        //
        // Every app defect used to arrive as 'normal', so a CRITICAL defect
        // showed an "N" on its card and vanished the moment the planner pressed
        // Urgent or High. The filter looked broken because it was hiding the
        // very jobs those buttons are for.
        priority: SEVERITY_TO_PRIORITY[(d as any).defect?.severity || ''] || 'normal',
      })),
    ].filter(filterJob);

    // Trade filter for defects (no trade = shown under both buttons)
    defect = defect.filter((d: any) => matchesTradeFilter(d, tradeFilter));

    // Sort defects by priority (urgent first), then overdue
    defect = defect.sort((a: any, b: any) => {
      // Overdue first
      const aOverdue = isJobOverdue(a) ? 1 : 0;
      const bOverdue = isJobOverdue(b) ? 1 : 0;
      if (bOverdue !== aOverdue) return bOverdue - aOverdue;

      // Then by priority
      // `?? 2`, not `|| 2`: urgent is 0, and `0 || 2` made every urgent job
      // sort as normal (2026-09-24 audit).
      const aPriority = PRIORITY_ORDER[a.priority || 'normal'] ?? 2;
      const bPriority = PRIORITY_ORDER[b.priority || 'normal'] ?? 2;
      return aPriority - bPriority;
    });

    return { prmJobs: prm, defectJobs: defect,
             prmAllCount: prmAll.length,
             hourlyCount: prmHourly.length,
             calendarCount: prmCalendar.length,
             hiddenNotReady };
  }, [availableJobs, searchText, equipmentFilter, equipmentTypeFilter, priorityFilter, startFilter, prmSubTab, tradeFilter,
      readyOnly, partsData, stoppedMachines, eqtData, mustDoOnly, mustDoData]);

  // Worst overdue (per unit) across the pool — normalises the overdue heat so the
  // most-overdue pool items run hot, consistent with the day-column heat scale.
  const poolOverdueMax = useMemo(
    () => computeOverdueMax([...prmJobs, ...defectJobs] as any[]),
    [prmJobs, defectJobs],
  );

  // Counts
  const prmCount = prmJobs.length;
  const defectCount = defectJobs.length;
  // Everything the filters let through, on BOTH sub-tabs. This is what the
  // headline badge shows, so it stops moving when the sub-tab changes.
  const totalCount = prmAllCount + defectCount;

  // ⭐ how many and how heavy, across the WHOLE pool (not just this tab/filter).
  const mustDoSummary = useMemo(() => {
    const all = [...(availableJobs?.sap_orders || []), ...(availableJobs?.defect_jobs || [])] as any[];
    const starred = all.filter((j) => isMustDo(j, mustDoData));
    const hours = starred.reduce((sum, j) => sum + (Number(j.estimated_hours) || 0), 0);
    return { count: starred.length, hours: Math.round(hours * 10) / 10 };
  }, [availableJobs, mustDoData]);

  // Get current jobs based on active tab
  const currentJobs = activeTab === 'prm' ? prmJobs : defectJobs;
  const currentJobType = activeTab === 'prm' ? 'sap' : 'defect';

  return (
    <MustDoContext.Provider value={planId ? mustDoApi : null}>
    <div
      ref={setPoolDropRef}
      style={embedded ? {
        display: 'flex',
        flexDirection: 'column' as const,
        height: '100%',
        width: '100%',
        overflow: 'hidden',
        backgroundColor: isPoolOver ? '#fff1f0' : '#fff',
        outline: isPoolOver ? '2px dashed #ff4d4f' : undefined,
        outlineOffset: isPoolOver ? '-2px' : undefined,
        transition: 'background-color 0.15s, outline 0.15s',
      } : {
        position: 'fixed' as const,
        top: 0,
        right: 0,
        width: isCollapsed ? '40px' : '18%',
        minWidth: isCollapsed ? '40px' : '280px',
        height: '100vh',
        backgroundColor: '#fff',
        boxShadow: '-2px 0 8px rgba(0,0,0,0.15)',
        zIndex: 1000,
        display: 'flex',
        flexDirection: 'column' as const,
        overflow: 'hidden',
        transition: 'width 0.3s ease',
      }}
    >
      {/* Collapse Toggle Button - standalone mode only */}
      {!embedded && (
        <Tooltip title={isCollapsed ? 'Open Jobs Pool' : 'Close Jobs Pool'} placement="left">
          <div
            onClick={() => setIsCollapsed(!isCollapsed)}
            style={{
              position: 'absolute',
              left: 0,
              top: '50%',
              transform: 'translateY(-50%) translateX(-50%)',
              width: 24,
              height: 48,
              backgroundColor: '#1890ff',
              borderRadius: '4px 0 0 4px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              cursor: 'pointer',
              boxShadow: '-2px 0 4px rgba(0,0,0,0.15)',
              zIndex: 1001,
            }}
          >
            {isCollapsed ? <LeftOutlined style={{ color: '#fff', fontSize: 12 }} /> : <RightOutlined style={{ color: '#fff', fontSize: 12 }} />}
          </div>
        </Tooltip>
      )}

      {/* Collapsed State - Show badge only (standalone mode) */}
      {!embedded && isCollapsed ? (
        <div
          style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 8,
            padding: '16px 8px',
          }}
        >
          <span style={{ fontSize: 20 }}>📦</span>
          <Badge count={totalCount} style={{ backgroundColor: '#1890ff' }} />
        </div>
      ) : (
        <>
          {/* Header */}
          <div style={{
            padding: '8px 10px',
            borderBottom: '1px solid #f0f0f0',
            backgroundColor: '#fafafa',
            flexShrink: 0,
          }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <span style={{ fontSize: 16 }}>📦</span>
                <span style={{ fontWeight: 600, fontSize: 14 }}>Jobs Pool</span>
                <Badge count={totalCount} style={{ backgroundColor: '#1890ff' }} />
              </div>
              <Space size={4}>
                <Button size="small" type="primary" icon={<UploadOutlined />} onClick={onImportSAP}>
                  Import
                </Button>
                <Button size="small" icon={<PlusOutlined />} onClick={onAddJob}>
                  Add
                </Button>
                {totalCount > 0 && onClearPool && (
                  <Popconfirm
                    title="Clear all jobs from pool?"
                    description="This will remove all SAP orders from the pool."
                    onConfirm={onClearPool}
                    okText="Clear"
                    cancelText="Cancel"
                    okButtonProps={{ danger: true }}
                  >
                    <Button size="small" danger icon={<DeleteOutlined />} />
                  </Popconfirm>
                )}
              </Space>
            </div>

            {sourceLine && (
              <div style={{ fontSize: 10, color: '#8c8c8c', marginTop: -4, marginBottom: 6 }}>
                {sourceLine}
              </div>
            )}

            {/* Filters */}
            <Space direction="vertical" style={{ width: '100%' }} size={6}>
              {/* Text Search */}
              <Input
                placeholder="Search equipment, description..."
                allowClear
                size="small"
                prefix={<SearchOutlined style={{ color: '#bfbfbf' }} />}
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
              />

              {/* Foldable filters (Ali, 2026-12-04). Search stays out; the count
                  shows even when folded, so a hidden filter never surprises anyone. */}
              <Button type="link" size="small" style={{ padding: 0, height: 'auto', fontSize: 11, alignSelf: 'flex-start' }}
                onClick={toggleFiltersOpen}>
                {filtersOpen ? '▾' : '▸'} {t('pool_filters.title')}
                {activeFilterCount > 0 && <Tag color="blue" style={{ marginInlineStart: 6, fontSize: 10 }}>
                  {t('pool_filters.active', { count: activeFilterCount })}</Tag>}
              </Button>
              {filtersOpen && (<>
              {/* Equipment Filter */}
              <Select
                placeholder="Filter by equipment..."
                allowClear
                showSearch
                style={{ width: '100%' }}
                size="small"
                value={equipmentFilter || undefined}
                onChange={(v) => setEquipmentFilter(v || '')}
                filterOption={(input, option) =>
                  (option?.label as string || '').toLowerCase().includes(input.toLowerCase())
                }
                options={equipmentList.map(eq => ({ value: eq.id.toString(), label: eq.name }))}
              />

              {/* Equipment Type Filter */}
              <Select
                placeholder="Filter by equipment type..."
                allowClear
                style={{ width: '100%' }}
                size="small"
                value={equipmentTypeFilter || undefined}
                onChange={(v) => setEquipmentTypeFilter(v || '')}
                options={equipmentTypeList.map(t => ({ value: t, label: t }))}
              />

              {/* Priority Filter */}
              <div style={{ display: 'flex', gap: 4 }}>
                {['all', 'urgent', 'high', 'normal'].map(p => (
                  <Button
                    key={p}
                    size="small"
                    type={priorityFilter === p ? 'primary' : 'default'}
                    danger={p === 'urgent' && priorityFilter === p}
                    onClick={() => setPriorityFilter(p)}
                    style={{ flex: 1, fontSize: 10 }}
                  >
                    {p === 'all' ? 'All' : p.charAt(0).toUpperCase() + p.slice(1)}
                  </Button>
                ))}
              </div>

              {/* Started filter — SAP REL (without CNF) or started in the app */}
              <div style={{ display: 'flex', gap: 4 }}>
                {([
                  { key: 'all', en: 'All', ar: 'الكل' },
                  { key: 'started', en: 'Started (REL)', ar: 'بدأ (REL)' },
                  { key: 'not_started', en: 'Not started', ar: 'لم يبدأ' },
                ] as const).map(o => (
                  <Button
                    key={o.key}
                    size="small"
                    type={startFilter === o.key ? 'primary' : 'default'}
                    onClick={() => setStartFilter(o.key)}
                    style={{
                      flex: 1, fontSize: 10,
                      ...(o.key === 'started' && startFilter === o.key
                        ? { background: '#fa8c16', borderColor: '#fa8c16' } : {}),
                    }}
                  >
                    {isRTL ? o.ar : o.en}
                  </Button>
                ))}
              </div>

              {/* Pool B (2026-12-04): Ready to plan — parts here, machine available. */}
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <Tooltip title={t('parts_tag.ready_tip')}>
                  <Button size="small" type={readyOnly ? 'primary' : 'default'}
                    onClick={() => setReadyOnly(!readyOnly)} style={{ fontSize: 10 }}>
                    ✅ {t('parts_tag.ready')}
                  </Button>
                </Tooltip>
                {planId && (
                  <Tooltip title={t('must_do.only_tip')}>
                    <Button size="small" type={mustDoOnly ? 'primary' : 'default'}
                      onClick={() => setMustDoOnly(!mustDoOnly)} style={{ fontSize: 10 }}>
                      ⭐ {t('must_do.count', { count: mustDoSummary.count, hours: mustDoSummary.hours })}
                    </Button>
                  </Tooltip>
                )}
                <Button size="small" type={groupMachines ? 'primary' : 'default'}
                  onClick={toggleGroupMachines} style={{ fontSize: 10 }}>
                  ▦ {t('pool_groups.toggle')}
                </Button>
                {readyOnly && (hiddenNotReady ?? 0) > 0 && (
                  <Button type="link" size="small" style={{ fontSize: 10, padding: 0 }}
                    onClick={() => setReadyOnly(false)}>
                    {t('parts_tag.hidden', { count: hiddenNotReady })}
                  </Button>
                )}
              </div>
              </>)}
            </Space>
          </div>

          {/* Tab bar — custom (no content area, zero gap) */}
          <div style={{ display: 'flex', borderBottom: '2px solid #f0f0f0', padding: '0 12px', flexShrink: 0 }}>
            {([
              { key: 'prm',    label: 'PRM',    icon: <ToolOutlined />, count: prmCount },
              { key: 'defect', label: 'Defect', icon: <BugOutlined />,  count: defectCount },
            ] as const).map(tab => (
              <div
                key={tab.key}
                onClick={() => setActiveTab(tab.key)}
                style={{
                  padding: '6px 10px',
                  cursor: 'pointer',
                  borderBottom: activeTab === tab.key ? '2px solid #1890ff' : '2px solid transparent',
                  marginBottom: -2,
                  color: activeTab === tab.key ? '#1890ff' : '#595959',
                  fontWeight: activeTab === tab.key ? 600 : 400,
                  fontSize: 12,
                  display: 'flex', alignItems: 'center', gap: 4,
                  userSelect: 'none',
                  transition: 'color 0.2s',
                }}
              >
                {tab.icon}
                {tab.label}
                {tab.count > 0 && (
                  <Badge count={tab.count} size="small" style={{ marginLeft: 2 }} />
                )}
              </div>
            ))}
          </div>

          {/* Defect trade filter */}
          {activeTab === 'defect' && (
            <div style={{ padding: '6px 12px', borderBottom: '1px solid #f0f0f0' }}>
              <Space size={4}>
                {([
                  { key: 'all', label: 'All', icon: null },
                  { key: 'mechanical', label: '⚙️ Mech', icon: null },
                  { key: 'electrical', label: '⚡ Elec', icon: null },
                ] as const).map(t => (
                  <Button
                    key={t.key}
                    size="small"
                    type={tradeFilter === t.key ? 'primary' : 'default'}
                    onClick={() => setTradeFilter(t.key)}
                    style={{ fontSize: 11 }}
                  >
                    {t.label}
                  </Button>
                ))}
              </Space>
            </div>
          )}

          {/* PRM Sub-tabs */}
          {activeTab === 'prm' && (
            <div style={{ padding: '6px 12px', borderBottom: '1px solid #f0f0f0' }}>
              <Space size={4}>
                <Button
                  size="small"
                  type={prmSubTab === 'hourly' ? 'primary' : 'default'}
                  onClick={() => setPrmSubTab('hourly')}
                  icon={<ClockCircleOutlined />}
                >
                  Hourly ({hourlyCount})
                </Button>
                <Button
                  size="small"
                  type={prmSubTab === 'calendar' ? 'primary' : 'default'}
                  onClick={() => setPrmSubTab('calendar')}
                >
                  Calendar ({calendarCount})
                </Button>
              </Space>
              <span style={{ fontSize: 10, color: '#8c8c8c', marginLeft: 8 }}>
                {prmSubTab === 'hourly' ? '(4000h → 250h)' : '(3-weeks → yearly)'}
              </span>
            </div>
          )}

          {/* Jobs List */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '6px 8px' }}>
            {isLoading ? (
              <div style={{ textAlign: 'center', padding: 40 }}>
                <Spin />
              </div>
            ) : currentJobs.length === 0 ? (
              <Empty
                description={
                  searchText || equipmentFilter || equipmentTypeFilter || priorityFilter !== 'all'
                  || startFilter !== 'all'
                    ? "No jobs match filters"
                    : `No ${activeTab.toUpperCase()} jobs available`
                }
                image={Empty.PRESENTED_IMAGE_SIMPLE}
              />
            ) : (() => {
              // The card itself is unchanged in both views: dragging one order works as before.
              const card = (job: any, index: number) => (
                <DraggableJobItem
                  key={`${currentJobType}-${job.id || index}`}
                  job={job}
                  jobType={currentJobType}
                  onClick={() => onJobClick?.(job, currentJobType)}
                  days={days}
                  onQuickSchedule={onQuickSchedule}
                  overdueMax={poolOverdueMax}
                />
              );
              if (!groupMachines) return currentJobs.map(card);
              return groupByMachine(currentJobs).map((g) => {
                if (g.jobs.length === 1) return card(g.jobs[0], 0);
                const open = openMachines.has(g.key);
                return (
                  <div key={g.key} style={{ marginBottom: 6 }}>
                    <button type="button" aria-expanded={open}
                      onClick={() => setOpenMachines((prev) => {
                        const n = new Set(prev); if (n.has(g.key)) n.delete(g.key); else n.add(g.key); return n;
                      })}
                      style={{ display: 'flex', alignItems: 'center', gap: 6, width: '100%', padding: '6px 8px',
                        border: '1px solid #d9d9d9', borderRadius: 6, background: open ? '#fafafa' : '#fff',
                        cursor: 'pointer', textAlign: 'start', fontSize: 12 }}>
                      <span style={{ width: 10, color: '#595959' }}>{open ? '▾' : (isRTL ? '◂' : '▸')}</span>
                      <b>{g.name}</b>
                      <span style={{ color: '#595959' }}>
                        {t('pool_groups.summary', { count: g.jobs.length, hours: Math.round(g.hours * 10) / 10 })}
                      </span>
                    </button>
                    {open && <div style={{ paddingInlineStart: 8, marginTop: 4 }}>{g.jobs.map(card)}</div>}
                  </div>
                );
              });
            })()}
          </div>

          {/* Footer hint */}
          <div style={{
            padding: '10px 12px',
            borderTop: '1px solid #f0f0f0',
            backgroundColor: isPoolOver ? '#fff1f0' : '#fafafa',
            fontSize: 11,
            color: isPoolOver ? '#ff4d4f' : '#8c8c8c',
            textAlign: 'center',
            transition: 'background-color 0.15s',
          }}>
            {isPoolOver ? '🗑 Release to remove from plan' : '↕ Drag to calendar · Drag back to remove'}
          </div>
        </>
      )}
    </div>
    </MustDoContext.Provider>
  );
};

export default JobsPool;
