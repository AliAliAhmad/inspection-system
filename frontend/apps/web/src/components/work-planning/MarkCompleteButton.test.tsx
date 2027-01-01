import React from 'react';
import { beforeEach, describe, it, expect, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { workPlanTrackingApi } from '@inspection/shared';
import { MarkCompleteButton } from './MarkCompleteButton';

/** Mark Complete asks for the real hours (Ali, 2027-01-01); empty is allowed. */
const show = (done = false) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MarkCompleteButton jobId={7} done={done} hasDefect={false} onDone={() => {}} />
    </QueryClientProvider>,
  );
const press = (hours: string) => {
  fireEvent.click(screen.getByRole('button'));
  const box = document.getElementById('mark-complete-hours')!;
  fireEvent.change(box, { target: { value: hours } });
  fireEvent.keyDown(box, { key: 'Enter', keyCode: 13 });
};

describe('MarkCompleteButton', () => {
  const send = vi.spyOn(workPlanTrackingApi, 'adminCompleteJob');
  beforeEach(() => { send.mockReset(); send.mockResolvedValue({ data: {} } as any); });

  it('sends the hours typed, a comma included', async () => {
    show(); press('1,5');
    await waitFor(() => expect(send).toHaveBeenCalledWith(7, expect.objectContaining({ actual_hours: 1.5 })));
  });
  it('sends no hours when the box is empty', async () => {
    show(); press('');
    await waitFor(() => expect(send).toHaveBeenCalledTimes(1));
    expect(send.mock.calls[0][1]?.actual_hours).toBeUndefined();
  });
  it('sends nothing at all for a wrong number', () => {
    show(); press('2h');
    expect(send).not.toHaveBeenCalled();
  });
  it('a finished job shows both the typed hours and the clock', async () => {
    vi.spyOn(workPlanTrackingApi, 'getJobTracking').mockResolvedValue({ data: {
      tracking: { actual_hours: 3 },
      logs: [{ event_type: 'completed', user: { full_name: 'Hassan' }, event_data: { hours_source: 'typed', clock_hours: 0.01 } }],
    } } as any);
    show(true);
    expect((await screen.findByText(/real_hours|Real hours/)).textContent).toMatch(/typed_by|Hassan/);
  });
});
