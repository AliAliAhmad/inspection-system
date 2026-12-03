import React from 'react';
import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import GenerationGapsModal from './GenerationGapsModal';
import type { GenerationSummary } from '@inspection/shared';

// jsdom has no matchMedia; AntD List asks for it to read the screen size.
if (!window.matchMedia) {
  window.matchMedia = ((q: string) => ({ matches: false, media: q, onchange: null,
    addListener: () => {}, removeListener: () => {}, addEventListener: () => {},
    removeEventListener: () => {}, dispatchEvent: () => false })) as any;
}

// Ali, 2026-12-04: Generate must say what it could NOT do, by name, with a Fix.
const summary: GenerationSummary = {
  total_candidates: 3, scheduled: 2, bundles_created: 2, unscheduled: 1, recipe: 'priority_first',
  jobs_without_worker: 1,
  crewless_jobs: [{ job_id: 42, date: '2026-12-08', berth: 'west', equipment_name: 'TT024',
    description: '250HR SERVICE', reason: 'nobody_free' }],
  unscheduled_items: [{ order_number: '700000002002', equipment_name: 'RS109',
    description: '2000HR SERVICE', estimated_hours: 18, berth: 'east', reason: 'week_full' }],
};

describe('GenerationGapsModal', () => {
  it('names the crewless job and the job left in the pool', () => {
    render(<GenerationGapsModal open summary={summary} onClose={() => {}} />);
    expect(screen.getByText('TT024')).toBeTruthy();
    expect(screen.getByText(/RS109/)).toBeTruthy();
    expect(screen.getByText('#700000002002')).toBeTruthy();
  });

  it('Fix opens that exact job', () => {
    const onOpenJob = vi.fn();
    render(<GenerationGapsModal open summary={summary} onClose={() => {}} onOpenJob={onOpenJob} />);
    fireEvent.click(screen.getByRole('button', { name: /generation_gaps.fix|Fix/ }));
    expect(onOpenJob).toHaveBeenCalledWith(42);
  });
});
