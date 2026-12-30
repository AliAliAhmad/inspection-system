/**
 * Close the Day on the phone (Ali, 2026-12-30): the ‹ › arrows move one day at
 * a time, back from today and never past it — nobody can report on tomorrow
 * (the server refuses it too).
 */

/** YYYY-MM-DD in the DEVICE's timezone (never toISOString: that is UTC). */
export function localDay(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** `day` moved by `delta` days, never later than `today`. Both YYYY-MM-DD. */
export function stepDay(day: string, delta: number, today: string): string {
  const [y, m, d] = day.split('-').map(Number);
  const moved = localDay(new Date(y, m - 1, d + delta));
  return moved > today ? today : moved;
}
