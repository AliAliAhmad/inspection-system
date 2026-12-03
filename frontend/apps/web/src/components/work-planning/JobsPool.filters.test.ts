import { describe, it, expect } from 'vitest';
import { SEVERITY_TO_PRIORITY, isHandTypedOrder, matchesStartFilter, matchesTradeFilter } from './JobsPool';

/**
 * Ali, 2026-09-09: the job-pool filters "feel unreliable, specially when I open
 * web on iPad".
 *
 * Two of the four causes were pure logic and are pinned here. The other two —
 * the headline count changing when the Hourly/Calendar sub-tab was switched,
 * and the equipment list being unsorted — are rendering behaviour and were
 * measured in a real browser instead (5 -> 7 before, 9 -> 9 after).
 */

describe('a defect severity is translated into the priority the filter uses', () => {
  it('maps the whole scale', () => {
    expect(SEVERITY_TO_PRIORITY.critical).toBe('urgent');
    expect(SEVERITY_TO_PRIORITY.high).toBe('high');
    expect(SEVERITY_TO_PRIORITY.medium).toBe('normal');
    expect(SEVERITY_TO_PRIORITY.low).toBe('low');
  });

  it('a CRITICAL defect must not be filed under normal', () => {
    // This is the bug. Every app defect arrived hard-coded 'normal', so a
    // critical one showed an "N" and disappeared the moment Ali pressed Urgent
    // — the filter hid exactly the jobs that button exists to find.
    expect(SEVERITY_TO_PRIORITY.critical).not.toBe('normal');
  });

  it('an unknown severity falls back to normal at the call site', () => {
    expect(SEVERITY_TO_PRIORITY['' as string]).toBeUndefined();
    expect(SEVERITY_TO_PRIORITY['nonsense']).toBeUndefined();
  });
});

describe('a hand-typed job parked in the pool is recognised as such', () => {
  // The rule itself (MAN- prefix, split parts, order_type MANUAL) is tested on
  // the server, which owns it: tests/test_manual_jobs_single_source.py.
  it('trusts the flag the server sends', () => {
    expect(isHandTypedOrder({ order_number: 'MAN-6-9', is_manual: true })).toBe(true);
  });

  it('does not re-derive it from the number', () => {
    expect(isHandTypedOrder({ order_number: 'MAN-6-9' })).toBe(false);
    expect(isHandTypedOrder({ order_number: '4000123456', is_manual: false })).toBe(false);
    expect(isHandTypedOrder({})).toBe(false);
    expect(isHandTypedOrder(null)).toBe(false);
  });
});

describe('the Started (SAP REL) filter', () => {
  // Ali, 2026-12-01. `started` is decided by the server (REL without CNF, or a
  // worker pressed Start in the app) — the filter only reads it.
  const started = { started: true };
  const fresh = { started: false };
  const appDefect = {}; // app defects carry no flag

  it('All keeps everything', () => {
    for (const j of [started, fresh, appDefect]) {
      expect(matchesStartFilter(j, 'all')).toBe(true);
    }
  });

  it('Started keeps only started orders', () => {
    expect(matchesStartFilter(started, 'started')).toBe(true);
    expect(matchesStartFilter(fresh, 'started')).toBe(false);
    expect(matchesStartFilter(appDefect, 'started')).toBe(false);
  });

  it('Not started keeps the rest, including a job with no flag', () => {
    expect(matchesStartFilter(started, 'not_started')).toBe(false);
    expect(matchesStartFilter(fresh, 'not_started')).toBe(true);
    expect(matchesStartFilter(appDefect, 'not_started')).toBe(true);
  });
});

describe('defects tab trade buttons (2026-12-03)', () => {
  it('a defect with no trade shows under Mech AND Elec, not only All', () => {
    const none = { work_center: '', defect: { category: null } };
    expect(matchesTradeFilter(none, 'mechanical')).toBe(true);
    expect(matchesTradeFilter(none, 'electrical')).toBe(true);
  });
  it('a known trade still shows only under its own button; ELME under both', () => {
    expect(matchesTradeFilter({ work_center: 'MECH' }, 'electrical')).toBe(false);
    expect(matchesTradeFilter({ defect: { category: 'electrical' } }, 'mechanical')).toBe(false);
    expect(matchesTradeFilter({ defect: { category: 'electrical' } }, 'electrical')).toBe(true);
    expect(matchesTradeFilter({ work_center: 'ELME' }, 'mechanical')).toBe(true);
    expect(matchesTradeFilter({ work_center: 'ELME' }, 'electrical')).toBe(true);
  });
});
