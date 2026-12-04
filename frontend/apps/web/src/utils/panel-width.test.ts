import { describe, it, expect } from 'vitest';
import { clampPanelWidth, widthAfterDrag, PANEL_MIN, PANEL_MAX } from './panel-width';

describe('resizable side panel', () => {
  it('stays between the limits', () => {
    expect(clampPanelWidth(100)).toBe(PANEL_MIN);
    expect(clampPanelWidth(5000)).toBe(PANEL_MAX);
    expect(clampPanelWidth(NaN)).toBe(300);
  });
  it('dragging the inner edge toward the board widens it, in both directions of reading', () => {
    expect(widthAfterDrag(300, 1000, 900, false)).toBe(400);   // English: panel on the right, drag left
    expect(widthAfterDrag(300, 300, 400, true)).toBe(400);     // Arabic: panel on the left, drag right
  });
});
