import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';

const bulkAction = vi.fn();
vi.mock('@inspection/shared', () => ({ approvalsApi: { bulkAction: (...a: any[]) => bulkAction(...a) } }));
import { CrewRequestBanner } from './CrewRequestBanner';

// Crew C (2026-12-04): approve / refuse a supervisor's request from Job Details.
const req: any = { id: 7, work_plan_job_id: 3, requested_by: { id: 1, name: 'Senior Fitter' },
  remove_user: { id: 2, name: 'Karim' }, add_user: { id: 4, name: 'Spare Man' }, reason: 'crane' };

describe('CrewRequestBanner', () => {
  it('Approve sends exactly this crew_change request', async () => {
    bulkAction.mockResolvedValue({ data: { data: { results: [{ success: true }] } } });
    const onDone = vi.fn();
    render(<CrewRequestBanner requests={[req]} onDone={onDone} />);
    fireEvent.click(screen.getByRole('button', { name: /approve/i }));
    await waitFor(() => expect(onDone).toHaveBeenCalled());
    expect(bulkAction).toHaveBeenCalledWith({ items: [{ type: 'crew_change', id: 7 }], action: 'approve' });
  });

  it('shows nothing when no request waits', () => {
    const { container } = render(<CrewRequestBanner requests={[]} onDone={() => {}} />);
    expect(container.innerHTML).toBe('');
  });
});
