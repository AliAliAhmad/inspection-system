/**
 * Which pool orders wait for parts — GET /api/parts-status (app/api/parts_status.py).
 * Pool A (Ali, 2026-12-04). Read-only; planners only. `stale` = a parts file
 * (ME5K / ME5A / ME2L) is more than 3 days old.
 */
import { getApiClient } from './client';
import type { ApiResponse } from '../types';

export interface PartsLine {
  pr: string | null; po: string | null; state: string;
  /** Day its PO arrived in the store (mb51 movement 101), if known. */
  arrived_on?: string | null;
}
export interface PartsOrder { status: 'waiting' | 'check' | 'clear'; parts: PartsLine[] }
export interface PartsStatus {
  available: boolean;
  written_at: string | null;
  oldest_file_at: string | null;
  stale: boolean;
  by_order: Record<string, PartsOrder>;
  /** order -> day the store gave parts to it (mb51 movement 261). */
  issued_by_order?: Record<string, string>;
  mb51_at?: string | null;
  /** mb51 older than 3 days: greys only the arrived / issued dates. */
  mb51_stale?: boolean;
}

export const partsStatusApi = {
  get() {
    return getApiClient().get<ApiResponse<PartsStatus>>('/api/parts-status');
  },
};
