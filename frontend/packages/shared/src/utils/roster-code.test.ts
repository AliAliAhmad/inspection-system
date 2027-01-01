import { describe, expect, it } from 'vitest';
import { rosterCode } from './roster-code';

describe('rosterCode', () => {
  it('a standby night is SN, not N (Hassan, 1-4 Jan 2027)', () => {
    expect(rosterCode('night', true)).toBe('SN');
    expect(rosterCode('night', false)).toBe('N');
  });

  it('a standby day is SD, not D', () => {
    expect(rosterCode('day', true)).toBe('SD');
    expect(rosterCode('day')).toBe('D');
  });

  it('off and leave ignore the standby mark; no day gives nothing', () => {
    expect(rosterCode('off', true)).toBe('Off');
    expect(rosterCode('leave')).toBe('L');
    expect(rosterCode(undefined)).toBeNull();
    expect(rosterCode('something-new')).toBeNull();
  });
});
