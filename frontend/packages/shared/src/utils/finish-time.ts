/**
 * Honest job hours (Ali, 2027-01-01): jobs were finished with "0.0h" because
 * Start and Finish were pressed seconds apart, or the job was left on pause.
 * The clock is a stopwatch between two presses, so a very short or still-paused
 * job asks the worker: is this right, or what were the real hours?
 */

/** Under this, the worker must confirm the clock or type the real hours. */
export const CONFIRM_UNDER_SECONDS = 5 * 60;

/** The most hours one job may be given by hand (the server's own limit). */
export const MAX_TYPED_HOURS = 99;

/**
 * Hours as a person types them: 1.5, 1,5, ١٫٥, ۲. Anything else is null —
 * never a guess (`parseFloat` read "1,5" as 1 and "٢" as nothing).
 */
export function parseHours(text: string): number | null {
  const plain = text
    .trim()
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/[,٫،]/g, '.');
  return /^(\d+(\.\d*)?|\.\d+)$/.test(plain) ? Number(plain) : null;
}

/** Real hours for a finished job: above 0, up to MAX_TYPED_HOURS. */
export function parseWorkedHours(text: string): number | null {
  const hours = parseHours(text);
  return hours !== null && hours >= 0.01 && hours <= MAX_TYPED_HOURS ? hours : null;
}

export interface ClockFields {
  started_at?: string | null;
  paused_at?: string | null;
  total_paused_minutes?: number | null;
}

export interface FinishCheck {
  seconds: number;
  stillPaused: boolean;
  mustConfirm: boolean;
}

/** What the clock will save if the job is finished now — the server's own sum. */
export function finishCheck(clock: ClockFields | null | undefined, now: Date): FinishCheck {
  const stillPaused = !!clock?.paused_at;
  let seconds = 0;
  if (clock?.started_at) {
    const end = clock.paused_at ? new Date(clock.paused_at) : now;
    const paused = (clock.total_paused_minutes || 0) * 60;
    seconds = Math.max(0, Math.floor((end.getTime() - new Date(clock.started_at).getTime()) / 1000 - paused));
  }
  return { seconds, stillPaused, mustConfirm: stillPaused || seconds < CONFIRM_UNDER_SECONDS };
}

/** 14220 -> {h: 3, m: 57, s: 0}. Seconds matter only under a minute. */
export function durationParts(seconds: number): { h: number; m: number; s: number } {
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return { h: 0, m: 0, s: total };
  const minutes = Math.round(total / 60);
  return { h: Math.floor(minutes / 60), m: minutes % 60, s: 0 };
}
