/**
 * Tasks C (Ali, 2026-12-04): planned vs real hours on one operation line.
 * Over by more than 30% turns red and says by how much — the lines SAP
 * under-prices, visible at a glance. No real hours yet -> null (nothing shown).
 */
export const OVER_LIMIT = 0.3;

export function hoursVerdict(planned: number | null | undefined, actual: number | null | undefined):
  { over: boolean; pct: number } | null {
  if (actual == null || planned == null || planned <= 0) return null;
  const pct = Math.round(((actual - planned) / planned) * 100);
  return { over: actual > planned * (1 + OVER_LIMIT), pct };
}
