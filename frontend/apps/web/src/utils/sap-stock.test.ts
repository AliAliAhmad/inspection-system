import { describe, expect, it } from 'vitest';
import { sapStockCell } from './sap-stock';

const stock = { available: true, stale: false, by_code: { 'CM01-E002-002': [2, 'EA', 3] } } as any;

describe('SAP stock column (beside the typed stock, never instead)', () => {
  it('shows SAP\'s number and marks a difference from the typed one', () => {
    const cell = sapStockCell(stock, { code: 'CM01-E002-002', current_stock: 5 });
    expect(cell).toEqual({ text: '2 EA', differs: true, stale: false, lines: 3 });
    expect(sapStockCell(stock, { code: ' CM01-E002-002 ', current_stock: 2 }).differs).toBe(false);
  });

  it('shows a dash, never a fake 0, when SAP says nothing', () => {
    expect(sapStockCell(stock, { code: 'NOT-IN-SAP', current_stock: 4 }).text).toBe('–');
    expect(sapStockCell({ available: false }, { code: 'CM01-E002-002', current_stock: 4 }).text).toBe('–');
    expect(sapStockCell(undefined, { code: 'CM01-E002-002', current_stock: 4 }).text).toBe('–');
  });

  it('greys an old file', () => {
    expect(sapStockCell({ ...stock, stale: true }, { code: 'CM01-E002-002', current_stock: 5 }).stale).toBe(true);
  });
});
