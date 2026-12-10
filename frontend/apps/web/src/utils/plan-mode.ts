import type { PlanAgentSettings } from '@inspection/shared';

export type PlanMode = 'manual' | 'ai';

export interface PlanModeView {
  /** What the switch shows: what the board was SET to. */
  value: PlanMode;
  /** What is really in force. The server's master switch can overrule the board. */
  aiRunning: boolean;
  /** The server's master switch is off: AI cannot be chosen at all. */
  serverOff: boolean;
  /** Set to AI, but the server says no — say so instead of pretending. */
  overruled: boolean;
}

/**
 * How the Manual / AI switch looks (Ali, 2026-12-10). The board trusts the
 * server's `effective_mode`, never its own guess: a switch showing "AI" while
 * nothing plans would be worse than no switch.
 */
export function planModeView(settings: PlanAgentSettings | null | undefined): PlanModeView {
  const value: PlanMode = settings?.mode === 'ai' ? 'ai' : 'manual';
  const aiRunning = settings?.effective_mode === 'ai';
  const serverOff = !settings?.enabled;
  return { value, aiRunning, serverOff, overruled: value === 'ai' && !aiRunning };
}
