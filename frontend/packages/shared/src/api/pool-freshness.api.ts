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
  /** 'source' = the Backlog is the order list (Ali, 2026-12-10, option B). */
  mode?: 'source' | 'overlay';
  /** Set when the 80% guard kept the old list. */
  warning?: string;
  guard?: { passed: boolean; covered: number; pool_orders: number; why: string };
  /** sap_import/Backlog IW49.XLSX */
  iw49?: { used: boolean; file_at: string | null; reason?: string };
}

export interface PoolFreshness {
  available: boolean;
  rebuilt_at: string | null;   // UTC, no zone suffix
  iw39_file_at: string | null;
  backlog: PoolBacklogInfo | null;
  /** The courier's roster workbook (Ali, 2027-01-01: team pool "last update"). */
  roster?: RosterFreshness;
}

export interface RosterFreshness {
  available: boolean;
  received_at: string | null;  // UTC, no zone suffix
  parsed_at: string | null;
  covers_to: string | null;    // YYYY-MM-DD, last day the courier's roster gave
  ends_soon: boolean;          // fewer than 7 days of roster left
}

export const poolFreshnessApi = {
  get() {
    return getApiClient().get<ApiResponse<PoolFreshness>>('/api/pool-freshness');
  },
};
