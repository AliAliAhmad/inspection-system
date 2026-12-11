import { useState, useCallback, useMemo, useEffect, useRef } from 'react';
import React from 'react';
import {
  Card,
  Button,
  Space,
  Typography,
  Modal,
  Form,
  DatePicker,
  Input,
  message,
  Row,
  Col,
  Badge,
  Upload,
  Divider,
  Tabs,
  Dropdown,
  Tooltip,
  Select,
  Radio,
  Spin,
  Alert,
  Checkbox,
  Popconfirm,
  Drawer,
  Switch,
  Tag,
  Popover,
  notification,
} from 'antd';
import {
  PlusOutlined,
  LeftOutlined,
  RightOutlined,
  CalendarOutlined,
  FileExcelOutlined,
  FilePdfOutlined,
  SendOutlined,
  UploadOutlined,
  DownloadOutlined,
  SettingOutlined,
  TeamOutlined,
  WarningOutlined,
  ExclamationCircleOutlined,
  DeleteOutlined,
  SwapOutlined,
  CheckSquareOutlined,
  CloseOutlined,
  CopyOutlined,
  BulbOutlined,
  AlertOutlined,
  RobotOutlined,
  WarningFilled,
  UpOutlined,
  DownOutlined, SearchOutlined
} from '@ant-design/icons';
import {
  DndContext,
  DragEndEvent,
  DragOverlay,
  DragStartEvent,
  closestCenter,
  pointerWithin,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  useSensor,
  useSensors,
  DragOverEvent,
  useDroppable,
  useDraggable,
} from '@dnd-kit/core';
import { CSS } from '@dnd-kit/utilities';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi, workPlanTrackingApi, equipmentApi, rosterApi, usersApi, materialsApi, defectsApi, jobSubTasksApi, getApiClient, type WorkPlan, type WorkPlanJob, type WorkPlanDay, type Berth, type JobType, type JobPriority, type WorkPlanMaterial, type Material, type MaterialKit, type GenerationResult, type PlanScore as PlanScoreType, type PdfFilters, type RelatedJobCandidate, type WorkPlanAssignment } from '@inspection/shared';
import dayjs from 'dayjs';
import isoWeek from 'dayjs/plugin/isoWeek';
import {
  TimelineView,
  CalendarView,
  ViewToggle,
  JobsPool,
  EmployeePool,
  TimelineJobBlock,
  AnalyticsView,
  GanttChartView,
  ResourceHeatmap,
  WorkPlanAIPanel,
  ConflictResolutionPanel,
  IncompleteJobsWarning,
  generateMockPredictions,
  TimeAccuracyChart,
  calculateTimeAccuracy,
  type ViewMode,
  GeneratePlanButton,
  BundleCard,
  JobAttachments,
  RelatedJobsModal,
  LinkSapOrder,
  JobOperations,
  PlanScoreCard,
  GenerationActionBar,
  PdfFilterModal,
} from '../../components/work-planning';
import InspectionSummaryBar, { InspectionCountBadge, useInspectedMachines } from '../../components/work-planning/InspectionSummaryBar';
import InspectionDefectsButton from '../../components/work-planning/InspectionDefectsButton';
import WeekHealthButton from '../../components/work-planning/WeekHealthButton';
import WeekSupervisorsButton from '../../components/work-planning/WeekSupervisorsButton';
import MachinePicker from '../../components/work-planning/MachinePicker';
import JobWhyHere from '../../components/work-planning/JobWhyHere';
import CrewRequestBanner from '../../components/work-planning/CrewRequestBanner';
import { originalDays } from '../../utils/move-undo';
import { PANEL_DEFAULT, PANEL_KEY, savedPanelWidth, widthAfterDrag } from '../../utils/panel-width';
import VoiceTextArea from '../../components/VoiceTextArea';
import { InputNumber } from 'antd';
import { getOverdueInfo, isJobOverdue, computeOverdueMax, getOverdueHeat } from '../../utils/overdue';
import { PrmOverdueButton, PrmOverdueTag } from '../../components/work-planning/PrmOverdue';
import { EqtAvailabilityButton, EqtAvailabilityTag } from '../../components/work-planning/EqtAvailability';
import { LastPmLine } from '../../components/work-planning/LastPm';
import { shortName } from '../../utils/short-name';
import { hoursByUserAndDate } from '../../utils/crew-hours';
import { dayChoices, matchesHomeBerth, matchesName, workingOn } from '../../utils/team-pool-filter';
import { isGroupOpen, loadOpenGroups, nightCount, saveOpenGroups, toggleGroup } from '../../utils/team-pool-folds';
import { DayPills } from '../../components/work-planning/DayPills';
import { DayGauge } from '../../components/work-planning/DayGauge';
import { PlanModeToggle, usePlanAgentSettings } from '../../components/work-planning/PlanModeToggle';
import { AgentRunsButton } from '../../components/work-planning/AgentRunsButton';
import { FoundOkButton } from '../../components/work-planning/FoundOkButton';
import type { PillRoster } from '../../utils/day-pills';
import { useLanguage } from '../../providers/LanguageProvider';
import { defaultBundleJobIds, isPrmJob, subTeamForJob } from '../../components/work-planning/bundleAssignRule';
import { sapOrderNumber } from '../../utils/sap-order-number';

dayjs.extend(isoWeek);

const { Title, Text } = Typography;

type BerthTab = 'east' | 'west';

// Droppable Day Wrapper for receiving jobs from pool
const DroppableDay: React.FC<{
  day: WorkPlanDay;
  berth: BerthTab;
  children: React.ReactNode;
  containerStyle?: React.CSSProperties;
}> = ({ day, berth, children, containerStyle }) => {
  const { setNodeRef, isOver } = useDroppable({
    id: `day-${day.id}-${berth}`,
    data: { type: 'day', day, berth },
  });

  return (
    <div
      ref={setNodeRef}
      style={containerStyle ? {
        ...containerStyle,
        backgroundColor: isOver ? '#e6f7ff' : containerStyle.backgroundColor,
        outline: isOver ? '2px dashed #1890ff' : undefined,
        outlineOffset: isOver ? '-2px' : undefined,
      } : {
        backgroundColor: isOver ? '#e6f7ff' : undefined,
        border: isOver ? '2px dashed #1890ff' : '2px solid transparent',
        borderRadius: 8,
        transition: 'all 0.2s',
        minHeight: 100,
      }}
    >
      {children}
    </div>
  );
};

