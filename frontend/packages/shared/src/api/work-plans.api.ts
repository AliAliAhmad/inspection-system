import { getApiClient, getApiBaseUrl } from './client';
import { ApiResponse } from '../types';
import {
  WorkPlan,
  WorkPlanJob,
  WorkPlanAssignment,
  WorkPlanMaterial,
  JobDetails,
  CrewChangeOptions,
  CrewChangeRequest,
  MyWorkPlanResponse,
  AvailableJobsResponse,
  CreateWorkPlanPayload,
  AddJobPayload,
  UpdateJobPayload,
  AssignUserPayload,
  AddMaterialPayload,
  MoveJobPayload,
  MoveJobResponse,
  // Enhanced Work Planning Types
  JobTemplate,
  JobDependency,
  CapacityConfig,
  WorkerSkill,
  EquipmentRestriction,
  WorkPlanVersion,
  JobChecklistResponse,
  SchedulingConflict,
  // Payloads
  CreateTemplatePayload,
  UpdateTemplatePayload,
  AddDependencyPayload,
  SplitJobPayload,
  AddSkillPayload,
  SubmitChecklistResponsePayload,
  AutoScheduleOptions,
  SimulateScenarioPayload,
  CreateCapacityConfigPayload,
  UpdateCapacityConfigPayload,
  CreateEquipmentRestrictionPayload,
  UpdateEquipmentRestrictionPayload,
  ResolveConflictPayload,
  // Response Types
  TemplatesListResponse,
  CapacityConfigsListResponse,
  WorkerSkillsListResponse,
  EquipmentRestrictionsListResponse,
  WorkPlanVersionsListResponse,
  ConflictsListResponse,
  ChecklistResponsesListResponse,
  TeamSuggestionsResponse,
  DurationPredictionResponse,
  DelayRiskResponse,
  CompletionPredictionResponse,
  WorkloadForecastResponse,
  AnomaliesResponse,
  BottlenecksResponse,
  LiveStatusResponse,
  SkillGapsResponse,
  EfficiencyScoreResponse,
  PlanValidationResponse,
  SimulationResponse,
  DayInspections,
  PlanRecipe,
  PlanScore,
  GenerationResult,
  PdfFilters,
} from '../types/work-plan.types';

export interface WorkPlanListParams {
  week_start?: string;
  status?: 'draft' | 'published';
  include_days?: boolean;
}

export interface WorkPlansListResponse {
  status: string;
  work_plans: WorkPlan[];
  count: number;
}

export interface SAPImportResponse {
  status: string;
  message: string;
  created: number;
  skipped: number;
  templates_linked: number;
  materials_added: number;
  errors: string[];
}

/** ⭐ must-do: exactly one of these. */
export type MustDoTarget = { sap_order_number: string } | { defect_id: number };

/** The AI planner's standing switch (2026-12-10). `effective_mode` is what is really in force. */
/** One question to the planner and its answer (AI planner step 6, 2027-01-01). */
export interface PlannerChatItem {
  run_id: number;
  status: 'running' | 'done' | 'skipped' | 'failed' | 'undone';
  question: string | null;
  answer: string | null;
  changes: Array<{ kind: 'move' | 'star'; job_id?: number; order?: string; date?: string;
                   week_start?: string; reason?: string }>;
  asked_at: string | null;
}

export interface PlanAgentSettings {
  mode: 'manual' | 'ai';
  effective_mode: 'manual' | 'ai';
  /** The server's master switch (PLAN_AGENT_ENABLED). */
  enabled: boolean;
  auto_publish: boolean;
  weekly_weekday: number;
  weekly_hour: number;
  daily_hour: number;
  daily_minute: number;
  roster_level: number;
  /** Stored AI order, e.g. "claude,gemini"; null = the default order. */
  head_providers?: string | null;
  /** The order in force, first to last (2026-12-12). */
  provider_order?: PlanAgentProviderName[];
  /** Every AI, whether its key (and model) is set on the server. Never a key. */
  providers?: PlanAgentProvider[];
  changed_by_id: number | null;
  changed_at: string | null;
}

export type PlanAgentProviderName = 'claude' | 'openai' | 'gemini' | 'ollama';

export interface PlanAgentProvider {
  name: PlanAgentProviderName;
  label: string;
  ready: boolean;
  model: string | null;
}

/** Fleet rules (2026-12-11): one machine type, its size, how many are down, and its rule. */
export interface FleetRule {
  equipment_type: string;
  min_available: number | null;
  importance_rank: number | null;
  /** 'human' = final; the AI may not change it. */
  source: 'ai' | 'human';
  note: string | null;
  updated_at: string | null;
}

export interface FleetType {
  equipment_type: string;
  total: number;
  /** null = no fresh availability mail. */
  down_now: number | null;
  /** In the app but missing from the mail (which lists every machine). null = no fresh mail. */
  unknown: number | null;
  rule: FleetRule | null;
}

/** Close the day (2026-12-11): what is known about one job, and from whom. */
export type DayCloseTruth = 'done' | 'partly' | 'not_done' | 'no_report';

export interface DayCloseJob {
  job_id: number;
  sap_order_number: string | null;
  machine: string | null;
  description: string;
  berth: string | null;
  estimated_hours: number | null;
  crew: string[];
  truth: DayCloseTruth;
  /** sap = SAP closed the order; person = a supervisor or worker said so; worker = a timer is running. */
  source: 'sap' | 'person' | 'worker' | null;
  reason: string | null;
  remaining_hours: number | null;
  can_close: boolean;
}

export interface DayCloseBoard {
  available: boolean;
  date: string;
  jobs: DayCloseJob[];
  counts: Partial<Record<DayCloseTruth, number>>;
  reasons?: string[];
  is_future?: boolean;
}

export interface DayCloseAnswer {
  outcome: 'done' | 'not_done';
  reason?: string;
  remaining_hours?: number | null;
  notes?: string;
}

/** One time the AI planner worked (2026-12-10), with its report in the reader's language. */
export interface PlanAgentRun {
  id: number;
  work_plan_id: number | null;
  kind: 'weekly' | 'daily' | 'chat';
  status: 'running' | 'done' | 'failed' | 'undone' | 'skipped';
  head_used: boolean;
  started_at: string | null;
  ended_at: string | null;
  report: string | null;
}

export interface PlanAgentUndoResult {
  removed: number;
  unpublished: boolean;
  kept_started: { job_id: number; sap_order_number: string | null; description: string }[];
}

/** One crew's day on the board (2026-12-10): booked man-hours vs men x 6 h. */
export interface DayGaugeRow {
  team: 'all' | 'pm' | 'spec';
  men: number;
  /** men x 6 h — what ordinary planning fills to. */
  plannable: number;
  /** men x 8 h — the whole shift. */
  full: number;
  used: number;
}

export interface DayGaugesResponse {
  status: string;
  data: { available: boolean; days: Record<string, { east?: DayGaugeRow[]; west?: DayGaugeRow[] }> };
}

