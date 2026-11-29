import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { PdfFilterModal } from './PdfFilterModal';
import type { WorkPlanDay } from '@inspection/shared';

/**
 * Ali, 2026-11-29: "sometimes i need just the job not the tasks like the prm"
 * and "i should have task filter so i choose if i remove or keep". Tasks are
 * OFF by default; when on, the kinds and job types ticked go to the server.
 */
const DAYS = [
  { id: 1, date: '2026-11-29', total_jobs: 3 },
  { id: 2, date: '2026-11-30', total_jobs: 2 },
] as unknown as WorkPlanDay[];

const setup = () => {
  const onGenerate = vi.fn();
  render(<PdfFilterModal open days={DAYS} onCancel={vi.fn()} onGenerate={onGenerate} />);
  const generate = () => fireEvent.click(screen.getByRole('button', { name: /Generate/ }));
  return { onGenerate, generate };
};

describe('PdfFilterModal tasks', () => {
  it('tasks are off by default: the full week goes with no filter at all', () => {
    const { onGenerate, generate } = setup();
    generate();
    expect(onGenerate.mock.calls[0][0]).toBeUndefined();
  });

  it('notes only, under defects and COM: the PRM stays one line', () => {
    const { onGenerate, generate } = setup();
    fireEvent.click(screen.getByRole('checkbox', { name: 'pdf_tasks.tasks_title' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'pdf_tasks.operations' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'PRM' }));
    generate();
    expect(onGenerate.mock.calls[0][0]).toEqual({
      tasks: ['notes'], task_job_types: ['defect', 'corrective'],
    });
  });

  it('COM / other is a job type, so unticking another one keeps COM jobs', () => {
    const { onGenerate, generate } = setup();
    fireEvent.click(screen.getByRole('checkbox', { name: 'Inspections' }));
    generate();
    expect(onGenerate.mock.calls[0][0]).toEqual({ job_types: ['pm', 'defect', 'corrective'] });
  });
});