// Draggable Team Member for Compact Team Pool
const DraggableTeamMember: React.FC<{
  user: any;
  isOnLeave: boolean;
  leaveInfo?: string;
  leaveDates?: string[];
  offDates?: string[];
  planDays?: { date: string; day_name: string }[];
  assignedCount?: number;
  dailyBreakdown?: { label: string; count: number }[];
  /** {date: hours} for this man — the bars Ali asked for (2026-11-30). */
  hoursByDate?: Record<string, number>;
  /** His roster week: shift per date + the SD/SN standby dates (2026-12-02). */
  roster?: { shifts?: Record<string, string>; standby?: string[] };
}> = ({ user, isOnLeave, leaveInfo, leaveDates = [], offDates = [], planDays = [], assignedCount = 0, dailyBreakdown, hoursByDate, roster }) => {
  const { isRTL } = useLanguage();
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: `employee-${user.id}`,
    data: { type: 'employee', user },
    disabled: isOnLeave,
  });

  const hasPartialLeave = !isOnLeave && (leaveDates.length > 0 || offDates.length > 0);
  const leaveDateSet = new Set(leaveDates);
  const offDateSet = new Set(offDates);

  const style: React.CSSProperties = {
    transform: CSS.Translate.toString(transform),
    opacity: isDragging ? 0.4 : 1,
    cursor: isOnLeave ? 'not-allowed' : 'grab',
    display: 'inline-flex',
    alignItems: 'center',
    gap: 6,
    padding: '4px 6px',
    backgroundColor: isDragging ? '#e6f7ff' : isOnLeave ? '#f5f5f5' : hasPartialLeave ? '#fffbe6' : '#fff',
    border: `1px ${isOnLeave ? 'dashed' : 'solid'} ${isDragging ? '#1890ff' : hasPartialLeave ? '#faad14' : '#d9d9d9'}`,
    borderRadius: 6,
    marginBottom: 2,
  };

  const badgeColor = assignedCount >= 5 ? '#ff4d4f' : assignedCount >= 3 ? '#fa8c16' : '#52c41a';
  const badgeTitle = dailyBreakdown?.map(d => `${d.label}: ${d.count}`).join(' · ') || `${assignedCount} job${assignedCount !== 1 ? 's' : ''} this week`;

  // Day status based on roster: leave, off (rest day), or working
  const getDayStatus = (date: string): 'leave' | 'off' | 'working' => {
    if (leaveDateSet.has(date)) return 'leave';
    if (offDateSet.has(date)) return 'off';
    return 'working';
  };

  // Build tooltip with day-by-day breakdown
  const statusEmoji = { working: '🟢', leave: '🔴', off: '⚪' };
  const statusLabel = { working: 'Working', leave: 'On Leave', off: 'Off / Rest' };
  const tooltipContent = isOnLeave
    ? `${user.full_name} — On Leave all week`
    : hasPartialLeave
    ? `${user.full_name}\n${planDays.map(d => { const s = getDayStatus(d.date); return `${dayjs(d.date).format('ddd')}: ${statusEmoji[s]} ${statusLabel[s]}`; }).join('\n')}`
    : user.full_name;

  return (
    <Tooltip title={<span style={{ whiteSpace: 'pre-line', fontSize: 11 }}>{tooltipContent}</span>}>
      <div
        ref={setNodeRef}
        style={style}
        className={`wp-team-member ${isOnLeave ? 'wp-team-member-leave' : ''}`}
        {...(isOnLeave ? {} : { ...listeners, ...attributes })}
      >
        <span style={{ fontSize: 10, width: 18, height: 18, borderRadius: 9, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', background: isOnLeave ? '#d9d9d9' : hasPartialLeave ? '#fa8c16' : '#1890ff', color: '#fff', flexShrink: 0 }}>
          {user.full_name?.charAt(0) || '?'}
        </span>
        {/* Ali.K.A.A, not just Ali — several men share a first name. minWidth 0
            lets it end in "…" in a narrow column instead of pushing the week
            dots off the edge; the tooltip still has the whole name. */}
        <span style={{ display: 'flex', flexDirection: 'column', gap: 3, minWidth: 0 }}>
          <span style={{ display: 'flex', alignItems: 'center', gap: 4, minWidth: 0 }}>
            <span style={{ fontSize: 14, fontWeight: 700, color: isOnLeave ? '#8c8c8c' : '#262626', whiteSpace: 'nowrap', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {shortName(user.full_name)}
            </span>
            {isOnLeave && leaveInfo && (
              <span style={{ fontSize: 9, color: '#fa8c16' }}>All week</span>
            )}
            {!isOnLeave && assignedCount > 0 && (
              <Tooltip title={badgeTitle} placement="top">
                <span style={{
                  fontSize: 9, fontWeight: 700, lineHeight: '14px',
                  padding: '0 4px', borderRadius: 8, marginInlineStart: 'auto',
                  background: badgeColor, color: '#fff', flexShrink: 0,
                }}>
                  {assignedCount}
                </span>
              </Tooltip>
            )}
          </span>
          {/* Day pills (Ali, 2026-12-02): one box per plan day — its colour is
              the kind of day (purple = standby SD/SN, navy 🌙 = night), its fill
              his planned hours. Replaces the dots and bars that drew the week twice. */}
          {!isOnLeave && planDays.length > 0 && (
            <DayPills
              planDates={planDays.map(d => d.date)}
              roster={{ ...roster, leaveDates, offDates } as PillRoster}
              hoursByDate={hoursByDate}
              rtl={isRTL}
            />
          )}
        </span>
      </div>
    </Tooltip>
  );
};

// ── Equipment group row: shows "3× RS" compact chip with hover detail popover ──
const EquipmentGroupRow: React.FC<{
  eqType: string;
  jobs: WorkPlanJob[];
  berth: BerthTab;
  onJobClick: (job: WorkPlanJob) => void;
}> = ({ eqType, jobs, berth, onJobClick }) => {
  const assignedCount = jobs.filter(j => (j.assignments || []).length > 0).length;
  const unassigned = jobs.length - assignedCount;
  const jobTypes = [...new Set(jobs.map(j => j.job_type))];
  const hasOverdue = jobs.some(j => isJobOverdue(j as any));
  const typeColor = jobTypes[0] === 'defect' ? '#ff4d4f' : jobTypes[0] === 'inspection' ? '#722ed1' : '#1890ff';

  const popoverContent = (
    <div style={{ width: 260 }}>
      <div style={{ fontWeight: 600, marginBottom: 6, fontSize: 12 }}>
        {jobs.length}× {eqType} — {berth === 'east' ? 'East' : 'West'} Berth
      </div>
      {jobs.slice(0, 5).map((job, idx) => {
        const lead = (job.assignments || []).find((a: any) => a.is_lead);
        const isAssigned = (job.assignments || []).length > 0;
        const eqName =
          (job as any).equipment?.name ||
          (job as any).inspection_assignment?.equipment?.name ||
          (job as any).equipment_name ||
          (job as any).inspection_assignment?.equipment?.serial_number ||
          (job as any).equipment_serial ||
          (job as any).equipment?.serial_number ||
          (job.job_type === 'inspection' && job.description
            ? job.description.replace(/^inspection\s*:\s*/i, '').split(' - ')[0].trim()
            : null) ||
          job.description?.split(' - ')[0]?.trim() ||
          `Job #${job.id}`;
        return (
          <div
            key={job.id}
            onClick={() => onJobClick(job)}
            style={{
              display: 'flex', alignItems: 'center', gap: 6,
              padding: '3px 4px', marginBottom: 2, borderRadius: 4,
              cursor: 'pointer', background: isAssigned ? '#f6ffed' : '#fff7e6',
            }}
          >
            <Text style={{ fontSize: 10, color: '#8c8c8c', minWidth: 16 }}>{idx + 1}</Text>
            <Text style={{ fontSize: 11, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {eqName}
            </Text>
            <Text style={{ fontSize: 10, color: isAssigned ? '#52c41a' : '#fa8c16', whiteSpace: 'nowrap' }}>
              {isAssigned ? `✓ ${shortName(lead?.user?.full_name) || ''}` : '⚠ None'}
            </Text>
          </div>
        );
      })}
      {jobs.length > 5 && (
        <div style={{ textAlign: 'center', marginTop: 4 }}>
          <Text type="secondary" style={{ fontSize: 10 }}>+{jobs.length - 5} more — click chip to view</Text>
        </div>
      )}
    </div>
  );

  return (
    <Popover content={popoverContent} trigger="hover" placement="left" mouseEnterDelay={0.3}>
      <div
        onClick={() => onJobClick(jobs[0])}
        style={{
          display: 'flex', alignItems: 'center', gap: 4,
          padding: '3px 6px', borderRadius: 4, marginBottom: 3,
          background: unassigned > 0 ? '#fff7e6' : '#f6ffed',
          border: `1px solid ${unassigned > 0 ? '#ffd591' : '#b7eb8f'}`,
          cursor: 'pointer', userSelect: 'none',
        }}
      >
        <div style={{ width: 7, height: 7, borderRadius: '50%', flexShrink: 0, background: typeColor }} />
        <Text style={{ fontSize: 11, fontWeight: 700, color: '#262626', whiteSpace: 'nowrap' }}>
          {jobs.length}× {eqType}
        </Text>
        <div style={{ flex: 1 }} />
        {jobTypes.map(jt => (
          <Tag key={jt} style={{ fontSize: 9, margin: 0, padding: '0 3px', lineHeight: '16px' }}
            color={jt === 'defect' ? 'error' : jt === 'inspection' ? 'purple' : 'blue'}>
            {jt === 'pm' ? 'PM' : jt === 'defect' ? 'DEF' : 'INS'}
          </Tag>
        ))}
        {unassigned > 0 && <span style={{ fontSize: 9, color: '#fa8c16' }}>⚠{unassigned}</span>}
        {hasOverdue && <span style={{ fontSize: 9, color: '#ff4d4f' }}>!</span>}
      </div>
    </Popover>
  );
};

// ── Draggable at-risk job row (used inside at-risk drawer) ──
// At-risk jobs are already in the plan — drag them to MOVE to another day (not re-add)
const DraggableRiskJob: React.FC<{
  risk: { id: number; dayId: number; reason: string; equipment: string; description: string };
  job: WorkPlanJob | undefined;
}> = ({ risk, job }) => {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: `risk-pool-${risk.id}`,
    data: {
      type: 'job',  // already in plan → triggers moveMutation in handleDragEnd Case 2
      job: job || { id: risk.id } as any,
      dayId: risk.dayId,
    },
  });
  return (
    <div
      ref={setNodeRef}
      {...listeners}
      {...attributes}
      style={{ transform: CSS.Translate.toString(transform), opacity: isDragging ? 0.5 : 1, cursor: 'grab', marginBottom: 6 }}
    >
      <div style={{
        display: 'flex', alignItems: 'center', gap: 8,
        padding: '8px 12px', background: '#fff',
        border: '1px solid #ffccc7', borderLeft: '4px solid #ff4d4f', borderRadius: 6,
      }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <Text style={{ fontSize: 15, fontWeight: 700, display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: '#262626', background: '#fffbe6', borderRadius: 3, padding: '0 4px' }}>
            {risk.equipment}
          </Text>
          {risk.description && (() => {
            // Strip equipment name prefix if the description was concatenated with it
            const stripped = risk.description.startsWith(risk.equipment)
              ? risk.description.slice(risk.equipment.length).replace(/^[\s\-_.]+/, '').trim()
              : risk.description;
            return stripped ? (
              <Text style={{ fontSize: 13, fontWeight: 700, fontStyle: 'italic', color: '#262626', display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {stripped.substring(0, 60)}
              </Text>
            ) : null;
          })()}
          <Text style={{ fontSize: 11, color: '#ff4d4f' }}>{risk.reason}</Text>
        </div>
        {job && (
          <Tag color={job.job_type === 'defect' ? 'error' : job.job_type === 'inspection' ? 'purple' : job.job_type === 'corrective' ? 'gold' : 'blue'}
            style={{ fontSize: 9, flexShrink: 0 }}>
            {job.job_type === 'corrective' ? 'CORR' : job.job_type?.toUpperCase()}
          </Tag>
        )}
      </div>
    </div>
  );
};

// ── Simple row for PM / Defect jobs in day column — draggable between days & back to pool ──
const SimpleJobRow: React.FC<{
  job: WorkPlanJob;
  dayId: number;
  onJobClick: (job: WorkPlanJob) => void;
}> = ({ job, dayId, onJobClick }) => {
  const isOverdue = isJobOverdue(job as any);
  const isAssigned = (job.assignments || []).length > 0;
  const equipmentName =
    (job as any).equipment?.name ||
    (job as any).equipment_name ||
    (job as any).defect?.equipment?.name ||
    (job as any).inspection_assignment?.equipment?.name ||
    (job as any).equipment?.serial_number ||
    (job as any).equipment_serial ||
    (job as any).defect?.equipment?.serial_number ||
    (job as any).inspection_assignment?.equipment?.serial_number ||
    (job.description?.split(' - ')[0]?.trim()) ||
    `Job #${job.id}`;
  const rawDesc = job.description || (job as any).defect?.description || '';
  const description = rawDesc && equipmentName && !equipmentName.startsWith('Job #') && rawDesc.startsWith(equipmentName)
    ? rawDesc.slice(equipmentName.length).replace(/^[\s\-_.]+/, '').trim()
    : rawDesc;

  const { attributes, listeners, setNodeRef: setDragRef, transform, isDragging } = useDraggable({
    id: `plan-job-${job.id}`,
    data: { type: 'job', job, dayId },
  });
  // Also droppable so employees can be dragged onto it for assignment
  const { setNodeRef: setDropRef, isOver: isEmployeeOver } = useDroppable({
    id: `droppable-job-${job.id}`,
    data: { type: 'job', job, dayId },
  });
  const setNodeRef = (el: HTMLElement | null) => { setDragRef(el); setDropRef(el); };

  return (
    <div
      ref={setNodeRef}
      {...listeners}
      {...attributes}
      onClick={() => onJobClick(job)}
      style={{
        display: 'flex', flexDirection: 'column', gap: 1,
        padding: '3px 6px', borderRadius: 4, marginBottom: 3,
        background: isDragging ? '#e6f7ff' : isEmployeeOver ? '#f9f0ff' : isOverdue ? '#fff1f0' : isAssigned ? '#f6ffed' : '#fafafa',
        border: `1px solid ${isDragging ? '#1890ff' : isEmployeeOver ? '#722ed1' : isOverdue ? '#ffccc7' : isAssigned ? '#b7eb8f' : '#f0f0f0'}`,
        cursor: isDragging ? 'grabbing' : 'grab', userSelect: 'none', touchAction: 'manipulation',
        opacity: isDragging ? 0.4 : 1,
        transform: CSS.Translate.toString(transform),
      }}
    >
      {isEmployeeOver && (
        <div style={{ fontSize: 9, color: '#722ed1', fontWeight: 700, marginBottom: 1, letterSpacing: 0.3 }}>
          ↓ Assign here
        </div>
      )}
      <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
        <div style={{ width: 6, height: 6, borderRadius: '50%', flexShrink: 0, background: job.job_type === 'defect' ? '#ff4d4f' : job.job_type === 'corrective' ? '#faad14' : '#1890ff' }} />
        <Text style={{ fontSize: 14, fontWeight: 700, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: '#262626', background: '#fffbe6', borderRadius: 3, padding: '0 4px' }}>
          {equipmentName}
        </Text>
        <Tag
          style={{ fontSize: 9, margin: 0, padding: '0 3px', lineHeight: '16px' }}
          color={job.job_type === 'defect' ? 'error' : job.job_type === 'corrective' ? 'gold' : 'blue'}
        >
          {job.job_type === 'defect' ? 'DEF' : job.job_type === 'corrective' ? 'CORR' : 'PM'}
        </Tag>
        {isOverdue && <span style={{ fontSize: 9, color: '#ff4d4f', fontWeight: 700 }}>!</span>}
      </div>
      {description && (
        <Text style={{ fontSize: 13, fontWeight: 700, fontStyle: 'italic', color: '#262626', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', paddingLeft: 10 }}>
          {description.substring(0, 55)}
        </Text>
      )}
      {(job.assignments || []).length > 0 && (
        <div style={{ display: 'flex', gap: 2, marginTop: 3, flexWrap: 'wrap', paddingLeft: 10 }}>
          {(job.assignments || []).slice(0, 3).map(a => (
            <Tooltip key={a.id} title={`${a.user?.full_name || 'User'}${a.is_lead ? ' ★ Lead' : ''}`}>
              <div style={{
                width: 18, height: 18, borderRadius: '50%', fontSize: 9, fontWeight: 700,
                background: a.is_lead ? '#faad14' : '#1890ff', color: '#fff',
                display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0, cursor: 'default',
              }}>
                {(a.user?.full_name || '?').split(' ').map((w: string) => w[0]).join('').slice(0, 2).toUpperCase()}
              </div>
            </Tooltip>
          ))}
          {(job.assignments || []).length > 3 && (
            <div style={{ width: 18, height: 18, borderRadius: '50%', fontSize: 9, background: '#d9d9d9',
              color: '#595959', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              +{(job.assignments || []).length - 3}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const fmtHours = (h: number | null | undefined) => parseFloat((h ?? 0).toFixed(1));

/** What the Lead/Member modal is about to assign — one job, or a whole bundle. */
type PendingAssignment =
  | { kind: 'job'; user: any; job: WorkPlanJob }
  | { kind: 'bundle'; user: any; jobs: WorkPlanJob[]; equipmentName: string; dayId: number };

// ==================== OPTIMISTIC CACHE HELPERS ====================
// Drag & drop used to wait for two round-trips before a card visibly moved:
// the write itself, then the full-plan refetch triggered by invalidateQueries.
// These helpers patch the cached plan directly so the card lands immediately;
// the refetch still runs afterwards to reconcile with the server.

// Jobs live ONLY in the three per-berth arrays — the API deliberately sends no
// flat `jobs` list (it doubled the payload). Patch all three and recompute
// total_jobs from them.
/** Who may be named a job's SUPERVISOR. A copy of SUPERVISOR_ROLES in
 *  app/utils/roles.py — `tests/test_roles_single_source.py` fails if they drift,
 *  because offering a man the save would refuse is the bug that cost a morning
 *  on the inspection assignment page. */
const SUPERVISOR_ROLES: readonly string[] = ['engineer', 'admin', 'specialist', 'maintenance'];

const JOB_ARRAY_KEYS = ['jobs_east', 'jobs_west', 'jobs_both'] as const;

const berthArrayKey = (job: any): 'jobs_east' | 'jobs_west' | 'jobs_both' =>
  job?.berth === 'east' ? 'jobs_east' : job?.berth === 'west' ? 'jobs_west' : 'jobs_both';

/** Every job on a day, across all berths. */
const allDayJobs = (day: any): any[] => [
  ...(day.jobs_east || []),
  ...(day.jobs_west || []),
  ...(day.jobs_both || []),
];

/** Immutably replace one plan's days inside the cached list payload. */
function updatePlanDays(cache: any, planId: number, updateDays: (days: any[]) => any[]) {
  if (!cache?.work_plans) return cache;
  return {
    ...cache,
    work_plans: cache.work_plans.map((p: any) =>
      p.id === planId ? { ...p, days: updateDays(p.days || []) } : p
    ),
  };
}

/** Strip the given job ids out of a day and recompute its count. */
function stripJobs(day: any, ids: Set<number>) {
  const next: any = { ...day };
  for (const key of JOB_ARRAY_KEYS) {
    next[key] = (day[key] || []).filter((j: any) => !ids.has(j.id));
  }
  return next;
}

/** Move jobs to `targetDayId` within the cached plan. */
function applyOptimisticJobMove(cache: any, planId: number, jobIds: number[], targetDayId: number) {
  const ids = new Set(jobIds);
  return updatePlanDays(cache, planId, (days) => {
    // Grab the job objects before stripping them out of their source day
    const moving: any[] = [];
    const seen = new Set<number>();
    for (const day of days) {
      for (const job of allDayJobs(day)) {
        if (ids.has(job.id) && !seen.has(job.id)) {
          seen.add(job.id);
          moving.push(job);
        }
      }
    }
    if (moving.length === 0) return days;

    return days.map((day) => {
      const next = stripJobs(day, ids);
      if (day.id === targetDayId) {
        for (const job of moving) {
          const bk = berthArrayKey(job);
          next[bk] = [...next[bk], job];
        }
      }
      next.total_jobs = allDayJobs(next).length;
      return next;
    });
  });
}

/**
 * Insert a placeholder job into a day so a pool→day drag lands instantly.
 *
 * The real id is assigned by the server, so the placeholder carries a negative
 * one — negative ids can never collide with real rows, and `onSettled`'s refetch
 * replaces the whole thing a moment later. The server may also auto-add related
 * defects for the same equipment; those simply appear with that refetch.
 */
function applyOptimisticJobAdd(cache: any, planId: number, targetDayId: number, placeholder: any) {
  return updatePlanDays(cache, planId, (days) =>
    days.map((day) => {
      if (day.id !== targetDayId) return day;
      const next: any = { ...day };
      const bk = berthArrayKey(placeholder);
      for (const key of JOB_ARRAY_KEYS) next[key] = [...(day[key] || [])];
      next[bk] = [...next[bk], placeholder];
      next.total_jobs = allDayJobs(next).length;
      return next;
    })
  );
}

/** Add an assignment to the given jobs so a technician drop lands instantly. */
function applyOptimisticAssign(
  cache: any,
  planId: number,
  jobIds: number[],
  user: any,
  isLead: boolean
) {
  const ids = new Set(jobIds);
  return updatePlanDays(cache, planId, (days) =>
    days.map((day) => {
      const next: any = { ...day };
      for (const key of JOB_ARRAY_KEYS) {
        next[key] = (day[key] || []).map((job: any) => {
          if (!ids.has(job.id)) return job;
          const existing = (job.assignments || []).find((a: any) => a.user_id === user.id);
          if (existing) {
            // Already on the job — only the role can change.
            return {
              ...job,
              assignments: (job.assignments || []).map((a: any) =>
                a.user_id === user.id ? { ...a, is_lead: isLead } : a
              ),
            };
          }
          return {
            ...job,
            assignments: [
              ...(job.assignments || []),
              {
                // Negative placeholder id; the refetch supplies the real row.
                id: -Math.floor(Math.random() * 1e9) - 1,
                work_plan_job_id: job.id,
                user_id: user.id,
                is_lead: isLead,
                user: {
                  id: user.id,
                  full_name: user.full_name,
                  role: user.role,
                  role_id: user.role_id,
                  specialization: user.specialization,
                },
              },
            ],
          };
        });
      }
      return next;
    })
  );
}

/** Take one person off one job so the × on his circle acts instantly. */
function applyOptimisticUnassign(cache: any, planId: number, jobId: number, assignmentId: number) {
  return updatePlanDays(cache, planId, (days) =>
    days.map((day) => {
      const next: any = { ...day };
      for (const key of JOB_ARRAY_KEYS) {
        next[key] = (day[key] || []).map((job: any) =>
          job.id !== jobId
            ? job
            : { ...job, assignments: (job.assignments || []).filter((a: any) => a.id !== assignmentId) }
        );
      }
      return next;
    })
  );
}

/** Remove jobs from the cached plan (drag back to pool / at-risk drawer). */
function applyOptimisticJobRemove(cache: any, planId: number, jobIds: number[]) {
  const ids = new Set(jobIds);
  return updatePlanDays(cache, planId, (days) =>
    days.map((day) => {
      const next = stripJobs(day, ids);
      next.total_jobs = allDayJobs(next).length;
      return next;
    })
  );
}

export default function WorkPlanningPage() {
  const { t, i18n } = useTranslation();
  const { isRTL } = useLanguage();
  // Resizable side panel (Ali, 2026-12-04): drag the inner edge; double-click resets.
  const [panelWidth, setPanelWidth] = useState<number>(savedPanelWidth);
  const startPanelResize = (e: React.PointerEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startWidth = panelWidth;
    let latest = startWidth;
    const move = (ev: PointerEvent) => { latest = widthAfterDrag(startWidth, startX, ev.clientX, isRTL); setPanelWidth(latest); };
    const up = () => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      document.body.style.cursor = '';
      try { localStorage.setItem(PANEL_KEY, String(latest)); } catch { /* private mode */ }
    };
    document.body.style.cursor = 'col-resize';
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };
  const resetPanelWidth = () => {
    setPanelWidth(PANEL_DEFAULT);
    try { localStorage.setItem(PANEL_KEY, String(PANEL_DEFAULT)); } catch { /* private mode */ }
  };
  const queryClient = useQueryClient();

  const [weekOffset, setWeekOffset] = useState(0);
  const [viewMode, setViewMode] = useState<ViewMode>('calendar');
  const [berth, setBerth] = useState<BerthTab>('east');
  const [statsExpanded, setStatsExpanded] = useState(false);
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [addJobModalOpen, setAddJobModalOpen] = useState(false);
  // When the Add Job modal is opened from a specific day's "+" button, pre-select that day
  const [addJobDayId, setAddJobDayId] = useState<number | null>(null);
  const [assignModalOpen, setAssignModalOpen] = useState(false);
  const [jobDetailsModalOpen, setJobDetailsModalOpen] = useState(false);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [selectedJob, setSelectedJob] = useState<WorkPlanJob | null>(null);
  const [pendingAssignment, setPendingAssignment] = useState<PendingAssignment | null>(null);
  // Bundle drop: the jobs ticked in the pop-up. Starts from Ali's rule
  // (bundleAssignRule.ts) — PRM for everyone, other jobs by trade.
  const [bundleTicked, setBundleTicked] = useState<number[]>([]);
  const [activeItem, setActiveItem] = useState<{ type: string; data: any } | null>(null);
  const [selectedJobIds, setSelectedJobIds] = useState<Set<number>>(new Set());
  const [clearPreview, setClearPreview] = useState<{ would_delete: number; kept_worked: number;
    kept_locked: number; sap_orders_back_to_pool: number } | null>(null);
  const [bulkMoveModalOpen, setBulkMoveModalOpen] = useState(false);
  const [copyWeekModalOpen, setCopyWeekModalOpen] = useState(false);
  const [aiDrawerOpen, setAiDrawerOpen] = useState(false);
  const [conflictPanelOpen, setConflictPanelOpen] = useState(false);
  const [aiAssistanceEnabled, setAiAssistanceEnabled] = useState(true);
  const [expandedDay, setExpandedDay] = useState<string | null>(null);
  const [rightPanelTab, setRightPanelTab] = useState<'jobs' | 'team'>('jobs');
  const [rightPanelVisible, setRightPanelVisible] = useState(true);

  /**
   * The "also on this machine?" question, or null when there is nothing to ask.
   *
   * Ali, 2026-09-09: dragging one job used to drag in every other open job for
   * the same machine, unannounced. The dragged job still lands instantly; this
   * holds the EXTRAS the server offered so he can pick.
   */
  const [relatedPrompt, setRelatedPrompt] = useState<{
    candidates: RelatedJobCandidate[];
    dayId: number;
    berth?: Berth;
    equipmentName?: string;
    dayLabel?: string;
  } | null>(null);
  const [relatedBusy, setRelatedBusy] = useState(false);
  const [atRiskDrawerOpen, setAtRiskDrawerOpen] = useState(false);
  const [teamPoolDisc, setTeamPoolDisc] = useState<'all' | 'mechanical' | 'electrical'>('all');
  const [teamPoolBerth, setTeamPoolBerth] = useState<'all' | 'east' | 'west'>('all');
  // Ali, 2026-11-30: who is WORKING on a given day (rostered: not off, not on
  // leave), and a name search. '' = the whole week, as before.
  const [teamPoolDay, setTeamPoolDay] = useState<string>('');
  const [teamPoolSearch, setTeamPoolSearch] = useState<string>('');
  // Folding groups (Ali, 2026-12-02): null = nothing saved yet -> first group open.
  const [teamOpenGroups, setTeamOpenGroups] = useState<string[] | null>(
    () => loadOpenGroups(typeof window !== 'undefined' ? window.localStorage : null));
  const rememberOpenGroups = (keys: string[]) => {
    setTeamOpenGroups(keys);
    saveOpenGroups(typeof window !== 'undefined' ? window.localStorage : null, keys);
  };
  const [addMaterialId, setAddMaterialId] = useState<number | null>(null);
  const [addMaterialQty, setAddMaterialQty] = useState<number>(1);
  // Smart Plan Generator state
  const [generationResult, setGenerationResult] = useState<GenerationResult | null>(null);
  const [smartPlanScore, setSmartPlanScore] = useState<PlanScoreType | null>(null);
  const [showActionBar, setShowActionBar] = useState(false);
  const [pdfFilterModalOpen, setPdfFilterModalOpen] = useState(false);
  const [form] = Form.useForm();
  const [addJobForm] = Form.useForm();

  // Calculate week start (Sunday-based: week starts on Sunday)
  const currentWeekStart = dayjs().startOf('week').add(weekOffset, 'week');
  const weekStartStr = currentWeekStart.format('YYYY-MM-DD');

  // Sensors for drag & drop.
  //
  // MouseSensor + TouchSensor, NOT PointerSensor. On a desktop the two are the
  // same thing, but on an iPad the finger is both the scrollbar and the drag
  // handle, and PointerSensor cannot tell those apart: an 8px move claimed the
  // gesture as a drag, so a swipe inside a day column never scrolled. Ali
  // could not reach the jobs below the fold.
  //
  // The touch rule is therefore TIME, not distance — hold for a moment and it
  // is a drag; move sooner and the browser keeps the gesture and scrolls. The
  // mouse keeps the old 8px rule so nothing changes for the planners on a PC.
  //
  // Both sensors must be listed and PointerSensor must be gone: leaving it in
  // means both it and TouchSensor fire on every touch.
  //
  // This works only together with `touchAction: 'manipulation'` on the
  // draggable cards (it was 'none', which forbids scrolling outright).
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 8 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 8 } }),
    useSensor(KeyboardSensor)
  );

  // Single source of truth for this week's plan cache key — the optimistic
  // drag handlers patch exactly this entry, so it must match the query below.
  const planQueryKey = useMemo(() => ['work-plans', weekStartStr], [weekStartStr]);

  // Fetch work plan for current week with full details
  const { data: plansData, isLoading, refetch, error, isError, dataUpdatedAt: planUpdatedAt } = useQuery({
    queryKey: planQueryKey,
    queryFn: () => workPlansApi.list({ week_start: weekStartStr, include_days: true }).then((r) => r.data),
    staleTime: 30000, // Cache for 30 seconds to prevent excessive refetches
    refetchOnWindowFocus: false, // Don't refetch when window regains focus
    retry: 1,
  });

  // Track if error was already shown to prevent duplicate messages
  const errorShownRef = useRef<string | null>(null);
  const poolPanelRef = useRef<HTMLDivElement>(null);
  const lastPointerRef = useRef<{ x: number; y: number } | null>(null);
  const { setNodeRef: setAtRiskDropRef, isOver: isOverAtRisk } = useDroppable({
    id: 'at-risk-drop',
    data: { type: 'at-risk' },
  });

  // Show error once when query fails
  useEffect(() => {
    if (isError && error) {
      const errorMsg = (error as any)?.response?.data?.message || (error as any)?.message || 'Unknown error';
      if (errorShownRef.current !== errorMsg) {
        errorShownRef.current = errorMsg;
        console.error('Work plans query error:', error);
        message.error('Failed to load work plan: ' + errorMsg);
      }
    } else {
      errorShownRef.current = null;
    }
  }, [isError, error]);

  const currentPlan = plansData?.work_plans?.[0];

  // Crew fuel gauge (2026-12-10): re-read whenever the plan itself was re-read.
  const { data: dayGauges } = useQuery({
    queryKey: ['work-plans', 'day-gauges', currentPlan?.id, planUpdatedAt],
    queryFn: () => workPlansApi.getDayGauges(currentPlan!.id).then((r) => r.data.data),
    enabled: !!currentPlan?.id,
    staleTime: 30000,
    refetchOnWindowFocus: false,
    placeholderData: (previous) => previous,
  });
  const isDraft = currentPlan?.status === 'draft';
  // AI planner (2026-12-10): while the agent plans, the buttons that would fight it are off.
  const aiPlanning = usePlanAgentSettings().data?.effective_mode === 'ai';
  // Local date, not toISOString() — that converts to UTC first, so between
  // 00:00 and 03:00 Baghdad it reports yesterday.
  const todayISO = dayjs().format('YYYY-MM-DD');

  // Range covering the plan's own days. Every day column passes this identical
  // pair to the inspection components, so their React Query keys match and the
  // seven columns share ONE /week-inspections request instead of firing one
  // /day-inspections each.
  const planRangeStart = currentPlan?.week_start || weekStartStr;
  const planRangeEnd =
    currentPlan?.week_end ||
    currentPlan?.days?.[(currentPlan?.days?.length || 1) - 1]?.date ||
    weekStartStr;
  // Inspections A (2026-12-04): which machines are inspected which day.
  const isInspectedOn = useInspectedMachines(planRangeStart, planRangeEnd);

  // Worst overdue (per unit) across the whole plan — used to normalise the
  // overdue "heat" so the most-overdue jobs run hot and mild ones stay cool.
  const overdueMax = useMemo(() => {
    const all: any[] = [];
    (currentPlan?.days || []).forEach((d: any) => {
      all.push(...(d.jobs_east || []), ...(d.jobs_west || []), ...(d.jobs_both || []));
    });
    return computeOverdueMax(all);
  }, [currentPlan]);

  // Create plan mutation
  const createMutation = useMutation({
    mutationFn: (values: { week_start: string; notes?: string }) => workPlansApi.create(values),
    onSuccess: () => {
      message.success('Work plan created');
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      setCreateModalOpen(false);
      form.resetFields();
    },
    onError: (err: any, variables) => {
      const errorMsg = err.response?.data?.message || 'Failed to create plan';
      if (errorMsg.includes('already exists')) {
        message.info('A plan already exists for this week. Loading it now...');
        setCreateModalOpen(false);
        form.resetFields();
        // Navigate to the week that was selected
        const selectedWeek = dayjs(variables.week_start).startOf('week');
        const currentWeek = dayjs().startOf('week');
        const diffWeeks = selectedWeek.diff(currentWeek, 'week');

        // If same week, just refetch. Otherwise set offset which triggers refetch via queryKey change
        if (diffWeeks === weekOffset) {
          refetch();
        } else {
          setWeekOffset(diffWeeks);
        }
      } else {
        message.error(errorMsg);
      }
    },
  });

  // Publish mutation
  const publishMutation = useMutation({
    mutationFn: (planId: number) => workPlansApi.publish(planId),
    onSuccess: () => {
      message.success('Work plan published! PDF and email notifications are being processed.');
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      // PDF generates in background thread — refetch after delay to pick up pdf_url
      setTimeout(() => queryClient.invalidateQueries({ queryKey: ['work-plans'] }), 8000);
      setTimeout(() => queryClient.invalidateQueries({ queryKey: ['work-plans'] }), 20000);
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to publish plan');
    },
  });

  const generatePdfMutation = useMutation({
    mutationFn: async ({
      planId,
      filters,
      lang = 'en',
    }: {
      planId: number;
      filters?: PdfFilters;
      lang?: string;
    }) => {
      // Step 1: Generate canonical PDF on server (uploads to Cloudinary).
      //         Only when no filters — we don't want to overwrite the canonical
      //         copy with a filtered view.
      if (!filters) {
        await workPlansApi.generatePdf(planId, undefined, lang);
      }

      // Step 2: Download PDF via proxy endpoint as blob. When filters are
      // active, pass them as comma-separated query params. Language is
      // always passed so the PDF renders in the user's chosen language.
      const params: Record<string, string> = { lang };
      if (filters?.days?.length) params.days = filters.days.join(',');
      if (filters?.berths?.length) params.berths = filters.berths.join(',');
      if (filters?.work_centers?.length) params.work_centers = filters.work_centers.join(',');
      if (filters?.job_types?.length) params.job_types = filters.job_types.join(',');
      if (filters?.tasks?.length) params.tasks = filters.tasks.join(',');
      if (filters?.task_job_types?.length) params.task_job_types = filters.task_job_types.join(',');

      const response = await getApiClient().get(
        `/api/work-plans/${planId}/download-pdf`,
        { responseType: 'blob', params },
      );
      return { response, planId, hasFilters: !!filters };
    },
    onSuccess: ({ response, planId, hasFilters }) => {
      message.success(hasFilters ? 'Filtered PDF generated!' : 'PDF generated!');
      // Create blob URL and trigger download via anchor click (popup-blocker safe)
      const blob = new Blob([response.data], { type: 'application/pdf' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `work-plan-${planId}${hasFilters ? '-filtered' : ''}.pdf`;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      // Revoke after a delay so the download/tab has time to start
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      setPdfFilterModalOpen(false);
    },
    onError: (err: any) => {
      const detail = err.response?.data?.message || 'PDF generation failed';
      message.error(detail);
    },
  });

  const reviseMutation = useMutation({
    mutationFn: (planId: number) => workPlansApi.revise(planId),
    onSuccess: () => {
      message.success('Work plan reverted to draft. You can now edit it.');
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to revise plan');
    },
  });

  // Undo after a move (Jobs B, 2026-12-04): 6 seconds to put the jobs back on
  // the days they came from. One bulk-move per original day.
  const offerMoveUndo = (planId: number, from: Record<number, number[]>) => {
    const groups = Object.entries(from);
    if (groups.length === 0) return;
    const key = `move-undo-${Date.now()}`;
    message.open({
      key, type: 'success', duration: 6,
      content: (
        <span>
          {t('move_undo.moved')}{' '}
          <a onClick={async () => {
            message.destroy(key);
            try {
              for (const [dayId, jobIds] of groups) {
                await workPlansApi.bulkMoveJobs(planId, { job_ids: jobIds, target_day_id: Number(dayId) });
              }
              message.success(t('move_undo.undone'));
            } catch (err: any) {
              message.error(err?.response?.data?.message || t('move_undo.failed'));
            } finally {
              queryClient.invalidateQueries({ queryKey: ['work-plans'] });
            }
          }}>{t('move_undo.undo')}</a>
        </span>
      ),
    });
  };

  // 👥 Auto crew on drop (Ali, 2026-12-04). The notice STAYS until answered
  // ("bigger / stays longer"): [Auto crew] [Leave empty] x. Same rule as Generate.
  const runAutoCrew = async (planId: number, jobId: number, replace: boolean, key: string) => {
    notification.destroy(key);
    try {
      const r = await workPlansApi.autoCrew(planId, jobId, replace);
      if (r.data.picked > 0) message.success(t('auto_crew.done', { count: r.data.picked }));
      else message.warning(t('auto_crew.nobody'));
    } catch (err: any) {
      message.error(err?.response?.data?.message || t('auto_crew.failed'));
    } finally {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    }
  };

  const offerAutoCrew = (planId: number, jobId: number | undefined, what?: string) => {
    if (!jobId || jobId < 0) return;
    const key = `auto-crew-${jobId}`;
    notification.open({
      key, duration: 0, placement: 'bottomRight',
      message: t('auto_crew.no_crew', { what: what || t('auto_crew.this_job') }),
      btn: (
        <Space>
          <Button size="small" onClick={() => notification.destroy(key)}>{t('auto_crew.leave_empty')}</Button>
          <Button size="small" type="primary" onClick={() => runAutoCrew(planId, jobId, false, key)}>
            👥 {t('auto_crew.auto_crew')}
          </Button>
        </Space>
      ),
    });
  };

  // After a day -> day move: an empty job is offered Auto crew; a crew with men
  // off / on leave / on nights that day is offered [Keep crew] [Pick new crew].
  const checkMovedCrew = async (planId: number, jobId: number, what?: string) => {
    try {
      const r = await workPlansApi.crewCheck(planId, jobId);
      if (r.data.crew.length === 0) { offerAutoCrew(planId, jobId, what); return; }
      if (r.data.off.length === 0) return;
      const key = `crew-check-${jobId}`;
      notification.open({
        key, duration: 0, placement: 'bottomRight',
        message: t('auto_crew.men_off', { off: r.data.off.length, total: r.data.crew.length, what: what || t('auto_crew.this_job') }),
        description: r.data.off.map((m) => m.name).filter(Boolean).join(', '),
        btn: (
          <Space>
            <Button size="small" onClick={() => notification.destroy(key)}>{t('auto_crew.keep_crew')}</Button>
            <Button size="small" type="primary" onClick={() => runAutoCrew(planId, jobId, true, key)}>
              👥 {t('auto_crew.pick_new')}
            </Button>
          </Space>
        ),
      });
    } catch { /* the check is a courtesy; the move itself already succeeded */ }
  };

  // Move job mutation (for drag between days).
  // Optimistic: the card lands in the target day immediately, then the refetch
  // in onSettled reconciles. No success toast — the card moving IS the feedback.
  const moveMutation = useMutation({
    mutationFn: ({ planId, jobId, targetDayId, position }: { planId: number; jobId: number; targetDayId: number; position?: number }) =>
      workPlansApi.moveJob(planId, jobId, { target_day_id: targetDayId, position }),
    onMutate: async ({ planId, jobId, targetDayId }) => {
      // Cancel in-flight refetches so a late response can't clobber our patch
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      const from = originalDays(previous, planId, [jobId]);
      queryClient.setQueryData(planQueryKey, (old: any) =>
        applyOptimisticJobMove(old, planId, [jobId], targetDayId)
      );
      return { previous, from };
    },
    onSuccess: (_res, vars, context: any) => {
      if (context?.from && !context.from[vars.targetDayId]) {
        offerMoveUndo(vars.planId, context.from);
        checkMovedCrew(vars.planId, vars.jobId);
      }
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to move job');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
  });

  // Bulk move (bundle drag / multi-select) — one request, one refetch, one toast
  const bulkMoveJobsMutation = useMutation({
    mutationFn: ({ planId, jobIds, targetDayId }: { planId: number; jobIds: number[]; targetDayId: number }) =>
      workPlansApi.bulkMoveJobs(planId, { job_ids: jobIds, target_day_id: targetDayId }),
    onMutate: async ({ planId, jobIds, targetDayId }) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      const from = originalDays(previous, planId, jobIds);
      queryClient.setQueryData(planQueryKey, (old: any) =>
        applyOptimisticJobMove(old, planId, jobIds, targetDayId)
      );
      return { previous, from };
    },
    onSuccess: (_res, vars, context: any) => {
      if (context?.from) {
        const from = { ...context.from };
        delete from[vars.targetDayId];
        offerMoveUndo(vars.planId, from);
      }
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to move jobs');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
  });

  // Remove job from plan (used when dragging calendar job back to pool)
  const removeJobMutation = useMutation({
    // `discard` is only set by the "Remove from plan" button in the job modal.
    // Dragging a job onto the pool leaves it undefined, which parks the job —
    // unchanged behaviour.
    mutationFn: ({ planId, jobId, discard }:
                 { planId: number; jobId: number; discard?: boolean }) =>
      workPlansApi.removeJob(planId, jobId, discard ? { discard: true } : undefined),
    onMutate: async ({ planId, jobId }) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      queryClient.setQueryData(planQueryKey, (old: any) =>
        applyOptimisticJobRemove(old, planId, [jobId])
      );
      return { previous };
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to remove job');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
    },
  });

  // Bulk remove (bundle dragged back to pool) — one request instead of N
  const bulkRemoveJobsMutation = useMutation({
    mutationFn: ({ planId, jobIds }: { planId: number; jobIds: number[] }) =>
      workPlansApi.bulkDeleteJobs(planId, { job_ids: jobIds }),
    onMutate: async ({ planId, jobIds }) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      queryClient.setQueryData(planQueryKey, (old: any) =>
        applyOptimisticJobRemove(old, planId, jobIds)
      );
      return { previous };
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to unschedule jobs');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
    },
  });

  // Add job mutation (for drag from pool - non-SAP jobs)
  const addJobMutation = useMutation({
    mutationFn: (payload: { planId: number; dayId: number; jobType: JobType; berth: Berth; equipmentId?: number; defectId?: number; inspectionAssignmentId?: number; estimatedHours: number; sourceJob?: any; autoGroup?: boolean; askAbout?: { equipmentName?: string; dayLabel?: string } }) =>
      workPlansApi.addJob(payload.planId, {
        day_id: payload.dayId,
        job_type: payload.jobType,
        berth: payload.berth,
        equipment_id: payload.equipmentId,
        defect_id: payload.defectId,
        inspection_assignment_id: payload.inspectionAssignmentId,
        estimated_hours: payload.estimatedHours,
        // undefined leaves the server on its old default (sweep everything in).
        // The board passes false when it intends to ASK — see askAboutRelated.
        auto_group: payload.autoGroup,
      }),
    // Dragging from the pool is THE core planning action, so it must land
    // instantly like the day-to-day drags do.
    onMutate: async (vars) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      const src = vars.sourceJob || {};
      const placeholder = {
        id: -Math.floor(Math.random() * 1e9) - 1,
        work_plan_day_id: vars.dayId,
        job_type: vars.jobType,
        berth: vars.berth,
        equipment_id: vars.equipmentId,
        equipment: src.equipment || (src.equipment_name ? { id: vars.equipmentId, name: src.equipment_name } : null),
        equipment_name: src.equipment_name || src.equipment?.name,
        defect_id: vars.defectId,
        defect: src.defect || null,
        description: src.description || src.defect?.description || '',
        estimated_hours: vars.estimatedHours,
        priority: src.priority || 'normal',
        assignments: [],
        materials: [],
        _optimistic: true,
      };
      queryClient.setQueryData(planQueryKey, (old: any) =>
        applyOptimisticJobAdd(old, vars.planId, vars.dayId, placeholder)
      );
      return { previous };
    },
    onSuccess: (data: any, vars: any) => {
      offerAutoCrew(vars.planId, data?.data?.job?.id, data?.data?.job?.equipment_name || vars?.askAbout?.equipmentName);
      const autoAdded = data?.data?.auto_added_defects || 0;
      if (autoAdded > 0) {
        message.success(`+${autoAdded} related defect${autoAdded > 1 ? 's' : ''} auto-added`);
      }
      // When the board opted out of the sweep, the server hands back what it
      // WOULD have added and the planner picks. Nothing to show if the machine
      // has no other open work — no dialog for an empty list.
      const related = data?.data?.related_candidates || [];
      if (vars?.askAbout && related.length > 0) {
        setRelatedPrompt({
          candidates: related,
          dayId: vars.dayId,
          berth: vars.berth,
          equipmentName: vars.askAbout.equipmentName,
          dayLabel: vars.askAbout.dayLabel,
        });
      }
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to add job');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
    },
  });

  // Schedule SAP order mutation (for drag SAP orders from pool)
  const scheduleSAPMutation = useMutation({
    mutationFn: (payload: { planId: number; sapOrderId: number; dayId: number; berth?: Berth; sourceJob?: any; autoGroup?: boolean; askAbout?: { equipmentName?: string; dayLabel?: string } }) =>
      workPlansApi.scheduleSAPOrder(payload.planId, {
        sap_order_id: payload.sapOrderId,
        day_id: payload.dayId,
        auto_group: payload.autoGroup,
      }),
    onMutate: async (vars) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      const src = vars.sourceJob || {};
      const placeholder = {
        id: -Math.floor(Math.random() * 1e9) - 1,
        work_plan_day_id: vars.dayId,
        job_type: src.job_type || 'pm',
        berth: vars.berth ?? src.berth ?? 'both',
        equipment_id: src.equipment?.id || src.equipment_id,
        equipment: src.equipment || (src.equipment_name ? { id: src.equipment_id, name: src.equipment_name } : null),
        equipment_name: src.equipment_name || src.equipment?.name,
        sap_order_number: src.order_number,
        is_manual: !!src.is_manual,
        description: src.description || '',
        estimated_hours: src.estimated_hours || 4,
        priority: src.priority || 'normal',
        assignments: [],
        materials: [],
        _optimistic: true,
      };
      queryClient.setQueryData(planQueryKey, (old: any) =>
        applyOptimisticJobAdd(old, vars.planId, vars.dayId, placeholder)
      );
      return { previous };
    },
    onSuccess: (data: any, vars: any) => {
      offerAutoCrew(vars.planId, data?.data?.job?.id, data?.data?.job?.equipment_name || vars?.askAbout?.equipmentName);
      const autoAdded = data?.data?.auto_added_defects || 0;
      if (autoAdded > 0) {
        message.success(`+${autoAdded} related defect${autoAdded > 1 ? 's' : ''} auto-added`);
      }
      const related = data?.data?.related_candidates || [];
      if (vars?.askAbout && related.length > 0) {
        setRelatedPrompt({
          candidates: related,
          dayId: vars.dayId,
          berth: vars.berth,
          equipmentName: vars.askAbout.equipmentName,
          dayLabel: vars.askAbout.dayLabel,
        });
      }
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to schedule SAP order');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
    },
  });

  // Assign user mutation (for drag employee to job)
  const assignMutation = useMutation({
    mutationFn: ({ planId, jobId, userId, isLead }: { planId: number; jobId: number; userId: number; isLead: boolean; user?: any }) =>
      workPlansApi.assignUser(planId, jobId, { user_id: userId, is_lead: isLead }),
    onMutate: async (vars) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      if (vars.user) {
        queryClient.setQueryData(planQueryKey, (old: any) =>
          applyOptimisticAssign(old, vars.planId, [vars.jobId], vars.user, vars.isLead)
        );
      }
      // Close the modal straight away — the name is already on the card.
      setAssignModalOpen(false);
      setPendingAssignment(null);
      return { previous };
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to assign user');
    },
  });

  // Bulk assign (worker dropped on a whole bundle) — one request for every job
  const bulkAssignMutation = useMutation({
    mutationFn: ({ planId, jobIds, userId, isLead }: { planId: number; jobIds: number[]; userId: number; isLead: boolean; user?: any }) =>
      workPlansApi.bulkAssignUsers(planId, { job_ids: jobIds, user_ids: [userId], is_lead: isLead }),
    onMutate: async (vars) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      if (vars.user) {
        queryClient.setQueryData(planQueryKey, (old: any) =>
          applyOptimisticAssign(old, vars.planId, vars.jobIds, vars.user, vars.isLead)
        );
      }
      // Close immediately — the names are already on the cards.
      setAssignModalOpen(false);
      setPendingAssignment(null);
      return { previous };
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to assign user to bundle');
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
  });

  const unassignMutation = useMutation({
    mutationFn: ({ planId, jobId, assignmentId }: { planId: number; jobId: number; assignmentId: number }) =>
      workPlansApi.unassignUser(planId, jobId, assignmentId),
    onSuccess: (_res, vars) => {
      message.success('User unassigned');
      // Job Details holds a snapshot of the job; without this the removed name
      // stayed on screen until the window was closed and opened again.
      setSelectedJob((prev) => prev && prev.id === vars.jobId
        ? { ...prev, assignments: (prev.assignments || []).filter((a) => a.id !== vars.assignmentId) }
        : prev);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to unassign user');
    },
  });

  // The × on a person's circle on the board. Ali, 2026-11-29: remove at once,
  // with an Undo for a mis-click. The name leaves the card before the server
  // answers; if the server refuses (a published job already started), he comes
  // back and its reason is shown as it is. Undo adds him again with the same
  // lead/member role. It cannot bring back the operation lines he was named on:
  // the server clears those when he leaves the job (Rule A, an unnamed line is
  // the team's), so after Undo those lines read "team" until named again.
  const circleUnassignMutation = useMutation({
    mutationFn: ({ planId, jobId, assignment }: { planId: number; jobId: number; assignment: WorkPlanAssignment }) =>
      workPlansApi.unassignUser(planId, jobId, assignment.id),
    onMutate: async (vars) => {
      await queryClient.cancelQueries({ queryKey: planQueryKey });
      const previous = queryClient.getQueryData(planQueryKey);
      queryClient.setQueryData(planQueryKey, (old: any) =>
        applyOptimisticUnassign(old, vars.planId, vars.jobId, vars.assignment.id)
      );
      return { previous };
    },
    onSuccess: (_res, vars) => {
      const name = shortName(vars.assignment.user?.full_name || 'User');
      const key = `circle-unassign-${vars.jobId}-${vars.assignment.id}`;
      message.open({
        key,
        type: 'success',
        duration: 6,
        content: (
          <span>
            {t('crew_circle.removed', { name })}{' '}
            <Button
              type="link"
              size="small"
              style={{ padding: 0, height: 'auto' }}
              onClick={() => {
                message.destroy(key);
                assignMutation.mutate(
                  {
                    planId: vars.planId,
                    jobId: vars.jobId,
                    userId: vars.assignment.user_id,
                    isLead: !!vars.assignment.is_lead,
                    user: vars.assignment.user,
                  },
                  { onSuccess: () => message.success(t('crew_circle.restored', { name })) }
                );
              }}
            >
              {t('crew_circle.undo')}
            </Button>
          </span>
        ),
      });
    },
    onError: (err: any, _vars, context: any) => {
      if (context?.previous) queryClient.setQueryData(planQueryKey, context.previous);
      message.error(err.response?.data?.message || 'Failed to unassign user');
    },
    onSettled: (_res, _err, vars) => {
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      // The server also clears his name from the job's operation lines; those
      // come from their own query, so without this he stays green on a line.
      queryClient.invalidateQueries({ queryKey: ['plan-job-sub-tasks', vars.planId] });
    },
  });

  // Add a person from Job Details. The only way to add someone to a PUBLISHED
  // week: the drag is draft-only because it also moves jobs. Ali, 2026-09-23 —
  // a published job nobody has started may change its crew without Revise
  // (Revise hides the whole week from every phone). The server refuses a started
  // job and a man on leave that day; its reason is shown as it is.
  const detailsAssignMutation = useMutation({
    mutationFn: ({ planId, jobId, userId }: { planId: number; jobId: number; userId: number }) =>
      workPlansApi.assignUser(planId, jobId, { user_id: userId }),
    onSuccess: (res: any, vars) => {
      const added = res?.data?.assignment;
      message.success(currentPlan?.status === 'published'
        ? 'Added — he has been told'
        : 'Added to the job');
      if (added) {
        setSelectedJob((prev) => prev && prev.id === vars.jobId
          ? { ...prev, assignments: [...(prev.assignments || []).filter((a) => a.user_id !== added.user_id), added] }
          : prev);
      }
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to add to the job');
    },
  });

  // Crew C (2026-12-04): every waiting crew-change request this week.
  const { data: pendingCrewData, refetch: refetchPendingCrew } = useQuery({
    queryKey: ['crew-requests-pending', currentPlan?.id],
    queryFn: () => workPlansApi.getPendingCrewRequests(currentPlan!.id).then((r) => r.data.data),
    enabled: !!currentPlan?.id,
    staleTime: 60_000,
  });
  const pendingCrewByJob = useMemo(() => {
    const m: Record<number, number> = {};
    (pendingCrewData || []).forEach((r) => { m[r.work_plan_job_id] = (m[r.work_plan_job_id] || 0) + 1; });
    return m;
  }, [pendingCrewData]);

  // Crew A + B (2026-12-04): ★ make lead / ⇄ replace, from Job Details.
  const [replacingUserId, setReplacingUserId] = useState<number | null>(null);
  const crewEditMutation = useMutation({
    mutationFn: (v: { kind: 'lead' | 'replace'; planId: number; jobId: number; userId: number; addUserId?: number }) =>
      v.kind === 'lead'
        ? workPlansApi.makeLead(v.planId, v.jobId, v.userId)
        : workPlansApi.replaceMember(v.planId, v.jobId, v.userId, v.addUserId!),
    onSuccess: (res: any, v) => {
      const rows = res?.data?.assignments;
      if (Array.isArray(rows)) {
        setSelectedJob((prev) => prev && prev.id === v.jobId ? { ...prev, assignments: rows } : prev);
      }
      setReplacingUserId(null);
      message.success(t(v.kind === 'lead' ? 'crew_edit.lead_done' : 'crew_edit.replace_done'));
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => message.error(err.response?.data?.message || t('crew_edit.failed')),
  });

  // Make the dropped man the SUPERVISOR of one job, or of every job on a bundle.
  //
  // Ali, 2026-09-24: "can we make the supervisor assign also like the team
  // assign drag and drop ... add a supervisor also" — a third button beside
  // Lead and Member in the same pop-up. A supervisor gets NO assignment row
  // (he costs the day nothing), so this is a PUT of engineer_id, the same call
  // the Job Details dropdown makes. One request per job; the server refuses a
  // started job on a published week and says so, and those are reported by name.
  const supervisorMutation = useMutation({
    mutationFn: async ({ planId, jobIds, userId }: { planId: number; jobIds: number[]; userId: number }) => {
      const results = await Promise.allSettled(
        jobIds.map((jobId) => workPlansApi.updateJob(planId, jobId, { engineer_id: userId } as any)));
      const failed = results
        .map((r, i) => ({ r, jobId: jobIds[i] }))
        .filter((x) => x.r.status === 'rejected')
        .map((x) => ({
          jobId: x.jobId,
          reason: ((x.r as PromiseRejectedResult).reason?.response?.data?.message) || 'failed',
        }));
      return { done: jobIds.length - failed.length, failed };
    },
    onSuccess: ({ done, failed }, vars) => {
      const who = shortName(pendingAssignment?.user?.full_name);
      if (done > 0) {
        message.success(done === 1
          ? `${who} is supervising this job`
          : `${who} is supervising ${done} jobs`);
      }
      if (failed.length > 0) {
        message.error(failed.length === vars.jobIds.length && failed.length === 1
          ? failed[0].reason
          : `${failed.length} not changed: ${failed.map((f) => f.reason).join(' · ')}`, 6);
      }
      setAssignModalOpen(false);
      setPendingAssignment(null);
    },
    onError: (err: any) => message.error(err?.message || 'Could not set the supervisor'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['work-plans'] }),
  });

  // Import SAP mutation
  const [importResult, setImportResult] = useState<{ created: number; skipped: number; errors: string[] } | null>(null);

  const importMutation = useMutation({
    mutationFn: ({ planId, file }: { planId: number; file: File }) => workPlansApi.importSAP(planId, file),
    onSuccess: (response) => {
      const data = response.data;
      setImportResult({
        created: data.created || 0,
        skipped: (data as any).skipped || 0,
        errors: data.errors || [],
      });
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
      setImportModalOpen(false);
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Import failed');
    },
  });

  const clearPoolMutation = useMutation({
    mutationFn: () => workPlansApi.clearPool(weekStartStr),
    onSuccess: (response) => {
      message.success(`Cleared ${response.data.deleted} jobs from pool`);
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to clear pool');
    },
  });

  // Auto-schedule mutation
  const autoScheduleMutation = useMutation({
    mutationFn: (options?: { include_weekends?: boolean; max_hours_per_day?: number; berth?: string }) =>
      workPlansApi.autoSchedule(currentPlan!.id, options),
    onSuccess: (response) => {
      const data = response.data;
      if (data.scheduled > 0) {
        message.success(`Auto-scheduled ${data.scheduled} jobs! ${data.skipped > 0 ? `(${data.skipped} skipped)` : ''}`);
      } else {
        message.info('No jobs were scheduled. Pool may be empty.');
      }
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Auto-schedule failed');
    },
  });

  // Job materials mutations
  const addMaterialMutation = useMutation({
    mutationFn: ({ planId, jobId, materialId, quantity, kitId }: { planId: number; jobId: number; materialId?: number; quantity?: number; kitId?: number }) =>
      workPlansApi.addMaterial(planId, jobId, { material_id: materialId, quantity, kit_id: kitId }),
    onSuccess: (res) => {
      message.success('Material added');
      // Update selectedJob materials in-place so the modal refreshes instantly
      // The server answers `materials` = only the NEW rows; reading `data` wiped the list.
      const added = ((res.data as any).materials || []) as WorkPlanMaterial[];
      setSelectedJob((prev) => prev ? { ...prev, materials: [...(prev.materials || []), ...added] } : prev);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to add material');
    },
  });

  const removeMaterialMutation = useMutation({
    mutationFn: ({ planId, jobId, materialId }: { planId: number; jobId: number; materialId: number }) =>
      workPlansApi.removeMaterial(planId, jobId, materialId),
    onSuccess: (_res, vars) => {
      message.success('Material removed');
      setSelectedJob((prev) => prev ? { ...prev, materials: prev.materials?.filter((m) => m.id !== vars.materialId) || [] } : prev);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to remove material');
    },
  });

  // Materials list for Add Material dropdown in job modal
  const { data: materialsData } = useQuery({
    queryKey: ['materials-list-all'],
    queryFn: () => materialsApi.list({ active_only: true }).then((r: any) => r.data),
  });
  const allMaterials: Material[] = (materialsData as any)?.materials || [];

  // Material kits for Add Kit dropdown
  const { data: kitsData } = useQuery({
    queryKey: ['material-kits-all'],
    queryFn: () => materialsApi.listKits({ active_only: true }).then((r: any) => r.data),
  });
  const allKits: MaterialKit[] = (kitsData as any)?.kits || [];

  // Fetch equipment list for Add Job form
  const { data: equipmentData } = useQuery({
    queryKey: ['equipment-list'],
    queryFn: () => equipmentApi.list({ per_page: 500 }).then((r) => r.data),
  });
  const equipmentList = ((equipmentData as any)?.equipment || (equipmentData as any)?.data || []).filter((eq: any) => eq.is_active !== false);

  // Fetch open defects for Add Job defect selector
  const { data: defectsData } = useQuery({
    queryKey: ['defects-open'],
    queryFn: () => defectsApi.list({ status: 'open', per_page: 500 }).then((r) => r.data),
  });
  const openDefects = ((defectsData as any)?.data || []);

  // Sub-task / note counts for EVERY job on the plan, in one request. Asking
  // per job would be 100 requests to draw one board — the same N+1 that made
  // the pool slow. The badge on each job row reads from this map.
  const { data: subTaskCountsData } = useQuery({
    queryKey: ['plan-job-sub-tasks', currentPlan?.id],
    queryFn: () => jobSubTasksApi.forPlan(currentPlan!.id).then((r) => r.data),
    enabled: !!currentPlan?.id,
  });
  const subTaskCounts = subTaskCountsData?.jobs;
  // The same one request also carries the SAP operations per job, in their own
  // key — the badge above counts written NOTES, and operations landing in it
  // once turned a quiet '+' into '0/10'.
  const operationsByJob = subTaskCountsData?.operations;

  // Fetch roster for leave status
  const { data: rosterData } = useQuery({
    queryKey: ['roster', weekStartStr],
    queryFn: async () => {
      const response = await rosterApi.getWeek(weekStartStr);
      return response.data.data;
    },
    enabled: !!weekStartStr,
  });

  // Get users on leave/off for the week
  // Map userId -> { leave: Set<date>, off: Set<date> }
  const userLeaveDatesMap = useMemo(() => {
    const map = new Map<number, Set<string>>();
    if (rosterData?.users) {
      rosterData.users.forEach((u: any) => {
        const entries = u.entries || {};
        const leaveDates = Object.entries(entries)
          .filter(([_, status]) => status === 'leave')
          .map(([date]) => date);
        if (leaveDates.length > 0 || u.is_on_leave) {
          map.set(u.id, new Set(leaveDates));
        }
      });
    }
    return map;
  }, [rosterData]);

  // userId -> his roster week, for the day pills (shift per date + SD/SN days)
  const rosterByUser = useMemo(() => {
    const map: Record<number, { shifts: Record<string, string>; standby: string[] }> = {};
    (rosterData?.users || []).forEach((u: any) => {
      map[u.id] = { shifts: u.entries || {}, standby: u.standby || [] };
    });
    return map;
  }, [rosterData]);

  // Map userId -> set of "off" (rest day) dates
  const userOffDatesMap = useMemo(() => {
    const map = new Map<number, Set<string>>();
    if (rosterData?.users) {
      rosterData.users.forEach((u: any) => {
        const entries = u.entries || {};
        const offDates = Object.entries(entries)
          .filter(([_, status]) => status === 'off')
          .map(([date]) => date);
        if (offDates.length > 0) {
          map.set(u.id, new Set(offDates));
        }
      });
    }
    return map;
  }, [rosterData]);

  // Users on leave for the ENTIRE week (all working days) — fully disabled
  const leaveUserIds = useMemo(() => {
    const ids = new Set<number>();
    const weekDays = currentPlan?.days?.map((d: any) => d.date) || [];
    userLeaveDatesMap.forEach((leaveDates, userId) => {
      // Only mark as fully on leave if on leave for ALL days in the plan
      if (weekDays.length > 0 && weekDays.every((d: string) => leaveDates.has(d))) {
        ids.add(userId);
      }
    });
    return ids;
  }, [userLeaveDatesMap, currentPlan]);

  // Users with partial leave — draggable but shown with indicator
  const partialLeaveUserIds = useMemo(() => {
    const ids = new Set<number>();
    userLeaveDatesMap.forEach((leaveDates, userId) => {
      if (!leaveUserIds.has(userId) && leaveDates.size > 0) {
        ids.add(userId);
      }
    });
    return ids;
  }, [userLeaveDatesMap, leaveUserIds]);

  // Helper to check if user is on leave for a specific day
  const isUserOnLeaveForDay = useCallback((userId: number, dayDate: string): boolean => {
    if (!rosterData?.users) return false;
    const userRoster = rosterData.users.find((u) => u.id === userId);
    if (!userRoster) return false;
    const entries = userRoster.entries || {};
    const dayStatus = entries[dayDate];
    return dayStatus === 'leave';
  }, [rosterData]);

  // Calculate total hours for a day
  const getDayTotalHours = useCallback((day: WorkPlanDay): number => {
    const allJobs = [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])];
    return allJobs.reduce((sum, job) => sum + (job.estimated_hours || 0), 0);
  }, []);

  // Get conflict warnings for pending assignment
  const assignmentWarnings = useMemo(() => {
    const warnings: { type: 'error' | 'warning'; message: string }[] = [];
    if (!pendingAssignment || !currentPlan) return warnings;

    const user = pendingAssignment.user;
    const firstName = shortName(user.full_name);

    // Resolve the day. A bundle carries its dayId directly (all its jobs share
    // one day); a single job has to be searched for.
    const day =
      pendingAssignment.kind === 'bundle'
        ? currentPlan.days?.find(d => d.id === pendingAssignment.dayId)
        : currentPlan.days?.find(d =>
            [...(d.jobs_east || []), ...(d.jobs_west || []), ...(d.jobs_both || [])]
              .some(j => j.id === pendingAssignment.job.id)
          );

    // Check if user is on leave
    if (day && isUserOnLeaveForDay(user.id, day.date)) {
      warnings.push({
        type: 'error',
        message: `${firstName} is on leave on ${dayjs(day.date).format('ddd, MMM D')}!`,
      });
    }

    // Check day capacity (>10 hours warning)
    if (day) {
      const totalHours = getDayTotalHours(day);
      if (totalHours > 10) {
        warnings.push({
          type: 'warning',
          message: `This day has ${fmtHours(totalHours)}h scheduled (high workload)`,
        });
      }
    }

    // Already-assigned. The modal's disable check is a STRING MATCH on
    // 'already assigned', so partial overlap must be a warning whose wording
    // avoids that phrase — otherwise adding someone to the remaining jobs of a
    // bundle would be blocked, defeating additive assignment.
    if (pendingAssignment.kind === 'job') {
      const existingAssignment = (pendingAssignment.job.assignments || []).find((a: any) => a.user_id === user.id);
      if (existingAssignment) {
        warnings.push({
          type: 'error',
          message: `${firstName} is already assigned to this job`,
        });
      }
    } else {
      const total = pendingAssignment.jobs.length;
      const already = pendingAssignment.jobs.filter(j =>
        (j.assignments || []).some((a: any) => a.user_id === user.id)
      ).length;

      if (already === total) {
        warnings.push({
          type: 'error',
          message: `${firstName} is already assigned to all ${total} jobs`,
        });
      } else if (already > 0) {
        warnings.push({
          type: 'warning',
          message: `${firstName} is already on ${already} of ${total} jobs — will be added to the other ${total - already}`,
        });
      }
    }

    return warnings;
  }, [pendingAssignment, currentPlan, isUserOnLeaveForDay, getDayTotalHours]);

  // Fetch engineers for the Add Job modal
  const { data: assignableUsersData } = useQuery({
    queryKey: ['users-for-assignment'],
    queryFn: () => usersApi.getForAssignment().then((r) => r.data),
    staleTime: 0,
  });
  /**
   * Who may be named as a job's SUPERVISOR.
   *
   * Ali, 2026-09-23: a supervisor "watches over it — not one of the workers",
   * and any senior person may do it, not only an engineer. See SUPERVISOR_ROLES.
   *
   * Inspectors are left out: they inspect, they do not run jobs.
   */
  const engineersList = useMemo(() => {
    if (!assignableUsersData) return [];
    const users = (assignableUsersData as any)?.data || assignableUsersData;
    return (Array.isArray(users) ? users : [])
      .filter((u: any) => SUPERVISOR_ROLES.includes(u.role));
  }, [assignableUsersData]);

  // Manual add job mutation
  const manualAddJobMutation = useMutation({
    mutationFn: (values: {
      day_id: number;
      job_type: JobType;
      berth: Berth;
      equipment_id: number;
      defect_id?: number;
      description?: string;
      estimated_hours: number;
      priority: JobPriority;
      notes?: string;
      difficulty: 'minor' | 'major';
      engineer_id?: number | null;
      work_center?: 'ELEC' | 'MECH' | 'ELME' | null;
    }) => workPlansApi.addJob(currentPlan!.id, {
      day_id: values.day_id,
      job_type: values.job_type,
      berth: values.berth,
      equipment_id: values.equipment_id,
      defect_id: values.defect_id,
      description: values.description,
      estimated_hours: values.estimated_hours,
      priority: values.priority,
      notes: values.notes,
      difficulty: values.difficulty,
      engineer_id: values.engineer_id || null,
      work_center: values.work_center || null,
    }),
    onSuccess: () => {
      message.success('Job added successfully');
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
      setAddJobModalOpen(false);
      addJobForm.resetFields();
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to add job');
    },
  });

  // Bulk delete jobs mutation
  const bulkDeleteMutation = useMutation({
    mutationFn: async (jobIds: number[]) => {
      if (!currentPlan) throw new Error('No plan');
      await workPlansApi.bulkDeleteJobs(currentPlan.id, { job_ids: jobIds });
    },
    onSuccess: () => {
      message.success(`Deleted ${selectedJobIds.size} jobs`);
      setSelectedJobIds(new Set());
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to delete jobs');
    },
  });

  // Bulk move jobs mutation
  const bulkMoveMutation = useMutation({
    mutationFn: async ({ jobIds, targetDayId }: { jobIds: number[]; targetDayId: number }) => {
      if (!currentPlan) throw new Error('No plan');
      await workPlansApi.bulkMoveJobs(currentPlan.id, { job_ids: jobIds, target_day_id: targetDayId });
    },
    onSuccess: () => {
      message.success(`Moved ${selectedJobIds.size} jobs`);
      setSelectedJobIds(new Set());
      setBulkMoveModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to move jobs');
    },
  });

  // Copy from previous week mutation
  const copyFromWeekMutation = useMutation({
    mutationFn: (sourceWeekStart: string) => workPlansApi.copyFromWeek(currentPlan!.id, sourceWeekStart),
    onSuccess: (response) => {
      const data = response.data;
      message.success(`Copied ${data.copied} jobs from previous week!`);
      setCopyWeekModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => {
      message.error(err.response?.data?.message || 'Failed to copy jobs');
    },
  });

  // Get all jobs from current plan
  const allJobs = useMemo(() => {
    if (!currentPlan?.days) return [];
    const jobs: WorkPlanJob[] = [];
    currentPlan.days.forEach(day => {
      jobs.push(...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || []));
    });
    return jobs;
  }, [currentPlan]);

  // AI predictions for incomplete jobs
  const incompleteJobPredictions = useMemo(() => {
    if (!aiAssistanceEnabled || !allJobs.length) return [];
    return generateMockPredictions(allJobs as any);
  }, [allJobs, aiAssistanceEnabled]);

  // Time accuracy data
  const timeAccuracyData = useMemo(() => {
    if (!aiAssistanceEnabled || !allJobs.length) return null;
    return calculateTimeAccuracy(allJobs as any);
  }, [allJobs, aiAssistanceEnabled]);

  // Week summary stats
  const weekStats = useMemo(() => {
    if (!currentPlan) return null;
    let totalJobs = 0;
    let unassigned = 0;
    let noSAP = 0;
    let totalHours = 0;
    currentPlan.days?.forEach((day) => {
      const jobs = [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])];
      totalJobs += jobs.length;
      unassigned += jobs.filter((j) => !(j.assignments?.length)).length;
      noSAP += jobs.filter((j) => !(j as any).sap_order_number).length;
      totalHours += jobs.reduce((s, j) => s + (j.estimated_hours || 0), 0);
    });
    return { totalJobs, unassigned, noSAP, totalHours };
  }, [currentPlan]);

  // Plan confidence score (% of jobs with at least one person assigned)
  const planScore = useMemo(() => {
    if (!weekStats || weekStats.totalJobs === 0) return 0;
    const assigned = weekStats.totalJobs - weekStats.unassigned;
    return Math.min(100, Math.round((assigned / weekStats.totalJobs) * 100));
  }, [weekStats]);

  // At-risk jobs computation
  const atRiskJobs = useMemo(() => {
    if (!currentPlan?.days) return [];
    const risks: { id: number; dayId: number; reason: string; equipment: string; description: string }[] = [];
    currentPlan.days.forEach(day => {
      const jobs = [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])];
      jobs.forEach((job: any) => {
        if (job.job_type === 'inspection') return; // inspection jobs excluded from At-Risk
        // Equipment name — check all nested paths, then extract from "inspection: {name}" description
        const eqName =
          job.equipment?.name ||
          job.equipment_name ||
          job.inspection_assignment?.equipment?.name ||
          job.inspection_assignment?.equipment?.serial_number ||
          job.defect?.equipment?.name ||
          job.equipment?.serial_number ||
          job.equipment_serial ||
          (job.job_type === 'inspection' && job.description
            ? job.description.replace(/^inspection\s*:\s*/i, '').split(' - ')[0].trim() || null
            : null) ||
          'Unknown Equipment';
        // Description — strip "inspection: " prefix, then strip redundant equipment name
        const rawDesc = job.description || job.defect?.description || '';
        const cleanDesc = rawDesc.replace(/^inspection\s*:\s*/i, '').trim();
        const strippedDesc = cleanDesc === eqName
          ? ''
          : cleanDesc.startsWith(eqName)
            ? cleanDesc.slice(eqName.length).replace(/^[\s\-_.]+/, '').trim()
            : cleanDesc;
        const jobTypeLabel = job.job_type === 'inspection' ? 'Inspection'
          : job.job_type === 'defect' ? 'Defect' : 'PM';
        const desc = strippedDesc || jobTypeLabel;

        if (!job.sap_order_number) {
          risks.push({ id: job.id, dayId: day.id, reason: 'No SAP order', equipment: eqName, description: desc });
        }
        if (!job.assignments || job.assignments.length === 0) {
          risks.push({ id: job.id, dayId: day.id, reason: 'No team assigned', equipment: eqName, description: desc });
        }
        if (job.computed_priority === 'critical' && isJobOverdue(job)) {
          risks.push({ id: job.id, dayId: day.id, reason: 'Critical & overdue', equipment: eqName, description: desc });
        }
      });
    });
    // Deduplicate by job id (keep first risk per job)
    const seen = new Set<number>();
    return risks.filter(r => {
      if (seen.has(r.id)) return false;
      seen.add(r.id);
      return true;
    });
  }, [currentPlan]);

  // Overdue jobs (non-inspection, overdue_value > 0), deduped by job id
  const overdueJobs = useMemo(() => {
    if (!currentPlan?.days) return [];
    const result: { id: number; dayId: number; reason: string; equipment: string; description: string }[] = [];
    const seen = new Set<number>();
    currentPlan.days.forEach(day => {
      const jobs = [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])];
      jobs.forEach((job: any) => {
        if (job.job_type === 'inspection') return;
        if (!isJobOverdue(job) && !job.is_overdue) return;
        if (seen.has(job.id)) return;
        seen.add(job.id);
        const eqName = job.equipment?.name || job.equipment_name || job.equipment?.serial_number || job.equipment_serial || 'Unknown';
        const rawDesc = job.description || job.defect?.description || '';
        const cleanDesc = rawDesc.replace(/^inspection\s*:\s*/i, '').trim();
        const desc = cleanDesc === eqName ? '' : cleanDesc.startsWith(eqName)
          ? cleanDesc.slice(eqName.length).replace(/^[\s\-_.]+/, '').trim()
          : cleanDesc;
        result.push({
          id: job.id,
          dayId: day.id,
          reason: `Overdue by ${getOverdueInfo(job).amount || '?'}${getOverdueInfo(job).shortUnit}`,
          equipment: eqName,
          description: desc || 'Overdue',
        });
      });
    });
    return result;
  }, [currentPlan]);

  // Per-user assignment counts across all days in the current plan week
  const userAssignmentMap = useMemo(() => {
    const map: Record<number, { total: number; days: { label: string; count: number }[] }> = {};
    if (!currentPlan?.days) return map;
    currentPlan.days.forEach((day: any) => {
      const label = dayjs(day.date).format('ddd'); // 'Mon', 'Tue', …
      const allJobs = [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])];
      allJobs.forEach((job: any) => {
        (job.assignments || []).forEach((a: any) => {
          if (!map[a.user_id]) map[a.user_id] = { total: 0, days: [] };
          map[a.user_id].total += 1;
          const existing = map[a.user_id].days.find(d => d.label === label);
          if (existing) existing.count += 1;
          else map[a.user_id].days.push({ label, count: 1 });
        });
      });
    });
    return map;
  }, [currentPlan]);

  // Hours per person per day, for the bars on the team cards.
  const userHoursByDate = useMemo(
    () => hoursByUserAndDate(currentPlan?.days as any),
    [currentPlan],
  );

  // Fetch team users for compact team pool
  const { data: teamUsersData } = useQuery({
    queryKey: ['users', 'active'],
    queryFn: () => usersApi.list({ is_active: true, per_page: 500 }).then(r => r.data.data),
    staleTime: 60000,
  });

  // Grouped team columns
  const teamColumns = useMemo(() => {
    const users = teamUsersData || [];
    const cols = {
      engineers: [] as any[],
      specMech: [] as any[],
      specElec: [] as any[],
      inspMech: [] as any[],
      inspElec: [] as any[],
      maintenance: [] as any[],
      other: [] as any[],
    };
    (users as any[]).forEach((u: any) => {
      if (u.role === 'admin') return;
      const spec = u.specialization?.toLowerCase() || 'other';
      if (u.role === 'engineer') cols.engineers.push(u);
      else if (u.role === 'specialist') {
        if (spec === 'mechanical') cols.specMech.push(u);
        else if (spec === 'electrical') cols.specElec.push(u);
        else cols.specMech.push(u); // default to mechanical
      } else if (u.role === 'inspector') {
        if (spec === 'mechanical') cols.inspMech.push(u);
        else if (spec === 'electrical') cols.inspElec.push(u);
        else cols.inspMech.push(u);
      } else if (u.role === 'maintenance') {
        cols.maintenance.push(u);
      } else {
        cols.other.push(u);
      }
    });
    return cols;
  }, [teamUsersData]);

  // Free non-engineer team members by discipline (for smart berth-bar pills)
  const discTeamFree = useMemo(() => {
    const mechFree = [...(teamColumns.specMech || []), ...(teamColumns.inspMech || [])]
      .filter((u: any) => !leaveUserIds.has(u.id)).length;
    const elecFree = [...(teamColumns.specElec || []), ...(teamColumns.inspElec || [])]
      .filter((u: any) => !leaveUserIds.has(u.id)).length;
    const maintFree = (teamColumns.maintenance || [])
      .filter((u: any) => !leaveUserIds.has(u.id)).length;
    return { mechFree, elecFree, maintFree };
  }, [teamColumns, leaveUserIds]);

  // Leave details for team pool
  const leaveDetails = useMemo(() => {
    if (!rosterData?.users) return [];
    const details: { userId: number; name: string; dates: string[]; coveredBy?: string }[] = [];
    rosterData.users.forEach((u: any) => {
      const entries = u.entries || {};
      const leaveDates = Object.entries(entries)
        .filter(([_, status]) => status === 'leave')
        .map(([date]) => date);
      if (leaveDates.length > 0) {
        details.push({
          userId: u.id,
          name: u.full_name || `User ${u.id}`,
          dates: leaveDates.sort(),
          coveredBy: u.covered_by_name || undefined,
        });
      }
    });
    return details;
  }, [rosterData]);

  // Toggle job selection
  const toggleJobSelection = useCallback((jobId: number) => {
    setSelectedJobIds(prev => {
      const next = new Set(prev);
      if (next.has(jobId)) {
        next.delete(jobId);
      } else {
        next.add(jobId);
      }
      return next;
    });
  }, []);

  // Select all jobs for current berth
  const selectAllJobs = useCallback(() => {
    const jobIds = new Set<number>();
    currentPlan?.days?.forEach(day => {
      const jobs = berth === 'east'
        ? [...(day.jobs_east || []), ...(day.jobs_both || [])]
        : [...(day.jobs_west || []), ...(day.jobs_both || [])];
      jobs.forEach(j => jobIds.add(j.id));
    });
    setSelectedJobIds(jobIds);
  }, [currentPlan, berth]);

  // Bulk B (2026-12-04): the bar could not be reached — nothing ever selected a
  // job. Select a whole machine's week, or one day's column, to open it.
  const selectMachineJobs = useCallback((equipmentId: number | null | undefined) => {
    if (!equipmentId) return;
    const ids = new Set<number>();
    currentPlan?.days?.forEach((day: any) =>
      [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])]
        .forEach((j: any) => { if (j.equipment_id === equipmentId) ids.add(j.id); }));
    setSelectedJobIds(ids);
  }, [currentPlan]);
  const selectJobs = useCallback((jobIds: number[]) => {
    setSelectedJobIds(new Set(jobIds));
  }, []);

  // Bulk C: one priority for every selected job (the server route existed, unused).
  const bulkPriorityMutation = useMutation({
    mutationFn: (priority: string) =>
      workPlansApi.bulkUpdatePriority(currentPlan!.id, { job_ids: Array.from(selectedJobIds), priority }),
    onSuccess: (_r, priority) => {
      message.success(t('bulk_more.priority_done', { count: selectedJobIds.size, priority }));
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => message.error(err.response?.data?.message || t('bulk_more.failed')),
  });

  // Bulk A: spread from a day, never past a day's real budget.
  const bulkSpreadMutation = useMutation({
    mutationFn: (fromDayId: number) =>
      workPlansApi.bulkSpreadJobs(currentPlan!.id, { job_ids: Array.from(selectedJobIds), from_day_id: fromDayId }),
    onSuccess: (res) => {
      const { placed, unplaced } = res.data;
      if (unplaced.length === 0) {
        message.success(t('bulk_more.spread_done', { count: placed.length }));
      } else {
        Modal.warning({
          title: t('bulk_more.spread_partial', { placed: placed.length, left: unplaced.length }),
          content: (
            <ul style={{ paddingInlineStart: 18, margin: 0 }}>
              {unplaced.map((u) => <li key={u.job_id}>{u.equipment_name || '—'} · {u.description}</li>)}
            </ul>
          ),
        });
      }
      setSelectedJobIds(new Set());
      setBulkMoveModalOpen(false);
      queryClient.invalidateQueries({ queryKey: ['work-plans'] });
    },
    onError: (err: any) => message.error(err.response?.data?.message || t('bulk_more.failed')),
  });

  // Clear selection
  const clearSelection = useCallback(() => {
    setSelectedJobIds(new Set());
  }, []);

  // Drag handlers
  const handleDragStart = useCallback((event: DragStartEvent) => {
    const { active } = event;
    const data = active.data.current;
    if (data) {
      setActiveItem({ type: data.type, data: data });
    }
    // Track pointer position during drag for pool-drop detection
    lastPointerRef.current = null;
    const onMove = (e: PointerEvent) => {
      lastPointerRef.current = { x: e.clientX, y: e.clientY };
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', () => window.removeEventListener('pointermove', onMove), { once: true });
  }, []);

  const handleDragEnd = useCallback((event: DragEndEvent) => {
    const { active, over } = event;
    setActiveItem(null);

    if (!currentPlan || !isDraft) return;

    const activeData = active.data.current;
    if (!activeData) return;

    // Case: Dropping a scheduled job onto the at-risk drawer → unschedule (same as pool drop)
    if (activeData.type === 'job' && over?.id === 'at-risk-drop') {
      const job = activeData.job as WorkPlanJob;
      removeJobMutation.mutate({ planId: currentPlan.id, jobId: job.id });
      return;
    }

    // Case 4 (checked first): Dragging calendar job back to pool via pointer coords.
    // We use raw pointer position rather than collision detection because the pool panel
    // and rightmost day column DOM rects overlap in the flex layout, making droppable
    // detection unreliable.
    if (activeData.type === 'job') {
      const poolRect = poolPanelRef.current?.getBoundingClientRect();
      const ptr = lastPointerRef.current;
      if (poolRect && ptr &&
          ptr.x >= poolRect.left && ptr.x <= poolRect.right &&
          ptr.y >= poolRect.top  && ptr.y <= poolRect.bottom) {
        const job = activeData.job as WorkPlanJob;
        removeJobMutation.mutate({ planId: currentPlan.id, jobId: job.id });
        return;
      }
    }

    // Case 4b: Dragging an entire BUNDLE back to the pool to unschedule
    // every constituent job in one motion. Same pointer-based detection
    // as individual jobs since the pool panel overlaps the rightmost
    // day column in the flex layout.
    if (activeData.type === 'bundle') {
      const poolRect = poolPanelRef.current?.getBoundingClientRect();
      const ptr = lastPointerRef.current;
      if (poolRect && ptr &&
          ptr.x >= poolRect.left && ptr.x <= poolRect.right &&
          ptr.y >= poolRect.top  && ptr.y <= poolRect.bottom) {
        const bundleJobs = (activeData.jobs || []) as WorkPlanJob[];
        if (bundleJobs.length > 0) {
          // One bulk request instead of one per job — the whole bundle
          // disappears from the day in a single optimistic update.
          bulkRemoveJobsMutation.mutate({
            planId: currentPlan.id,
            jobIds: bundleJobs.map((j) => j.id),
          });
          message.success(
            `Unscheduled ${bundleJobs.length} job${bundleJobs.length !== 1 ? 's' : ''} — returned to pool`
          );
        }
        return;
      }
    }

    // Also support dropping a bundle onto the at-risk drawer to unschedule
    if (activeData.type === 'bundle' && over?.id === 'at-risk-drop') {
      const bundleJobs = (activeData.jobs || []) as WorkPlanJob[];
      if (bundleJobs.length > 0) {
        bulkRemoveJobsMutation.mutate({
          planId: currentPlan.id,
          jobIds: bundleJobs.map((j) => j.id),
        });
        message.success(
          `Unscheduled ${bundleJobs.length} job${bundleJobs.length !== 1 ? 's' : ''}`
        );
      }
      return;
    }

    if (!over) return;

    const overData = over.data.current;
    if (!overData) return;

    // Case 1: Moving job from pool to day
    if (activeData.type === 'pool-job' && overData.type === 'day') {
      const job = activeData.job;
      const targetDay = overData.day as WorkPlanDay;
      const targetBerth = overData.berth as Berth;
      const jobType = activeData.jobType as string;

      // Handle SAP orders specially (PRM tab uses jobType 'sap', but SAP defects come with jobType 'defect' + order_number)
      const isSAPOrder = jobType === 'sap' || (job.order_number && job.status === 'pending');

      // Ali, 2026-09-09: dropping one job used to drag every other open job for
      // the same machine in with it. Now the server is told NOT to sweep, and
      // hands back the list so he can choose. askAbout carries the words the
      // dialog needs — the mutation only knows ids.
      const askAbout = {
        equipmentName: job.equipment?.name || (job as any).equipment_name,
        dayLabel: dayjs(targetDay.date).format('ddd D MMM'),
      };
      // Inspections A (2026-12-04): the machine is being inspected that day too.
      if (isInspectedOn(targetDay.date, askAbout.equipmentName)) {
        message.info(t('insp_more.same_machine', { machine: askAbout.equipmentName, day: askAbout.dayLabel }), 6);
      }

      if (isSAPOrder && job.id) {
        scheduleSAPMutation.mutate({
          planId: currentPlan.id,
          sapOrderId: job.id,
          dayId: targetDay.id,
          berth: targetBerth,
          sourceJob: job,   // used to render the optimistic placeholder card
          autoGroup: false,
          askAbout,
        });
      } else {
        // Regular job from pool — resolve equipment_id even for defect pool items
        const equipmentId = job.equipment?.id || (job as any).defect?.equipment_id_direct || (job as any).defect?.equipment?.id;
        const defectId = job.defect?.id || (job as any).defect_id;
        const inspectionAssignmentId = job.assignment?.id;
        // Inspections default to 20 min (0.333h); other jobs default to 4h
        const estimatedHours = jobType === 'inspection' ? (job.estimated_hours || 0.333) : (job.estimated_hours || 4);

        addJobMutation.mutate({
          planId: currentPlan.id,
          dayId: targetDay.id,
          jobType: jobType as JobType,
          berth: targetBerth,
          equipmentId,
          defectId,
          inspectionAssignmentId,
          estimatedHours,
          sourceJob: job,   // used to render the optimistic placeholder card
          autoGroup: false,
          askAbout,
        });
      }
    }

    // Case 2: Moving job between days
    if (activeData.type === 'job' && overData.type === 'day') {
      const job = activeData.job as WorkPlanJob;
      const targetDay = overData.day as WorkPlanDay;
      const sourceDayId = activeData.dayId;

      if (sourceDayId !== targetDay.id) {
        moveMutation.mutate({
          planId: currentPlan.id,
          jobId: job.id,
          targetDayId: targetDay.id,
        });
      }
    }

    // Case 2b: Moving an ENTIRE BUNDLE between days
    // A bundle is a group of jobs sharing the same equipment_id rendered
    // as one card. Dragging it moves every constituent job to the target
    // day in one motion — faster than dragging each job individually.
    if (activeData.type === 'bundle' && overData.type === 'day') {
      const bundleJobs = (activeData.jobs || []) as WorkPlanJob[];
      const targetDay = overData.day as WorkPlanDay;
      const sourceDayId = activeData.dayId;

      if (sourceDayId !== targetDay.id && bundleJobs.length > 0) {
        // One bulk request for the whole bundle. Previously this fired one
        // mutation per job, each with its own invalidation and refetch, so a
        // 5-job bundle cost 5 round-trips before the cards settled.
        // The success message (with Undo) comes from the mutation itself.
        bulkMoveJobsMutation.mutate({
          planId: currentPlan.id,
          jobIds: bundleJobs.map((j) => j.id),
          targetDayId: targetDay.id,
        });
      }
    }

    // Case 3: Dropping employee on a job
    if (activeData.type === 'employee' && overData.type === 'job') {
      const user = activeData.user;
      const job = overData.job as WorkPlanJob;

      // Check if user is on leave for this job's day
      const jobDay = currentPlan?.days?.find((d: any) => d.id === job.work_plan_day_id);
      const leaveDates = userLeaveDatesMap.get(user.id);
      if (jobDay && leaveDates?.has(jobDay.date)) {
        message.warning(`${user.full_name} is on leave on ${jobDay.date}. Cannot assign to this day.`);
        return;
      }

      // Show modal to choose Lead or Member
      setPendingAssignment({ kind: 'job', job, user });
      setAssignModalOpen(true);
    }

    // Case 3a-ii: Dropping an employee on ONE OPERATION of a job.
    //
    // Ali, 2026-09-15, asking for the operations under the job "so i can easly
    // assign people". No Lead/Member dialog here: a line is one man's piece of
    // work, and the lead is a property of the ORDER, which he already has.
    if (activeData.type === 'employee' && overData.type === 'operation') {
      const user = activeData.user;
      const job = overData.job as WorkPlanJob;
      const op = overData.operation;

      // Same leave check as the job drop. A man on leave cannot be given a line
      // any more than he can be given an order.
      const jobDay = currentPlan?.days?.find((d: any) => d.id === job.work_plan_day_id);
      const leaveDates = userLeaveDatesMap.get(user.id);
      if (jobDay && leaveDates?.has(jobDay.date)) {
        message.warning(`${user.full_name} is on leave on ${jobDay.date}. Cannot assign to this day.`);
        return;
      }

      assignOperationMutation.mutate({ jobId: job.id, taskId: op.id, userId: user.id });
      return;
    }

    // Case 3b: Dropping employee on a whole BUNDLE — staff every job on the card
    if (activeData.type === 'employee' && overData.type === 'bundle-target') {
      const user = activeData.user;
      const bundleJobs = (overData.jobs || []) as WorkPlanJob[];
      if (bundleJobs.length === 0) return;

      // All jobs on a bundle share one day, so one leave check covers them all
      const day = currentPlan?.days?.find((d: any) => d.id === overData.dayId);
      const leaveDates = userLeaveDatesMap.get(user.id);
      if (day && leaveDates?.has(day.date)) {
        message.warning(`${user.full_name} is on leave on ${day.date}. Cannot assign to this day.`);
        return;
      }

      setBundleTicked(defaultBundleJobIds(user, bundleJobs));
      setPendingAssignment({
        kind: 'bundle',
        user,
        jobs: bundleJobs,
        equipmentName: overData.equipmentName || 'this equipment',
        dayId: overData.dayId,
      });
      setAssignModalOpen(true);
    }
  }, [currentPlan, isDraft, addJobMutation, moveMutation, scheduleSAPMutation, removeJobMutation, isInspectedOn,
      bulkMoveJobsMutation, bulkRemoveJobsMutation, userLeaveDatesMap]);

  /**
   * Add the related jobs the planner ticked.
   *
   * No new bulk endpoint: this reuses the two calls the board already makes,
   * with auto_group false on every one of them. That last part matters — without
   * it, adding a related defect would set off ANOTHER sweep and pull the rest of
   * the machine's work in behind the planner's back, which is the exact thing he
   * asked to stop.
   *
   * One at a time and awaited, so a failure halfway is visible rather than a
   * half-filled day nobody was told about. N here is one machine's open work.
   */
  // Putting one person on ONE line of an order. The server also puts him on the
  // JOB — /my-plan finds a worker's week through the job's assignments, so a man
  // placed only on a line would open his phone to an empty day.
  const assignOperationMutation = useMutation({
    mutationFn: (v: { jobId: number; taskId: number; userId: number }) =>
      jobSubTasksApi.assignToOperation(v.jobId, v.taskId, v.userId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['plan-job-sub-tasks', currentPlan?.id] });
      queryClient.invalidateQueries({ queryKey: planQueryKey });
    },
    onError: (err: any) => {
      message.error(err?.response?.data?.message || 'Could not assign to that operation');
    },
  });

  const addChosenRelated = useCallback(async (chosen: RelatedJobCandidate[]) => {
    if (!currentPlan || !relatedPrompt) return;
    setRelatedBusy(true);
    let added = 0;
    // ONE FAILURE USED TO CANCEL EVERY JOB BEHIND IT. The loop awaited inside a
    // single try/catch, so the first rejection left the rest unattempted — and
    // the rejection was reliable: a defect was sent with no equipment_id, which
    // `POST /jobs` refuses, and defects are listed FIRST. Ali, 2026-09-13:
    // "i choose drag all related job with, but not all comming".
    //
    // Per item now, so the order of the list stops mattering, and whatever could
    // not be added is NAMED rather than counted.
    const failed: string[] = [];
    try {
      for (const c of chosen) {
        try {
          if (c.kind === 'sap') {
            await scheduleSAPMutation.mutateAsync({
              planId: currentPlan.id,
              sapOrderId: c.id,
              dayId: relatedPrompt.dayId,
              berth: relatedPrompt.berth,
              // equipment_id + name: the instant card is grouped into the machine's
              // bundle by equipment_id. Without them each related order landed as
              // its own lone card until the refetch filled them in (Ali, 2026-11-29:
              // "first it shows each alone then after some time become a bundle").
              sourceJob: { description: c.description, order_number: c.reference,
                           estimated_hours: c.estimated_hours, job_type: c.job_type,
                           equipment_id: c.equipment_id ?? undefined,
                           equipment_name: relatedPrompt.equipmentName },
              autoGroup: false,
            });
          } else {
            await addJobMutation.mutateAsync({
              planId: currentPlan.id,
              dayId: relatedPrompt.dayId,
              jobType: 'defect' as JobType,
              berth: (relatedPrompt.berth || 'both') as Berth,
              // The server stamps this on every candidate. Without it the add is
              // refused outright — see RelatedJobCandidate.equipment_id.
              equipmentId: c.equipment_id ?? undefined,
              defectId: c.id,
              estimatedHours: c.estimated_hours || 2,
              sourceJob: { description: c.description, equipment_name: relatedPrompt.equipmentName },
              autoGroup: false,
            });
          }
          added += 1;
        } catch {
          failed.push(c.reference || c.description || `#${c.id}`);
        }
      }
      if (failed.length === 0) {
        message.success(`Added ${added} job${added !== 1 ? 's' : ''} to the day`);
      } else if (added > 0) {
        message.warning(
          `Added ${added}. Could not add: ${failed.join(', ')}`, 6);
      } else {
        message.error(`Could not add: ${failed.join(', ')}`, 6);
      }
    } finally {
      setRelatedBusy(false);
      setRelatedPrompt(null);
      queryClient.invalidateQueries({ queryKey: planQueryKey });
    }
  }, [currentPlan, relatedPrompt, scheduleSAPMutation, addJobMutation, queryClient, planQueryKey]);

  const handleCreatePlan = (values: any) => {
    const weekStart = values.week_start.startOf('week').format('YYYY-MM-DD');
    createMutation.mutate({ week_start: weekStart, notes: values.notes });
  };

  const handleImport = (file: File) => {
    if (!currentPlan) {
      message.error('Please create or select a work plan first');
      return false;
    }
    if (!isDraft) {
      message.error('Cannot import to a published plan');
      return false;
    }
    importMutation.mutate({ planId: currentPlan.id, file });
    return false;
  };

  // useCallback so memoized BundleCards don't re-render on every parent render
  /** A job a planner typed in, with no origin outside this plan — `MAN-...`
   *  placeholders included. The SERVER decides (`is_manually_added()` in
   *  app/utils/manual_jobs.py) and sends `is_manual`; the board never re-derives
   *  it, because a copy that drifted is what once hid the delete button. */
  const isManuallyAddedJob = (job: WorkPlanJob | null): boolean => !!job?.is_manual;

  const handleJobClick = useCallback((job: WorkPlanJob) => {
    setSelectedJob(job);
    setJobDetailsModalOpen(true);
  }, []);

  // Stable identity: BundleCard is memoised and compares this prop.
  const circleUnassign = circleUnassignMutation.mutate;
  const planIdForCircles = currentPlan?.id;
  const handleCircleUnassign = useCallback((job: WorkPlanJob, assignment: WorkPlanAssignment) => {
    if (!planIdForCircles) return;
    circleUnassign({ planId: planIdForCircles, jobId: job.id, assignment });
  }, [circleUnassign, planIdForCircles]);

  const handleAssign = (isLead: boolean) => {
    if (!pendingAssignment || !currentPlan) return;

    if (pendingAssignment.kind === 'bundle') {
      const ticked = pendingAssignment.jobs.filter(j => bundleTicked.includes(j.id));
      if (ticked.length === 0) return;
      bulkAssignMutation.mutate({
        planId: currentPlan.id,
        jobIds: ticked.map(j => j.id),
        userId: pendingAssignment.user.id,
        isLead,
        user: pendingAssignment.user,   // rendered optimistically on the cards
      });
      return;
    }

    assignMutation.mutate({
      planId: currentPlan.id,
      jobId: pendingAssignment.job.id,
      userId: pendingAssignment.user.id,
      isLead,
      user: pendingAssignment.user,   // rendered optimistically on the card
    });
  };

  /** The jobs the dropped man can SUPERVISE: those he is not working on. A
   *  supervisor "watches over it — not one of the workers" (Ali, 2026-09-23),
   *  so a man already on a job's team is never made its watcher as well. */
  const supervisableJobs = (pa: PendingAssignment | null): WorkPlanJob[] => {
    if (!pa) return [];
    const jobs = pa.kind === 'bundle' ? pa.jobs : [pa.job];
    return jobs.filter((j) => !(j.assignments || []).some((a) => a.user_id === pa.user.id));
  };

  const handleAssignSupervisor = () => {
    if (!pendingAssignment || !currentPlan) return;
    const jobs = supervisableJobs(pendingAssignment);
    if (jobs.length === 0) return;
    supervisorMutation.mutate({
      planId: currentPlan.id,
      jobIds: jobs.map((j) => j.id),
      userId: pendingAssignment.user.id,
    });
  };

  // Get jobs for current berth
  const getJobsForBerth = (day: WorkPlanDay): WorkPlanJob[] => {
    const jobs = berth === 'east'
      ? [...(day.jobs_east || []), ...(day.jobs_both || [])]
      : [...(day.jobs_west || []), ...(day.jobs_both || [])];
    // Filter out old inspection jobs — inspections now show in InspectionSummaryBar
    return jobs.filter(j => j.job_type !== 'inspection');
  };

  // Team column config for rendering
  const teamColumnConfig = [
    { key: 'engineers', label: 'Engineers', emoji: '🔧', color: '#1890ff', users: teamColumns.engineers },
    { key: 'specMech', label: 'Spec (Mech)', emoji: '⚙️', color: '#52c41a', users: teamColumns.specMech },
    { key: 'specElec', label: 'Spec (Elec)', emoji: '⚡', color: '#faad14', users: teamColumns.specElec },
    { key: 'inspMech', label: 'Insp (Mech)', emoji: '🔍', color: '#722ed1', users: teamColumns.inspMech },
    { key: 'inspElec', label: 'Insp (Elec)', emoji: '⚡', color: '#eb2f96', users: teamColumns.inspElec },
    { key: 'maintenance', label: 'Maintenance', emoji: '🛠️', color: '#fa8c16', users: teamColumns.maintenance },
    ...(teamColumns.other.length > 0 ? [{ key: 'other', label: 'Other', emoji: '👤', color: '#8c8c8c', users: teamColumns.other }] : []),
  ];

  // Groups shown in the team pool (engineers have their own list; the trade buttons narrow it).
  const shownTeamGroups = teamColumnConfig
    .filter(col => col.key !== 'engineers')
    .filter(col => {
      if (teamPoolDisc === 'all') return true;
      if (col.key === 'maintenance' || col.key === 'other') return true; // always show
      if (teamPoolDisc === 'mechanical') return ['specMech', 'inspMech'].includes(col.key);
      return ['specElec', 'inspElec'].includes(col.key);
    });
  // Any filter (trade, berth, name, day) opens every group still shown, so a match never hides
  // inside a closed group (Ali, 2026-12-03: "mech elect ... all users disappear").
  const teamPoolFiltering = !!(teamPoolSearch || teamPoolDay)
    || teamPoolDisc !== 'all' || teamPoolBerth !== 'all';
  const openTeamGroupKeys = shownTeamGroups
    .filter(col => isGroupOpen(col.key, teamOpenGroups, shownTeamGroups[0]?.key, false))
    .map(col => col.key);


  // Pointer-first collision: if pointer is inside a droppable rect, prefer that over closest center.
  // This ensures dragging back to the Jobs Pool panel works even when calendar columns dominate.
  const customCollision = useCallback((args: Parameters<typeof pointerWithin>[0]) => {
    let hits = pointerWithin(args);
    if (hits.length > 0) {
      // Only an EMPLOYEE drag may land on a whole bundle (to staff every job on
      // the card). For job / bundle / pool-job drags the bundle target must be
      // invisible — otherwise dragging a job over a day that contains a bundle
      // would resolve to the bundle instead of the day, overData.type would not
      // be 'day', and handleDragEnd Case 1/2/2b would silently do nothing.
      const activeType = args.active.data.current?.type;
      if (activeType !== 'employee') {
        hits = hits.filter(h => !String(h.id).startsWith('droppable-bundle-'));
      }

      // Priority 1: Pool panel — drag job back to pool
      const poolHit = hits.find(h => h.id === 'job-pool-drop');
      if (poolHit) return [poolHit];
      // Priority 2: At-risk drawer — drag scheduled job to unschedule it
      const atRiskHit = hits.find(h => h.id === 'at-risk-drop');
      if (atRiskHit) return [atRiskHit];
      // Priority 3: ONE OPERATION of a job — the innermost target there is.
      //
      // The operation rows are rendered INSIDE the element that carries the
      // `droppable-job-` ref, so pointerWithin returns BOTH and the job would
      // win every time on the next line — a drop on a line would silently
      // assign the whole order instead. Nesting a droppable inside a droppable
      // only works if the priority list says which one is meant.
      //
      // Only an employee drag: dragging the JOB itself must still resolve to
      // the day, exactly as the bundle filter above already ensures.
      if (activeType === 'employee') {
        const operationHit = hits.find(h => String(h.id).startsWith('operation-'));
        if (operationHit) return [operationHit];
      }
      // Priority 4: Job droppables — employee dragged onto ONE job card.
      // Deliberately ABOVE the bundle target so per-job assignment still wins
      // when the pointer is over a specific row.
      const jobHit = hits.find(h => String(h.id).startsWith('droppable-job-'));
      if (jobHit) return [jobHit];
      // Priority 5: Bundle target — employee dropped anywhere else on the card
      const bundleHit = hits.find(h => String(h.id).startsWith('droppable-bundle-'));
      if (bundleHit) return [bundleHit];
      if (hits.length > 0) return hits;
    }
    return closestCenter(args);
  }, []);

  return (
    <>
    <DndContext
      sensors={sensors}
      collisionDetection={customCollision}
      onDragStart={handleDragStart}
      onDragEnd={handleDragEnd}
      // Auto-scroll OFF while dragging a person onto a job.
      //
      // dnd-kit scrolls a container when the pointer nears its edge. Moving a
      // JOB needs that — the day you are aiming at may be off-screen. Dropping
      // a WORKER does not: the job is already on screen, you are just aiming at
      // it. On an iPad the finger is large and the day column narrow, so the
      // edge was being grazed constantly and the column slid away mid-drop —
      // Ali kept landing the worker on the wrong job.
      autoScroll={activeItem?.type !== 'employee'}
    >
      {/* Fix Ant Design Tabs so children can flex + scroll properly */}
      <style>{`
        .wp-right-panel .ant-tabs { display: flex; flex-direction: column; flex: 1; overflow: hidden; height: 100%; }
        .wp-right-panel .ant-tabs-content-holder { flex: 1; overflow: hidden; display: flex; flex-direction: column; }
        .wp-right-panel .ant-tabs-content { flex: 1; overflow: hidden; display: flex; flex-direction: column; height: 100%; }
        .wp-right-panel .ant-tabs-tabpane { flex: 1; overflow: hidden; display: flex; flex-direction: column; height: 100%; }
        .wp-right-panel .ant-tabs-tabpane-active { flex: 1; overflow: hidden; display: flex; flex-direction: column; }
        .wp-right-panel .ant-tabs-tabpane-hidden { display: none !important; }
        @media (max-width: 1440px) {
          .wp-view-toggle .wp-view-label { display: none; }
          .wp-right-panel-container { width: 240px !important; min-width: 240px !important; }
          .wp-day-columns { gap: 3px !important; padding: 4px 6px 6px !important; }
          .wp-day-header { padding: 4px 6px !important; }
          .wp-day-date { font-size: 14px !important; }
          .wp-health-stat-number { font-size: 16px !important; }
          .wp-health-stat { min-width: 60px !important; margin-right: 12px !important; }
        }
        @media (max-width: 1280px) {
          .wp-autoschedule-label { display: none; }
          .wp-health-contextual { display: none; }
        }
      `}</style>
      <div style={{ minWidth: 1024, width: '100%', overflowX: 'auto' }}>
      <div style={{ display: 'flex', flexDirection: 'row', height: 'calc(100vh - 52px)', overflow: 'hidden', minWidth: 1024 }}>
        {/* ── LEFT COLUMN: toolbar, bars, calendar ── */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', minWidth: 0 }}>

        {/* COMPACT TOOLBAR */}
        {/* flexWrap is load-bearing on an iPad.
            This row sits in the left column (flex:1, minWidth:0, overflow:hidden)
            beside the 300px pool panel, so on a 1024-wide board it gets ~724px.
            Both button groups were flexShrink:0 with no wrap, so the right-hand
            group ran past the column edge and was clipped exactly at the panel —
            which is Ali seeing Publish "hiding under the pool". Wrapping puts it
            on a second line instead of nowhere. */}
        <div style={{ padding: '8px 16px', borderBottom: '1px solid #f0f0f0', background: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexShrink: 0, gap: 12, flexWrap: 'wrap', rowGap: 8 }}>

          {/* Left side: Week Nav + View Toggle */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
            <Space size={4}>
              <Button size="small" icon={<LeftOutlined />} onClick={() => setWeekOffset(o => o - 1)} />
              <Text strong style={{ fontSize: 13, minWidth: 170, textAlign: 'center', display: 'inline-block' }}>
                {currentWeekStart.format('MMM D')} - {currentWeekStart.add(6, 'day').format('MMM D, YYYY')}
              </Text>
              <Button size="small" icon={<RightOutlined />} onClick={() => setWeekOffset(o => o + 1)} />
              {weekOffset !== 0 && <Button type="link" size="small" onClick={() => setWeekOffset(0)}>Today</Button>}
            </Space>
            <div className="wp-view-toggle"><ViewToggle value={viewMode} onChange={setViewMode} /></div>
            <PlanModeToggle />
            {aiPlanning && <AgentRunsButton planId={currentPlan?.id} weekStart={weekStartStr} />}
          </div>

          {/* Right side: primary actions only */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>

            {/* Smart Plan Generator */}
            {currentPlan && isDraft && !aiPlanning && (
              <GeneratePlanButton
                planId={currentPlan.id}
                planStatus={currentPlan.status}
                onGenerated={(result) => {
                  setGenerationResult(result);
                  setSmartPlanScore(result.score);
                  setShowActionBar(true);
                  // Refresh BOTH the plan AND the pool so newly scheduled jobs leave the pool
                  queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
                  queryClient.invalidateQueries({ queryKey: ['defects'] });
                  refetch();
                }}
              />
            )}

            {/* Clear All Jobs (admin + engineer) */}
            {currentPlan && isDraft && (<>
              <WeekHealthButton planId={currentPlan.id} onOpenJob={(jobId) => {
                const job = (currentPlan?.days || []).flatMap((d: any) =>
                  [...(d.jobs_east || []), ...(d.jobs_west || []), ...(d.jobs_both || [])])
                  .find((j: any) => j.id === jobId);
                if (job) handleJobClick(job);
              }} />
              <Popconfirm
                title="Clear ALL jobs from this plan?"
                onOpenChange={async (opening) => {
                  // Admin A (2026-12-04): real numbers BEFORE anything is deleted.
                  if (!opening) { setClearPreview(null); return; }
                  try {
                    setClearPreview((await workPlansApi.previewClearAllJobs(currentPlan.week_start)).data);
                  } catch { setClearPreview(null); }
                }}
                description={
                  <div style={{ maxWidth: 280 }}>
                    {clearPreview ? (
                      <p style={{ margin: 0, marginBottom: 4 }}>
                        {t('week_health.clear_preview', {
                          del: clearPreview.would_delete, worked: clearPreview.kept_worked,
                          locked: clearPreview.kept_locked, back: clearPreview.sap_orders_back_to_pool })}
                      </p>
                    ) : null}
                    <p style={{ margin: 0, marginBottom: 4 }}>
                      This will <strong>delete every job</strong> from the current week.
                    </p>
                    <p style={{ margin: 0, fontSize: 12, color: '#8c8c8c' }}>
                      SAP orders return to the pool. Manual + auto-generated jobs are removed.
                      You can regenerate after.
                    </p>
                  </div>
                }
                okText="Yes, Clear All"
                okType="danger"
                cancelText="Cancel"
                onConfirm={async () => {
                  try {
                    const weekStart = currentPlan.week_start; // YYYY-MM-DD
                    const res = await workPlansApi.clearAllJobs(weekStart);
                    const deleted = res.data?.deleted ?? 0;
                    const sapReset = res.data?.sap_orders_reset ?? 0;
                    message.success(
                      `Cleared ${deleted} job${deleted !== 1 ? 's' : ''}` +
                      (sapReset > 0 ? ` • ${sapReset} SAP order${sapReset !== 1 ? 's' : ''} returned to pool` : '')
                    );
                    setGenerationResult(null);
                    setSmartPlanScore(null);
                    setShowActionBar(false);
                    // Refresh BOTH the work plan AND the pool sidebar so cleared jobs reappear in the pool
                    queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
                    queryClient.invalidateQueries({ queryKey: ['work-plans'] });
                    queryClient.invalidateQueries({ queryKey: ['defects'] });
                    refetch();
                  } catch (err: any) {
                    const errorMsg = err?.response?.data?.message || err?.message || 'Clear failed';
                    message.error(errorMsg);
                  }
                }}
              >
                <Button
                  size="small"
                  danger
                  disabled={aiPlanning}
                  icon={<DeleteOutlined />}
                  style={{ fontWeight: 500 }}
                >
                  Clear All
                </Button>
              </Popconfirm>
              </>
            )}

            {/* Auto-Schedule */}
            {currentPlan && isDraft && !aiPlanning && (
              <Button
                size="small"
                type="primary"
                style={{ background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)', borderColor: '#667eea' }}
                onClick={() => {
                  Modal.confirm({
                    title: 'Auto-Schedule Jobs',
                    content: (
                      <div>
                        <p>This will automatically distribute all jobs from the pool to the calendar based on:</p>
                        <ul>
                          <li>Critical jobs first (overdue {'>'} 100h or {'>'} 7 days)</li>
                          <li>Then overdue jobs</li>
                          <li>Then by priority (urgent &rarr; high &rarr; normal &rarr; low)</li>
                          <li>Balanced across days (max ~8h/day per berth)</li>
                        </ul>
                        <p style={{ marginTop: 12, color: '#8c8c8c' }}>Weekends will be skipped.</p>
                      </div>
                    ),
                    okText: 'Auto-Schedule',
                    cancelText: 'Cancel',
                    onOk: () => autoScheduleMutation.mutate({ include_weekends: false, max_hours_per_day: 8 }),
                  });
                }}
                loading={autoScheduleMutation.isPending}
              >
                <span className="wp-autoschedule-label">Auto-Schedule</span>
              </Button>
            )}

            {/* Actions Dropdown */}
            <Dropdown
              menu={{
                items: [
                  {
                    key: 'import',
                    label: 'Import SAP Orders',
                    icon: <FileExcelOutlined />,
                    onClick: () => setImportModalOpen(true),
                    disabled: !currentPlan || !isDraft,
                  },
                  {
                    key: 'download-template',
                    label: 'Download SAP Template',
                    icon: <DownloadOutlined />,
                    onClick: () => {
                      window.open(workPlansApi.getSAPImportTemplateUrl(), '_blank');
                    },
                  },
                  { type: 'divider' },
                  {
                    key: 'copy-from-week',
                    label: 'Copy from Previous Week',
                    icon: <CopyOutlined />,
                    onClick: () => setCopyWeekModalOpen(true),
                    disabled: !currentPlan || !isDraft,
                  },
                  {
                    key: 'auto-schedule-weekends',
                    label: 'Auto-Schedule (Include Weekends)',
                    icon: <CalendarOutlined />,
                    onClick: () => {
                      if (currentPlan) {
                        Modal.confirm({
                          title: 'Auto-Schedule Including Weekends',
                          content: 'This will schedule jobs on Saturday and Sunday as well.',
                          onOk: () => autoScheduleMutation.mutate({ include_weekends: true, max_hours_per_day: 8 }),
                        });
                      }
                    },
                    disabled: !currentPlan || !isDraft,
                  },
                  { type: 'divider' },
                  {
                    key: 'publish',
                    label: 'Publish Plan',
                    icon: <SendOutlined />,
                    onClick: () => {
                      if (currentPlan) {
                        Modal.confirm({
                          title: 'Publish Work Plan?',
                          content: 'This will notify all assigned employees via email.',
                          onOk: () => publishMutation.mutate(currentPlan.id),
                        });
                      }
                    },
                    disabled: !currentPlan || !isDraft,
                  },
                  {
                    key: 'revise',
                    label: 'Revise Published Plan',
                    icon: <SwapOutlined />,
                    onClick: () => {
                      if (currentPlan) {
                        Modal.confirm({
                          title: 'Revise Work Plan?',
                          content: 'This will revert the plan to draft so you can make changes. All assigned employees will be notified. You can re-publish when done.',
                          okText: 'Yes, Revise',
                          okType: 'danger',
                          onOk: () => reviseMutation.mutate(currentPlan.id),
                        });
                      }
                    },
                    disabled: !currentPlan || isDraft,
                  },
                  {
                    key: 'pdf',
                    label: 'Download PDF',
                    icon: <FilePdfOutlined />,
                    onClick: async () => {
                      if (currentPlan?.pdf_url) {
                        try {
                          const lang = (i18n.language || 'en').startsWith('ar') ? 'ar' : 'en';
                          const resp = await getApiClient().get(
                            `/api/work-plans/${currentPlan.id}/download-pdf`,
                            { responseType: 'blob', params: { lang } },
                          );
                          const blob = new Blob([resp.data], { type: 'application/pdf' });
                          const url = URL.createObjectURL(blob);
                          const a = document.createElement('a');
                          a.href = url;
                          a.download = `work-plan-${currentPlan.id}.pdf`;
                          a.target = '_blank';
                          a.rel = 'noopener noreferrer';
                          document.body.appendChild(a);
                          a.click();
                          document.body.removeChild(a);
                          setTimeout(() => URL.revokeObjectURL(url), 10000);
                        } catch { message.error('Failed to download PDF'); }
                      } else {
                        message.info('PDF not available — click Regenerate PDF first');
                      }
                    },
                    disabled: !currentPlan?.pdf_url,
                  },
                ],
              }}
            >
              <Button size="small" icon={<SettingOutlined />}>Actions</Button>
            </Dropdown>

            {currentPlan && (
              <>
                {currentPlan.pdf_url && (
                  <Button
                    size="small"
                    icon={<FilePdfOutlined />}
                    onClick={async () => {
                      try {
                        const lang = (i18n.language || 'en').startsWith('ar') ? 'ar' : 'en';
                        const resp = await getApiClient().get(
                          `/api/work-plans/${currentPlan.id}/download-pdf`,
                          { responseType: 'blob', params: { lang } },
                        );
                        const blob = new Blob([resp.data], { type: 'application/pdf' });
                        const url = URL.createObjectURL(blob);
                        const a = document.createElement('a');
                        a.href = url;
                        a.download = `work-plan-${currentPlan.id}.pdf`;
                        a.target = '_blank';
                        a.rel = 'noopener noreferrer';
                        document.body.appendChild(a);
                        a.click();
                        document.body.removeChild(a);
                        setTimeout(() => URL.revokeObjectURL(url), 10000);
                      } catch { message.error('Failed to download PDF'); }
                    }}
                    style={{ color: '#ff4d4f', borderColor: '#ff4d4f' }}
                  >
                    PDF
                  </Button>
                )}
                <Button
                  size="small"
                  icon={<FilePdfOutlined />}
                  loading={generatePdfMutation.isPending}
                  onClick={() => setPdfFilterModalOpen(true)}
                >
                  {currentPlan.pdf_url ? 'Regenerate PDF' : 'Generate PDF'}
                </Button>
              </>
            )}

            {currentPlan && isDraft && (
              <Popconfirm
                title="Publish Work Plan?"
                description="This will notify all assigned employees."
                onConfirm={() => publishMutation.mutate(currentPlan.id)}
                okText="Publish"
                cancelText="Cancel"
              >
                <Button size="small" type="primary" icon={<SendOutlined />} loading={publishMutation.isPending} style={{ background: '#52c41a', borderColor: '#52c41a' }}>
                  Publish
                </Button>
              </Popconfirm>
            )}

            {currentPlan && !isDraft && (
              <Popconfirm
                title="Revise Published Plan?"
                description="This will revert to draft for editing. Users will be notified."
                onConfirm={() => reviseMutation.mutate(currentPlan.id)}
                okText="Yes, Revise"
                okType="danger"
                cancelText="Cancel"
              >
                <Button size="small" icon={<SwapOutlined />} loading={reviseMutation.isPending}>
                  Revise
                </Button>
              </Popconfirm>
            )}

            {!currentPlan && (
              <Button size="small" type="primary" icon={<PlusOutlined />} onClick={() => setCreateModalOpen(true)}>New Plan</Button>
            )}

            {/* Panel toggle */}
            <Tooltip title={rightPanelVisible ? 'Hide Panel' : 'Show Panel'}>
              <Button
                size="small"
                icon={rightPanelVisible ? <RightOutlined /> : <LeftOutlined />}
                onClick={() => setRightPanelVisible(v => !v)}
              />
            </Tooltip>
          </div>
        </div>

        {/* BERTH BAR: Row 1 — always visible (toggle + key alerts + actions) */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          padding: '4px 12px',
          borderBottom: statsExpanded ? 'none' : '1px solid #f0f0f0',
          background: '#fff',
          flexShrink: 0,
        }}>
          {/* Berth Toggle Buttons */}
          <div style={{ display: 'flex', gap: 0, border: '1px solid #d9d9d9', borderRadius: 6, overflow: 'hidden', flexShrink: 0 }}>
            <Button
              type={berth === 'east' ? 'primary' : 'default'}
              size="small"
              style={{ borderRadius: 0, borderRight: '1px solid #d9d9d9', minWidth: 100 }}
              onClick={() => setBerth('east')}
            >
              East Berth&nbsp;
              {currentPlan && (
                <Badge
                  count={(currentPlan.days || []).reduce((sum, d) => sum + (d.jobs_east?.length || 0) + (d.jobs_both?.length || 0), 0)}
                  size="small"
                  style={{ backgroundColor: berth === 'east' ? 'rgba(255,255,255,0.35)' : '#1890ff' }}
                />
              )}
            </Button>
            <Button
              type={berth === 'west' ? 'primary' : 'default'}
              size="small"
              style={{ borderRadius: 0, minWidth: 100 }}
              onClick={() => setBerth('west')}
            >
              West Berth&nbsp;
              {currentPlan && (
                <Badge
                  count={(currentPlan.days || []).reduce((sum, d) => sum + (d.jobs_west?.length || 0) + (d.jobs_both?.length || 0), 0)}
                  size="small"
                  style={{ backgroundColor: berth === 'west' ? 'rgba(255,255,255,0.35)' : '#52c41a' }}
                />
              )}
            </Button>
          </div>

          {/* The planner's PRM list (PRM_Overdue.xlsx) and the planners' availability
              mail (EQT_Availability.xlsx). Moved here from the top header — Ali,
              2026-11-29: "move them to the bar that has the east and west berth". */}
          <PrmOverdueButton />
          <EqtAvailabilityButton />
          <InspectionDefectsButton />
          {/* 👁 This week's supervisors — East / West day, Night (Ali, 2026-12-04). */}
          {currentPlan && <WeekSupervisorsButton planId={currentPlan.id} people={engineersList} />}
          {currentPlan && <MachinePicker planId={currentPlan.id} />}

          {/* Critical alert — always visible */}
          {currentPlan && weekStats && weekStats.unassigned > 0 && (
            <Tag color="error" style={{ fontSize: 10, margin: 0, cursor: 'default' }}>
              ⚠ {weekStats.unassigned} unassigned
            </Tag>
          )}

          {/* Status badge */}
          {currentPlan && (
            <Badge status={currentPlan.status === 'published' ? 'success' : 'warning'} text={<Text type="secondary" style={{ fontSize: 11 }}>{currentPlan.status.toUpperCase()} &bull; {currentPlan.total_jobs} jobs</Text>} />
          )}

          {/* A draft week that has already started is invisible to the crews.
              /my-plan matches published plans only, so every worker opens his
              phone to an empty day and has no way to tell why. On 2026-09-09
              that cost a morning: a man was reported as seeing nothing, and the
              plan simply had not been published.

              The badge beside this already says DRAFT, in 11px grey — it was
              there and it was missed, because nothing about it says "your team
              cannot see this". Only shown once the week has actually begun; a
              draft for next week is just work in progress. */}
          {currentPlan && isDraft && currentPlan.week_start <= todayISO && (
            <Tooltip title="Workers see only published plans. Until you publish, every one of them opens an empty day.">
              <Tag
                color="error"
                style={{ fontSize: 10, margin: 0, fontWeight: 700, cursor: 'default' }}
              >
                🔒 NOT VISIBLE TO THE TEAM
              </Tag>
            </Tooltip>
          )}

          {/* Spacer */}
          <div style={{ flex: 1 }} />

          {/* Right-aligned controls */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexShrink: 0 }}>
            <Switch checked={aiAssistanceEnabled} onChange={setAiAssistanceEnabled} checkedChildren={<RobotOutlined />} unCheckedChildren={<RobotOutlined />} size="small" />
            <Button size="small" icon={<BulbOutlined />} onClick={() => setAiDrawerOpen(true)} disabled={!aiAssistanceEnabled}>{t('plan_agent.hints')}</Button>
            <Button size="small" icon={<AlertOutlined />} onClick={() => setConflictPanelOpen(true)}>Conflicts</Button>
            {expandedDay && (
              <Button type="text" size="small" onClick={() => setExpandedDay(null)} style={{ fontSize: 11, color: '#8c8c8c' }}>
                ✕ Collapse
              </Button>
            )}
            <Button
              type="text"
              size="small"
              icon={statsExpanded ? <UpOutlined /> : <DownOutlined />}
              onClick={() => setStatsExpanded(v => !v)}
              style={{ fontSize: 11, color: '#8c8c8c' }}
            >
              Stats
            </Button>
          </div>
        </div>

        {/* BERTH BAR: Row 2 — collapsible stats (plan score + team availability + SAP) */}
        <div style={{
          overflow: 'hidden',
          maxHeight: statsExpanded ? 40 : 0,
          transition: 'max-height 0.25s ease',
          borderBottom: statsExpanded ? '1px solid #f0f0f0' : 'none',
          background: '#fafafa',
          flexShrink: 0,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '4px 12px' }}>
            {/* Plan Confidence Score */}
            {currentPlan && weekStats && weekStats.totalJobs > 0 && (
              <div style={{
                display: 'flex',
                alignItems: 'center',
                gap: 5,
                padding: '2px 8px',
                background: planScore >= 80 ? '#f6ffed' : planScore >= 50 ? '#fff7e6' : '#fff2f0',
                border: `1px solid ${planScore >= 80 ? '#b7eb8f' : planScore >= 50 ? '#ffd591' : '#ffccc7'}`,
                borderRadius: 12,
                flexShrink: 0,
              }}>
                <div style={{ width: 6, height: 6, borderRadius: '50%', background: planScore >= 80 ? '#52c41a' : planScore >= 50 ? '#fa8c16' : '#ff4d4f' }} />
                <Text style={{ fontSize: 11, fontWeight: 700, color: planScore >= 80 ? '#52c41a' : planScore >= 50 ? '#fa8c16' : '#ff4d4f' }}>{planScore}%</Text>
                <Text type="secondary" style={{ fontSize: 10 }}>Plan Score</Text>
              </div>
            )}

            {/* Team availability pills */}
            {currentPlan && (
              <>
                {discTeamFree.mechFree > 0 && (
                  <Tag color="orange" style={{ fontSize: 10, margin: 0, cursor: 'default' }}>
                    🔧 Mech: {discTeamFree.mechFree} free
                  </Tag>
                )}
                {discTeamFree.elecFree > 0 && (
                  <Tag color="purple" style={{ fontSize: 10, margin: 0, cursor: 'default' }}>
                    ⚡ Elec: {discTeamFree.elecFree} free
                  </Tag>
                )}
                {weekStats && weekStats.noSAP > 0 && (
                  <Tag color="red" style={{ fontSize: 10, margin: 0, cursor: 'default' }}>
                    📋 {weekStats.noSAP} no SAP
                  </Tag>
                )}
              </>
            )}
          </div>
        </div>

        {/* ── Smart Plan Score (shown after AI generation) ── */}
        {smartPlanScore && currentPlan && (
          <PlanScoreCard score={smartPlanScore} />
        )}

        {/* ── Smart Week Health Strip ─────────────────────────────── */}
        {weekStats && (() => {
          const assigned = weekStats.totalJobs - weekStats.unassigned;
          const assignedPct = weekStats.totalJobs > 0 ? Math.round((assigned / weekStats.totalJobs) * 100) : 100;
          const sapPct = weekStats.totalJobs > 0 ? Math.round(((weekStats.totalJobs - weekStats.noSAP) / weekStats.totalJobs) * 100) : 100;
          const avgHours = weekStats.totalHours / 5;
          // Health score: based on assignment + SAP coverage only (no hours penalty)
          const healthScore = Math.max(0, Math.round(
            100
            - (weekStats.unassigned / Math.max(weekStats.totalJobs, 1)) * 50
            - (weekStats.noSAP / Math.max(weekStats.totalJobs, 1)) * 40
          ));
          const health = healthScore >= 80
            ? { label: 'Plan Healthy', color: '#52c41a', bg: '#f6ffed', glow: 'rgba(82,196,26,0.3)' }
            : healthScore >= 50
            ? { label: 'Needs Attention', color: '#fa8c16', bg: '#fff7e6', glow: 'rgba(250,140,22,0.3)' }
            : { label: 'Action Required', color: '#ff4d4f', bg: '#fff2f0', glow: 'rgba(255,77,79,0.3)' };

          return (
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: 0,
              padding: '0 16px',
              borderBottom: '1px solid #f0f0f0',
              background: `linear-gradient(135deg, ${health.bg} 0%, #fff 60%)`,
              flexShrink: 0,
              height: 52,
            }}>
              {/* Health Pill */}
              <div style={{
                display: 'flex',
                alignItems: 'center',
                gap: 7,
                padding: '5px 12px',
                background: '#fff',
                borderRadius: 20,
                border: `1.5px solid ${health.color}`,
                boxShadow: `0 0 10px ${health.glow}`,
                marginRight: 16,
                whiteSpace: 'nowrap',
              }}>
                <div style={{
                  width: 8, height: 8, borderRadius: '50%',
                  background: health.color,
                  boxShadow: `0 0 6px ${health.color}`,
                }} />
                <Text style={{ fontSize: 11, fontWeight: 600, color: health.color }}>{health.label}</Text>
                <Text style={{ fontSize: 11, color: '#8c8c8c' }}>{healthScore}%</Text>
              </div>

              {/* Vertical divider */}
              <div style={{ width: 1, height: 32, background: '#e8e8e8', marginRight: 16, flexShrink: 0 }} />

              {/* Stat: Jobs */}
              <div className="wp-health-stat" style={{ display: 'flex', flexDirection: 'column', minWidth: 70, marginRight: 20 }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 4 }}>
                  <Text className="wp-health-stat-number" style={{ fontSize: 20, fontWeight: 700, color: '#262626', lineHeight: 1 }}>{weekStats.totalJobs}</Text>
                  <Text type="secondary" style={{ fontSize: 10 }}>jobs</Text>
                </div>
                <Text type="secondary" style={{ fontSize: 10, marginTop: 1 }}>This week</Text>
              </div>

              {/* Stat: Assigned (with bar) */}
              <div className="wp-health-stat" style={{ display: 'flex', flexDirection: 'column', minWidth: 90, marginRight: 20 }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 4 }}>
                  <Text className="wp-health-stat-number" style={{ fontSize: 20, fontWeight: 700, color: weekStats.unassigned > 0 ? '#fa8c16' : '#52c41a', lineHeight: 1 }}>
                    {assigned}
                  </Text>
                  <Text type="secondary" style={{ fontSize: 10 }}>/ {weekStats.totalJobs} assigned</Text>
                </div>
                <div style={{ height: 4, background: '#f0f0f0', borderRadius: 2, marginTop: 4, width: 80 }}>
                  <div style={{
                    height: 4, borderRadius: 2,
                    width: `${assignedPct}%`,
                    background: weekStats.unassigned > 0
                      ? 'linear-gradient(90deg, #fa8c16, #ffc53d)'
                      : 'linear-gradient(90deg, #52c41a, #95de64)',
                    transition: 'width 0.6s ease',
                  }} />
                </div>
              </div>

              {/* Stat: SAP coverage (with bar) */}
              <div className="wp-health-stat" style={{ display: 'flex', flexDirection: 'column', minWidth: 90, marginRight: 20 }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 4 }}>
                  <Text className="wp-health-stat-number" style={{ fontSize: 20, fontWeight: 700, color: weekStats.noSAP > 0 ? '#ff4d4f' : '#52c41a', lineHeight: 1 }}>
                    {weekStats.noSAP > 0 ? weekStats.noSAP : '✓'}
                  </Text>
                  <Text type="secondary" style={{ fontSize: 10 }}>{weekStats.noSAP > 0 ? 'no SAP #' : 'all SAP ok'}</Text>
                </div>
                <div style={{ height: 4, background: '#f0f0f0', borderRadius: 2, marginTop: 4, width: 80 }}>
                  <div style={{
                    height: 4, borderRadius: 2,
                    width: `${sapPct}%`,
                    background: weekStats.noSAP > 0
                      ? 'linear-gradient(90deg, #ff4d4f, #ff7875)'
                      : 'linear-gradient(90deg, #52c41a, #95de64)',
                    transition: 'width 0.6s ease',
                  }} />
                </div>
              </div>

              {/* At-Risk Jobs */}
              {atRiskJobs.length > 0 && (
                <Badge count={atRiskJobs.length} size="small" offset={[-2, 2]} style={{ flexShrink: 0 }}>
                  <Button
                    size="small"
                    danger
                    icon={<WarningFilled />}
                    onClick={() => setAtRiskDrawerOpen(true)}
                    style={{ fontSize: 11, height: 28 }}
                  >
                    At Risk
                  </Button>
                </Badge>
              )}


              {/* Contextual message (right-aligned) */}
              <div style={{ flex: 1 }} />
              <span className="wp-health-contextual">
              <Text type="secondary" style={{ fontSize: 11, fontStyle: 'italic' }}>
                {weekStats.totalJobs === 0
                  ? 'Drag jobs from the right panel to schedule them'
                  : weekStats.unassigned === 0 && weekStats.noSAP === 0
                  ? '✓ Week is fully planned'
                  : weekStats.unassigned > 0
                  ? `${weekStats.unassigned} job${weekStats.unassigned > 1 ? 's' : ''} need a team`
                  : `${weekStats.noSAP} job${weekStats.noSAP > 1 ? 's' : ''} missing SAP order`
                }
              </Text>
              </span>
            </div>
          );
        })()}

        {/* Bulk Actions Toolbar */}
        {selectedJobIds.size > 0 && isDraft && (
          <Card
            size="small"
            bodyStyle={{ padding: '8px 16px' }}
            style={{
              marginBottom: 0,
              background: 'linear-gradient(135deg, #e6f7ff 0%, #f0f5ff 100%)',
              border: '1px solid #91d5ff',
              borderRadius: 0,
            }}
          >
            <Row justify="space-between" align="middle">
              <Col>
                <Space>
                  <CheckSquareOutlined style={{ color: '#1890ff' }} />
                  <Text strong style={{ color: '#1890ff' }}>
                    {selectedJobIds.size} job{selectedJobIds.size > 1 ? 's' : ''} selected
                  </Text>
                  <Button
                    type="link"
                    size="small"
                    onClick={selectAllJobs}
                    style={{ padding: 0 }}
                  >
                    Select All
                  </Button>
                  <Button
                    type="link"
                    size="small"
                    icon={<CloseOutlined />}
                    onClick={clearSelection}
                    style={{ padding: 0 }}
                  >
                    Clear
                  </Button>
                </Space>
              </Col>
              <Col>
                <Space>
                  <Select
                    placeholder={t('bulk_more.priority')}
                    style={{ width: 130 }}
                    value={null as any}
                    loading={bulkPriorityMutation.isPending}
                    onSelect={(p: string) => bulkPriorityMutation.mutate(p)}
                    options={['urgent', 'high', 'normal', 'low'].map((p) => ({ value: p, label: t(`bulk_more.p_${p}`) }))}
                  />
                  <Button
                    icon={<SwapOutlined />}
                    onClick={() => setBulkMoveModalOpen(true)}
                  >
                    Move to Day
                  </Button>
                  <Popconfirm
                    title={`Delete ${selectedJobIds.size} job${selectedJobIds.size > 1 ? 's' : ''}?`}
                    description="This action cannot be undone."
                    onConfirm={() => bulkDeleteMutation.mutate(Array.from(selectedJobIds))}
                    okText="Delete"
                    okButtonProps={{ danger: true }}
                  >
                    <Button
                      icon={<DeleteOutlined />}
                      danger
                      loading={bulkDeleteMutation.isPending}
                    >
                      Delete
                    </Button>
                  </Popconfirm>
                </Space>
              </Col>
            </Row>
          </Card>
        )}

          {/* ── CALENDAR / ENGINEERS AREA ── */}
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>

            {/* ENGINEERS STRIP (horizontal, scroll) */}
            {currentPlan && viewMode === 'calendar' && (
              <div style={{
                borderBottom: '1px solid #d6e4ff',
                padding: '5px 12px',
                flexShrink: 0,
                background: 'linear-gradient(90deg, #f0f5ff 0%, #fafafa 100%)',
                overflowX: 'auto',
                overflowY: 'hidden',
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 'max-content' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 5, paddingRight: 10, borderRight: '1px solid #d6e4ff', flexShrink: 0 }}>
                    <span style={{ fontSize: 14 }}>👷</span>
                    <Text style={{ fontSize: 11, fontWeight: 700, color: '#1890ff', whiteSpace: 'nowrap' }}>Engineers</Text>
                    <Badge
                      count={teamColumns.engineers.filter((u: any) => !leaveUserIds.has(u.id)).length}
                      size="small"
                      style={{ backgroundColor: '#1890ff' }}
                    />
                  </div>
                  {teamColumns.engineers.length === 0
                    ? <Text type="secondary" style={{ fontSize: 11 }}>No engineers found</Text>
                    : (teamColumns.engineers as any[]).map((user: any) => (
                        <DraggableTeamMember
                          key={user.id}
                          user={user}
                          isOnLeave={leaveUserIds.has(user.id)}
                          leaveInfo={leaveDetails.find(l => l.userId === user.id)?.dates.map(d => dayjs(d).format('ddd')).join(',')}
                          leaveDates={leaveDetails.find(l => l.userId === user.id)?.dates || []}
                          offDates={[...(userOffDatesMap.get(user.id) || [])]}
                          planDays={(currentPlan?.days || []).map(d => ({ date: d.date, day_name: d.day_name || '' })).sort((a, b) => a.date.localeCompare(b.date))}
                          assignedCount={userAssignmentMap[user.id]?.total ?? 0}
                          dailyBreakdown={userAssignmentMap[user.id]?.days}
                          hoursByDate={userHoursByDate[user.id]}
                          roster={rosterByUser[user.id]}
                        />
                      ))
                  }
                </div>
              </div>
            )}

            {/* CALENDAR / VIEW AREA */}
            <div style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
              {isLoading ? (
                <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <Spin size="large" />
                </div>
              ) : isError ? (
                <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <div style={{ textAlign: 'center', color: '#ff4d4f' }}>
                    <Text type="danger" style={{ fontSize: 16 }}>Error loading work plan</Text>
                    <br />
                    <Text type="secondary">{(error as any)?.response?.data?.message || (error as any)?.message || 'Unknown error'}</Text>
                    <br />
                    <Button onClick={() => refetch()} style={{ marginTop: 16 }}>Retry</Button>
                  </div>
                </div>
              ) : currentPlan ? (
                viewMode === 'analytics' ? (
                  <div style={{ flex: 1, overflow: 'auto', padding: 12 }}>
                    {aiAssistanceEnabled && incompleteJobPredictions.length > 0 && (
                      <IncompleteJobsWarning
                        jobs={incompleteJobPredictions}
                        compact
                        maxItems={5}
                        onTakeAction={(jobId, action) => { message.info(`Recommended action for job ${jobId}: ${action}`); }}
                      />
                    )}
                    <AnalyticsView plan={currentPlan} weekStart={weekStartStr} />
                    {aiAssistanceEnabled && timeAccuracyData && timeAccuracyData.overallAccuracy > 0 && (
                      <div style={{ marginTop: 16 }}>
                        <TimeAccuracyChart
                          overallAccuracy={timeAccuracyData.overallAccuracy}
                          underEstimatedCount={timeAccuracyData.underEstimatedCount}
                          overEstimatedCount={timeAccuracyData.overEstimatedCount}
                          accurateCount={timeAccuracyData.accurateCount}
                          byJobType={timeAccuracyData.byJobType}
                          periodLabel={`Week of ${dayjs(weekStartStr).format('MMM D')}`}
                        />
                      </div>
                    )}
                  </div>
                ) : viewMode === 'gantt' ? (
                  <GanttChartView
                    jobs={allJobs}
                    weekStart={weekStartStr}
                    onJobClick={(job) => handleJobClick(job as WorkPlanJob)}
                  />
                ) : viewMode === 'timeline' ? (
                  <TimelineView
                    plan={{
                      ...currentPlan,
                      days: currentPlan.days?.map(d => ({
                        ...d,
                        jobs_east: berth === 'east' ? d.jobs_east : [],
                        jobs_west: berth === 'west' ? d.jobs_west : [],
                        jobs_both: d.jobs_both,
                      })),
                    }}
                    onJobClick={handleJobClick}
                    readOnly={!isDraft}
                  />
                ) : (
                  // CALENDAR VIEW: flex day columns with expand/collapse
                  <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
                    {/* 7 Flex Day Columns */}
                    <div className="wp-day-columns" style={{ flex: 1, display: 'flex', gap: 5, padding: '6px 8px 8px', overflow: 'hidden', background: '#fff' }}>
                      {(currentPlan.days || [])
                        .sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime())
                        .map((day) => {
                          const date = dayjs(day.date);
                          const isToday = day.date === dayjs().format('YYYY-MM-DD');
                          const jobs = getJobsForBerth(day);
                          const totalHours = jobs.reduce((sum, job) => sum + (job.estimated_hours || 0), 0);
                          const workloadColor = totalHours > 10 ? '#ff4d4f' : totalHours > 6 ? '#fa8c16' : totalHours > 0 ? '#52c41a' : undefined;
                          const isExpanded = expandedDay === day.date;
                          const isCollapsed = expandedDay !== null && expandedDay !== day.date;

                          return (
                            <div
                              key={day.id}
                              style={{
                                flex: isExpanded ? '3.5 3.5 0' : isCollapsed ? '0 0 42px' : '1 1 0',
                                transition: 'flex 0.3s ease',
                                display: 'flex',
                                flexDirection: 'column',
                                overflow: 'hidden',
                                minWidth: 42,
                              }}
                            >
                              <DroppableDay
                                day={day}
                                berth={berth}
                                containerStyle={{
                                  flex: 1,
                                  display: 'flex',
                                  flexDirection: 'column',
                                  overflow: 'hidden',
                                  borderRadius: 8,
                                  border: `1.5px solid ${isToday ? '#52c41a' : workloadColor || '#e8e8e8'}`,
                                  background: isToday ? '#f6ffed' : '#fff',
                                  transition: 'all 0.2s',
                                }}
                              >
                                {isCollapsed ? (
                                  // Mini collapsed column — click to expand
                                  <div
                                    onClick={() => setExpandedDay(day.date)}
                                    style={{
                                      display: 'flex',
                                      flexDirection: 'column',
                                      alignItems: 'center',
                                      justifyContent: 'center',
                                      height: '100%',
                                      gap: 6,
                                      cursor: 'pointer',
                                      padding: 4,
                                      overflow: 'hidden',
                                    }}
                                  >
                                    <div style={{
                                      writingMode: 'vertical-rl',
                                      textOrientation: 'mixed',
                                      transform: 'rotate(180deg)',
                                      fontSize: 10,
                                      fontWeight: 600,
                                      color: isToday ? '#52c41a' : workloadColor || '#8c8c8c',
                                      letterSpacing: 1,
                                    }}>
                                      {date.format('ddd D')}
                                    </div>
                                    {jobs.length > 0 && (
                                      <Badge
                                        count={jobs.length}
                                        size="small"
                                        style={{ backgroundColor: workloadColor || '#1890ff' }}
                                      />
                                    )}
                                    <InspectionCountBadge date={day.date} berth={berth} weekStart={planRangeStart} weekEnd={planRangeEnd} />
                                  </div>
                                ) : (
                                  <>
                                    {/* Column Header — click to expand/collapse */}
                                    <div
                                      className="wp-day-header"
                                      onClick={() => setExpandedDay(isExpanded ? null : day.date)}
                                      style={{
                                        padding: '6px 8px',
                                        borderBottom: '1px solid #f0f0f0',
                                        background: isToday ? '#f0fff4' : '#fafafa',
                                        flexShrink: 0,
                                        cursor: 'pointer',
                                        userSelect: 'none',
                                      }}
                                    >
                                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                                        <div>
                                          <div style={{ fontSize: 9, fontWeight: 600, color: isToday ? '#52c41a' : '#8c8c8c', textTransform: 'uppercase', letterSpacing: 1 }}>
                                            {date.format('ddd')}
                                          </div>
                                          <div className="wp-day-date" style={{ fontSize: 18, fontWeight: 700, color: isToday ? '#52c41a' : workloadColor || '#262626', lineHeight: 1.1 }}>
                                            {date.format('D')}
                                          </div>
                                        </div>
                                        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 2 }}>
                                          <Badge
                                            count={jobs.length}
                                            showZero
                                            size="small"
                                            style={{ backgroundColor: jobs.length > 0 ? (workloadColor || '#1890ff') : '#d9d9d9' }}
                                          />
                                          {totalHours > 0 && (
                                            <Text style={{ fontSize: 9, color: workloadColor || '#8c8c8c', fontWeight: totalHours > 6 ? 600 : 400 }}>
                                              {fmtHours(totalHours)}h
                                            </Text>
                                          )}
                                          <InspectionCountBadge date={day.date} berth={berth} weekStart={planRangeStart} weekEnd={planRangeEnd} />
                                          {isDraft && (
                                            <Tooltip title="Add a job to this day">
                                              <Button
                                                type="link"
                                                size="small"
                                                icon={<PlusOutlined />}
                                                style={{ padding: 0, height: 16, fontSize: 10 }}
                                                onClick={(e) => {
                                                  e.stopPropagation();
                                                  setAddJobDayId(day.id);
                                                  setAddJobModalOpen(true);
                                                }}
                                              >
                                                Add
                                              </Button>
                                            </Tooltip>
                                          )}
                                          {isDraft && jobs.length > 0 && (
                                            // Bulk B: select this day's column to open the bulk bar.
                                            <Tooltip title={t('bulk_more.select_day')}>
                                              <Button type="link" size="small" aria-label={t('bulk_more.select_day')}
                                                style={{ padding: 0, height: 16, fontSize: 10 }}
                                                onClick={(e) => { e.stopPropagation(); selectJobs(jobs.map((j: any) => j.id)); }}>
                                                ☑
                                              </Button>
                                            </Tooltip>
                                          )}
                                          {isDraft && currentPlan && (() => {
                                            // 🔒 Lock / unlock the whole day against Generate (2026-12-04).
                                            const dayJobs = [...(day.jobs_east || []), ...(day.jobs_west || []), ...(day.jobs_both || [])];
                                            if (dayJobs.length === 0) return null;
                                            const allLocked = dayJobs.every((j: any) => j.locked);
                                            return (
                                              <Tooltip title={t(allLocked ? 'why_here.unlock_day' : 'why_here.lock_day')}>
                                                <Button type="link" size="small"
                                                  aria-label={t(allLocked ? 'why_here.unlock_day' : 'why_here.lock_day')}
                                                  style={{ padding: 0, height: 16, fontSize: 10, opacity: allLocked ? 1 : 0.55 }}
                                                  onClick={async (e) => {
                                                    e.stopPropagation();
                                                    try {
                                                      await workPlansApi.lockDay(currentPlan.id, day.id, !allLocked);
                                                      message.success(t(allLocked ? 'why_here.day_unlocked_done' : 'why_here.day_locked_done', { count: dayJobs.length }));
                                                      refetch();
                                                    } catch (err: any) {
                                                      message.error(err?.response?.data?.message || t('why_here.lock_failed'));
                                                    }
                                                  }}>
                                                  {allLocked ? '🔒' : '🔓'}
                                                </Button>
                                              </Tooltip>
                                            );
                                          })()}
                                        </div>
                                      </div>
                                      {/* Stats shown without judgment colors */}
                                      <DayGauge rows={dayGauges?.days?.[String(day.id)]?.[berth as 'east' | 'west']} />
                                    </div>

                                    {/* Jobs List — grouped into bundles by equipment_id */}
                                    <div style={{ flex: 1, overflowY: 'auto', padding: '4px 5px' }}>
                                      {(() => {
                                        // Filter out inspection jobs — they now show in InspectionSummaryBar
                                        const nonInspectionJobs = jobs.filter(j => j.job_type !== 'inspection');

                                        if (nonInspectionJobs.length === 0) {
                                          return (
                                            <div style={{
                                              textAlign: 'center',
                                              padding: 16,
                                              color: '#bfbfbf',
                                              border: isDraft ? '2px dashed #d9d9d9' : undefined,
                                              borderRadius: 6,
                                              margin: '4px 0',
                                            }}>
                                              {isDraft ? (
                                                <>
                                                  <div style={{ fontSize: 16 }}>＋</div>
                                                  <div style={{ fontSize: 10 }}>Drag job here</div>
                                                </>
                                              ) : 'No jobs'}
                                            </div>
                                          );
                                        }

                                        // Group jobs by equipment_id, BUT split AC PM jobs into their
                                        // own bundle. AC PMs are handled by a separate AC specialist
                                        // (not the regular PM team), and the defects on the same equipment
                                        // are handled by the defect team — they're operationally distinct
                                        // even though they share the same equipment and same workshop visit.
                                        // - Regular PM + defects → one bundle (PM team does both)
                                        // - AC PM alone           → one bundle (AC specialist)
                                        // - Defects only          → one bundle (defect team)
                                        const isAcPmJob = (j: WorkPlanJob) => {
                                          if (j.job_type !== 'pm') return false;
                                          const desc = (j.description || '').toUpperCase();
                                          return ` ${desc} `.includes(' AC ') || desc.includes('AC SYSTEM');
                                        };
                                        const groups = new Map<string, WorkPlanJob[]>();
                                        for (const job of nonInspectionJobs) {
                                          let key: string;
                                          if (!job.equipment_id) {
                                            key = `orphan-${job.id}`;
                                          } else if (isAcPmJob(job)) {
                                            key = `eq-${job.equipment_id}-ac`;
                                          } else {
                                            key = `eq-${job.equipment_id}`;
                                          }
                                          if (!groups.has(key)) groups.set(key, []);
                                          groups.get(key)!.push(job);
                                        }

                                        // Sort: PM bundles first, then defect, by overdue desc
                                        const sortedGroups = Array.from(groups.entries()).sort((a, b) => {
                                          const aHasPm = a[1].some(j => j.job_type === 'pm') ? 0 : 1;
                                          const bHasPm = b[1].some(j => j.job_type === 'pm') ? 0 : 1;
                                          if (aHasPm !== bHasPm) return aHasPm - bHasPm;
                                          const aOver = Math.max(...a[1].map(j => getOverdueInfo(j as any).amount));
                                          const bOver = Math.max(...b[1].map(j => getOverdueInfo(j as any).amount));
                                          return bOver - aOver;
                                        });

                                        return sortedGroups.map(([key, bundleJobs]) => (
                                          <BundleCard
                                            key={key}
                                            jobs={bundleJobs}
                                            equipmentId={bundleJobs[0]?.equipment_id || null}
                                            dayId={day.id}
                                            onJobClick={handleJobClick}
                                            overdueMax={overdueMax}
                                            planId={currentPlan?.id}
                                            subTaskCounts={subTaskCounts}
                                            operationsByJob={operationsByJob}
                                            dayExpanded={isExpanded}
                                            onUnassign={handleCircleUnassign}
                                            pendingCrewByJob={pendingCrewByJob}
                                          />
                                        ));
                                      })()}
                                      {/* Inspection Summary — inside scroll area so cards are scrollable */}
                                      {isExpanded && <InspectionSummaryBar date={day.date} berth={berth} weekStart={planRangeStart} weekEnd={planRangeEnd} />}
                                    </div>

                                    {/* Capacity Bar */}
                                    <div style={{ padding: '4px 8px', borderTop: '1px solid #f0f0f0', flexShrink: 0 }}>
                                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                                        <Text style={{ fontSize: 9, color: '#8c8c8c' }}>{jobs.length} job{jobs.length !== 1 ? 's' : ''}</Text>
                                        <Text style={{ fontSize: 9, color: workloadColor || '#8c8c8c', fontWeight: totalHours > 0 ? 600 : 400 }}>
                                          {totalHours > 0 ? `${fmtHours(totalHours)}h / 8h` : '—'}
                                        </Text>
                                      </div>
                                      <div style={{ height: 4, background: '#f0f0f0', borderRadius: 2, overflow: 'hidden' }}>
                                        <div style={{
                                          height: '100%',
                                          borderRadius: 2,
                                          width: `${Math.min(100, (totalHours / 8) * 100)}%`,
                                          background: totalHours > 10
                                            ? 'linear-gradient(90deg, #ff4d4f, #ff7875)'
                                            : totalHours > 6
                                            ? 'linear-gradient(90deg, #fa8c16, #ffc53d)'
                                            : 'linear-gradient(90deg, #52c41a, #95de64)',
                                          transition: 'width 0.5s ease',
                                        }} />
                                      </div>
                                    </div>
                                  </>
                                )}
                              </DroppableDay>
                            </div>
                          );
                        })}
                    </div>
                  </div>
                )
              ) : (
                <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <div style={{ textAlign: 'center' }}>
                    <Text type="secondary" style={{ fontSize: 16 }}>No plan for this week</Text>
                    <br />
                    <Button type="primary" onClick={() => setCreateModalOpen(true)} style={{ marginTop: 16 }}>
                      Create Plan
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>{/* END left-column */}

        {/* ── RIGHT PANEL: Tabbed Jobs + Team ── */}
        {rightPanelVisible && (
        <div ref={poolPanelRef} className="wp-right-panel wp-right-panel-container" style={{ width: panelWidth, minWidth: panelWidth, borderLeft: '1px solid #f0f0f0', display: 'flex', flexDirection: 'column', backgroundColor: '#fff', overflow: 'hidden', flexShrink: 0, position: 'relative' }}>
          {/* Grab strip on the inner edge: drag to resize, double-click for 300 px. */}
          <div
            role="separator"
            aria-orientation="vertical"
            title={t('panel_resize.tip')}
            onPointerDown={startPanelResize}
            onDoubleClick={resetPanelWidth}
            style={{
              position: 'absolute', top: 0, bottom: 0, [isRTL ? 'right' : 'left']: 0, width: 6,
              cursor: 'col-resize', zIndex: 5, touchAction: 'none',
            }}
          />
            <Tabs
              activeKey={rightPanelTab}
              onChange={(k) => setRightPanelTab(k as 'jobs' | 'team')}
              size="small"
              style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}
              tabBarStyle={{ margin: 0, padding: '0 8px', flexShrink: 0, borderBottom: '1px solid #f0f0f0' }}
              items={[
                {
                  key: 'jobs',
                  label: (
                    <span>
                      Jobs Pool
                      {weekStats && weekStats.unassigned > 0 && (
                        <Badge count={weekStats.unassigned} size="small" style={{ marginLeft: 4, backgroundColor: '#fa8c16' }} />
                      )}
                    </span>
                  ),
                  children: (
                    <div style={{ flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
                      <JobsPool
                        embedded
                        berth={berth}
                        planId={currentPlan?.id}
                        days={currentPlan?.days?.map(d => ({ id: d.id, date: d.date, day_name: dayjs(d.date).format('ddd') })) || []}
                        onAddJob={() => { setAddJobDayId(null); setAddJobModalOpen(true); }}
                        onJobClick={(job, type) => {
                          // Keep the job's REAL type: the pool passes 'sap' for SAP orders,
                          // which made the title read "Inspection Job Details".
                          setSelectedJob({ ...job, job_type: (job.job_type || type) as JobType } as any);
                          setJobDetailsModalOpen(true);
                        }}
                        onImportSAP={() => setImportModalOpen(true)}
                        onClearPool={async () => { await clearPoolMutation.mutateAsync(); }}
                        onQuickSchedule={(job, jobType, dayId) => {
                          if (!currentPlan || !isDraft) return;
                          if (jobType === 'sap' && job.id) {
                            scheduleSAPMutation.mutate({ planId: currentPlan.id, sapOrderId: job.id, dayId });
                          } else {
                            addJobMutation.mutate({
                              planId: currentPlan.id,
                              dayId,
                              jobType: jobType as JobType,
                              berth: berth as Berth,
                              equipmentId: job.equipment?.id,
                              defectId: job.defect?.id,
                              inspectionAssignmentId: job.assignment?.id,
                              estimatedHours: jobType === 'inspection' ? (job.estimated_hours || 0.333) : (job.estimated_hours || 4),
                            });
                          }
                        }}
                      />
                    </div>
                  ),
                },
                {
                  key: 'team',
                  label: (
                    <span>
                      Team Pool
                      {currentPlan && (
                        <Badge
                          count={[...teamColumns.specMech, ...teamColumns.specElec, ...teamColumns.inspMech, ...teamColumns.inspElec, ...teamColumns.maintenance, ...teamColumns.other]
                            .filter((u: any) => !leaveUserIds.has(u.id)).length}
                          size="small"
                          style={{ marginLeft: 4, backgroundColor: '#52c41a' }}
                        />
                      )}
                    </span>
                  ),
                  children: (
                    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', padding: 8 }}>
                      {/* Discipline + Berth Filters */}
                      <div style={{ display: 'flex', gap: 8, marginBottom: 8, flexShrink: 0, alignItems: 'center' }}>
                        <Space size={4}>
                          {(['all', 'mechanical', 'electrical'] as const).map(d => (
                            <Button
                              key={d}
                              size="small"
                              type={teamPoolDisc === d ? 'primary' : 'default'}
                              onClick={() => setTeamPoolDisc(d)}
                              style={{ fontSize: 11 }}
                            >
                              {d === 'all' ? 'All' : d === 'mechanical' ? '🔧 Mech' : '⚡ Elec'}
                            </Button>
                          ))}
                        </Space>
                        <div style={{ borderLeft: '1px solid #e8e8e8', height: 20 }} />
                        <Space size={4}>
                          {(['all', 'east', 'west'] as const).map(b => (
                            <Button
                              key={b}
                              size="small"
                              type={teamPoolBerth === b ? 'primary' : 'default'}
                              onClick={() => setTeamPoolBerth(b)}
                              style={{ fontSize: 11 }}
                            >
                              {b === 'all' ? 'All' : b === 'east' ? 'East' : 'West'}
                            </Button>
                          ))}
                        </Space>
                      </div>

                      {/* Day filter + name search (Ali, 2026-11-30) */}
                      <div style={{ display: 'flex', gap: 6, marginBottom: 8, flexShrink: 0, alignItems: 'center', flexWrap: 'wrap' }}>
                        <Input
                          size="small"
                          allowClear
                          prefix={<SearchOutlined style={{ color: '#bfbfbf' }} />}
                          placeholder={t('team_pool_filter.search')}
                          value={teamPoolSearch}
                          onChange={e => setTeamPoolSearch(e.target.value)}
                          style={{ flex: '1 1 140px', minWidth: 120 }}
                        />
                        <Select
                          size="small"
                          value={teamPoolDay}
                          onChange={setTeamPoolDay}
                          style={{ flex: '0 0 170px' }}
                          options={dayChoices(
                            (currentPlan?.days || []).map((d: any) => d.date).sort(),
                            dayjs().format('YYYY-MM-DD'),
                            dayjs().add(1, 'day').format('YYYY-MM-DD'),
                            d => dayjs(d).format('ddd D MMM'),
                            { week: t('team_pool_filter.whole_week'), today: t('team_pool_filter.today'),
                              tomorrow: t('team_pool_filter.tomorrow') },
                          )}
                        />
                      </div>

                      {/* Open all / Close all (Ali, 2026-12-02) — hidden while filtering: every match is open then. */}
                      {!teamPoolFiltering && (
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6, flexShrink: 0, fontSize: 11 }}>
                          <Text type="secondary" style={{ fontSize: 11 }}>
                            {t('team_pool_filter.groups_open', { open: openTeamGroupKeys.length, total: shownTeamGroups.length })}
                          </Text>
                          <Space size={4}>
                            <Button type="link" size="small" style={{ fontSize: 11, padding: '0 4px' }}
                              onClick={() => rememberOpenGroups(shownTeamGroups.map(col => col.key))}>
                              {t('team_pool_filter.open_all')}
                            </Button>
                            <Button type="link" size="small" style={{ fontSize: 11, padding: '0 4px' }}
                              onClick={() => rememberOpenGroups([])}>
                              {t('team_pool_filter.close_all')}
                            </Button>
                          </Space>
                        </div>
                      )}

                      {/* Leave summary */}
                      {leaveDetails.length > 0 && (
                        <div style={{ marginBottom: 8, padding: '4px 8px', background: '#fff7e6', borderRadius: 4, flexShrink: 0 }}>
                          <WarningOutlined style={{ color: '#fa8c16', marginRight: 4, fontSize: 11 }} />
                          <Text style={{ fontSize: 11, color: '#fa8c16' }}>
                            {leaveDetails.length} on leave this week
                          </Text>
                        </div>
                      )}

                      {/* Non-engineer team groups */}
                      <div style={{ flex: 1, overflowY: 'auto' }}>
                        {(() => { const rows = shownTeamGroups
                          .map(col => {
                            const wanted = (u: any) => matchesName(u, teamPoolSearch) && (!teamPoolDay
                              || workingOn(teamPoolDay, userLeaveDatesMap.get(u.id), userOffDatesMap.get(u.id)));
                            const availableUsers = col.users.filter((u: any) =>
                              !leaveUserIds.has(u.id) && matchesHomeBerth(u, teamPoolBerth)
                              && wanted(u)
                            );
                            // A day filter means "who works that day" — the all-week leave list is not that.
                            const fullLeaveUsers = teamPoolDay ? [] : col.users.filter((u: any) =>
                              leaveUserIds.has(u.id) && matchesName(u, teamPoolSearch));
                            // While filtering, a group with nobody in it is noise.
                            if (teamPoolFiltering && availableUsers.length === 0
                                && fullLeaveUsers.length === 0) return null;
                            const groupOpen = isGroupOpen(col.key, teamOpenGroups, shownTeamGroups[0]?.key, teamPoolFiltering);
                            return (
                              <div key={col.key} style={{ marginBottom: groupOpen ? 10 : 4 }}>
                                {/* Click the group name to fold it (Ali, 2026-12-02). */}
                                <button
                                  type="button"
                                  aria-expanded={groupOpen}
                                  disabled={teamPoolFiltering}
                                  onClick={() => rememberOpenGroups(toggleGroup(col.key, openTeamGroupKeys))}
                                  style={{ display: 'flex', alignItems: 'center', gap: 4, width: '100%', marginBottom: groupOpen ? 4 : 0, padding: '2px 0 4px', border: 0, borderBottom: `2px solid ${col.color}30`, background: 'none', cursor: teamPoolFiltering ? 'default' : 'pointer', textAlign: 'start' }}
                                >
                                  <span style={{ fontSize: 10, width: 10, color: '#595959' }}>{groupOpen ? '▾' : (isRTL ? '◂' : '▸')}</span>
                                  <span style={{ fontSize: 12 }}>{col.emoji}</span>
                                  <Text style={{ fontSize: 11, fontWeight: 600, color: col.color }}>{col.label}</Text>
                                  <Badge count={availableUsers.length} size="small" style={{ backgroundColor: col.color }} />
                                  {fullLeaveUsers.length > 0 && (
                                    <Text type="secondary" style={{ fontSize: 10 }}>({fullLeaveUsers.length} on leave)</Text>
                                  )}
                                  {!groupOpen && (
                                    <Text type="secondary" style={{ fontSize: 10, marginInlineStart: 'auto' }}>
                                      {t('team_pool_filter.group_summary', {
                                        men: availableUsers.length,
                                        nights: nightCount(availableUsers.map((u: any) => u.id),
                                          (currentPlan?.days || []).map((d: any) => d.date), rosterByUser),
                                      })}
                                    </Text>
                                  )}
                                </button>
                                {groupOpen && (
                                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                                  {availableUsers.map((user: any) => {
                                    const userLeave = leaveDetails.find(l => l.userId === user.id);
                                    return (
                                      <DraggableTeamMember
                                        key={user.id}
                                        user={user}
                                        isOnLeave={false}
                                        leaveDates={userLeave?.dates || []}
                                        offDates={[...(userOffDatesMap.get(user.id) || [])]}
                                        planDays={(currentPlan?.days || []).map(d => ({ date: d.date, day_name: d.day_name || '' })).sort((a, b) => a.date.localeCompare(b.date))}
                                        assignedCount={userAssignmentMap[user.id]?.total ?? 0}
                                        dailyBreakdown={userAssignmentMap[user.id]?.days}
                                        hoursByDate={userHoursByDate[user.id]}
                                        roster={rosterByUser[user.id]}
                                      />
                                    );
                                  })}
                                  {fullLeaveUsers.map((user: any) => (
                                    <DraggableTeamMember
                                      key={user.id}
                                      user={user}
                                      isOnLeave={true}
                                      leaveInfo="All week"
                                      leaveDates={leaveDetails.find(l => l.userId === user.id)?.dates || []}
                                      offDates={[...(userOffDatesMap.get(user.id) || [])]}
                                      planDays={(currentPlan?.days || []).map(d => ({ date: d.date, day_name: d.day_name || '' })).sort((a, b) => a.date.localeCompare(b.date))}
                                    />
                                  ))}
                                  {availableUsers.length === 0 && fullLeaveUsers.length === 0 && (
                                    <Text type="secondary" style={{ fontSize: 10, padding: 4 }}>None</Text>
                                  )}
                                </div>
                                )}
                              </div>
                            );
                          })
                          .filter(Boolean);
                        return rows.length > 0 ? rows : (
                          <Text type="secondary" style={{ display: 'block', fontSize: 11, padding: 8 }}>
                            {t(teamPoolBerth !== 'all' ? 'team_pool_filter.nobody_on_berth' : 'team_pool_filter.nobody')}
                          </Text>
                        ); })()}
                      </div>
                    </div>
                  ),
                },
              ]}
            />
        </div>
        )}{/* END right panel conditional */}
      </div>
      </div>{/* END minWidth wrapper */}

      {/* Drag Overlay */}
      <DragOverlay dropAnimation={null}>
        {activeItem && (
          <div style={{
            padding: '6px 12px',
            backgroundColor: '#e6f7ff',
            border: '2px solid #1890ff',
            borderRadius: 6,
            boxShadow: '0 4px 12px rgba(0,0,0,0.2)',
            maxWidth: 250,
            fontSize: 12,
            fontWeight: 600,
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            cursor: 'grabbing',
          }}>
            {activeItem.type === 'pool-job' && (
              <span>{activeItem.data.job?.equipment?.name || activeItem.data.job?.equipment_name || activeItem.data.job?.defect?.description?.substring(0, 30) || 'Job'}</span>
            )}
            {activeItem.type === 'job' && (
              <span>{activeItem.data.job?.equipment?.name || activeItem.data.job?.equipment_name || activeItem.data.job?.description?.substring(0, 30) || 'Job'}</span>
            )}
            {activeItem.type === 'employee' && (
              <span>{activeItem.data.user?.full_name}</span>
            )}
          </div>
        )}
      </DragOverlay>

      {/* Create Plan Modal */}
      <Modal
        title="Create New Work Plan"
        open={createModalOpen}
        onCancel={() => setCreateModalOpen(false)}
        onOk={() => form.submit()}
        confirmLoading={createMutation.isPending}
      >
        <Form form={form} layout="vertical" onFinish={handleCreatePlan}>
          <Form.Item
            name="week_start"
            label="Week Starting (Monday)"
            rules={[{ required: true }]}
            initialValue={currentWeekStart}
          >
            <DatePicker picker="week" style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="notes" label="Notes">
            <Input.TextArea rows={3} placeholder="Optional notes" />
          </Form.Item>
        </Form>
      </Modal>

      {/* Import SAP Modal */}
      <Modal
        title="Import SAP Work Orders"
        open={importModalOpen}
        onCancel={() => setImportModalOpen(false)}
        footer={null}
        width={600}
      >
        <Card size="small" style={{ marginBottom: 16, backgroundColor: '#f9f9f9' }}>
          <Text strong>Required columns:</Text>
          <ul style={{ margin: '8px 0', paddingLeft: 20 }}>
            <li><code>order_number</code>, <code>type</code>, <code>equipment_code</code>, <code>date</code>, <code>estimated_hours</code></li>
          </ul>
          <Text strong>Optional columns:</Text>
          <ul style={{ margin: '8px 0', paddingLeft: 20 }}>
            <li><code>description</code>, <code>priority</code>, <code>cycle_value</code>, <code>cycle_unit</code></li>
            <li><code>overdue_value</code>, <code>overdue_unit</code>, <code>planned_date</code>, <code>note</code></li>
          </ul>
        </Card>
        <Upload accept=".xlsx,.xls" beforeUpload={handleImport} showUploadList={false}>
          <Button icon={<FileExcelOutlined />} loading={importMutation.isPending} type="primary">
            Select Excel File
          </Button>
        </Upload>
      </Modal>

      {/* Assign Role Modal (Lead/Member) */}
      <Modal
        title={
          <Space>
            <TeamOutlined />
            <span>Assign Team Role</span>
          </Space>
        }
        open={assignModalOpen}
        onCancel={() => {
          setAssignModalOpen(false);
          setPendingAssignment(null);
        }}
        footer={null}
        width={450}
      >
        {pendingAssignment && (
          <div style={{ textAlign: 'center' }}>
            {pendingAssignment.kind === 'bundle' ? (
              <>
                <p style={{ fontSize: 15, marginBottom: 4 }}>
                  Assign <strong>{pendingAssignment.user.full_name}</strong> to{' '}
                  <strong>{bundleTicked.length} of {pendingAssignment.jobs.length} jobs</strong> on{' '}
                  <strong>{pendingAssignment.equipmentName}</strong>
                </p>
                <Text type="secondary" style={{ fontSize: 11, display: 'block', marginBottom: 6 }}>
                  PRM: everyone · other jobs: {pendingAssignment.user.specialization
                    ? `his trade (${pendingAssignment.user.specialization})`
                    : 'no trade on his profile, so all'} — tick to change
                </Text>
                <div style={{ textAlign: 'left', margin: '0 0 8px 0', maxHeight: 220, overflowY: 'auto' }}>
                  {pendingAssignment.jobs.map(j => {
                    const team = subTeamForJob(j);
                    const type = isPrmJob(j) ? 'PRM' : j.job_type === 'defect' ? 'DEF' : j.job_type === 'corrective' ? 'CORR' : (j.job_type || '').toUpperCase();
                    return (
                      <div key={j.id} style={{ padding: '2px 0' }}>
                        <Checkbox
                          checked={bundleTicked.includes(j.id)}
                          onChange={(e) => setBundleTicked(prev => e.target.checked
                            ? [...prev, j.id] : prev.filter(id => id !== j.id))}
                        >
                          <Tag style={{ fontSize: 10, marginInlineEnd: 4 }}>{type}</Tag>
                          <Tag color={team === 'mech' ? 'blue' : team === 'elec' ? 'orange' : 'default'}
                               style={{ fontSize: 10, marginInlineEnd: 4 }}>
                            {team === 'mech' ? '🔧 MECH' : team === 'elec' ? '⚡ ELEC' : 'BOTH'}
                          </Tag>
                          <span style={{ fontSize: 12 }}>{j.description || `Job #${j.id}`}</span>
                          {j.estimated_hours ? (
                            <Text type="secondary" style={{ fontSize: 11 }}> · {fmtHours(j.estimated_hours)}h</Text>
                          ) : null}
                        </Checkbox>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : (
              <p style={{ fontSize: 15 }}>
                Assign <strong>{pendingAssignment.user.full_name}</strong> to{' '}
                <strong>{pendingAssignment.job.equipment?.name || 'this job'}</strong>
              </p>
            )}

            {/* Conflict Warnings */}
            {assignmentWarnings.length > 0 && (
              <div style={{ marginBottom: 16, textAlign: 'left' }}>
                {assignmentWarnings.map((warning, idx) => (
                  <Alert
                    key={idx}
                    message={warning.message}
                    type={warning.type}
                    showIcon
                    icon={warning.type === 'error' ? <ExclamationCircleOutlined /> : <WarningOutlined />}
                    style={{ marginBottom: 8 }}
                  />
                ))}
              </div>
            )}

            <Divider />
            <Space size="large">
              <Button
                type="primary"
                size="large"
                onClick={() => handleAssign(true)}
                loading={assignMutation.isPending || bulkAssignMutation.isPending}
                disabled={assignmentWarnings.some(w => w.type === 'error' && w.message.includes('already assigned'))
                  || (pendingAssignment.kind === 'bundle' && bundleTicked.length === 0)}
              >
                As Lead
              </Button>
              <Button
                size="large"
                onClick={() => handleAssign(false)}
                loading={assignMutation.isPending || bulkAssignMutation.isPending}
                disabled={assignmentWarnings.some(w => w.type === 'error' && w.message.includes('already assigned'))
                  || (pendingAssignment.kind === 'bundle' && bundleTicked.length === 0)}
              >
                As Member
              </Button>
              {(() => {
                const role = pendingAssignment.user.role;
                const allowedRole = SUPERVISOR_ROLES.includes(role);
                const jobs = supervisableJobs(pendingAssignment);
                const total = pendingAssignment.kind === 'bundle' ? pendingAssignment.jobs.length : 1;
                const why = !allowedRole
                  ? `A ${role} cannot supervise a job`
                  : jobs.length === 0
                    ? 'He is working on this job. A supervisor watches, he does not work — remove him from the team first.'
                    : jobs.length < total
                      ? `Supervises ${jobs.length} of ${total} — he is working on the others`
                      : 'Watches the job. Not one of the workers, costs the day no hours.';
                return (
                  <Tooltip title={why}>
                    <Button
                      size="large"
                      onClick={handleAssignSupervisor}
                      loading={supervisorMutation.isPending}
                      disabled={!allowedRole || jobs.length === 0}
                      style={allowedRole && jobs.length > 0
                        ? { borderColor: '#722ed1', color: '#722ed1' } : undefined}
                    >
                      👁 As Supervisor
                    </Button>
                  </Tooltip>
                );
              })()}
            </Space>
            {(() => {
              // Say so when this REPLACES someone, so nobody is swapped out unseen.
              const current = supervisableJobs(pendingAssignment)
                .map((j) => (j as any).engineer_id && (j as any).engineer_id !== pendingAssignment.user.id
                  ? (j as any).engineer_name : null)
                .filter(Boolean) as string[];
              const names = Array.from(new Set(current));
              return names.length > 0 ? (
                <div style={{ marginTop: 8 }}>
                  <Text style={{ fontSize: 12, color: '#722ed1' }}>
                    👁 As Supervisor replaces: {names.map(shortName).join(', ')}
                  </Text>
                </div>
              ) : null;
            })()}
            <Divider />
            <Text type="secondary" style={{ fontSize: 12 }}>
              Lead: Responsible for the job | Member: Part of the team | Supervisor: Watches it, does not work on it
            </Text>
            {assignmentWarnings.some(w => w.type === 'error' && !w.message.includes('already assigned')) && (
              <div style={{ marginTop: 8 }}>
                <Text type="warning" style={{ fontSize: 11 }}>
                  You can still assign despite warnings
                </Text>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Bulk Move Modal */}
      <Modal
        title={
          <Space>
            <SwapOutlined />
            <span>Move {selectedJobIds.size} Job{selectedJobIds.size > 1 ? 's' : ''} to Day</span>
          </Space>
        }
        open={bulkMoveModalOpen}
        onCancel={() => setBulkMoveModalOpen(false)}
        footer={null}
        width={400}
      >
        <div style={{ marginBottom: 16 }}>
          <Text type="secondary">
            Select the target day to move all selected jobs:
          </Text>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 8 }}>
          {currentPlan?.days?.map(day => (
            <Button
              key={day.id}
              block
              onClick={() => {
                bulkMoveMutation.mutate({
                  jobIds: Array.from(selectedJobIds),
                  targetDayId: day.id,
                });
              }}
              loading={bulkMoveMutation.isPending}
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                height: 'auto',
                padding: '12px 8px',
              }}
            >
              <span style={{ fontWeight: 600, fontSize: 14 }}>
                {dayjs(day.date).format('ddd')}
              </span>
              <span style={{ fontSize: 11, color: '#8c8c8c' }}>
                {dayjs(day.date).format('MMM D')}
              </span>
            </Button>
          ))}
        </div>
        {/* Bulk A (2026-12-04): realistic — fill each day only to its crew's 6 h a man. */}
        <div style={{ marginTop: 16, marginBottom: 8 }}>
          <Text strong>{t('bulk_more.spread_title')}</Text>
          <div><Text type="secondary" style={{ fontSize: 12 }}>{t('bulk_more.spread_help')}</Text></div>
        </div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {[...(currentPlan?.days || [])].sort((a: any, b: any) => a.date.localeCompare(b.date)).map((day: any) => (
            <Button key={day.id} size="small" loading={bulkSpreadMutation.isPending}
              onClick={() => bulkSpreadMutation.mutate(day.id)}>
              {t('bulk_more.from')} {dayjs(day.date).format('ddd D')}
            </Button>
          ))}
        </div>
      </Modal>

      {/* Copy from Previous Week Modal */}
      <Modal
        title={
          <Space>
            <CopyOutlined />
            <span>Copy from Previous Week</span>
          </Space>
        }
        open={copyWeekModalOpen}
        onCancel={() => setCopyWeekModalOpen(false)}
        footer={null}
        width={400}
      >
        <div style={{ marginBottom: 16 }}>
          <Alert
            message="Copy job structure from a previous week"
            description="This copies equipment assignments, teams, and materials. SAP order numbers are NOT copied (they are unique per week)."
            type="info"
            showIcon
            style={{ marginBottom: 16 }}
          />
          <Text type="secondary">Select a week to copy from:</Text>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(1, 1fr)', gap: 8 }}>
          {/* Last 4 weeks */}
          {[1, 2, 3, 4].map(weeksAgo => {
            const weekStart = currentWeekStart.subtract(weeksAgo, 'week');
            const weekStartStr = weekStart.format('YYYY-MM-DD');
            return (
              <Button
                key={weeksAgo}
                block
                onClick={() => copyFromWeekMutation.mutate(weekStartStr)}
                loading={copyFromWeekMutation.isPending}
                style={{ textAlign: 'left', height: 'auto', padding: '10px 16px' }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <div style={{ fontWeight: 500 }}>
                      {weekStart.format('MMM D')} - {weekStart.add(6, 'day').format('MMM D, YYYY')}
                    </div>
                    <div style={{ fontSize: 11, color: '#8c8c8c' }}>
                      {weeksAgo === 1 ? 'Last week' : `${weeksAgo} weeks ago`}
                    </div>
                  </div>
                  <CopyOutlined style={{ color: '#1890ff' }} />
                </div>
              </Button>
            );
          })}
        </div>
      </Modal>

      {/* Job Details Modal */}
      <Modal
        title={
          <Space>
            {getOverdueHeat(selectedJob as any, overdueMax).active && <span>{getOverdueHeat(selectedJob as any, overdueMax).isWorst ? '🔥' : '⚠️'}</span>}
            <span style={{ color: getOverdueHeat(selectedJob as any, overdueMax).active ? getOverdueHeat(selectedJob as any, overdueMax).stripe : undefined }}>
              {selectedJob?.job_type === 'pm' ? 'PM' : selectedJob?.job_type === 'defect' ? 'Defect' : selectedJob?.job_type === 'corrective' ? 'Corrective' : 'Inspection'}
            </span>
            <span style={{ color: getOverdueHeat(selectedJob as any, overdueMax).active ? getOverdueHeat(selectedJob as any, overdueMax).stripe : undefined }}>Job Details</span>
            <PrmOverdueTag equipmentName={(selectedJob as any)?.equipment?.name || (selectedJob as any)?.equipment_name} />
            <EqtAvailabilityTag equipmentName={(selectedJob as any)?.equipment?.name || (selectedJob as any)?.equipment_name} />
            <LastPmLine equipmentName={(selectedJob as any)?.equipment?.name || (selectedJob as any)?.equipment_name} />
          </Space>
        }
        open={jobDetailsModalOpen}
        onCancel={() => {
          setJobDetailsModalOpen(false);
          setSelectedJob(null);
        }}
        footer={
          // "Remove from plan", for a job the planner typed in by hand.
          //
          // Ali, 2026-09-08: "sometimes i added a job wrongly i need to be able
          // to remove or delete a job that is added manually".
          //
          // The two existing delete gestures — drag a job onto the pool, and the
          // bulk toolbar — are both behind `isDraft`, and his live week is
          // published nearly all of its life, so a mistyped job stayed on the
          // board all week with nothing to click.
          //
          // Only offered for a MANUAL job: one with no SAP order, no defect and
          // no inspection behind it. Anything with an origin outside the plan
          // must go back through unpublishing. Whether the job has been STARTED
          // is not known here (the compact payload the board uses carries no
          // tracking), so the server decides that and its refusal is shown.
          selectedJob?.work_plan_day_id && isManuallyAddedJob(selectedJob) ? (
            <Popconfirm
              title="Remove this job from the plan?"
              description="It was added by hand, so nothing is sent back to the pool."
              okText="Remove"
              okButtonProps={{ danger: true }}
              onConfirm={() => {
                if (!currentPlan || !selectedJob) return;
                removeJobMutation.mutate(
                  { planId: currentPlan.id, jobId: selectedJob.id, discard: true },
                  {
                    onSuccess: () => {
                      message.success('Job removed from the plan');
                      setJobDetailsModalOpen(false);
                      setSelectedJob(null);
                    },
                  }
                );
              }}
            >
              <Button danger icon={<DeleteOutlined />} loading={removeJobMutation.isPending}>
                Remove from plan
              </Button>
            </Popconfirm>
          ) : null
        }
        width={700}
        styles={getOverdueHeat(selectedJob as any, overdueMax).active
          ? { content: { borderTop: `4px solid ${getOverdueHeat(selectedJob as any, overdueMax).stripe}`, background: getOverdueHeat(selectedJob as any, overdueMax).cardTint }, header: { background: getOverdueHeat(selectedJob as any, overdueMax).cardTint } }
          : undefined}
      >
        {selectedJob && (
          <div>
            {/* Equipment Info */}
            <Card size="small" style={{ marginBottom: 16 }}>
              <Row gutter={16}>
                <Col span={12}>
                  <Text type="secondary">Equipment</Text>
                  <div style={{ fontWeight: 600 }}>{selectedJob.equipment?.name || (selectedJob as any).equipment_name || 'N/A'}</div>
                  <div style={{ fontSize: 12, color: '#8c8c8c' }}>{selectedJob.equipment?.serial_number}</div>
                </Col>
                <Col span={12}>
                  <Text type="secondary">Type</Text>
                  <div>
                    <Badge status={selectedJob.job_type === 'pm' ? 'processing' : selectedJob.job_type === 'defect' ? 'error' : selectedJob.job_type === 'corrective' ? 'warning' : 'success'} />
                    {selectedJob.job_type.toUpperCase()}
                  </div>
                </Col>
              </Row>
            </Card>

            {/* SAP Order. A job on a day carries `sap_order_number`, a pool order
                `order_number` — reading only the first said "No SAP Order Number"
                on EVERY pool order (Ali, 2026-11-25). Red is kept for the one case
                that is really missing; a hand-typed job or an inspection defect
                never had an order, and saying so is not an alarm. */}
            {sapOrderNumber(selectedJob) ? (
              <Card size="small" style={{ marginBottom: 16 }}>
                <Text type="secondary">SAP Order</Text>
                <div style={{ fontWeight: 600, fontFamily: 'monospace', direction: 'ltr' }}>
                  {sapOrderNumber(selectedJob)}
                </div>
              </Card>
            ) : (selectedJob as any).is_manual ? (
              <Card size="small" style={{ marginBottom: 16 }}>
                <Text type="secondary">✎ Typed in by hand — no SAP order</Text>
              </Card>
            ) : (selectedJob.defect_id || selectedJob.inspection_assignment_id) ? (
              <Card size="small" style={{ marginBottom: 16 }}>
                <Text type="secondary">From an inspection in the app — no SAP order</Text>
              </Card>
            ) : (
              <Card size="small" style={{ marginBottom: 16, backgroundColor: '#fff2f0', borderColor: '#ffccc7' }}>
                <Text type="danger">No SAP Order Number</Text>
              </Card>
            )}

            {/* Description */}
            {selectedJob.description && (
              <Card size="small" style={{ marginBottom: 16 }}>
                <Text type="secondary">Description</Text>
                <div>{selectedJob.description}</div>
              </Card>
            )}

            {/* Defect Details — photos, voice, AI analysis */}
            {selectedJob.job_type === 'defect' && selectedJob.defect && (() => {
              const defect = selectedJob.defect as any;
              const answer = defect.inspection_answer;
              const photoUrl = answer?.photo_file?.url || answer?.photo_file?.file_path || defect.photo_url;
              const voiceUrl = answer?.voice_note?.url || answer?.voice_note?.file_path || defect.voice_note_url;
              const videoUrl = answer?.video_file?.url || answer?.video_file?.file_path;
              const aiAnalysis = answer?.photo_ai_analysis;
              const voiceTranscription = answer?.voice_transcription;
              const hasMedia = photoUrl || voiceUrl || videoUrl || aiAnalysis;

              return hasMedia ? (
                <Card size="small" style={{ marginBottom: 16 }} title={<><WarningOutlined style={{ marginRight: 6, color: '#fa8c16' }} />Defect Evidence</>}>
                  {/* Severity & Status */}
                  <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
                    {defect.severity && <Tag color={defect.severity === 'critical' ? 'red' : defect.severity === 'high' ? 'orange' : defect.severity === 'medium' ? 'gold' : 'default'}>{defect.severity?.toUpperCase()}</Tag>}
                    {defect.status && <Tag>{defect.status}</Tag>}
                    {answer?.urgency_level != null && answer.urgency_level > 0 && (
                      <Tag color={answer.urgency_level >= 3 ? 'red' : answer.urgency_level >= 2 ? 'orange' : 'gold'}>
                        Urgency: {answer.urgency_level}
                      </Tag>
                    )}
                  </div>

                  {/* Photo */}
                  {photoUrl && (
                    <div style={{ marginBottom: 12 }}>
                      <Text type="secondary" style={{ fontSize: 11, display: 'block', marginBottom: 4 }}>Photo</Text>
                      <img
                        src={photoUrl}
                        alt="Defect"
                        style={{ maxWidth: '100%', maxHeight: 300, borderRadius: 8, border: '1px solid #f0f0f0', cursor: 'pointer' }}
                        onClick={() => window.open(photoUrl, '_blank')}
                      />
                    </div>
                  )}

                  {/* Video */}
                  {videoUrl && (
                    <div style={{ marginBottom: 12 }}>
                      <Text type="secondary" style={{ fontSize: 11, display: 'block', marginBottom: 4 }}>Video</Text>
                      <video src={videoUrl} controls style={{ maxWidth: '100%', maxHeight: 250, borderRadius: 8 }} />
                    </div>
                  )}

                  {/* Voice Recording */}
                  {voiceUrl && (
                    <div style={{ marginBottom: 12 }}>
                      <Text type="secondary" style={{ fontSize: 11, display: 'block', marginBottom: 4 }}>Voice Note</Text>
                      <audio src={voiceUrl} controls style={{ width: '100%' }} />
                      {voiceTranscription && (
                        <div style={{ marginTop: 4, padding: 8, background: '#f5f5f5', borderRadius: 6, fontSize: 12 }}>
                          <Text type="secondary">Transcription: </Text>
                          {voiceTranscription.en || voiceTranscription.ar || JSON.stringify(voiceTranscription)}
                        </div>
                      )}
                    </div>
                  )}

                  {/* AI Analysis */}
                  {aiAnalysis && (
                    <div style={{ padding: 8, background: '#f0f5ff', borderRadius: 6, border: '1px solid #d6e4ff' }}>
                      <Text type="secondary" style={{ fontSize: 11 }}>AI Analysis</Text>
                      <div style={{ fontSize: 12, marginTop: 4 }}>
                        {typeof aiAnalysis === 'string' ? aiAnalysis : (aiAnalysis.en || aiAnalysis.ar || JSON.stringify(aiAnalysis))}
                      </div>
                    </div>
                  )}
                </Card>
              ) : null;
            })()}

            {/* Overdue */}
            {isJobOverdue(selectedJob as any) && (
              <Card size="small" style={{ marginBottom: 16, backgroundColor: getOverdueHeat(selectedJob as any, overdueMax).cardTint, borderColor: getOverdueHeat(selectedJob as any, overdueMax).border }}>
                <Text strong style={{ color: getOverdueHeat(selectedJob as any, overdueMax).stripe }}>
                  {getOverdueHeat(selectedJob as any, overdueMax).isWorst ? '🔥 ' : '⚠️ '}
                  Overdue by {getOverdueInfo(selectedJob as any).amount} {getOverdueInfo(selectedJob as any).unit}
                </Text>
              </Card>
            )}

            {/* A POOL item is not on a plan: its id is a SAP order / defect id, so
                every control below wrote to whichever plan job shared that number
                (audit 2026-12-12). From the pool this window is read-only. */}
            {/* "Check found OK" — an inspection defect, from the pool or on a day. */}
            <FoundOkButton defect={(selectedJob as any).defect}
              onDone={() => {
                queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
                queryClient.invalidateQueries({ queryKey: ['defects'] });
                queryClient.invalidateQueries({ queryKey: ['work-plans'] });
                setJobDetailsModalOpen(false);
                setSelectedJob(null);
              }} />
            {!selectedJob.work_plan_day_id && (
              <Alert type="info" showIcon style={{ marginBottom: 16 }}
                message={t('job_details.in_pool', 'In the job pool — drag it onto a day to plan it, then open it there to change it.')} />
            )}
            {selectedJob.work_plan_day_id && (<>
            {/* Crew C: a supervisor's waiting request — approve / refuse here. */}
            <CrewRequestBanner
              requests={(pendingCrewData || []).filter((r) => r.work_plan_job_id === selectedJob.id)}
              onDone={() => { refetchPendingCrew(); refetch(); setJobDetailsModalOpen(false); }} />

            {/* Why here? + 🔒 lock (Ali, 2026-12-04 — Generation B + C). */}
            <JobWhyHere job={selectedJob} planId={currentPlan?.id}
              onLockedChange={(locked) => { setSelectedJob({ ...selectedJob, locked }); refetch(); }} />

            {/* Supervisor & Difficulty — MOVED UP beside the team, 2026-09-24.
                It was the LAST thing in this window, under the whole operations
                list (10+ lines on a SAP order), photos, hours and berth. Ali
                opened Job Details, saw no Supervisor box, and asked why he could
                not assign one. The person watching a job belongs next to the
                people doing it. */}
            {/* `|| isDraft` is the half of the gap that made the rest unusable.
                Ali, 2026-09-23: "any job should have supervisor". The row was
                hidden unless the job ALREADY had a supervisor, so a job with
                none showed no card — and there was nowhere to add one. The only
                place a supervisor could be named was the "Add Job Manually"
                window, which almost no real job goes through: everything comes
                from SAP or the generator. */}
            {(selectedJob.difficulty || selectedJob.engineer_name
              || (selectedJob as any).engineer_id || !!currentPlan) && (
              <Row gutter={16} style={{ marginBottom: 16 }}>
                <Col span={12}>
                  <Card size="small">
                    <Text type="secondary">Difficulty</Text>
                    <div>
                      {selectedJob.difficulty ? (
                        <Tag color={selectedJob.difficulty === 'major' ? 'red' : 'blue'}>
                          {selectedJob.difficulty === 'major' ? 'Major' : 'Minor'}
                        </Tag>
                      ) : (
                        <span style={{ color: '#8c8c8c' }}>Not set</span>
                      )}
                    </div>
                  </Card>
                </Col>
                <Col span={12}>
                  <Card size="small">
                    <Text strong style={{ color: '#722ed1' }}>👁 Supervisor</Text>
                    {currentPlan ? (
                      /* Editable on ANY job — SAP, generated or hand-typed.
                         Draft OR published: Ali, 2026-09-24, "make supervisor
                         changeable until job starts" — the same rule as the
                         crew. On a published week the server refuses a started
                         job and tells both supervisors; its reason is shown.

                         Inline, the same shape the Berth transfer above uses,
                         so there is one pattern in this modal and not two. */
                      <Select
                        size="small"
                        style={{ width: '100%', marginTop: 4 }}
                        placeholder="Nobody watching"
                        allowClear
                        showSearch
                        optionFilterProp="label"
                        value={(selectedJob as any).engineer_id ?? undefined}
                        options={engineersList.map((u: any) => ({
                          value: u.id,
                          label: u.full_name,
                        }))}
                        onChange={(value) => {
                          if (!currentPlan) return;
                          const chosen = engineersList.find((u: any) => u.id === value);
                          workPlansApi.updateJob(currentPlan.id, selectedJob.id,
                                                 { engineer_id: value ?? null } as any)
                            .then(() => {
                              message.success(value
                                ? `${chosen?.full_name} is watching this job${isDraft ? '' : ' — he has been told'}`
                                : 'Supervisor removed');
                              queryClient.invalidateQueries({ queryKey: ['work-plans'] });
                              setSelectedJob({
                                ...selectedJob,
                                engineer_id: value ?? null,
                                engineer_name: chosen?.full_name ?? null,
                              } as any);
                            })
                            .catch((err: any) => message.error(
                              err?.response?.data?.message
                              || err?.response?.data?.error
                              || 'Could not set the supervisor'));
                        }}
                      />
                    ) : (
                      <div style={{ fontWeight: 600 }}>
                        {selectedJob.engineer_name
                          ? <>👁 {selectedJob.engineer_name}</>
                          : <span style={{ color: '#8c8c8c', fontWeight: 400 }}>Nobody watching</span>}
                      </div>
                    )}
                  </Card>
                </Col>
              </Row>
            )}
            {/* Team */}
            <Card size="small" style={{ marginBottom: 16 }}>
              {/* "Team on this job", not just "Assigned Team" — RULE A. These
                  are the people coming to the machine. A line with nobody's
                  name on it belongs to THEM; a named line belongs to that man.
                  Anyone named on a line is always in this list too. */}
              <Text type="secondary">Team on this job</Text>
              {selectedJob.assignments?.length > 0 ? (
                <div style={{ marginTop: 8 }}>
                  {selectedJob.assignments.map((a) => (
                    <div key={a.id} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                      <Tag color={a.is_lead ? 'gold' : 'blue'} style={{ margin: 0 }}>{a.is_lead ? 'Lead' : 'Member'}</Tag>
                      <span style={{ flex: 1 }}>{a.user?.full_name}</span>
                      <Text type="secondary" style={{ fontSize: 12 }}>({a.user?.role})</Text>
                      {currentPlan && !a.is_lead && (
                        <Tooltip title={t('crew_edit.make_lead')}>
                          <Button type="text" size="small" aria-label={t('crew_edit.make_lead')}
                            loading={crewEditMutation.isPending}
                            onClick={() => crewEditMutation.mutate({ kind: 'lead', planId: currentPlan.id, jobId: selectedJob.id, userId: a.user_id })}>
                            ★
                          </Button>
                        </Tooltip>
                      )}
                      {currentPlan && (
                        <Tooltip title={t('crew_edit.replace')}>
                          <Button type="text" size="small" aria-label={t('crew_edit.replace')}
                            onClick={() => setReplacingUserId(replacingUserId === a.user_id ? null : a.user_id)}>
                            ⇄
                          </Button>
                        </Tooltip>
                      )}
                      {/* Draft OR published. On a published week the server
                          allows it only while nobody has started the job, and
                          tells the man. */}
                      {currentPlan && (
                        <Popconfirm
                          title={isDraft
                            ? `Remove ${a.user?.full_name} from this job?`
                            : `Remove ${a.user?.full_name}? The plan is published — he will be told.`}
                          onConfirm={() => currentPlan && unassignMutation.mutate({ planId: currentPlan.id, jobId: selectedJob.id, assignmentId: a.id })}
                          okText="Yes"
                          cancelText="No"
                        >
                          <Button type="text" size="small" danger icon={<DeleteOutlined />} loading={unassignMutation.isPending} />
                        </Popconfirm>
                      )}
                    </div>
                  ))}
                  {currentPlan && replacingUserId && (
                    <Select
                      showSearch autoFocus defaultOpen
                      size="small"
                      style={{ width: '100%', marginTop: 4 }}
                      placeholder={t('crew_edit.replace_with', {
                        name: selectedJob.assignments.find((x) => x.user_id === replacingUserId)?.user?.full_name || '' })}
                      optionFilterProp="label"
                      value={null as any}
                      loading={crewEditMutation.isPending}
                      onSelect={(addUserId: number) => crewEditMutation.mutate({
                        kind: 'replace', planId: currentPlan.id, jobId: selectedJob.id, userId: replacingUserId, addUserId })}
                      onBlur={() => setReplacingUserId(null)}
                      options={((assignableUsersData as any)?.data || [])
                        .filter((u: any) => !(selectedJob.assignments || []).some((x) => x.user_id === u.id))
                        .map((u: any) => {
                          const day = currentPlan.days?.find((d: any) => d.id === selectedJob.work_plan_day_id);
                          const onLeave = !!(day && userLeaveDatesMap.get(u.id)?.has(day.date));
                          return { value: u.id, disabled: onLeave,
                            label: onLeave ? `🔴 ${u.full_name} — On Leave` : `${u.full_name} (${u.role})` };
                        })}
                    />
                  )}
                </div>
              ) : (
                <div style={{ color: '#8c8c8c', marginTop: 8 }}>No team assigned yet</div>
              )}
              {currentPlan && (
                <Select
                  showSearch
                  size="small"
                  style={{ width: '100%', marginTop: 8 }}
                  placeholder={isDraft ? '+ Add a person' : '+ Add a person (published — he will be told)'}
                  optionFilterProp="label"
                  value={null as any}
                  loading={detailsAssignMutation.isPending}
                  onSelect={(userId: number) => {
                    detailsAssignMutation.mutate({ planId: currentPlan.id, jobId: selectedJob.id, userId });
                  }}
                  options={((assignableUsersData as any)?.data || [])
                    .filter((u: any) => !(selectedJob.assignments || []).some((a) => a.user_id === u.id))
                    .map((u: any) => {
                      // Same leave rule the drag uses — the man on leave that
                      // day is shown, and cannot be picked.
                      const day = currentPlan.days?.find((d: any) => d.id === selectedJob.work_plan_day_id);
                      const onLeave = !!(day && userLeaveDatesMap.get(u.id)?.has(day.date));
                      return {
                        value: u.id,
                        disabled: onLeave,
                        label: onLeave ? `🔴 ${u.full_name} — On Leave` : `${u.full_name} (${u.role})`,
                      };
                    })}
                />
              )}
            </Card>

            {/* Materials */}
            <Card size="small" style={{ marginBottom: 16 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                <Text type="secondary">Required Materials</Text>
                {isDraft && (
                  <Space size={4}>
                    <Select
                      showSearch
                      placeholder="Add kit..."
                      style={{ width: 140 }}
                      size="small"
                      optionFilterProp="children"
                      onSelect={(kitId: any) => {
                        if (!currentPlan || !selectedJob || !kitId) return;
                        addMaterialMutation.mutate({ planId: currentPlan.id, jobId: selectedJob.id, kitId: kitId as number });
                      }}
                      value={undefined}
                    >
                      {allKits.map((k) => (
                        <Select.Option key={k.id} value={k.id}>{k.name}</Select.Option>
                      ))}
                    </Select>
                    <Select
                      showSearch
                      placeholder="Add material..."
                      style={{ width: 160 }}
                      size="small"
                      optionFilterProp="children"
                      value={addMaterialId}
                      onChange={(v) => setAddMaterialId(v)}
                    >
                      {allMaterials.map((m) => (
                        <Select.Option key={m.id} value={m.id}>{m.name} ({m.code})</Select.Option>
                      ))}
                    </Select>
                    <InputNumber
                      min={1}
                      value={addMaterialQty}
                      onChange={(v) => setAddMaterialQty(v || 1)}
                      style={{ width: 60 }}
                      size="small"
                    />
                    <Button
                      size="small"
                      type="primary"
                      icon={<PlusOutlined />}
                      loading={addMaterialMutation.isPending}
                      disabled={!addMaterialId}
                      onClick={() => {
                        if (!currentPlan || !selectedJob || !addMaterialId) return;
                        addMaterialMutation.mutate(
                          { planId: currentPlan.id, jobId: selectedJob.id, materialId: addMaterialId, quantity: addMaterialQty },
                          { onSuccess: () => { setAddMaterialId(null); setAddMaterialQty(1); } }
                        );
                      }}
                    />
                  </Space>
                )}
              </div>
              {(selectedJob.materials?.length || 0) === 0 ? (
                <div style={{ color: '#8c8c8c', fontSize: 12 }}>No materials assigned</div>
              ) : (
                <div>
                  {selectedJob.materials!.map((m: WorkPlanMaterial) => {
                    const stock = m.material?.current_stock ?? 0;
                    const needed = m.quantity;
                    const stockColor = stock >= needed ? '#52c41a' : stock > 0 ? '#faad14' : '#ff4d4f';
                    const stockIcon = stock >= needed ? '✅' : stock > 0 ? '⚠️' : '❌';
                    return (
                      <div key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 0', borderBottom: '1px solid #f0f0f0' }}>
                        <span style={{ flex: 1 }}>
                          {m.material?.name}
                          {m.from_kit && <Tag color="blue" style={{ marginLeft: 4, fontSize: 10 }}>kit</Tag>}
                        </span>
                        <span style={{ color: '#595959' }}>×{m.quantity} {m.material?.unit}</span>
                        <Tooltip title={`Stock: ${stock} / Needed: ${needed}`}>
                          <span style={{ color: stockColor, fontSize: 12 }}>{stockIcon} {stock}</span>
                        </Tooltip>
                        {isDraft && (
                          <Popconfirm
                            title="Remove this material?"
                            onConfirm={() => {
                              if (!currentPlan || !selectedJob) return;
                              removeMaterialMutation.mutate({ planId: currentPlan.id, jobId: selectedJob.id, materialId: m.id });
                            }}
                            okText="Remove"
                            cancelText="Cancel"
                          >
                            <Button size="small" type="text" icon={<CloseOutlined />} danger />
                          </Popconfirm>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>

            {/* Job Notes */}
            <Card size="small" style={{ marginBottom: 16 }}>
              <Text type="secondary">Notes</Text>
              {isDraft ? (
                <Input.TextArea
                  rows={2}
                  placeholder="Add notes for this job..."
                  defaultValue={selectedJob.notes || ''}
                  onBlur={(e) => {
                    const val = e.target.value;
                    if (val !== (selectedJob.notes || '') && currentPlan) {
                      workPlansApi.updateJob(currentPlan.id, selectedJob.id, { notes: val } as any).then(() => {
                        message.success('Notes saved');
                        setSelectedJob((prev) => prev ? { ...prev, notes: val } : prev);
                        queryClient.invalidateQueries({ queryKey: ['work-plans'] });
                      }).catch((err: any) => message.error(err?.response?.data?.message || 'Failed to save notes'));
                    }
                  }}
                  style={{ marginTop: 4 }}
                />
              ) : (
                <div style={{ marginTop: 4, color: selectedJob.notes ? '#262626' : '#8c8c8c' }}>
                  {selectedJob.notes || 'No notes'}
                </div>
              )}
            </Card>

            </>)}

            {/* Defect Info */}
            {selectedJob.job_type === 'defect' && selectedJob.defect && (
              <Card size="small" style={{ marginBottom: 16 }}>
                <Text type="secondary">Defect Details</Text>
                <div style={{ marginTop: 8 }}>
                  <div><strong>Description:</strong> {selectedJob.defect.description}</div>
                  <div><strong>Status:</strong> {selectedJob.defect.status}</div>
                  {(selectedJob.defect as any).reported_at && (
                    <div><strong>Reported:</strong> {dayjs((selectedJob.defect as any).reported_at).format('MMM D, YYYY')}</div>
                  )}
                </div>
              </Card>
            )}

            {/* Photos and voice notes on the job itself.
                Ali, 2026-09-09: they belong HERE, in the details window, not
                behind the "+" on the card. They stick to the job wherever it
                goes — see JobAttachments for why that is storage and not a
                feature. */}
            {/* Ali, 2026-09-10: a job typed before the order existed can be
                joined to it here. Linking MOVES the notes and photos onto the
                order number — a bare rename used to orphan them. */}
            {currentPlan && selectedJob.work_plan_day_id && (
              <LinkSapOrder
                planId={currentPlan.id}
                jobId={selectedJob.id}
                isManual={isManuallyAddedJob(selectedJob)}
                currentHours={Number(selectedJob.estimated_hours) || 0}
              />
            )}

            {/* The operations inside the order: SAP's, and Ali's own.
                Ali, 2026-09-11: "how i can added or see operations?" — the phone
                had them and this board did not. */}
            {selectedJob.work_plan_day_id && (<>
            <JobOperations jobId={selectedJob.id} planId={currentPlan?.id} />

            <JobAttachments
              jobId={selectedJob.id}
              planId={currentPlan?.id}
            />
            </>)}

            {/* Timing */}
            <Row gutter={16}>
              <Col span={8}>
                <Card size="small">
                  <Text type="secondary">Est. Hours</Text>
                  <div style={{ fontWeight: 600, fontSize: 18 }}>{fmtHours(selectedJob.estimated_hours)}h</div>
                </Card>
              </Col>
              <Col span={8}>
                <Card size="small">
                  <Text type="secondary">Priority</Text>
                  <div>
                    <Badge
                      status={selectedJob.computed_priority === 'critical' ? 'error' : selectedJob.computed_priority === 'high' ? 'warning' : 'success'}
                    />
                    {selectedJob.computed_priority || selectedJob.priority}
                  </div>
                </Card>
              </Col>
              <Col span={8}>
                <Card size="small">
                  <Text type="secondary">Berth</Text>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span style={{ fontWeight: 600 }}>{selectedJob.berth?.toUpperCase() || 'Both'}</span>
                    {/* Only a job ON a day: a pool item's id is a SAP order / defect id,
                        not a plan job's, so the PUT went to the wrong row (2026-12-12). */}
                    {isDraft && selectedJob.work_plan_day_id && selectedJob.berth !== 'both' && (
                      <Tooltip title={`Transfer to ${selectedJob.berth === 'east' ? 'West' : 'East'}`}>
                        <Button
                          type="link"
                          size="small"
                          icon={<SwapOutlined />}
                          style={{ padding: 0, fontSize: 12 }}
                          onClick={() => {
                            if (!currentPlan) return;
                            const newBerth = selectedJob.berth === 'east' ? 'west' : 'east';
                            workPlansApi.updateJob(currentPlan.id, selectedJob.id, { berth: newBerth }).then(() => {
                              message.success(`Transferred to ${newBerth.toUpperCase()}`);
                              queryClient.invalidateQueries({ queryKey: ['work-plans'] });
                              setSelectedJob({ ...selectedJob, berth: newBerth });
                            }).catch((err: any) => message.error(err?.response?.data?.message || 'Failed to transfer'));
                          }}
                        >
                          {selectedJob.berth === 'east' ? '→ West' : '→ East'}
                        </Button>
                      </Tooltip>
                    )}
                  </div>
                </Card>
              </Col>
            </Row>

            {/* Jobs A (Ali, 2026-12-04): move without dragging — the iPad's long
                drag across a narrow column often misses. Draft only, like the drag. */}
            {isDraft && currentPlan && selectedJob.work_plan_day_id && (
              <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 12, flexWrap: 'wrap' }}>
                <Text type="secondary">{t('move_undo.move_to')}</Text>
                <Select
                  size="small"
                  style={{ minWidth: 170 }}
                  value={selectedJob.work_plan_day_id}
                  loading={moveMutation.isPending}
                  onChange={(dayId: number) => {
                    if (dayId === selectedJob.work_plan_day_id) return;
                    // Show the new day only once the server agreed (a refusal kept the old one).
                    moveMutation.mutate({ planId: currentPlan.id, jobId: selectedJob.id, targetDayId: dayId }, {
                      onSuccess: () => setSelectedJob((prev) => prev ? { ...prev, work_plan_day_id: dayId } : prev),
                    });
                  }}
                  options={[...(currentPlan.days || [])]
                    .sort((a: any, b: any) => a.date.localeCompare(b.date))
                    .map((d: any) => ({ value: d.id, label: dayjs(d.date).format('ddd D MMM') }))}
                />
                <Popconfirm
                  title={t('move_undo.back_to_pool_q')}
                  okText={t('move_undo.back_to_pool')}
                  onConfirm={() => {
                    removeJobMutation.mutate({ planId: currentPlan.id, jobId: selectedJob.id }, {
                      onSuccess: () => {
                        message.success(t('move_undo.back_to_pool_done'));
                        setJobDetailsModalOpen(false);
                        setSelectedJob(null);
                      },
                    });
                  }}
                >
                  <Button size="small" loading={removeJobMutation.isPending}>↩ {t('move_undo.back_to_pool')}</Button>
                </Popconfirm>
                {selectedJob.equipment_id && (
                  <Button size="small" onClick={() => {
                    selectMachineJobs(selectedJob.equipment_id);
                    setJobDetailsModalOpen(false);
                  }}>☑ {t('bulk_more.select_machine')}</Button>
                )}
              </div>
            )}


            {/* Mark Complete — only for a job ON a day (a pool item's id is not a
                plan job's id), and not again once it is done (2026-12-12). */}
            {selectedJob.work_plan_day_id && (
            <div style={{ marginTop: 16, display: 'flex', gap: 8 }}>
              {selectedJob.tracking_status === 'completed' ? (
                <Tag color="success" style={{ fontSize: 13, padding: '4px 10px' }}>✓ {t('status.completed', 'Completed')}</Tag>
              ) : (
              <Popconfirm
                title="Mark this job as completed?"
                description={selectedJob.defect ? 'This will also resolve the linked defect.' : undefined}
                onConfirm={() => {
                  if (!currentPlan) return;
                  workPlanTrackingApi.adminCompleteJob(selectedJob.id, {
                    notes: `Completed from work plan by admin`,
                  }).then(() => {
                    message.success('Job marked as completed');
                    queryClient.invalidateQueries({ queryKey: ['work-plans'] });
                    setJobDetailsModalOpen(false);
                    setSelectedJob(null);
                  }).catch((err: any) => {
                    message.error(err?.response?.data?.message || 'Failed to complete job');
                  });
                }}
                okText="Complete"
                cancelText="Cancel"
              >
                <Button type="primary" icon={<CheckSquareOutlined />}>
                  Mark Complete
                </Button>
              </Popconfirm>
              )}
            </div>
            )}
          </div>
        )}
      </Modal>

      {/* Add Job Modal */}
      <Modal
        title="Add Job Manually"
        open={addJobModalOpen}
        onCancel={() => {
          setAddJobModalOpen(false);
          addJobForm.resetFields();
        }}
        footer={null}
        width={600}
      >
        {currentPlan && isDraft ? (
          <Form
            key={`addjob-${addJobDayId ?? 'pool'}`}
            form={addJobForm}
            layout="vertical"
            onFinish={(values) => {
              manualAddJobMutation.mutate({
                day_id: values.day_id,
                job_type: values.job_type,
                berth: values.berth || berth,
                equipment_id: values.equipment_id,
                defect_id: values.defect_id,
                description: values.description,
                estimated_hours: values.estimated_hours,
                priority: values.priority || 'normal',
                notes: values.notes,
                difficulty: values.difficulty || 'minor',
                engineer_id: values.engineer_id || null,
                work_center: values.work_center || null,
              });
            }}
            initialValues={{
              job_type: 'pm',
              berth: berth,
              priority: 'normal',
              estimated_hours: 4,
              difficulty: 'minor',
              day_id: addJobDayId ?? undefined,
            }}
          >
            {/* Day Selection */}
            <Form.Item
              name="day_id"
              label="Day"
              rules={[{ required: true, message: 'Select a day' }]}
            >
              <Select placeholder="Select day to add job">
                {(currentPlan.days || [])
                  .sort((a, b) => new Date(a.date).getTime() - new Date(b.date).getTime())
                  .map((day) => (
                    <Select.Option key={day.id} value={day.id}>
                      {dayjs(day.date).format('ddd, MMM D')} - {day.day_name}
                    </Select.Option>
                  ))}
              </Select>
            </Form.Item>

            {/* Equipment Selection */}
            <Form.Item
              name="equipment_id"
              label="Equipment"
              rules={[{ required: true, message: 'Select equipment' }]}
            >
              <Select
                placeholder="Select equipment"
                showSearch
                filterOption={(input, option) =>
                  (option?.label as string || '').toLowerCase().includes(input.toLowerCase())
                }
                options={equipmentList.map((eq: any) => ({
                  value: eq.id,
                  label: `${eq.name || eq.serial_number} - ${eq.equipment_type || ''}`,
                }))}
              />
            </Form.Item>

            {/* Defect Selection (only when job_type is defect) */}
            <Form.Item noStyle shouldUpdate={(prev, cur) => prev.job_type !== cur.job_type}>
              {({ getFieldValue }) => getFieldValue('job_type') === 'defect' ? (
                <Form.Item
                  name="defect_id"
                  label="Defect"
                  rules={[{ required: true, message: 'Select a defect' }]}
                >
                  <Select
                    placeholder="Select open defect"
                    showSearch
                    filterOption={(input, option) =>
                      (option?.label as string || '').toLowerCase().includes(input.toLowerCase())
                    }
                    options={openDefects
                      .filter((d: any) => {
                        const eqId = addJobForm.getFieldValue('equipment_id');
                        if (!eqId) return true;
                        return d.equipment_id === eqId || d.inspection?.equipment_id === eqId;
                      })
                      .map((d: any) => ({
                        value: d.id,
                        label: `#${d.id} — ${d.description || d.description_ar || 'No description'} (${d.severity || 'unknown'})`,
                      }))}
                  />
                </Form.Item>
              ) : null}
            </Form.Item>

            <Row gutter={16}>
              {/* Job Type */}
              <Col span={6}>
                <Form.Item
                  name="job_type"
                  label="Job Type"
                  rules={[{ required: true }]}
                >
                  <Select onChange={() => addJobForm.setFieldValue('defect_id', undefined)}>
                    <Select.Option value="pm">PM</Select.Option>
                    <Select.Option value="defect">Defect</Select.Option>
                    <Select.Option value="corrective">Corrective</Select.Option>
                  </Select>
                </Form.Item>
              </Col>

              {/* Trade */}
              <Col span={6}>
                <Form.Item name="work_center" label="Trade">
                  <Select allowClear placeholder="Auto">
                    <Select.Option value="MECH">⚙️ Mechanical</Select.Option>
                    <Select.Option value="ELEC">⚡ Electrical</Select.Option>
                    <Select.Option value="ELME">⚙️⚡ Both</Select.Option>
                  </Select>
                </Form.Item>
              </Col>

              {/* Berth */}
              <Col span={6}>
                <Form.Item name="berth" label="Berth">
                  <Select>
                    <Select.Option value="east">East</Select.Option>
                    <Select.Option value="west">West</Select.Option>
                    <Select.Option value="both">Both</Select.Option>
                  </Select>
                </Form.Item>
              </Col>

              {/* Priority */}
              <Col span={6}>
                <Form.Item name="priority" label="Priority">
                  <Select>
                    <Select.Option value="low">Low</Select.Option>
                    <Select.Option value="normal">Normal</Select.Option>
                    <Select.Option value="high">High</Select.Option>
                    <Select.Option value="urgent">Urgent</Select.Option>
                  </Select>
                </Form.Item>
              </Col>
            </Row>

            {/* Difficulty & Engineer */}
            <Row gutter={16}>
              <Col span={12}>
                <Form.Item
                  name="difficulty"
                  label="Difficulty"
                  rules={[{ required: true, message: 'Select difficulty' }]}
                >
                  <Radio.Group buttonStyle="solid">
                    <Radio.Button value="minor">Minor</Radio.Button>
                    <Radio.Button value="major">Major</Radio.Button>
                  </Radio.Group>
                </Form.Item>
              </Col>
              <Col span={12}>
                {/* The field is `engineer_id` for historical reasons — see
                    SUPERVISOR_ROLES in app/utils/roles.py. Only the label
                    changed; the wire contract did not, so the phone keeps
                    working without an OTA. */}
                <Form.Item name="engineer_id" label="Supervisor">
                  <Select
                    placeholder="Who watches this job? (optional)"
                    allowClear
                    showSearch
                    filterOption={(input, option) =>
                      (option?.label as string || '').toLowerCase().includes(input.toLowerCase())
                    }
                    options={engineersList.map((eng: any) => ({
                      value: eng.id,
                      label: eng.full_name,
                    }))}
                  />
                </Form.Item>
              </Col>
            </Row>

            {/* Estimated Hours */}
            <Form.Item
              name="estimated_hours"
              label="Estimated Hours"
              rules={[{ required: true, message: 'Enter estimated hours' }]}
            >
              <InputNumber min={0.5} max={24} step={0.5} style={{ width: '100%' }} />
            </Form.Item>

            {/* Description — required for corrective (it has no defect record to describe it) */}
            <Form.Item noStyle shouldUpdate={(prev, cur) => prev.job_type !== cur.job_type}>
              {({ getFieldValue }) => {
                const isCorrective = getFieldValue('job_type') === 'corrective';
                return (
                  <Form.Item
                    name="description"
                    label="Description"
                    rules={isCorrective ? [{ required: true, message: 'Describe the corrective work' }] : []}
                    extra={isCorrective ? 'Corrective: a field-found fix not tied to a registered defect.' : undefined}
                  >
                    <Input.TextArea rows={2} placeholder="Job description" />
                  </Form.Item>
                );
              }}
            </Form.Item>

            {/* Notes with Voice Recording */}
            <Form.Item name="notes" label="Notes (Voice Recording)">
              <VoiceTextArea
                rows={3}
                placeholder="Add notes or use microphone to record voice..."
                value={addJobForm.getFieldValue('notes')}
                onChange={(e) => addJobForm.setFieldValue('notes', e.target.value)}
              />
            </Form.Item>

            {/* Actions */}
            <Divider />
            <Space style={{ width: '100%', justifyContent: 'space-between' }}>
              <Button
                onClick={() => {
                  setAddJobModalOpen(false);
                  setImportModalOpen(true);
                }}
                icon={<UploadOutlined />}
              >
                Import SAP Instead
              </Button>
              <Space>
                <Button onClick={() => setAddJobModalOpen(false)}>Cancel</Button>
                <Button
                  type="primary"
                  htmlType="submit"
                  loading={manualAddJobMutation.isPending}
                >
                  Add Job
                </Button>
              </Space>
            </Space>
          </Form>
        ) : (
          <Text type="warning">
            {!currentPlan ? 'Create a work plan first.' : 'Cannot add jobs to a published plan.'}
          </Text>
        )}
      </Modal>

      {/* AI Insights Drawer */}
      <Drawer
        title={
          <Space>
            <BulbOutlined />
            <span>AI Work Plan Insights</span>
          </Space>
        }
        open={aiDrawerOpen}
        onClose={() => setAiDrawerOpen(false)}
        width={500}
      >
        {currentPlan && (
          <WorkPlanAIPanel
            planId={currentPlan.id}
          />
        )}
      </Drawer>

      {/* Conflict Resolution Panel */}
      <Drawer
        title={
          <Space>
            <AlertOutlined />
            <span>Scheduling Conflicts</span>
          </Space>
        }
        open={conflictPanelOpen}
        onClose={() => setConflictPanelOpen(false)}
        width={600}
      >
        {currentPlan && (
          <ConflictResolutionPanel
            planId={currentPlan.id}
          />
        )}
      </Drawer>

      {/* At-Risk Jobs Drawer — drag from here to any day column */}
      <Drawer
        title={
          <Space>
            <WarningFilled style={{ color: '#ff4d4f' }} />
            <span>Jobs Needing Attention</span>
          </Space>
        }
        open={atRiskDrawerOpen}
        onClose={() => setAtRiskDrawerOpen(false)}
        width={340}
        placement="right"
        mask={false}
        styles={{ body: { padding: '8px 12px' } }}
      >
        <Tabs
          size="small"
          items={[
            {
              key: 'at-risk',
              label: <span><WarningFilled style={{ color: '#ff4d4f', marginRight: 4 }} />{atRiskJobs.length} At Risk</span>,
              children: (
                <div
                  ref={setAtRiskDropRef}
                  style={{
                    minHeight: 200, padding: 4, borderRadius: 8, transition: 'all 0.2s',
                    background: isOverAtRisk ? '#fff1f0' : undefined,
                    border: isOverAtRisk ? '2px dashed #ff4d4f' : '2px dashed transparent',
                  }}
                >
                  <Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 8 }}>
                    Drag a job from the calendar here to unschedule, or drag to a day to reschedule.
                  </Text>
                  {atRiskJobs.map(risk => (
                    <DraggableRiskJob key={risk.id} risk={risk} job={allJobs.find(j => j.id === risk.id)} />
                  ))}
                  {atRiskJobs.length === 0 && (
                    <div style={{ textAlign: 'center', padding: 32, color: '#52c41a' }}>
                      <div style={{ fontSize: 24 }}>✓</div>
                      <Text type="secondary">No at-risk jobs this week</Text>
                    </div>
                  )}
                </div>
              ),
            },
            {
              key: 'overdue',
              label: <span style={{ color: overdueJobs.length > 0 ? '#fa8c16' : undefined }}>⏰ {overdueJobs.length} Overdue</span>,
              children: (
                <div style={{ minHeight: 200, padding: 4 }}>
                  <Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 8 }}>
                    Jobs past their scheduled completion date.
                  </Text>
                  {overdueJobs.map(risk => (
                    <DraggableRiskJob key={risk.id} risk={risk} job={allJobs.find(j => j.id === risk.id)} />
                  ))}
                  {overdueJobs.length === 0 && (
                    <div style={{ textAlign: 'center', padding: 32, color: '#52c41a' }}>
                      <div style={{ fontSize: 24 }}>✓</div>
                      <Text type="secondary">No overdue jobs this week</Text>
                    </div>
                  )}
                </div>
              ),
            },
          ]}
        />
      </Drawer>
    </DndContext>

    {/* Import Result Dialog */}
    <Modal
      title={importResult?.errors?.length ? 'Import Completed with Issues' : 'Import Successful'}
      open={!!importResult}
      onCancel={() => setImportResult(null)}
      onOk={() => setImportResult(null)}
      footer={<Button type="primary" onClick={() => setImportResult(null)}>OK</Button>}
      width={520}
    >
      {importResult && (
        <div>
          <div style={{ display: 'flex', gap: 16, marginBottom: 16, marginTop: 8 }}>
            <div style={{ textAlign: 'center', flex: 1, padding: 12, background: '#f6ffed', borderRadius: 8, border: '1px solid #b7eb8f' }}>
              <div style={{ fontSize: 24, fontWeight: 700, color: '#52c41a' }}>{importResult.created}</div>
              <div style={{ fontSize: 12, color: '#52c41a' }}>Imported</div>
            </div>
            <div style={{ textAlign: 'center', flex: 1, padding: 12, background: importResult.skipped > 0 ? '#fff7e6' : '#fafafa', borderRadius: 8, border: `1px solid ${importResult.skipped > 0 ? '#ffd591' : '#f0f0f0'}` }}>
              <div style={{ fontSize: 24, fontWeight: 700, color: importResult.skipped > 0 ? '#fa8c16' : '#8c8c8c' }}>{importResult.skipped}</div>
              <div style={{ fontSize: 12, color: importResult.skipped > 0 ? '#fa8c16' : '#8c8c8c' }}>Skipped (duplicates)</div>
            </div>
            <div style={{ textAlign: 'center', flex: 1, padding: 12, background: importResult.errors.length > 0 ? '#fff2f0' : '#fafafa', borderRadius: 8, border: `1px solid ${importResult.errors.length > 0 ? '#ffccc7' : '#f0f0f0'}` }}>
              <div style={{ fontSize: 24, fontWeight: 700, color: importResult.errors.length > 0 ? '#ff4d4f' : '#8c8c8c' }}>{importResult.errors.length}</div>
              <div style={{ fontSize: 12, color: importResult.errors.length > 0 ? '#ff4d4f' : '#8c8c8c' }}>Errors</div>
            </div>
          </div>
          {importResult.errors.length > 0 && (
            <div style={{ maxHeight: 200, overflowY: 'auto', border: '1px solid #ffccc7', borderRadius: 6, padding: 8, background: '#fff2f0' }}>
              <div style={{ fontSize: 11, fontWeight: 600, marginBottom: 4, color: '#ff4d4f' }}>Error Details:</div>
              {importResult.errors.map((e, i) => (
                <div key={i} style={{ fontSize: 11, color: '#cf1322', padding: '2px 0', borderBottom: '1px solid #ffccc7' }}>{e}</div>
              ))}
            </div>
          )}
        </div>
      )}
    </Modal>

    {/* Smart Plan Generation Action Bar */}
    {showActionBar && generationResult && (
      <GenerationActionBar
        summary={generationResult.summary}
        score={generationResult.score}
        planId={currentPlan?.id ?? 0}
        onAccept={() => {
          setShowActionBar(false);
        }}
        onReject={() => {
          setShowActionBar(false);
          setGenerationResult(null);
          setSmartPlanScore(null);
          // Refresh BOTH the plan AND the pool so cleared jobs reappear in the pool
          queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
          queryClient.invalidateQueries({ queryKey: ['defects'] });
          refetch();
        }}
        onRegenerate={() => {
          setShowActionBar(false);
          // The user picks a new recipe from the button again
        }}
        onOpenJob={(jobId) => {
          // Fix button in Generate's could-not-do list: open that job's details.
          const job = (currentPlan?.days || []).flatMap((d: any) =>
            [...(d.jobs_east || []), ...(d.jobs_west || []), ...(d.jobs_both || [])])
            .find((j: any) => j.id === jobId);
          if (job) handleJobClick(job);
          else message.info(t('generation_gaps.not_on_board'));
        }}
      />
    )}

    {/* PDF Filter Modal — opens when user clicks "Generate PDF" button */}
    {currentPlan && (
      <PdfFilterModal
        open={pdfFilterModalOpen}
        loading={generatePdfMutation.isPending}
        days={currentPlan.days ?? []}
        onCancel={() => setPdfFilterModalOpen(false)}
        onGenerate={(filters, lang) => {
          generatePdfMutation.mutate({ planId: currentPlan.id, filters, lang });
        }}
      />
    )}

    {/* "Also on this machine?" — the dragged job is already on the day; this
        asks about the OTHER open work that used to come along uninvited.
        Cancel means only this job, which is why cancel is not destructive. */}
    <RelatedJobsModal
      open={!!relatedPrompt}
      candidates={relatedPrompt?.candidates ?? []}
      equipmentName={relatedPrompt?.equipmentName}
      dayLabel={relatedPrompt?.dayLabel}
      busy={relatedBusy}
      onCancel={() => { if (!relatedBusy) setRelatedPrompt(null); }}
      onConfirm={addChosenRelated}
    />
    </>
  );
}
