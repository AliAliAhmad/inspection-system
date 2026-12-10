import { describe, expect, it } from 'vitest';
import { planModeView } from './plan-mode';

const base = { mode: 'manual', effective_mode: 'manual', enabled: true } as any;

describe('Manual / AI switch (the server decides what is really in force)', () => {
  it('starts on Manual, also before the server has answered', () => {
    expect(planModeView(undefined)).toEqual({ value: 'manual', aiRunning: false, serverOff: true, overruled: false });
    expect(planModeView(base).value).toBe('manual');
  });

  it('shows AI running only when the server says so', () => {
    expect(planModeView({ ...base, mode: 'ai', effective_mode: 'ai' })).toEqual(
      { value: 'ai', aiRunning: true, serverOff: false, overruled: false });
  });

  it('says it is overruled when the board is on AI but the server switch is off', () => {
    expect(planModeView({ ...base, mode: 'ai', effective_mode: 'manual', enabled: false })).toEqual(
      { value: 'ai', aiRunning: false, serverOff: true, overruled: true });
  });
});