export interface WeekSupervisorsResponse {
  status: string;
  supervisors: Record<'east' | 'west' | 'night', { id: number; name: string } | null>;
}

/** Pick by machine (Ali, 2026-12-04): every machine, incl. ones with no open order. */
export interface PickerMachine {
  id: number;
  name: string;
  code: string | null;          // 'RS109'
  type: string;                 // Equipment.equipment_type
  type_label: string;           // equipment_type_2, else type
  type_label_ar: string | null;
  berth: string | null;
  status: string | null;        // Equipment.status
  breakdowns: number | null;    // BDM orders, last 30 days; null = not known yet
}

export interface MachinePickerResponse {
  status: string;
  machines: PickerMachine[];
  breakdowns: { available: boolean; written_at: string | null; window_days: number };
}

export interface ManualMustDoInput {
  equipment_id: number;
  description: string;
  job_type: 'pm' | 'corrective';
  estimated_hours: number;
  work_center?: 'MECH' | 'ELEC' | 'ELME';
}

export interface MustDoResponse {
  status: string;
  must_do: { id: number; sap_order_number: string | null; defect_id: number | null;
             created_by_name: string | null; created_at: string | null }[];
  order_numbers: string[];
  defect_ids: number[];
}

export const workPlansApi = {
  // Work Plans
  list(params?: WorkPlanListParams) {
    return getApiClient().get<WorkPlansListResponse>('/api/work-plans', { params });
  },

  get(planId: number) {
    return getApiClient().get<ApiResponse<WorkPlan>>('/api/work-plans/' + planId);
  },

  create(payload: CreateWorkPlanPayload) {
    return getApiClient().post<ApiResponse<WorkPlan>>('/api/work-plans', payload);
  },

  update(planId: number, payload: { notes?: string }) {
    return getApiClient().put<ApiResponse<WorkPlan>>('/api/work-plans/' + planId, payload);
  },

  delete(planId: number) {
    return getApiClient().delete<ApiResponse<void>>('/api/work-plans/' + planId);
  },

  publish(planId: number) {
    return getApiClient().post<ApiResponse<WorkPlan>>(`/api/work-plans/${planId}/publish`);
  },

  revise(planId: number) {
    return getApiClient().post<ApiResponse<WorkPlan>>(`/api/work-plans/${planId}/revise`);
  },

  // Jobs
  addJob(planId: number, payload: AddJobPayload) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs`, payload);
  },

  /**
   * Attach a real SAP order number to a job that was typed by hand.
   *
   * NOT the same as updateJob({sap_order_number}) — this checks the order
   * exists, MOVES the job's notes and photos onto the new order number (they
   * hang on it, so a bare rename orphans them), takes the order out of the pool,
   * and re-prices the day with SAP's hours.
   */
  linkSapOrder(planId: number, jobId: number, orderNumber: string) {
    return getApiClient().post<ApiResponse<any>>(
      `/api/work-plans/${planId}/jobs/${jobId}/link-sap-order`,
      { order_number: orderNumber },
    );
  },

  /** Pool orders on the same machine that this hand-typed job might be. */
  linkCandidates(planId: number, jobId: number) {
    return getApiClient().get<any>(
      `/api/work-plans/${planId}/jobs/${jobId}/link-candidates`,
    );
  },

  updateJob(planId: number, jobId: number, payload: UpdateJobPayload) {
    return getApiClient().put<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/${jobId}`, payload);
  },

  /**
   * Take a job off a plan.
   *
   * By default the job is PARKED: a job from SAP goes back to the pool, and a
   * hand-typed one is kept there under a `MAN-...` placeholder so it can be
   * scheduled again. That is what dragging a job onto the pool means.
   *
   * `discard` means the opposite — the job was typed in by mistake and is not
   * work at all, so nothing is kept. A real SAP order is never destroyed
   * either way; the server enforces that.
   */
  removeJob(planId: number, jobId: number, opts?: { discard?: boolean }) {
    return getApiClient().delete<ApiResponse<void>>(
      `/api/work-plans/${planId}/jobs/${jobId}`,
      opts?.discard ? { params: { discard: true } } : undefined
    );
  },

  /**
   * Move a job to a different day (for drag & drop)
   */
  moveJob(planId: number, jobId: number, payload: MoveJobPayload) {
    return getApiClient().post<ApiResponse<MoveJobResponse>>(
      `/api/work-plans/${planId}/jobs/${jobId}/move`,
      payload
    );
  },

  // Assignments
  assignUser(planId: number, jobId: number, payload: AssignUserPayload) {
    return getApiClient().post<ApiResponse<WorkPlanAssignment>>(
      `/api/work-plans/${planId}/jobs/${jobId}/assignments`,
      payload
    );
  },

  unassignUser(planId: number, jobId: number, assignmentId: number) {
    return getApiClient().delete<ApiResponse<void>>(
      `/api/work-plans/${planId}/jobs/${jobId}/assignments/${assignmentId}`
    );
  },

  // Materials
  addMaterial(planId: number, jobId: number, payload: AddMaterialPayload) {
    return getApiClient().post<ApiResponse<WorkPlanMaterial[]>>(
      `/api/work-plans/${planId}/jobs/${jobId}/materials`,
      payload
    );
  },

  removeMaterial(planId: number, jobId: number, materialId: number) {
    return getApiClient().delete<ApiResponse<void>>(
      `/api/work-plans/${planId}/jobs/${jobId}/materials/${materialId}`
    );
  },

  // My Plan
  getMyPlan(weekStart?: string) {
    const params = weekStart ? { week_start: weekStart } : undefined;
    return getApiClient().get<MyWorkPlanResponse & { status: string }>('/api/work-plans/my-plan', { params });
  },

  // Available Jobs (includes SAP orders from pool)
  getAvailableJobs(params?: { berth?: string; job_type?: string; plan_id?: number }) {
    return getApiClient().get<AvailableJobsResponse & { status: string }>('/api/work-plans/available-jobs', { params });
  },

  // Schedule SAP order from pool to a day
  scheduleSAPOrder(planId: number, payload: { sap_order_id: number; day_id: number; position?: number; auto_group?: boolean }) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(
      `/api/work-plans/${planId}/schedule-sap-order`,
      payload
    );
  },

  // SAP Import
  importSAP(planId: number, file: File) {
    const formData = new FormData();
    formData.append('file', file);
    return getApiClient().post<SAPImportResponse>(
      `/api/work-plans/import-sap?plan_id=${planId}`,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
  },

  // Templates
  getSAPImportTemplateUrl() {
    return `${getApiBaseUrl()}/api/work-plans/templates/sap-import`;
  },

  getMaterialsTemplateUrl() {
    return `${getApiBaseUrl()}/api/work-plans/templates/materials`;
  },

  // Day PDF
  getDayPdf(planId: number, dayDate: string) {
    return getApiClient().get<ApiResponse<{ pdf_url: string }>>(`/api/work-plans/${planId}/pdf/day/${dayDate}`);
  },

  // Clear SAP orders from pool
  clearPool(weekStart: string) {
    return getApiClient().post<{ status: string; deleted: number }>(`/api/work-plans/clear-pool/${weekStart}`);
  },

  // Auto-schedule jobs from pool to calendar
  autoSchedule(planId: number, options?: { include_weekends?: boolean; max_hours_per_day?: number; berth?: string }) {
    return getApiClient().post<{
      status: string;
      message: string;
      scheduled: number;
      skipped: number;
      total_in_pool: number;
    }>(`/api/work-plans/${planId}/auto-schedule`, options);
  },

  // Copy jobs from a previous week
  copyFromWeek(planId: number, sourceWeekStart: string) {
    return getApiClient().post<{
      status: string;
      message: string;
      copied: number;
      skipped: number;
      source_week: string;
    }>(`/api/work-plans/${planId}/copy-from-week`, { source_week_start: sourceWeekStart });
  },

  // ==================== JOB TEMPLATES ====================

  listTemplates(params?: { job_type?: string; equipment_type?: string; is_active?: boolean }) {
    return getApiClient().get<TemplatesListResponse>('/api/work-plans/templates', { params });
  },

  getTemplate(templateId: number) {
    return getApiClient().get<ApiResponse<JobTemplate>>(`/api/work-plans/templates/${templateId}`);
  },

  createTemplate(payload: CreateTemplatePayload) {
    return getApiClient().post<ApiResponse<JobTemplate>>('/api/work-plans/templates', payload);
  },

  updateTemplate(templateId: number, payload: UpdateTemplatePayload) {
    return getApiClient().put<ApiResponse<JobTemplate>>(`/api/work-plans/templates/${templateId}`, payload);
  },

  deleteTemplate(templateId: number) {
    return getApiClient().delete<ApiResponse<void>>(`/api/work-plans/templates/${templateId}`);
  },

  cloneTemplate(templateId: number, payload: { new_name: string }) {
    return getApiClient().post<ApiResponse<JobTemplate>>(`/api/work-plans/templates/${templateId}/clone`, payload);
  },

  // Template Materials
  addTemplateMaterial(templateId: number, payload: { material_id: number; quantity: number; is_optional?: boolean }) {
    return getApiClient().post<ApiResponse<JobTemplate>>(`/api/work-plans/templates/${templateId}/materials`, payload);
  },

  removeTemplateMaterial(templateId: number, materialId: number) {
    return getApiClient().delete<ApiResponse<void>>(`/api/work-plans/templates/${templateId}/materials/${materialId}`);
  },

  // Template Checklist Items
  addTemplateChecklistItem(templateId: number, payload: {
    question: string;
    question_ar?: string;
    answer_type?: string;
    is_required?: boolean;
    order_index?: number;
    fail_action?: string;
  }) {
    return getApiClient().post<ApiResponse<JobTemplate>>(`/api/work-plans/templates/${templateId}/checklist`, payload);
  },

  updateTemplateChecklistItem(templateId: number, itemId: number, payload: {
    question?: string;
    question_ar?: string;
    answer_type?: string;
    is_required?: boolean;
    order_index?: number;
    fail_action?: string;
  }) {
    return getApiClient().put<ApiResponse<JobTemplate>>(`/api/work-plans/templates/${templateId}/checklist/${itemId}`, payload);
  },

  removeTemplateChecklistItem(templateId: number, itemId: number) {
    return getApiClient().delete<ApiResponse<void>>(`/api/work-plans/templates/${templateId}/checklist/${itemId}`);
  },

  // Create job from template
  createJobFromTemplate(planId: number, payload: { template_id: number; day_id: number; equipment_id?: number }) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/from-template`, payload);
  },

  // ==================== JOB DEPENDENCIES ====================

  listJobDependencies(planId: number, jobId: number) {
    return getApiClient().get<{ status: string; dependencies: JobDependency[] }>(`/api/work-plans/${planId}/jobs/${jobId}/dependencies`);
  },

  addJobDependency(planId: number, jobId: number, payload: AddDependencyPayload) {
    return getApiClient().post<ApiResponse<JobDependency>>(`/api/work-plans/${planId}/jobs/${jobId}/dependencies`, payload);
  },

  removeJobDependency(planId: number, jobId: number, dependencyId: number) {
    return getApiClient().delete<ApiResponse<void>>(`/api/work-plans/${planId}/jobs/${jobId}/dependencies/${dependencyId}`);
  },

  // ==================== JOB SPLITTING ====================

  splitJob(planId: number, jobId: number, payload: SplitJobPayload) {
    return getApiClient().post<ApiResponse<WorkPlanJob[]>>(`/api/work-plans/${planId}/jobs/${jobId}/split`, payload);
  },

  mergeSplitJobs(planId: number, jobId: number, payload: { merge_job_ids: number[] }) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/${jobId}/merge`, payload);
  },

  // ==================== CAPACITY CONFIGURATION ====================

  listCapacityConfigs(params?: { role?: string; shift?: string; is_active?: boolean }) {
    return getApiClient().get<CapacityConfigsListResponse>('/api/work-plans/capacity-configs', { params });
  },

  getCapacityConfig(configId: number) {
    return getApiClient().get<ApiResponse<CapacityConfig>>(`/api/work-plans/capacity-configs/${configId}`);
  },

  createCapacityConfig(payload: CreateCapacityConfigPayload) {
    return getApiClient().post<ApiResponse<CapacityConfig>>('/api/work-plans/capacity-configs', payload);
  },

  updateCapacityConfig(configId: number, payload: UpdateCapacityConfigPayload) {
    return getApiClient().put<ApiResponse<CapacityConfig>>(`/api/work-plans/capacity-configs/${configId}`, payload);
  },

  deleteCapacityConfig(configId: number) {
    return getApiClient().delete<ApiResponse<void>>(`/api/work-plans/capacity-configs/${configId}`);
  },

  // ==================== WORKER SKILLS ====================

  listWorkerSkills(params?: { user_id?: number; skill_name?: string; is_verified?: boolean; expiring_soon?: boolean }) {
    return getApiClient().get<WorkerSkillsListResponse>('/api/work-plans/worker-skills', { params });
  },

  getWorkerSkill(skillId: number) {
    return getApiClient().get<ApiResponse<WorkerSkill>>(`/api/work-plans/worker-skills/${skillId}`);
  },

  addWorkerSkill(userId: number, payload: AddSkillPayload) {
    return getApiClient().post<ApiResponse<WorkerSkill>>(`/api/work-plans/workers/${userId}/skills`, payload);
  },

  createWorkerSkill(payload: AddSkillPayload & { user_id: number }) {
    return getApiClient().post<ApiResponse<WorkerSkill>>(`/api/work-plans/workers/${payload.user_id}/skills`, payload);
  },

  updateWorkerSkill(skillId: number, payload: Partial<AddSkillPayload> & { is_verified?: boolean }) {
    return getApiClient().put<ApiResponse<WorkerSkill>>(`/api/work-plans/worker-skills/${skillId}`, payload);
  },

  deleteWorkerSkill(skillId: number) {
    return getApiClient().delete<ApiResponse<void>>(`/api/work-plans/worker-skills/${skillId}`);
  },

  verifyWorkerSkill(skillId: number) {
    return getApiClient().post<ApiResponse<WorkerSkill>>(`/api/work-plans/worker-skills/${skillId}/verify`);
  },

  getWorkerSkillsByUser(userId: number) {
    return getApiClient().get<WorkerSkillsListResponse>(`/api/work-plans/workers/${userId}/skills`);
  },

  // ==================== EQUIPMENT RESTRICTIONS ====================

  listEquipmentRestrictions(params?: { equipment_id?: number; restriction_type?: string; is_active?: boolean }) {
    return getApiClient().get<EquipmentRestrictionsListResponse>('/api/work-plans/equipment-restrictions', { params });
  },

  getEquipmentRestriction(restrictionId: number) {
    return getApiClient().get<ApiResponse<EquipmentRestriction>>(`/api/work-plans/equipment-restrictions/${restrictionId}`);
  },

  createEquipmentRestriction(payload: CreateEquipmentRestrictionPayload) {
    return getApiClient().post<ApiResponse<EquipmentRestriction>>('/api/work-plans/equipment-restrictions', payload);
  },

  updateEquipmentRestriction(restrictionId: number, payload: UpdateEquipmentRestrictionPayload) {
    return getApiClient().put<ApiResponse<EquipmentRestriction>>(`/api/work-plans/equipment-restrictions/${restrictionId}`, payload);
  },

  deleteEquipmentRestriction(restrictionId: number) {
    return getApiClient().delete<ApiResponse<void>>(`/api/work-plans/equipment-restrictions/${restrictionId}`);
  },

  getEquipmentRestrictionsByEquipment(equipmentId: number) {
    return getApiClient().get<EquipmentRestrictionsListResponse>(`/api/work-plans/equipment/${equipmentId}/restrictions`);
  },

  // ==================== WORK PLAN VERSIONS ====================

  listPlanVersions(planId: number) {
    return getApiClient().get<WorkPlanVersionsListResponse>(`/api/work-plans/${planId}/versions`);
  },

  getPlanVersion(planId: number, versionId: number) {
    return getApiClient().get<ApiResponse<WorkPlanVersion>>(`/api/work-plans/${planId}/versions/${versionId}`);
  },

  restorePlanVersion(planId: number, versionId: number) {
    return getApiClient().post<ApiResponse<WorkPlan>>(`/api/work-plans/${planId}/versions/${versionId}/restore`);
  },

  comparePlanVersions(planId: number, version1Id: number, version2Id: number) {
    return getApiClient().get<ApiResponse<{ changes: any[] }>>(`/api/work-plans/${planId}/versions/compare`, {
      params: { version1: version1Id, version2: version2Id }
    });
  },

  // ==================== JOB CHECKLISTS ====================

  getJobChecklist(planId: number, jobId: number) {
    return getApiClient().get<ChecklistResponsesListResponse>(`/api/work-plans/${planId}/jobs/${jobId}/checklist`);
  },

  submitChecklistResponse(planId: number, jobId: number, itemId: number, payload: SubmitChecklistResponsePayload) {
    return getApiClient().post<ApiResponse<JobChecklistResponse>>(`/api/work-plans/${planId}/jobs/${jobId}/checklist/${itemId}`, payload);
  },

  updateChecklistResponse(planId: number, jobId: number, responseId: number, payload: Partial<SubmitChecklistResponsePayload>) {
    return getApiClient().put<ApiResponse<JobChecklistResponse>>(`/api/work-plans/${planId}/jobs/${jobId}/checklist/${responseId}`, payload);
  },

  completeJobChecklist(planId: number, jobId: number) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/${jobId}/checklist/complete`);
  },

  // ==================== SCHEDULING CONFLICTS ====================

  listConflicts(planId: number, params?: { conflict_type?: string; severity?: string; is_resolved?: boolean }) {
    return getApiClient().get<ConflictsListResponse>(`/api/work-plans/${planId}/conflicts`, { params });
  },

  getConflict(planId: number, conflictId: number) {
    return getApiClient().get<ApiResponse<SchedulingConflict>>(`/api/work-plans/${planId}/conflicts/${conflictId}`);
  },

  resolveConflict(planId: number, conflictId: number, payload: ResolveConflictPayload) {
    return getApiClient().post<ApiResponse<SchedulingConflict>>(`/api/work-plans/${planId}/conflicts/${conflictId}/resolve`, payload);
  },

  ignoreConflict(planId: number, conflictId: number) {
    return getApiClient().post<ApiResponse<SchedulingConflict>>(`/api/work-plans/${planId}/conflicts/${conflictId}/ignore`);
  },

  detectConflicts(planId: number) {
    return getApiClient().post<ConflictsListResponse>(`/api/work-plans/${planId}/conflicts/detect`);
  },

  // ==================== AI / PREDICTION ENDPOINTS ====================

  // Team Suggestions
  getTeamSuggestions(planId: number, jobId: number) {
    return getApiClient().get<TeamSuggestionsResponse>(`/api/work-plans/${planId}/jobs/${jobId}/suggest-team`);
  },

  // Duration Prediction
  predictJobDuration(planId: number, jobId: number) {
    return getApiClient().get<DurationPredictionResponse>(`/api/work-plans/${planId}/jobs/${jobId}/predict-duration`);
  },

  // Delay Risk
  predictDelayRisk(planId: number, jobId: number) {
    return getApiClient().get<DelayRiskResponse>(`/api/work-plans/${planId}/jobs/${jobId}/delay-risk`);
  },

  // Completion Prediction
  predictCompletion(planId: number) {
    return getApiClient().get<CompletionPredictionResponse>(`/api/work-plans/${planId}/predict-completion`);
  },

  // Workload Forecast
  forecastWorkload(params?: { weeks_ahead?: number }) {
    return getApiClient().get<WorkloadForecastResponse>('/api/work-plans/forecast-workload', { params });
  },

  // Anomaly Detection
  detectAnomalies(planId: number) {
    return getApiClient().get<AnomaliesResponse>(`/api/work-plans/${planId}/detect-anomalies`);
  },

  // Bottleneck Analysis
  analyzeBottlenecks(planId: number) {
    return getApiClient().get<BottlenecksResponse>(`/api/work-plans/${planId}/bottlenecks`);
  },

  // Live Status Summary
  getLiveStatus(planId: number) {
    return getApiClient().get<LiveStatusResponse>(`/api/work-plans/${planId}/live-status`);
  },

  // Skill Gap Analysis
  analyzeSkillGaps(params?: { date_range_start?: string; date_range_end?: string }) {
    return getApiClient().get<SkillGapsResponse>('/api/work-plans/skill-gaps', { params });
  },

  // Efficiency Score
  getEfficiencyScore(planId: number) {
    return getApiClient().get<EfficiencyScoreResponse>(`/api/work-plans/${planId}/efficiency-score`);
  },

  // Plan Validation
  validatePlan(planId: number) {
    return getApiClient().get<PlanValidationResponse>(`/api/work-plans/${planId}/validate`);
  },

  // Scenario Simulation
  simulateScenario(payload: SimulateScenarioPayload) {
    return getApiClient().post<SimulationResponse>('/api/work-plans/simulate', payload);
  },

  // ==================== ENHANCED AUTO-SCHEDULING ====================

  autoScheduleEnhanced(planId: number, options?: AutoScheduleOptions) {
    return getApiClient().post<{
      status: string;
      message: string;
      scheduled: number;
      skipped: number;
      conflicts: SchedulingConflict[];
    }>(`/api/work-plans/${planId}/auto-schedule-enhanced`, options);
  },

  // ==================== JOB TIME TRACKING ====================

  startJob(planId: number, jobId: number) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/${jobId}/start`);
  },

  completeJob(planId: number, jobId: number, payload?: { notes?: string; photo_file_id?: number }) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/${jobId}/complete`, payload);
  },

  pauseJob(planId: number, jobId: number, payload?: { reason?: string }) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/${jobId}/pause`, payload);
  },

  resumeJob(planId: number, jobId: number) {
    return getApiClient().post<ApiResponse<WorkPlanJob>>(`/api/work-plans/${planId}/jobs/${jobId}/resume`);
  },

  // ==================== BULK OPERATIONS ====================

  bulkAssignUsers(
    planId: number,
    payload: { job_ids: number[]; user_ids: number[]; is_lead?: boolean }
  ) {
    return getApiClient().post<ApiResponse<{ assigned: number }>>(
      `/api/work-plans/${planId}/jobs/bulk-assign`,
      payload
    );
  },

  /** Inspections C (2026-12-04): defects inspections found since yesterday, still open. */
  getNewInspectionDefects() {
    return getApiClient().get<{ status: string; since: string; data: {
      id: number; equipment_name: string | null; description: string; severity: string; created_at: string | null;
    }[] }>('/api/work-plans/inspection-defects/new');
  },

  /** Bulk A (2026-12-04): spread from a day, never past a day's real budget. */
  bulkSpreadJobs(planId: number, payload: { job_ids: number[]; from_day_id: number }) {
    return getApiClient().post<{ status: string;
      placed: { job_id: number; day_id: number; date: string }[];
      unplaced: { job_id: number; reason: string; equipment_name: string | null; description: string }[];
    }>(`/api/work-plans/${planId}/jobs/bulk-spread`, payload);
  },

  bulkMoveJobs(planId: number, payload: { job_ids: number[]; target_day_id: number }) {
    return getApiClient().post<ApiResponse<{ moved: number }>>(`/api/work-plans/${planId}/jobs/bulk-move`, payload);
  },

  bulkUpdatePriority(planId: number, payload: { job_ids: number[]; priority: string }) {
    return getApiClient().post<ApiResponse<{ updated: number }>>(`/api/work-plans/${planId}/jobs/bulk-priority`, payload);
  },

  bulkDeleteJobs(planId: number, payload: { job_ids: number[] }) {
    return getApiClient().post<ApiResponse<{ deleted: number }>>(`/api/work-plans/${planId}/jobs/bulk-delete`, payload);
  },

  // ==================== REPORTS & EXPORTS ====================

  exportPlanToExcel(planId: number) {
    return getApiClient().get<Blob>(`/api/work-plans/${planId}/export/excel`, { responseType: 'blob' });
  },

  getResourceUtilizationReport(planId: number) {
    return getApiClient().get<ApiResponse<{
      by_worker: Array<{ user_id: number; name: string; hours: number; jobs: number; utilization: number }>;
      by_equipment: Array<{ equipment_id: number; name: string; hours: number; jobs: number }>;
      by_day: Array<{ date: string; total_hours: number; total_jobs: number }>;
    }>>(`/api/work-plans/${planId}/reports/resource-utilization`);
  },

  getHistoricalAnalysis(params?: { from_date?: string; to_date?: string; group_by?: string }) {
    return getApiClient().get<ApiResponse<{
      completion_rates: Array<{ period: string; rate: number }>;
      average_duration: Array<{ job_type: string; avg_hours: number }>;
      delay_frequency: Array<{ reason: string; count: number }>;
    }>>('/api/work-plans/reports/historical-analysis', { params });
  },

  // ==================== JOB CLASSIFICATION ====================

  classifyJob(description: string) {
    return getApiClient().post<ApiResponse<{
      difficulty: 'minor' | 'major';
      confidence: number;
      reason: string;
      source?: string;
    }>>('/api/work-plans/classify-job', { description });
  },

  // ==================== PDF GENERATION ====================

  generatePdf(planId: number, filters?: PdfFilters, lang?: string) {
    const langQuery = lang ? `?lang=${encodeURIComponent(lang)}` : '';
    return getApiClient().post<ApiResponse<{ pdf_url: string }>>(
      `/api/work-plans/${planId}/generate-pdf${langQuery}`,
      filters || {},
    );
  },

  getPdfDownloadUrl(planId: number) {
    return `${getApiBaseUrl()}/api/work-plans/${planId}/download-pdf`;
  },

  // ==================== DAY INSPECTIONS (Read-Only Visibility) ====================

  /**
   * Everything a worker needs to understand ONE job: SAP block or defect block
   * (photo, voice note, severity), equipment, times, team.
   *
   * Separate from getMyPlan on purpose — details are needed one job at a time,
   * and putting photos and translated text on every job in the week would bloat
   * the plan payload.
   */
  getJobDetails(jobId: number) {
    return getApiClient().get<ApiResponse<JobDetails>>(`/api/work-plans/jobs/${jobId}/details`);
  },

  /**
   * A job's supervisor who is not a planner ASKS to change its crew; any
   * engineer or admin approves in the Approvals inbox (Ali, 2026-09-23).
   * Nothing on the job changes until then.
   */
  getCrewChangeOptions(jobId: number) {
    return getApiClient().get<ApiResponse<CrewChangeOptions>>(
      `/api/work-plans/jobs/${jobId}/crew-change-options`);
  },

  listCrewChangeRequests(jobId: number) {
    return getApiClient().get<ApiResponse<CrewChangeRequest[]>>(
      `/api/work-plans/jobs/${jobId}/crew-change-requests`);
  },

  requestCrewChange(jobId: number, payload: {
    remove_user_id?: number | null; add_user_id?: number | null; reason?: string;
  }) {
    return getApiClient().post<ApiResponse<CrewChangeRequest>>(
      `/api/work-plans/jobs/${jobId}/crew-change-requests`, payload);
  },

  withdrawCrewChangeRequest(requestId: number) {
    return getApiClient().delete(`/api/work-plans/crew-change-requests/${requestId}`);
  },

  getDayInspections(date: string, berth?: string) {
    const params: Record<string, string> = { date };
    if (berth) params.berth = berth;
    return getApiClient().get<ApiResponse<DayInspections>>('/api/work-plans/day-inspections', { params });
  },

  /**
   * Inspections for a whole date range, keyed by date.
   * The web planner uses this so seven day columns cost ONE request instead of
   * seven. Mobile still uses getDayInspections above.
   */
  getWeekInspections(start: string, end: string, berth?: string) {
    const params: Record<string, string> = { start, end };
    if (berth) params.berth = berth;
    return getApiClient().get<ApiResponse<Record<string, DayInspections>>>(
      '/api/work-plans/week-inspections',
      { params }
    );
  },

  getDayInspectionEquipment(date: string) {
    return getApiClient().get<ApiResponse<number[]>>('/api/work-plans/day-inspection-equipment', { params: { date } });
  },

  // ==================== SMART PLAN GENERATOR ====================

  generatePlan(
    planId: number,
    recipe: PlanRecipe = 'priority_first',
    clearExisting: boolean = false,
    options?: { step?: 1 | 2 | 3; additive?: boolean },
  ) {
    return getApiClient().post<GenerationResult>(
      `/api/work-plans/${planId}/generate`,
      {
        recipe,
        clear_existing: clearExisting,
        step: options?.step,
        additive: options?.additive ?? false,
      },
    );
  },

  /** ★ Make one man the job's only lead (2026-12-04). */
  makeLead(planId: number, jobId: number, userId: number) {
    return getApiClient().post(`/api/work-plans/${planId}/jobs/${jobId}/lead`, { user_id: userId });
  },

  /** ⇄ Replace one man with another; the new man keeps the old role. */
  replaceMember(planId: number, jobId: number, removeUserId: number, addUserId: number) {
    return getApiClient().post(`/api/work-plans/${planId}/jobs/${jobId}/replace`,
      { remove_user_id: removeUserId, add_user_id: addUserId });
  },

  /** Every waiting crew-change request in this week (board badge + Job Details). */
  getPendingCrewRequests(planId: number) {
    return getApiClient().get<{ status: string; data: CrewChangeRequest[] }>(
      `/api/work-plans/${planId}/crew-change-requests/pending`);
  },

  /** 🔒 Lock / unlock one job against Generate, Re-generate and Reject. */
  lockJob(planId: number, jobId: number, locked: boolean) {
    return getApiClient().post(`/api/work-plans/${planId}/jobs/${jobId}/lock`, { locked });
  },

  /** ⭐ The week's must-do marks (Ali, 2026-12-04): Generate places them first. */
  getMustDo(planId: number) {
    return getApiClient().get<MustDoResponse>(`/api/work-plans/${planId}/must-do`);
  },

  /** ⭐ Star one pool item: a SAP order by its number, or an app defect by its id. */
  addMustDo(planId: number, target: MustDoTarget) {
    return getApiClient().post<MustDoResponse>(`/api/work-plans/${planId}/must-do`, target);
  },

  /** ⭐ Un-star one pool item. */
  removeMustDo(planId: number, target: MustDoTarget) {
    return getApiClient().delete<MustDoResponse>(`/api/work-plans/${planId}/must-do`, { data: target });
  },

  /** Pick by machine: every machine with type, berth and 30-day breakdowns. */
  getMachinePicker(planId: number) {
    return getApiClient().get<MachinePickerResponse>(`/api/work-plans/${planId}/machine-picker`);
  },

  /** Pick by machine › Apply: only the stars the planner changed. One commit. */
  bulkMustDo(planId: number, body: { add: MustDoTarget[]; remove: MustDoTarget[] }) {
    return getApiClient().post<MustDoResponse>(`/api/work-plans/${planId}/must-do/bulk`, body);
  },

  /** Pick by machine › + Add a job by hand: a pool job (no SAP order yet), starred. */
  addManualMustDo(planId: number, body: ManualMustDoInput) {
    return getApiClient().post<MustDoResponse & { order_number: string }>(
      `/api/work-plans/${planId}/must-do/manual`, body);
  },

  /** This week's supervisors: East day, West day, Night (Ali, 2026-12-04). */
  getWeekSupervisors(planId: number) {
    return getApiClient().get<WeekSupervisorsResponse>(`/api/work-plans/${planId}/supervisors`);
  },

  /** Change any of east / west / night (user id, or null to clear). */
  setWeekSupervisors(planId: number, body: Partial<Record<'east' | 'west' | 'night', number | null>>) {
    return getApiClient().put<WeekSupervisorsResponse>(`/api/work-plans/${planId}/supervisors`, body);
  },

  /** 👥 Auto crew (Ali, 2026-12-04): fill crew + lead by the Worker Assignment Rules
   *  (same rule as Generate) and the berth supervisor if none. replace=true swaps the crew. */
  autoCrew(planId: number, jobId: number, replace = false) {
    return getApiClient().post<{ status: string; picked: number; supervisor_id: number | null;
      crew: { id: number; name: string | null; is_lead: boolean }[] }>(
      `/api/work-plans/${planId}/jobs/${jobId}/auto-crew`, { replace });
  },

  /** Who of the job's crew is off / on leave / on nights on its (new) day. */
  crewCheck(planId: number, jobId: number) {
    return getApiClient().get<{ status: string; day: string;
      crew: { id: number; name: string | null; is_lead: boolean }[];
      off: { id: number; name: string | null; is_lead: boolean }[] }>(
      `/api/work-plans/${planId}/jobs/${jobId}/crew-check`);
  },

  /** 🔒 Lock / unlock every job on one day. */
  lockDay(planId: number, dayId: number, locked: boolean) {
    return getApiClient().post(`/api/work-plans/${planId}/days/${dayId}/lock`, { locked });
  },

  rejectGeneration(planId: number) {
    return getApiClient().post(`/api/work-plans/${planId}/generate/reject`);
  },

  getPlanScore(planId: number) {
    return getApiClient().get<{ status: string; score: PlanScore }>(`/api/work-plans/${planId}/score`);
  },

  previewCandidates(planId: number) {
    return getApiClient().get(`/api/work-plans/${planId}/generate/preview`);
  },

  /** Admin A (2026-12-04): what Clear WOULD do — deletes nothing. */
  previewClearAllJobs(weekStart: string) {
    return getApiClient().post<{ status: string; would_delete: number; sap_orders_back_to_pool: number;
      kept_worked: number; kept_locked: number }>(`/api/work-plans/clear-jobs/${weekStart}?preview=1`);
  },

  /** AI planner (2026-12-10): the standing Manual / AI switch. */
  getAgentSettings() {
    return getApiClient().get<{ status: string; data: PlanAgentSettings }>('/api/work-plans/agent/settings');
  },

  /** Admin only. The server refuses 'ai' while its master switch is off. */
  setAgentMode(mode: 'manual' | 'ai') {
    return getApiClient().put<{ status: string; data: PlanAgentSettings }>('/api/work-plans/agent/settings', { mode });
  },

  /** Admin only (2026-12-12): which AIs the planner may use, first to last. */
  setAgentProviders(order: PlanAgentProviderName[]) {
    return getApiClient().put<{ status: string; data: PlanAgentSettings }>('/api/work-plans/agent/providers', { order });
  },

  /** Fleet rules (2026-12-11): every machine type with its size and rule. */
  getFleet() {
    return getApiClient().get<{ status: string; data: FleetType[] }>('/api/work-plans/agent/fleet');
  },

  /** Admin: set one type's rule. A person's rule is final for the AI. */
  setFleetRule(equipmentType: string, body: { min_available: number | null; importance_rank: number | null; note?: string }) {
    return getApiClient().put<{ status: string; data: FleetRule }>(
      `/api/work-plans/agent/fleet/${encodeURIComponent(equipmentType)}`, body);
  },

  /** Close the day (2026-12-11): the jobs of one day the signed-in person may answer for. */
  getDayClose(date: string, berth?: 'east' | 'west') {
    return getApiClient().get<{ status: string; data: DayCloseBoard }>('/api/work-plans/day-close', {
      params: { date, ...(berth ? { berth } : {}) },
    });
  },

  /** Done, or not done + reason + hours left. The server decides who may answer. */
  closeDayJob(jobId: number, body: DayCloseAnswer) {
    return getApiClient().post<{ status: string; data: { job_id: number; truth: DayCloseTruth } }>(
      `/api/work-plans/day-close/jobs/${jobId}`, body);
  },

  /** Admin, AI mode only: plan this week now (weekStart = its Sunday). Answers at once. */
  runAgentNow(weekStart: string) {
    return getApiClient().post<{ status: string; data: { run_id: number; work_plan_id: number; week_start: string } }>(
      '/api/work-plans/agent/run', { week_start: weekStart });
  },

  /** Engineers and admins: ask the planner. Answers at once with the run; the
   *  answer itself comes from getPlannerAnswer when it is ready. */
  askPlanner(message: string) {
    return getApiClient().post<{ status: string; data: PlannerChatItem }>('/api/work-plans/agent/chat', { message });
  },

  /** This person's last 20 questions and answers, oldest first. */
  getPlannerChat() {
    return getApiClient().get<{ status: string; data: PlannerChatItem[] }>('/api/work-plans/agent/chat');
  },

  getPlannerAnswer(runId: number) {
    return getApiClient().get<{ status: string; data: PlannerChatItem }>(`/api/work-plans/agent/chat/${runId}`);
  },

  getAgentRuns(planId: number) {
    return getApiClient().get<{ status: string; data: PlanAgentRun[] }>(`/api/work-plans/${planId}/agent-runs`);
  },

  /** Admin: reverse the newest finished run. Started jobs are kept and named. */
  undoAgentRun(runId: number) {
    return getApiClient().post<{ status: string; data: PlanAgentUndoResult }>(
      `/api/work-plans/agent-runs/${runId}/undo`);
  },

  /** Crew fuel gauge (2026-12-10): how full each crew is on each day. */
  getDayGauges(planId: number) {
    return getApiClient().get<DayGaugesResponse>(`/api/work-plans/${planId}/day-gauges`);
  },

  /** Admin B (2026-12-04): duplicates, unstarted past-day jobs, crewless jobs. */
  getWeekHealth(planId: number) {
    type Row = { job_id: number; date: string; equipment_name: string | null; description: string };
    return getApiClient().get<{ status: string; data: {
      duplicates: { order_number: string; jobs: Row[] }[]; past_unstarted: Row[]; crewless: Row[];
    } }>(`/api/work-plans/${planId}/health`);
  },

  clearAllJobs(weekStart: string) {
    // weekStart format: 'YYYY-MM-DD'
    return getApiClient().post<{ status: string; deleted: number; sap_orders_reset: number }>(
      `/api/work-plans/clear-jobs/${weekStart}`
    );
  },
};

