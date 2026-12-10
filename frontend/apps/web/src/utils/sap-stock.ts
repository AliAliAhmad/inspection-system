import type { SapStock } from '@inspection/shared';

export interface SapStockCell {
  /** '–' when SAP says nothing about this material (never a fake 0). */
  text: string;
  /** SAP's number and the typed one disagree. */
  differs: boolean;
  /** The mb52 file is more than 3 days old: show it grey. */
  stale: boolean;
  lines: number;
}

/**
 * What the "SAP stock" column shows for one material (Ali, 2026-12-10, choice
 * "a"): SAP's number BESIDE the typed one, never instead of it.
 */
export function sapStockCell(
  stock: SapStock | null | undefined,
  material: { code: string; current_stock: number | null | undefined },
): SapStockCell {
  const line = stock?.available ? stock.by_code?.[(material.code || '').trim()] : undefined;
  if (!line) return { text: '–', differs: false, stale: !!stock?.stale, lines: 0 };
  const [qty, unit, lines] = line;
  const typed = Number(material.current_stock ?? 0);
  return {
    text: `${qty.toLocaleString('en-US', { maximumFractionDigits: 3 })}${unit ? ` ${unit}` : ''}`,
    differs: Math.abs(qty - typed) > 1e-6,
    stale: !!stock?.stale,
    lines,
  };
}
