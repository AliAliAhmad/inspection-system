import React, { useState } from 'react';
import { Tag, Tooltip, Typography, Badge } from 'antd';
import { JobOperationRows } from './JobOperationRows';
import { AssigneeCircle } from './AssigneeCircle';
import { isAcServiceJob, subTeamForJob } from './bundleAssignRule';
import { CSS } from '@dnd-kit/utilities';
import { useDraggable, useDroppable } from '@dnd-kit/core';
import type { JobSubTask, WorkPlanAssignment, WorkPlanJob } from '@inspection/shared';
import { getOverdueInfo, isJobOverdue, getOverdueHeat, type OverdueMax } from '../../utils/overdue';
import { PrmOverdueTag } from './PrmOverdue';
import { EqtAvailabilityTag } from './EqtAvailability';
import { JobSubTasks } from './JobSubTasks';
import { shortName } from '../../utils/short-name';
import { sapOrderNumber } from '../../utils/sap-order-number';

const { Text } = Typography;

interface BundleCardProps {
  /** All jobs that share the same equipment_id (or one orphan job) */
  jobs: WorkPlanJob[];
  /** equipment_id used as the bundle key (null/0 for orphans) */
  equipmentId: number | null;
  dayId: number;
  /** Click any individual job in the expanded view to open detail modal */
  onJobClick: (job: WorkPlanJob) => void;
  /** Initial expanded state (default false) */
  defaultExpanded?: boolean;
  /** Worst overdue (per unit) across the plan, to normalise the overdue heat */
  overdueMax?: OverdueMax;
  /** Plan id, so a sub-task change can refresh the plan-wide badge counts */
  planId?: number;
  /** {jobId: {total, done}} from the ONE plan-wide sub-task fetch, so each row
   *  can show its badge without asking the server per job. */
  subTaskCounts?: Record<string, { total: number; done: number }>;
  /**
   * SAP operations per job id, drawn INDENTED under each job.
   *
   * Ali, 2026-09-15: "is thier a way to be shown also when under the job father
   * with an indent, so i can easly assign people". Until now they were only
   * inside Job Details, so knowing an order needed a mechanic AND an electrician
   * meant opening it first.
   */
  operationsByJob?: Record<string, JobSubTask[]>;
  /** Is this DAY opened wide? A retracted column cannot hold a full operation row. */
  dayExpanded?: boolean;
  /** Take one person off one job — the × on his circle. Omitted: no ×. */
  onUnassign?: (job: WorkPlanJob, assignment: WorkPlanAssignment) => void;
  /** Waiting crew-change requests per job id (Crew C, 2026-12-04). */
  pendingCrewByJob?: Record<number, number>;
}

const equipmentDisplayName = (job: WorkPlanJob): string =>
  (job as any).equipment?.name ||
  (job as any).equipment_name ||
  (job as any).defect?.equipment?.name ||
  (job as any).inspection_assignment?.equipment?.name ||
  (job as any).equipment?.serial_number ||
  (job.description?.split(' - ')[0]?.trim()) ||
  `Job #${job.id}`;

const stripEquipmentPrefix = (raw: string, eq: string): string => {
  if (!raw || !eq || eq.startsWith('Job #')) return raw;
  if (raw.startsWith(eq)) return raw.slice(eq.length).replace(/^[\s\-_.]+/, '').trim();
  return raw;
};

interface IndividualJobRowProps {
  job: WorkPlanJob;
  dayId: number;
  onJobClick: (job: WorkPlanJob) => void;
  expanded: boolean;
  overdueMax?: OverdueMax;
  planId?: number;
  subTaskCount?: { total: number; done: number };
  operations?: JobSubTask[];
  dayExpanded?: boolean;
  /** Which crew's section this row sits under, so it shows only that trade's lines. */
  trade?: 'mech' | 'elec';
  onUnassign?: (job: WorkPlanJob, assignment: WorkPlanAssignment) => void;
}

