/**
 * ⭐ must-do marks (Ali, 2026-12-04): "I choose what I will do this week so you add".
 *
 * A pool card is either a SAP order (marked by its ORDER NUMBER — the nightly sync
 * rebuilds pool rows, the number survives) or an app defect with no order (marked
 * by its defect id). Same rule as the server's work_plan_must_do table.
 */
import { createContext, useContext } from 'react';
import type { MustDoTarget } from '@inspection/shared';

export interface MustDoMarks {
  order_numbers: string[];
  defect_ids: number[];
}

export function mustDoTarget(job: any): MustDoTarget | null {
  const order = String(job?.order_number || job?.sap_order_number || '').trim();
  if (order) return { sap_order_number: order };
  const defectId = job?.defect?.id ?? job?.defect_id;
  return typeof defectId === 'number' ? { defect_id: defectId } : null;
}

export function isMustDo(job: any, marks?: MustDoMarks | null): boolean {
  const target = mustDoTarget(job);
  if (!target || !marks) return false;
  return 'sap_order_number' in target
    ? marks.order_numbers.includes(target.sap_order_number)
    : marks.defect_ids.includes(target.defect_id);
}

/** What the pool gives every card: is it starred, and how to (un)star it. */
export interface MustDoApi {
  isMustDo: (job: any) => boolean;
  toggle: (job: any) => void;
}

export const MustDoContext = createContext<MustDoApi | null>(null);
export const useMustDo = () => useContext(MustDoContext);
