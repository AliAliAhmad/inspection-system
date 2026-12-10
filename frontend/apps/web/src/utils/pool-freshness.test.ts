import { describe, it, expect } from 'vitest';
import { poolSourceLine, shortBaghdadTime } from './pool-freshness';

const base = { available: true, rebuilt_at: '2026-11-30T21:00:00',
               iw39_file_at: '2026-11-26T06:00:00', backlog: null };

describe('the grey "which SAP file" line on the pool', () => {
  it('says nothing before the first rebuild', () => {
    expect(poolSourceLine(null)).toBeNull();
    expect(poolSourceLine({ ...base, rebuilt_at: null })).toBeNull();
  });

  it('names IW39 when the backlog was not used', () => {
    expect(poolSourceLine(base)).toBe('From IW39 26 Nov, 09:00');
  });

  it('names the backlog when it was used', () => {
    const line = poolSourceLine({ ...base, backlog: {
      used: true, backlog_file_at: '2026-11-29T17:58:00', iw39_file_at: base.iw39_file_at } });
    expect(line).toBe('Updated from Backlog 29 Nov, 20:58 · IW39 from 26 Nov, 09:00');
  });

  it('says when the Backlog is the order list, with its IW49', () => {
    const line = poolSourceLine({ ...base, backlog: {
      used: true, mode: 'source', backlog_file_at: '2026-11-29T17:58:00', iw39_file_at: base.iw39_file_at,
      iw49: { used: true, file_at: '2026-11-29T17:58:00' } } });
    expect(line).toBe('Order list from Backlog 29 Nov, 20:58 · IW39 from 26 Nov, 09:00'
      + ' · operations from Backlog IW49 29 Nov, 20:58');
  });

  it('warns when the 80% guard kept the old list', () => {
    const line = poolSourceLine({ ...base, backlog: {
      used: true, mode: 'overlay', backlog_file_at: '2026-11-29T17:58:00', iw39_file_at: base.iw39_file_at,
      warning: 'backlog lists only 10 of 237 pool orders',
      guard: { passed: false, covered: 10, pool_orders: 237, why: 'x' } } }, true);
    expect(line).toContain('⚠ Backlog فيه 10 من 237');
  });

  it('reads server times as UTC and shows Baghdad time', () => {
    expect(shortBaghdadTime('2026-11-29T21:30:00')).toBe('30 Nov, 00:30');
    expect(shortBaghdadTime(null)).toBe('?');
  });
});