// ==================== WORKER ASSIGNMENT RULES ====================

export interface RuleUserSummary {
  id: number;
  full_name: string;
  role: string;
}

export type RuleBerth = 'east' | 'west';
export type TeamType = 'regular_pm' | 'ac_pm' | 'defect_mech' | 'defect_elec';
export type EquipmentCategory = 'reach_stacker' | 'ech' | 'truck' | 'forklift' | 'trailer' | 'all';

export interface WorkerAssignmentRule {
  id: number;
  berth: RuleBerth;
  team_type: TeamType;
  equipment_category: EquipmentCategory;
  team_number: number;
  mech_count: number;
  elec_count: number;
  primary_mech_lead_id: number | null;
  primary_mech_lead: RuleUserSummary | null;
  successor_mech_lead_id: number | null;
  successor_mech_lead: RuleUserSummary | null;
  primary_elec_lead_id: number | null;
  primary_elec_lead: RuleUserSummary | null;
  successor_elec_lead_id: number | null;
  successor_elec_lead: RuleUserSummary | null;
  candidate_mech_workers: number[];
  candidate_elec_workers: number[];
  is_active: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkerAssignmentRulePayload {
  berth?: RuleBerth;
  team_type?: TeamType;
  equipment_category?: EquipmentCategory;
  team_number?: number;
  mech_count?: number;
  elec_count?: number;
  primary_mech_lead_id?: number | null;
  successor_mech_lead_id?: number | null;
  primary_elec_lead_id?: number | null;
  successor_elec_lead_id?: number | null;
  candidate_mech_workers?: number[];
  candidate_elec_workers?: number[];
  is_active?: boolean;
}

export const workerAssignmentRulesApi = {
  list(params?: { berth?: RuleBerth; team_type?: TeamType }) {
    return getApiClient().get<{ status: string; rules: WorkerAssignmentRule[]; table_missing?: boolean }>(
      '/api/worker-assignment-rules',
      { params }
    );
  },

  create(payload: WorkerAssignmentRulePayload) {
    return getApiClient().post<{ status: string; rule: WorkerAssignmentRule }>(
      '/api/worker-assignment-rules',
      payload
    );
  },

  update(ruleId: number, payload: WorkerAssignmentRulePayload) {
    return getApiClient().put<{ status: string; rule: WorkerAssignmentRule }>(
      `/api/worker-assignment-rules/${ruleId}`,
      payload
    );
  },

  delete(ruleId: number) {
    return getApiClient().delete<{ status: string; message: string }>(
      `/api/worker-assignment-rules/${ruleId}`
    );
  },

  seedDefaults() {
    return getApiClient().post<{ status: string; created: number; skipped: number; message: string }>(
      '/api/worker-assignment-rules/seed-defaults'
    );
  },
};

// ── Job sub-tasks / team notes ──────────────────────────────────────────────
//
// These stick to the JOB, not to its row in a plan: the same SAP order pulled
// back out of the pool next week carries the same list. The backend resolves a
// job id to that anchor, so the client only ever needs the job id.

export type OperationAction = 'start' | 'pause' | 'resume' | 'finish';

/**
 * The order's state, worked out FROM its operations — never stored twice.
 * null when the job has no SAP operations (a plain sub-task list).
 */
export interface OperationsProgress {
  total: number;
  done: number;
  running: number;
  is_started: boolean;
  all_done: boolean;
  remaining_hours: number;
  actual_hours: number;
  planned_hours: number;
}

export interface JobSubTask {
  id: number;
  content: string;
  is_done: boolean;
  position: number;
  anchor_kind: 'sap' | 'defect' | 'inspection' | 'job';
  anchor_key: string;
  created_by_id: number;
  created_by_name: string | null;
  done_by_id: number | null;
  done_by_name: string | null;
  done_at: string | null;
  created_at: string | null;
  /** 'photo' | 'voice' when this line carries one. */
  attachment_kind: 'photo' | 'voice' | null;
  attachment_url: string | null;
  /** 'sap' rows come from IW49; 'manual' ones Ali typed. They behave the same. */
  source?: 'manual' | 'sap';
  operation_number?: string | null;
  work_center?: string | null;
  planned_hours?: number | null;
  /**
   * SAP purchase requisition on this operation. Present = waiting on a part.
   * Ali, 2026-09-11: "PR means that this order waiting a material under
   * purchase order" — and PR is NOT translated; it stays as the yard writes it.
   */
  /** Set when this photo/voice belongs to ONE operation rather than the job. */
  parent_task_id?: number | null;
  purchase_requisition?: string | null;
  material_text?: string | null;
  waiting_on_material?: boolean;
  /**
   * Who is on THIS line, this week.
   *
   * Empty again next week if the order carries over: the assignment row hangs on
   * the WEEK's job row and dies with it, while the operation hangs on the SAP
   * order and survives with its timer. Rosters change weekly — see
   * app/models/work_plan_operation_assignment.py.
   */
  assignees?: { id: number; task_id: number; user_id: number; user_name: string | null }[];
  status?: string | null;
  started_at?: string | null;
  paused_at?: string | null;
  actual_hours?: number | null;
}

export interface JobSubTaskList {
  status: string;
  job_id: number;
  anchor_kind: string;
  anchor_key: string;
  tasks: JobSubTask[];
  total: number;
  done: number;
  /** null when the job carries no SAP operations. */
  operations_progress?: OperationsProgress | null;
}

export interface PlanJobSubTasks {
  status: string;
  plan_id: number;
  /** Keyed by job id as a STRING — JSON object keys are always strings. */
  jobs: Record<string, { tasks: JobSubTask[]; total: number; done: number }>;
  /**
   * SAP operations per job, so the board can draw them indented under each card.
   *
   * A SEPARATE key from `jobs` on purpose: that one counts written notes for the
   * '+' badge, and operations arriving in it once turned a quiet '+' into '0/10'
   * for lines the popover does not even draw.
   */
  operations?: Record<string, JobSubTask[]>;
}

export const jobSubTasksApi = {
  /** Every job's list for one plan, in one request. Used by the plan board. */
  forPlan(planId: number) {
    return getApiClient().get<PlanJobSubTasks>(`/api/work-plans/${planId}/job-tasks`);
  },

  list(jobId: number) {
    return getApiClient().get<JobSubTaskList>(`/api/work-plans/jobs/${jobId}/tasks`);
  },

  /**
   * Put one person on ONE operation.
   *
   * The server also assigns him to the JOB — /my-plan selects a worker's week
   * through the job's assignments, so a man placed only on a line would open his
   * phone to an empty day.
   */
  assignToOperation(jobId: number, taskId: number, userId: number) {
    return getApiClient().post<{ added_to_job: boolean }>(
      `/api/work-plans/jobs/${jobId}/tasks/${taskId}/assignees`,
      { user_id: userId });
  },

  /** Take one person off ONE operation. He stays on the job. */
  unassignFromOperation(jobId: number, taskId: number, userId: number) {
    return getApiClient().delete(
      `/api/work-plans/jobs/${jobId}/tasks/${taskId}/assignees/${userId}`);
  },

  /**
   * Add a line to a job — words, a photo, a voice note, or words with one.
   *
   * Ali, 2026-09-09: a job dropped onto a day should be able to carry a photo
   * and a voice note so the crew can see what it is about. A finding raised by
   * an inspection already has them; a SAP order or a hand-typed job never did.
   */
  add(jobId: number, content: string,
      attachment?: { fileId: number; kind: 'photo' | 'voice' }) {
    return getApiClient().post<JobSubTaskList & { task: JobSubTask }>(
      `/api/work-plans/jobs/${jobId}/tasks`,
      attachment
        ? { content, attachment_file_id: attachment.fileId, attachment_kind: attachment.kind }
        : { content }
    );
  },

  /** Tick/untick is open to the assigned worker; editing content is not. */
  /**
   * Start, pause, resume or finish ONE operation inside an order.
   *
   * Ali, 2026-09-11: "an order with many operations he should do 1 by 1".
   * The ORDER's own timer is not touched — its state is derived from these.
   */
  /**
   * Add an operation of Ali's own, alongside SAP's.
   *
   * Same list, same timer, same progress. `source` stays 'manual' on the server
   * so a re-sync never touches it — SAP does not know it exists.
   */
  addOperation(jobId: number, payload: {
    content: string;
    operation_number: string;
    planned_hours?: number;
    work_center?: 'ELEC' | 'MECH' | 'ELME';
  }) {
    return getApiClient().post<JobSubTaskList & { task: JobSubTask }>(
      `/api/work-plans/jobs/${jobId}/tasks`, payload);
  },

  /** A photo or voice note hung on ONE operation rather than on the job. */
  addOperationMedia(jobId: number, parentTaskId: number,
                    fileId: number, kind: 'photo' | 'voice') {
    return getApiClient().post<JobSubTaskList & { task: JobSubTask }>(
      `/api/work-plans/jobs/${jobId}/tasks`,
      { attachment_file_id: fileId, attachment_kind: kind,
        parent_task_id: parentTaskId });
  },

  /**
   * Start, pause, resume or finish ONE operation.
   *
   * `actualHours` is only meaningful on 'finish', and only matters when no timer
   * measured the work — a planner marking a line the crew did yesterday, or a
   * man correcting a timer he left running overnight. Omitted, the timer decides.
   */
  timer(jobId: number, taskId: number, action: OperationAction,
        actualHours?: number) {
    return getApiClient().post<any>(
      `/api/work-plans/jobs/${jobId}/tasks/${taskId}/timer`,
      actualHours === undefined ? { action } : { action, actual_hours: actualHours });
  },

  update(jobId: number, taskId: number, payload: { is_done?: boolean; content?: string }) {
    return getApiClient().patch<JobSubTaskList & { task: JobSubTask }>(
      `/api/work-plans/jobs/${jobId}/tasks/${taskId}`,
      payload
    );
  },

  remove(jobId: number, taskId: number) {
    return getApiClient().delete<JobSubTaskList>(
      `/api/work-plans/jobs/${jobId}/tasks/${taskId}`
    );
  },
};
