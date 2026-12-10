import { describe, it, expect } from 'vitest';
import { partsBadge, partsState } from './PartsStatus';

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

// mb51 (2026-12-10): green "Arrived" / "Issued" tags; dates only, never a status.
describe('green parts tags from mb51', () => {
  const d: any = { available: true, stale: false, mb51_stale: false,
    by_order: { '1': { status: 'clear', parts: [{ po: 'A', arrived_on: '2026-12-02' }, { po: 'B', arrived_on: '2026-12-08' }] },
                '2': { status: 'clear', parts: [] },
                '3': { status: 'waiting', parts: [{ po: 'A', arrived_on: '2026-12-02' }] } },
    issued_by_order: { '4': '2026-12-09' } };

  it('arrived: every part in and none given out, with the last arrival day', () => {
    expect(partsBadge(d, '1')).toEqual({ kind: 'arrived', day: '2026-12-08', grey: false });
  });
  it('issued wins, and only an old mb51 greys it', () => {
    expect(partsBadge(d, '4')).toEqual({ kind: 'issued', day: '2026-12-09', grey: false });
    expect(partsBadge({ ...d, mb51_stale: true }, '4')!.grey).toBe(true);
    expect(partsBadge({ ...d, mb51_stale: true }, '1')!.grey).toBe(true);
  });
  it('no green tag for a waiting order or one with no parts', () => {
    expect(partsBadge(d, '3')).toBeNull();
    expect(partsBadge(d, '2')).toBeNull();
    expect(partsState(d, '3')).toBe('waiting');
  });
});
