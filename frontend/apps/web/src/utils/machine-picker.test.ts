import { describe, expect, it } from 'vitest';
import {
  buildMachineTypes, findMachines, machineStatus, sortMachines, starChanges,
} from './machine-picker';

const machine = (id: number, code: string, extra: any = {}) => ({
  id, name: code, code, type: 'RS', type_label: 'Reach Stacker', type_label_ar: null,
  berth: 'east', status: 'active', breakdowns: null, ...extra,
});

const order = (number: string, equipment_id: number, extra: any = {}) => ({
  order_number: number, equipment_id, job_type: 'pm', description: 'Service',
  estimated_hours: 4.5, is_manual: false, ...extra,
});

describe('machine picker', () => {
  it('groups every machine by type, including machines with no open order', () => {
    const types = buildMachineTypes({
      machines: [machine(1, 'RS109'), machine(2, 'RS110'),
                 machine(3, 'TT058', { type: 'TT', type_label: 'Terminal Tractor' })] as any,
      pool: { sap_orders: [order('700001', 1), order('700002', 1, { job_type: 'defect' })],
              defect_jobs: [{ defect: { id: 9, description: 'Mirror' }, equipment: { id: 3 } }],
              pm_jobs: [], inspection_jobs: [] } as any,
    });
    expect(types.map((t) => [t.label, t.machines.length, t.orders])).toEqual([
      ['Reach Stacker · RS', 2, 2], ['Terminal Tractor · TT', 1, 1]]);
    const rs109 = types[0].machines.find((m) => m.code === 'RS109')!;
    expect(rs109.orders.map((o) => o.kind)).toEqual(['pm', 'defect']);
    expect(rs109.hours).toBe(9);
    expect(types[0].machines.find((m) => m.code === 'RS110')!.orders).toEqual([]);
    expect(types[1].machines[0].orders[0].target).toEqual({ defect_id: 9 });
  });

  it('never calls a machine working when the availability mail is missing or old', () => {
    expect(machineStatus('RS109', 'active', undefined)).toBe('unknown');
    const eqt = { available: true, is_stale: false, rows: [
      { equipment: 'RS109', available: false, stop_type: 'WAITING_PARTS' },
      { equipment: 'RS110', available: false, stop_type: 'OTHER' },
    ] } as any;
    expect(machineStatus('RS109', 'active', eqt)).toBe('parts');
    expect(machineStatus('RS110', 'active', eqt)).toBe('stopped');
    expect(machineStatus('RS111', 'active', { ...eqt, rows: [...eqt.rows,
      { equipment: 'RS111', available: true, stop_type: null }] })).toBe('working');
    // Missing from a fresh mail: never green by silence.
    expect(machineStatus('RS112', 'active', eqt)).toBe('unknown');
    expect(machineStatus('RS111', 'active', { ...eqt, is_stale: true })).toBe('unknown');
    expect(machineStatus('RS111', 'out_of_service', { ...eqt, is_stale: true })).toBe('stopped');
  });

  it('shows waiting-for-parts only from fresh parts files', () => {
    const base = {
      machines: [machine(1, 'RS109')] as any,
      pool: { sap_orders: [order('700001', 1)], defect_jobs: [], pm_jobs: [], inspection_jobs: [] } as any,
    };
    const parts = { available: true, stale: false, by_order: { '700001': { status: 'waiting', parts: [] } } } as any;
    expect(buildMachineTypes({ ...base, parts })[0].machines[0].orders[0].waitingParts).toBe(true);
    expect(buildMachineTypes({ ...base, parts: { ...parts, stale: true } })[0].machines[0].orders[0].waitingParts).toBe(false);
  });

  it('counts days since the last PM and keeps unknown breakdowns unknown', () => {
    const [type] = buildMachineTypes({
      machines: [machine(1, 'RS109', { breakdowns: 5 }), machine(2, 'RS110')] as any,
      lastPm: { available: true, written_at: null, by_machine: { RS109: '2026-11-24' } },
      today: new Date(2026, 11, 4),
    });
    const [rs109, rs110] = type.machines;
    expect([rs109.pmDays, rs109.breakdowns]).toEqual([10, 5]);
    expect([rs110.pmDays, rs110.breakdowns]).toEqual([null, null]);
  });

  it('sorts most at risk first: stopped, then breakdowns, then oldest PM', () => {
    const m = (code: string, status: any, breakdowns: number | null, pmDays: number | null) =>
      ({ id: 0, code, name: code, berth: null, status, orders: [], hours: 0, breakdowns, pmDays, prmDue: null });
    const sorted = sortMachines([m('A', 'working', 9, 1), m('B', 'stopped', 0, 1),
                                 m('C', 'working', 9, 50), m('D', 'working', null, 99)], 'risk');
    expect(sorted.map((x) => x.code)).toEqual(['B', 'C', 'A', 'D']);
  });

  it('Apply sends only what changed', () => {
    const targets = { 'o:1': { sap_order_number: '1' }, 'o:2': { sap_order_number: '2' },
                      'd:3': { defect_id: 3 } };
    expect(starChanges({ 'o:1': true, 'o:2': true }, { 'o:1': true, 'o:2': false, 'd:3': true }, targets))
      .toEqual({ add: [{ defect_id: 3 }], remove: [{ sap_order_number: '2' }] });
  });

  it('keeps one family together when the typed name is blank or spelt differently', () => {
    const types = buildMachineTypes({ machines: [
      machine(1, 'RS109', { type_label: 'Reach Stacker' }), machine(2, 'RS110', { type_label: '' }),
      machine(3, 'RS111', { type_label: 'reach stacker ' })] as any });
    expect(types.map((t) => [t.key, t.machines.length])).toEqual([['RS', 3]]);
  });

  it('finds a machine by code or name, any capitals', () => {
    const types = buildMachineTypes({ machines: [machine(1, 'RS109'), machine(2, 'TT058')] as any });
    expect(findMachines(types, 'rs1').map((x) => x.code)).toEqual(['RS109']);
    expect(findMachines(types, '  ')).toEqual([]);
  });
});
