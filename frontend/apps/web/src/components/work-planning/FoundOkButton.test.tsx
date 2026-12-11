import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { FoundOkButton } from './FoundOkButton';

/** "Check found OK" (Ali, 2026-12-12): only an OPEN defect an INSPECTION found. */
describe('FoundOkButton', () => {
  const noop = () => {};
  it('shows for an open inspection defect', () => {
    render(<FoundOkButton defect={{ id: 1, inspection_id: 9, status: 'open' }} onDone={noop} />);
    expect(screen.getByRole('button', { name: /found_ok.button|Check found OK/ })).toBeTruthy();
  });
  it('hides for a defect with no inspection, and for a closed one', () => {
    const { container: a } = render(<FoundOkButton defect={{ id: 1, inspection_id: null, status: 'open' }} onDone={noop} />);
    const { container: b } = render(<FoundOkButton defect={{ id: 2, inspection_id: 9, status: 'closed' }} onDone={noop} />);
    const { container: c } = render(<FoundOkButton defect={null} onDone={noop} />);
    expect(a.innerHTML + b.innerHTML + c.innerHTML).toBe('');
  });
});
