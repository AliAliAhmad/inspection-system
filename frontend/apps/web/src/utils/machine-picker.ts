/**
 * Pick by machine (Ali, 2026-12-04) — pure helpers, no React.
 *
 * Machine types -> machine cards -> one machine's open orders. The orders come
 * from the SAME pool the board shows (/available-jobs), so the picker can never
 * offer work the pool would not. Status and the small numbers come from lists
 * the board already has; a list that is missing or old shows as UNKNOWN (grey,
 * "–"), never as a green "Working" or a 0 nobody measured.
 */
import type {
  AvailableJobsResponse, EqtAvailabilityList, LastPmList, MustDoTarget,
  PartsStatus, PickerMachine, PrmOverdueList,
} from '@inspection/shared';

export type MachineStatus = 'stopped' | 'parts' | 'working' | 'unknown';
export type OrderKind = 'pm' | 'defect' | 'corrective';
export type MachineSort = 'risk' | 'orders' | 'az';

export interface PickerOrder {
  key: string;                 // 'o:<order number>' or 'd:<defect id>'
  target: MustDoTarget;
  label: string;               // order number, or '#812' for an app defect
  description: string;
  kind: OrderKind;
  hours: number;
  waitingParts: boolean;
  isManual: boolean;
}

export interface PickedMachine {
  id: number;
  code: string;
  name: string;
  berth: string | null;
  status: MachineStatus;
  orders: PickerOrder[];
  hours: number;
  breakdowns: number | null;   // null = not known yet
  pmDays: number | null;       // days since the last finished PM; null = none on record
  prmDue: number | null;       // planner's SAP sign: -91 = 91 h overdue
}

export interface MachineType {
  key: string;
  label: string;
  labelAr: string | null;
  machines: PickedMachine[];
  orders: number;
  hours: number;
  count: Record<MachineStatus, number>;
}

/** Hours Generate uses for an app defect that carries none (generator default). */
export const DEFECT_DEFAULT_HOURS = 2;

const STOPPED_EQUIPMENT_STATUS = new Set(['stopped', 'out_of_service']);
const KIND_ORDER: OrderKind[] = ['pm', 'defect', 'corrective'];

export function codeOf(name: string | null | undefined): string | null {
  const match = (name || '').trim().toUpperCase().match(/^[A-Z]{2,4}\d{2,4}/);
  return match ? match[0] : null;
}

export function orderKey(target: MustDoTarget): string {
  return 'sap_order_number' in target ? `o:${target.sap_order_number}` : `d:${target.defect_id}`;
}

export function daysSince(day: string, today: Date): number {
  const then = new Date(`${day}T00:00:00`);
  const now = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.max(0, Math.round((now.getTime() - then.getTime()) / 86400000));
}

function kindOf(jobType: string | null | undefined): OrderKind {
  if (jobType === 'pm') return 'pm';
  if (jobType === 'defect') return 'defect';
  return 'corrective';
}

/** The mail says stopped / waiting for parts; nothing fresh -> the machine's own
 *  status if it says stopped, else unknown. Never "working" from silence. */
export function machineStatus(
  code: string | null, equipmentStatus: string | null, eqt?: EqtAvailabilityList,
): MachineStatus {
  if (eqt?.available && !eqt.is_stale) {
    const row = code ? eqt.rows.find((r) => r.equipment === code) : undefined;
    if (row) {
      if (row.available) return 'working';
      return row.stop_type === 'WAITING_PARTS' ? 'parts' : 'stopped';
    }
    // Not in the mail at all: the mail says nothing about it — fall through.
  }
  if (equipmentStatus && STOPPED_EQUIPMENT_STATUS.has(equipmentStatus)) return 'stopped';
  return 'unknown';
}

export interface PickerInputs {
  machines: PickerMachine[];
  pool?: AvailableJobsResponse;
  eqt?: EqtAvailabilityList;
  parts?: PartsStatus;
  lastPm?: LastPmList;
  prm?: PrmOverdueList;
  today?: Date;
}

