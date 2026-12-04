/**
 * The board's side panel (Job pool + Team pool) is resizable (Ali, 2026-12-04).
 * Dragging its inner edge changes the width; the browser remembers it.
 */
export const PANEL_DEFAULT = 300;
export const PANEL_MIN = 260;
export const PANEL_MAX = 720;
export const PANEL_KEY = 'wp.panelWidth';

export function clampPanelWidth(width: number): number {
  if (!Number.isFinite(width)) return PANEL_DEFAULT;
  return Math.round(Math.min(PANEL_MAX, Math.max(PANEL_MIN, width)));
}

/** The panel sits on the right in English and on the left in Arabic, so
 *  dragging its inner edge toward the board widens it in both. */
export function widthAfterDrag(startWidth: number, startX: number, x: number, rtl: boolean): number {
  return clampPanelWidth(startWidth + (rtl ? x - startX : startX - x));
}

export function savedPanelWidth(): number {
  try {
    const raw = Number(localStorage.getItem(PANEL_KEY));
    return raw ? clampPanelWidth(raw) : PANEL_DEFAULT;
  } catch {
    return PANEL_DEFAULT;
  }
}