const IndividualJobRow: React.FC<IndividualJobRowProps> = ({ job, dayId, onJobClick, expanded, overdueMax, planId, subTaskCount, operations, dayExpanded, trade, onUnassign }) => {
  const overdue = getOverdueInfo(job as any);
  const isOverdue = overdue.isOverdue;
  const heat = getOverdueHeat(job as any, overdueMax);
  const jobName = stripEquipmentPrefix(
    job.description || (job as any).defect?.description || '',
    equipmentDisplayName(job)
  );

  const { attributes, listeners, setNodeRef: setDragRef, transform, isDragging } = useDraggable({
    id: `plan-job-${job.id}`,
    data: { type: 'job', job, dayId },
  });
  const { setNodeRef: setDropRef, isOver: isEmployeeOver } = useDroppable({
    id: `droppable-job-${job.id}`,
    data: { type: 'job', job, dayId },
  });
  const setNodeRef = (el: HTMLElement | null) => {
    setDragRef(el);
    setDropRef(el);
  };

  const tagColor =
    job.job_type === 'defect'
      ? (job as any).defect?.severity === 'critical'
        ? 'magenta'
        : (job as any).defect?.severity === 'high'
        ? 'red'
        : (job as any).defect?.severity === 'medium'
        ? 'orange'
        : 'gold'
      : job.job_type === 'corrective'
      ? 'gold'
      : isAcServiceJob(job)
      ? 'cyan'
      : 'blue';

  const tagLabel =
    job.job_type === 'defect'
      ? 'DEF'
      : job.job_type === 'corrective'
      ? 'CORR'
      : isAcServiceJob(job)
      ? 'AC PM'
      : 'PM';

  if (!expanded) return null;

  return (
    <div
      ref={setNodeRef}
      {...listeners}
      {...attributes}
      onClick={(e) => {
        e.stopPropagation();
        onJobClick(job);
      }}
      style={{
        display: 'flex',
        alignItems: 'flex-start',
        gap: 4,
        padding: '4px 6px',
        marginBottom: 3,
        background: isDragging ? '#e6f7ff' : isEmployeeOver ? '#f9f0ff' : heat.active ? heat.cardTint : '#fff',
        borderLeft: heat.active && !isDragging && !isEmployeeOver ? `4px solid ${heat.stripe}` : undefined,
        border: `1px solid ${
          isDragging ? '#1890ff' : isEmployeeOver ? '#722ed1' : heat.active ? heat.border : '#f0f0f0'
        }`,
        borderRadius: 4,
        boxShadow: heat.active ? `0 1px 4px ${heat.stripe}40` : undefined,
        cursor: isDragging ? 'grabbing' : 'grab',
        userSelect: 'none',
        // 'manipulation', not 'none'. 'none' forbids the browser from
        // panning when a finger starts here, which on an iPad means the
        // day column cannot be scrolled at all. The TouchSensor's delay
        // (WorkPlanningPage sensors) is what separates a scroll from a
        // drag now; 'manipulation' still kills double-tap zoom, which
        // would otherwise fire while holding to start a drag.
        touchAction: 'manipulation',
        opacity: isDragging ? 0.4 : 1,
        transform: CSS.Translate.toString(transform),
      }}
    >
      {/* Drag handle */}
      <span
        style={{
          color: '#bfbfbf',
          fontSize: 11,
          lineHeight: 1.2,
          cursor: 'grab',
          flexShrink: 0,
          marginTop: 1,
        }}
        title="Drag to another day"
      >
        ≡
      </span>

      <div style={{ flex: 1, minWidth: 0 }}>
        {/* Job header: tag + time */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 2 }}>
          <Tag color={tagColor} style={{ fontSize: 9, lineHeight: '14px', padding: '0 4px', margin: 0 }}>
            {tagLabel}
          </Tag>
          {job.estimated_hours ? (
            <Text style={{ fontSize: 9, color: '#8c8c8c', flexShrink: 0 }}>
              {job.estimated_hours}h
            </Text>
          ) : null}
          {isOverdue && (
            <span style={{
              fontSize: 9, fontWeight: 800, color: heat.badgeText, background: heat.badgeBg,
              padding: '0 5px', borderRadius: 8, lineHeight: '14px', flexShrink: 0,
              border: `1px solid ${heat.stripe}`,
            }}>
              {heat.isWorst ? '🔥 ' : ''}{overdue.amount}{overdue.shortUnit}
            </span>
          )}
          {/* Sub-tasks / team notes. Sticks to the job, not to this day. */}
          <JobSubTasks
            jobId={job.id}
            planId={planId}
            total={subTaskCount?.total ?? 0}
            done={subTaskCount?.done ?? 0}
          />
        </div>

        {/* Job description */}
        <Text
          style={{
            fontSize: 11,
            color: '#262626',
            display: 'block',
            lineHeight: 1.3,
            wordBreak: 'break-word',
          }}
        >
          {jobName || (job.job_type === 'defect' ? 'Defect repair' : job.job_type === 'corrective' ? 'Corrective work' : 'Preventive maintenance')}
        </Text>

        {/* The SAP order number — the one the planner types into SAP. Numbers
            read left-to-right in Arabic too, hence direction: ltr. */}
        {sapOrderNumber(job) && (
          <div title={`SAP ${sapOrderNumber(job)}`} style={{ fontSize: 9, color: '#8c8c8c', fontFamily: 'monospace', direction: 'ltr', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            #{sapOrderNumber(job)}
          </div>
        )}

        {/* Materials chips */}
        {(job.materials || []).length > 0 && (
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              gap: 2,
              marginTop: 3,
            }}
          >
            {(job.materials || []).slice(0, 4).map((m) => {
              const mat: any = (m as any).material;
              const code = mat?.code || mat?.name || 'MAT';
              return (
                <span
                  key={m.id}
                  style={{
                    fontSize: 8,
                    padding: '0 4px',
                    borderRadius: 2,
                    background: '#e6f4ff',
                    color: '#1677ff',
                    fontFamily: 'monospace',
                    border: '1px solid #bae0ff',
                  }}
                >
                  {code} ×{(m as any).quantity || 1}
                </span>
              );
            })}
            {(job.materials || []).length > 4 && (
              <span style={{ fontSize: 8, color: '#8c8c8c' }}>
                +{(job.materials || []).length - 4}
              </span>
            )}
          </div>
        )}

        {/* Notes */}
        {job.notes && (
          <Text
            style={{
              fontSize: 9,
              color: '#8c8c8c',
              fontStyle: 'italic',
              display: 'block',
              marginTop: 2,
            }}
          >
            📝 {job.notes.substring(0, 50)}
          </Text>
        )}

        {/* The SUPERVISOR — deliberately ABOVE the workers and shaped
            differently, because he is not one of them. Ali, 2026-09-23:
            "watches over it — not one of the workers". The field is
            `engineer_name` for historical reasons; see SUPERVISOR_ROLES. */}
        {!!(job as any).engineer_name && (
          <Tooltip title={`Supervisor — ${(job as any).engineer_name}`}>
            <div style={{
              display: 'inline-flex', alignItems: 'center', gap: 3,
              marginTop: 3, padding: '0 4px', borderRadius: 3,
              background: '#f9f0ff', border: '1px solid #d3adf7',
              maxWidth: '100%', overflow: 'hidden',
            }}>
              <span style={{ fontSize: 9 }}>👁</span>
              <Text style={{
                fontSize: 9, color: '#531dab', fontWeight: 600,
                whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
              }}>
                {(job as any).engineer_name}
              </Text>
            </div>
          </Tooltip>
        )}

        {/* Assigned workers (avatars) */}
        {(job.assignments || []).length > 0 && (
          <div style={{ display: 'flex', gap: 2, marginTop: 3, flexWrap: 'wrap' }}>
            {(job.assignments || []).slice(0, 4).map((a) => (
              <AssigneeCircle
                key={a.id}
                assignment={a}
                // A negative id is the instant placeholder of a drop still on
                // its way to the server: there is no row to delete yet.
                onRemove={onUnassign && a.id > 0 ? (x) => onUnassign(job, x) : undefined}
              />
            ))}
            {(job.assignments || []).length > 4 && (
              <div
                style={{
                  width: 16,
                  height: 16,
                  borderRadius: '50%',
                  fontSize: 8,
                  background: '#d9d9d9',
                  color: '#595959',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                +{(job.assignments || []).length - 4}
              </div>
            )}
          </div>
        )}
      </div>
      {/* The operations, indented under their own job. Each row is its own drop
          target — a person dropped on one goes onto THAT line. */}
      <JobOperationRows operations={operations} job={job} dayId={dayId}
                        dayExpanded={dayExpanded} trade={trade} />
    </div>
  );
};

const BundleCardInner: React.FC<BundleCardProps> = ({
  jobs,
  equipmentId,
  dayId,
  onJobClick,
  defaultExpanded = false,
  overdueMax,
  planId,
  subTaskCounts,
  operationsByJob,
  dayExpanded,
  onUnassign,
  pendingCrewByJob,
}) => {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const pendingCrew = jobs.reduce((n, j) => n + (pendingCrewByJob?.[j.id] || 0), 0);

  // Bundle drag (drag the whole bundle to another day)
  const { attributes, listeners, setNodeRef: setDragRef, transform, isDragging } = useDraggable({
    id: `plan-bundle-${equipmentId || jobs[0]?.id}-${dayId}`,
    data: { type: 'bundle', jobs, dayId, equipmentId },
  });

  // Bundle drop target — an employee dropped anywhere on the card (except on a
  // specific job row, which wins in customCollision) staffs EVERY job here.
  // customCollision hides this id from job/bundle drags so drag-to-move still
  // resolves to the day column.
  const { setNodeRef: setBundleDropRef, isOver: isEmployeeOverBundle } = useDroppable({
    id: `droppable-bundle-${equipmentId || jobs[0]?.id}-${dayId}`,
    data: {
      type: 'bundle-target',
      jobs,
      dayId,
      equipmentName: jobs[0] ? equipmentDisplayName(jobs[0]) : 'this equipment',
    },
  });
  const setBundleRef = (el: HTMLElement | null) => {
    setDragRef(el);
    setBundleDropRef(el);
  };

  // Pull stats
  const pmCount = jobs.filter((j) => j.job_type === 'pm').length;
  // Finished jobs (Mark Complete, a worker's Finish, Close the Day) — 2026-12-12.
  const doneCount = jobs.filter((j) => j.tracking_status === 'completed').length;
  const defectCount = jobs.filter((j) => j.job_type === 'defect').length;
  const totalHours = jobs.reduce((sum, j) => sum + (j.estimated_hours || 0), 0);
  const hasOverdue = jobs.some((j) => isJobOverdue(j as any));
  // Bundle heat = the hottest job in the bundle (most overdue)
  const bundleHeat = jobs
    .map((j) => getOverdueHeat(j as any, overdueMax))
    .reduce((a, b) => (b.level > a.level ? b : a), getOverdueHeat(null, overdueMax));

  // Determine bundle type — PM bundle if any PM, else defect bundle
  const isPmBundle = pmCount > 0;

  // Equipment name (from first job)
  const equipmentName = equipmentDisplayName(jobs[0]);

  // Stripe color — heat-tinted when the bundle contains an overdue job
  const stripeColor = bundleHeat.active ? bundleHeat.stripe : isPmBundle ? '#16a085' : '#c0392b';

  // Group jobs into mech / elec sub-teams for the team summary.
  // Jobs with subTeam='both' (e.g. regular PM that needs both teams) appear in BOTH lists.
  const mechJobs = jobs.filter((j) => {
    const t = subTeamForJob(j);
    return t === 'mech' || t === 'both';
  });
  const elecJobs = jobs.filter((j) => {
    const t = subTeamForJob(j);
    return t === 'elec' || t === 'both';
  });

  // Pull lead names from assignments
  const findLead = (jobsList: WorkPlanJob[]): string | null => {
    for (const j of jobsList) {
      const lead = (j.assignments || []).find((a) => a.is_lead);
      if (lead) return lead.user?.full_name || null;
    }
    return null;
  };

  const mechLead = findLead(mechJobs);
  const elecLead = findLead(elecJobs);

  // Count unique workers per sub-team
  const uniqueWorkers = (jobsList: WorkPlanJob[]): Set<number> => {
    const ids = new Set<number>();
    jobsList.forEach((j) => {
      (j.assignments || []).forEach((a) => {
        if (a.user_id) ids.add(a.user_id);
      });
    });
    return ids;
  };
  const mechWorkers = uniqueWorkers(mechJobs);
  const elecWorkers = uniqueWorkers(elecJobs);

  // Material count (sum across jobs)
  const totalMaterials = jobs.reduce((sum, j) => sum + (j.materials || []).length, 0);

  return (
    <div
      ref={setBundleRef}
      style={{
        display: 'flex',
        marginBottom: 4,
        background: isDragging
          ? '#e6f7ff'
          : isEmployeeOverBundle
          ? '#f9f0ff'
          : bundleHeat.active
          ? bundleHeat.cardTint
          : '#fff',
        borderRadius: 5,
        border: `1px solid ${
          isEmployeeOverBundle
            ? '#722ed1'
            : expanded
            ? '#1677ff'
            : bundleHeat.active
            ? bundleHeat.border
            : '#e8e8e8'
        }`,
        boxShadow: expanded ? '0 0 0 2px rgba(22,119,255,0.15)' : bundleHeat.active ? `0 1px 5px ${bundleHeat.stripe}40` : '0 1px 2px rgba(0,0,0,0.04)',
        cursor: isDragging ? 'grabbing' : 'pointer',
        opacity: isDragging ? 0.5 : 1,
        transform: CSS.Translate.toString(transform),
        overflow: 'hidden',
      }}
    >
      {/* Left stripe */}
      <div
        style={{
          width: 4,
          background: stripeColor,
          flexShrink: 0,
        }}
      />

      <div style={{ flex: 1, minWidth: 0 }}>
        {/* Header (clickable to expand/collapse) */}
        <div
          {...listeners}
          {...attributes}
          onClick={(e) => {
            e.stopPropagation();
            setExpanded(!expanded);
          }}
          style={{
            padding: '5px 7px',
            userSelect: 'none',
          }}
        >
          {/* Equipment name */}
          <div
            style={{
              display: 'flex',
              alignItems: 'flex-start',
              justifyContent: 'space-between',
              gap: 4,
            }}
          >
            <Text
              style={{
                fontSize: 11,
                fontWeight: 700,
                color: '#0f1e3d',
                background: '#fffbe6',
                // 2 px, not 4: in a busy day (inner scrollbar) the box was 38 px and
                // "ECH02" needs 39 — measured in the browser, 2026-12-12.
                padding: '0 2px',
                borderRadius: 2,
                lineHeight: 1.25,
                // One line, cut with "…" (2026-12-12): in a ~95 px day column the
                // name broke INSIDE words ("Termin al Tractor", "RS11 2"). The code
                // (TT058) stays readable; the whole name is on hover.
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                minWidth: 0,
                flex: 1,
                display: 'flex',
              }}
              title={equipmentName}
            >
              {/* The code (TT058) is never cut; only the words after it are. */}
              <span style={{ flexShrink: 0 }}>{equipmentName.split(' ')[0]}</span>
              {equipmentName.includes(' ') && (
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 600, marginInlineStart: 3 }}>
                  {equipmentName.slice(equipmentName.indexOf(' ') + 1)}
                </span>
              )}
            </Text>
            <span style={{ fontSize: 10, color: '#8c8c8c', flexShrink: 0 }}>
              {expanded ? '▲' : '▼'}
            </span>
          </div>

          {/* Badges row */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 3,
              marginTop: 3,
              flexWrap: 'wrap',
            }}
          >
            <PrmOverdueTag equipmentName={equipmentName} />
            <EqtAvailabilityTag equipmentName={equipmentName} />
            {pendingCrew > 0 && (
              // A supervisor asked to change the crew — open Job Details to decide.
              <Tag color="purple" style={{ fontSize: 9, lineHeight: '14px', padding: '0 4px', margin: 0 }}
                title="Crew change request waiting">⇄ {pendingCrew}</Tag>
            )}
            {jobs.some((j) => j.locked) && (
              // 🔒 Generate / Re-generate / Reject leave it alone (2026-12-04).
              <Tag style={{ fontSize: 9, lineHeight: '14px', padding: '0 4px', margin: 0 }}
                title="Locked">🔒</Tag>
            )}
            {doneCount > 0 && (
              <Tag color="success" style={{ fontSize: 9, lineHeight: '14px', padding: '0 4px', margin: 0, fontWeight: 700 }}
                title={`${doneCount} / ${jobs.length}`}>
                ✓ {doneCount === jobs.length ? '' : `${doneCount}/${jobs.length}`}
              </Tag>
            )}
            {pmCount > 0 && (
              <Tag
                color="cyan"
                style={{ fontSize: 9, lineHeight: '14px', padding: '0 4px', margin: 0 }}
              >
                {pmCount} PM
              </Tag>
            )}
            {defectCount > 0 && (
              <Tag
                color="red"
                style={{ fontSize: 9, lineHeight: '14px', padding: '0 4px', margin: 0 }}
              >
                {defectCount} DEF
              </Tag>
            )}
            {totalHours > 0 && (
              <Text style={{ fontSize: 9, color: '#8c8c8c' }}>
                · {totalHours}h
              </Text>
            )}
            {hasOverdue && (
              <Text style={{ fontSize: 9, color: '#ff4d4f', fontWeight: 700 }}>
                · OVERDUE
              </Text>
            )}
          </div>

          {/* Compact team line */}
          {!expanded && (
            <div style={{ marginTop: 3 }}>
              {mechWorkers.size > 0 && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 3, fontSize: 9, color: '#595959' }}>
                  <span style={{ color: '#1677ff' }}>🔧</span>
                  <Text style={{ fontSize: 9, color: '#262626', fontWeight: 600 }}>
                    {mechLead ? shortName(mechLead) : '—'}
                    {mechLead && ' ★'}
                  </Text>
                  {mechWorkers.size > 1 && (
                    <Text style={{ fontSize: 9, color: '#8c8c8c' }}>
                      +{mechWorkers.size - (mechLead ? 1 : 0)}
                    </Text>
                  )}
                </div>
              )}
              {elecWorkers.size > 0 && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 3, fontSize: 9, color: '#595959' }}>
                  <span style={{ color: '#fa8c16' }}>⚡</span>
                  <Text style={{ fontSize: 9, color: '#262626', fontWeight: 600 }}>
                    {elecLead ? shortName(elecLead) : '—'}
                    {elecLead && ' ★'}
                  </Text>
                  {elecWorkers.size > 1 && (
                    <Text style={{ fontSize: 9, color: '#8c8c8c' }}>
                      +{elecWorkers.size - (elecLead ? 1 : 0)}
                    </Text>
                  )}
                </div>
              )}
              {mechWorkers.size === 0 && elecWorkers.size === 0 && (
                <Text style={{ fontSize: 9, color: '#bfbfbf', fontStyle: 'italic' }}>
                  No team assigned
                </Text>
              )}
              {totalMaterials > 0 && (
                <Text style={{ fontSize: 9, color: '#8c8c8c' }}>
                  📦 {totalMaterials} items
                </Text>
              )}
            </div>
          )}
        </div>

        {/* Expanded content */}
        {expanded && (
          <div style={{ padding: '4px 7px 7px', borderTop: '1px dashed #e8e8e8' }}>
            {/* Mech sub-team block */}
            {mechJobs.length > 0 && (
              <div
                style={{
                  marginBottom: 6,
                  background: '#f0f5ff',
                  padding: 5,
                  borderRadius: 3,
                  border: '1px solid #d6e4ff',
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 4,
                    marginBottom: 4,
                    fontSize: 9,
                    fontWeight: 700,
                    color: '#1677ff',
                  }}
                >
                  <span>🔧 MECH</span>
                  {mechLead && (
                    <Text style={{ fontSize: 9, color: '#262626', fontWeight: 600 }}>
                      {mechLead} ★
                    </Text>
                  )}
                  {mechWorkers.size > 1 && (
                    <Text style={{ fontSize: 9, color: '#8c8c8c' }}>
                      +{mechWorkers.size - 1}
                    </Text>
                  )}
                </div>
                {mechJobs.map((job) => (
                  <IndividualJobRow
                    key={job.id}
                    job={job}
                    dayId={dayId}
                    onJobClick={onJobClick}
                    expanded={true}
                    overdueMax={overdueMax}
                    planId={planId}
                    subTaskCount={subTaskCounts?.[String(job.id)]}
                    operations={operationsByJob?.[String(job.id)]}
                    dayExpanded={dayExpanded}
                    trade="mech"
                    onUnassign={onUnassign}
                  />
                ))}
              </div>
            )}

            {/* Elec sub-team block */}
            {elecJobs.length > 0 && (
              <div
                style={{
                  background: '#fff7e6',
                  padding: 5,
                  borderRadius: 3,
                  border: '1px solid #ffe7ba',
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 4,
                    marginBottom: 4,
                    fontSize: 9,
                    fontWeight: 700,
                    color: '#fa8c16',
                  }}
                >
                  <span>⚡ ELEC</span>
                  {elecLead && (
                    <Text style={{ fontSize: 9, color: '#262626', fontWeight: 600 }}>
                      {elecLead} ★
                    </Text>
                  )}
                  {elecWorkers.size > 1 && (
                    <Text style={{ fontSize: 9, color: '#8c8c8c' }}>
                      +{elecWorkers.size - 1}
                    </Text>
                  )}
                </div>
                {elecJobs.map((job) => (
                  <IndividualJobRow
                    key={job.id}
                    job={job}
                    dayId={dayId}
                    onJobClick={onJobClick}
                    expanded={true}
                    overdueMax={overdueMax}
                    planId={planId}
                    subTaskCount={subTaskCounts?.[String(job.id)]}
                    operations={operationsByJob?.[String(job.id)]}
                    dayExpanded={dayExpanded}
                    trade="elec"
                    onUnassign={onUnassign}
                  />
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

// Memoized: `activeItem` state lives in WorkPlanningPage and DndContext wraps
// the whole page, so without this every bundle card in every day column
// re-renders on each drag start/end — the main source of drag lag.
//
// The default shallow compare isn't enough: the day columns rebuild the `jobs`
// array on every render while grouping jobs by equipment, so the reference is
// always new. The job objects themselves come from the React Query cache and
// stay stable until the data actually changes, so comparing element-by-element
// is both correct and cheap.
const sameJobs = (a: WorkPlanJob[], b: WorkPlanJob[]) =>
  a.length === b.length && a.every((job, i) => job === b[i]);

export const BundleCard = React.memo(BundleCardInner, (prev, next) =>
  prev.dayId === next.dayId &&
  prev.equipmentId === next.equipmentId &&
  prev.defaultExpanded === next.defaultExpanded &&
  prev.onJobClick === next.onJobClick &&
  prev.overdueMax === next.overdueMax &&
  prev.planId === next.planId &&
  // Reference compare: the counts map comes straight from the React Query
  // cache, so it only changes identity when a sub-task actually changed.
  // Leaving it out of this comparator meant a new count never reached the row.
  prev.subTaskCounts === next.subTaskCounts &&
  prev.operationsByJob === next.operationsByJob &&
  prev.dayExpanded === next.dayExpanded &&
  prev.onUnassign === next.onUnassign &&
  prev.pendingCrewByJob === next.pendingCrewByJob &&
  sameJobs(prev.jobs, next.jobs)
);
