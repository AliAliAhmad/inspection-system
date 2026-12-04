import { describe, it, expect } from 'vitest';
import { isMustDo, mustDoTarget } from './must-do';

const marks = { order_numbers: ['700001234567'], defect_ids: [42] };

describe('⭐ must-do marks', () => {
  it('a SAP order is marked by its order number', () => {
    expect(mustDoTarget({ id: 9, order_number: '700001234567' })).toEqual({ sap_order_number: '700001234567' });
    expect(isMustDo({ id: 9, order_number: '700001234567' }, marks)).toBe(true);
    expect(isMustDo({ id: 9, order_number: '700009999999' }, marks)).toBe(false);
  });
  it('an app defect with no order is marked by its defect id', () => {
    expect(mustDoTarget({ id: 3, defect: { id: 42 } })).toEqual({ defect_id: 42 });
    expect(isMustDo({ id: 3, defect: { id: 42 } }, marks)).toBe(true);
  });
  it('nothing to mark, or no marks loaded, is never starred', () => {
    expect(mustDoTarget({ id: 1 })).toBeNull();
    expect(isMustDo({ order_number: '700001234567' }, null)).toBe(false);
  });
});
