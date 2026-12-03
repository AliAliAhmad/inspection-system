import { describe, it, expect } from 'vitest';
import { partsState } from './PartsStatus';

// Pool A (2026-12-04): only 'waiting' and 'check' get a tag; nothing for clear or unknown orders.
const data: any = { available: true, stale: false, oldest_file_at: '2026-11-27T21:22:13',
  by_order: { '700001': { status: 'waiting', parts: [] }, '700002': { status: 'clear', parts: [] },
              '700003': { status: 'check', parts: [] } } };

describe('parts state for one pool order', () => {
  it('reads waiting / check and ignores clear', () => {
    expect(partsState(data, '700001')).toBe('waiting');
    expect(partsState(data, '700003')).toBe('check');
    expect(partsState(data, '700002')).toBeNull();
  });
  it('no file, no order number, or an order it never saw -> nothing', () => {
    expect(partsState({ ...data, available: false }, '700001')).toBeNull();
    expect(partsState(data, null)).toBeNull();
    expect(partsState(data, '999')).toBeNull();
  });
});
