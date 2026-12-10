import { describe, expect, it } from 'vitest';
import { gaugeHours, gaugeLook } from './day-gauge';

describe('crew fuel gauge (same ruler as Generate: men x 6 h)', () => {
  it('is green while the crew still has room', () => {
    expect(gaugeLook({ used: 9, plannable: 12, full: 16 })).toEqual({ level: 'room', color: '#52c41a', percent: 75 });
    expect(gaugeLook({ used: 0, plannable: 12, full: 16 }).level).toBe('room');
  });

  it('turns orange at the 6 h budget and stays orange up to the full shift', () => {
    expect(gaugeLook({ used: 12, plannable: 12, full: 16 }).level).toBe('full');
    expect(gaugeLook({ used: 16, plannable: 12, full: 16 })).toEqual({ level: 'full', color: '#fa8c16', percent: 100 });
  });

  it('turns red past the full shift', () => {
    expect(gaugeLook({ used: 16.5, plannable: 12, full: 16 }).level).toBe('over');
  });

  it('is red, never empty, when work sits on a crew with nobody working', () => {
    expect(gaugeLook({ used: 9, plannable: 0, full: 0 })).toEqual({ level: 'over', color: '#ff4d4f', percent: 100 });
    expect(gaugeLook({ used: 0, plannable: 0, full: 0 }).percent).toBe(0);
  });

  it('writes hours short', () => {
    expect([gaugeHours(9), gaugeHours(4.5), gaugeHours(13.499)]).toEqual(['9', '4.5', '13.5']);
  });
});
