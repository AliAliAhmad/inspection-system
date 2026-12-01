/**
 * Which SAP file the job pool is running on — GET /api/pool-freshness
 * (app/api/pool_freshness.py). When the courier's Backlog.XLSX is newer than
 * IW39, its open orders are laid over IW39's (Ali, 2026-12-01). Planners only.
 */
import { getApiClient } from './client';
import type { ApiResponse } from '../types';

export interface PoolBacklogInfo {
  used: boolean;
  reason?: string;
  backlog_file_at: string | null;
  iw39_file_at: string | null;
  orders_added?: number;
  orders_refreshed?: number;
}

export interface PoolFreshness {
  available: boolean;
  rebuilt_at: string | null;   // UTC, no zone suffix
  iw39_file_at: string | null;
  backlog: PoolBacklogInfo | null;
}

export const poolFreshnessApi = {
  get() {
    return getApiClient().get<ApiResponse<PoolFreshness>>('/api/pool-freshness');
  },
};