export function buildMachineTypes(input: PickerInputs): MachineType[] {
  const today = input.today ?? new Date();
  const partsFresh = !!input.parts?.available && !input.parts.stale;
  const prmFresh = !!input.prm?.available && !input.prm.is_stale;

  const ordersByMachine = new Map<number, PickerOrder[]>();
  const push = (machineId: number | null | undefined, order: PickerOrder) => {
    if (!machineId) return;
    const list = ordersByMachine.get(machineId) ?? [];
    if (!list.some((o) => o.key === order.key)) list.push(order);
    ordersByMachine.set(machineId, list);
  };

  for (const o of input.pool?.sap_orders ?? []) {
    const target: MustDoTarget = { sap_order_number: o.order_number };
    push(o.equipment_id, {
      key: orderKey(target),
      target,
      label: o.order_number,
      description: o.description || '',
      kind: kindOf(o.job_type),
      hours: Number(o.estimated_hours) || 0,
      waitingParts: partsFresh && input.parts!.by_order[o.order_number]?.status === 'waiting',
      isManual: !!o.is_manual,
    });
  }
  for (const d of input.pool?.defect_jobs ?? []) {
    const defect: any = d.defect;
    if (!defect?.id) continue;
    const target: MustDoTarget = { defect_id: defect.id };
    push(d.equipment?.id, {
      key: orderKey(target),
      target,
      label: `#${defect.id}`,
      description: defect.description || '',
      kind: 'defect',
      hours: DEFECT_DEFAULT_HOURS,
      waitingParts: false,
      isManual: false,
    });
  }

  const prmByCode = new Map<string, number | null>();
  if (prmFresh) {
    for (const row of input.prm!.rows) {
      if (!prmByCode.has(row.equipment)) prmByCode.set(row.equipment, row.due_hours);
    }
  }

  const types = new Map<string, MachineType>();
  for (const m of input.machines) {
    const code = m.code || codeOf(m.name) || m.name;
    const orders = [...(ordersByMachine.get(m.id) ?? [])].sort(
      (a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind));
    const lastPm = input.lastPm?.available ? input.lastPm.by_machine[code] : undefined;
    const machine: PickedMachine = {
      id: m.id,
      code,
      name: m.name,
      berth: m.berth,
      status: machineStatus(m.code, m.status, input.eqt),
      orders,
      hours: Math.round(orders.reduce((sum, o) => sum + o.hours, 0) * 10) / 10,
      breakdowns: m.breakdowns,
      pmDays: lastPm ? daysSince(lastPm, today) : null,
      prmDue: prmByCode.get(code) ?? null,
    };
    // Grouped by the type CODE the app builds from the name (stable); the typed
    // name (free text, may be blank or spelt two ways) is only the label.
    const key = (m.type || '').trim().toUpperCase() || 'OTHER';
    const type = types.get(key) ?? {
      key, label: key === 'OTHER' ? 'Other' : key, labelAr: null, machines: [], orders: 0, hours: 0,
      count: { stopped: 0, parts: 0, working: 0, unknown: 0 },
    };
    const typed = (m.type_label || '').trim();
    if (typed && typed.toUpperCase() !== key && type.label === key) type.label = `${typed} · ${key}`;
    if (!type.labelAr && m.type_label_ar) type.labelAr = `${m.type_label_ar} · ${key}`;
    type.machines.push(machine);
    type.orders += orders.length;
    type.hours = Math.round((type.hours + machine.hours) * 10) / 10;
    type.count[machine.status] += 1;
    types.set(key, type);
  }
  return [...types.values()].sort((a, b) => b.orders - a.orders || a.label.localeCompare(b.label));
}

const STATUS_RISK: Record<MachineStatus, number> = { stopped: 0, parts: 1, unknown: 2, working: 3 };

export function sortMachines(machines: PickedMachine[], sort: MachineSort): PickedMachine[] {
  const list = [...machines];
  if (sort === 'az') return list.sort((a, b) => a.code.localeCompare(b.code));
  if (sort === 'orders') {
    return list.sort((a, b) => b.orders.length - a.orders.length || b.hours - a.hours
      || a.code.localeCompare(b.code));
  }
  // Most at risk: stopped first, then most breakdowns, then the longest without a PM.
  return list.sort((a, b) => STATUS_RISK[a.status] - STATUS_RISK[b.status]
    || (b.breakdowns ?? -1) - (a.breakdowns ?? -1)
    || (b.pmDays ?? -1) - (a.pmDays ?? -1)
    || b.orders.length - a.orders.length
    || a.code.localeCompare(b.code));
}

/** Apply sends ONLY what the planner changed — a star the picker never showed
 *  (a job already on a day) is never touched. */
export function starChanges(
  initial: Record<string, boolean>, ticked: Record<string, boolean>,
  targets: Record<string, MustDoTarget>,
): { add: MustDoTarget[]; remove: MustDoTarget[] } {
  const add: MustDoTarget[] = [];
  const remove: MustDoTarget[] = [];
  for (const key of Object.keys(ticked)) {
    const was = !!initial[key];
    const now = !!ticked[key];
    if (was === now || !targets[key]) continue;
    (now ? add : remove).push(targets[key]);
  }
  return { add, remove };
}

/** Search a machine by code or name, any capitals. */
export function findMachines(types: MachineType[], text: string): PickedMachine[] {
  const q = text.trim().toUpperCase();
  if (!q) return [];
  return types.flatMap((t) => t.machines)
    .filter((m) => m.code.toUpperCase().includes(q) || m.name.toUpperCase().includes(q))
    .slice(0, 20);
}
