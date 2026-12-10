/**
 * SAP stock on hand (mb52) — GET /api/sap-stock (app/api/sap_stock.py).
 * Ali, 2026-12-10: shown BESIDE the app's own stock, never overwriting it.
 */
import { getApiClient } from './client';
import type { ApiResponse } from '../types';

/** [unrestricted quantity, SAP unit, number of location/batch lines] */
export type SapStockLine = [number, string | null, number];

export interface SapStock {
  available: boolean;
  reason?: string;
  file_at?: string | null;   // UTC, no zone suffix
  stale?: boolean;           // older than 3 days
  materials?: number;
  not_in_app?: number;
  by_code?: Record<string, SapStockLine>;
}

export const sapStockApi = {
  get() {
    return getApiClient().get<ApiResponse<SapStock>>('/api/sap-stock');
  },
};
