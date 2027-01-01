import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const api = vi.hoisted(() => ({
  getPlannerChat: vi.fn(),
  askPlanner: vi.fn(),
  getPlannerAnswer: vi.fn(),
}));
vi.mock('@inspection/shared', () => ({ workPlansApi: api }));
vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (k: string, v?: Record<string, unknown>) => (v ? `${k} ${JSON.stringify(v)}` : k),
                           i18n: { language: 'en' } }),
}));

import { AskPlannerButton } from './AskPlannerButton';

const answered = {
  run_id: 5, status: 'done', question: 'Put 7001 on Tuesday', answer: 'Moved 7001 to Tuesday.',
  changes: [{ kind: 'move', job_id: 12, date: '2027-01-05' }], asked_at: '2027-01-01T08:00:00',
};

function open(aiMode: boolean) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><AskPlannerButton aiMode={aiMode} /></QueryClientProvider>);
  fireEvent.click(screen.getByTestId('ask-planner'));
}

beforeEach(() => {
  Object.values(api).forEach((f) => f.mockReset());
  window.matchMedia ??= (() => ({ matches: false, addListener() {}, removeListener() {} })) as never;
});

/** Talking to the planner (AI planner step 6, Ali 2027-01-01: "1a 2b 3b"). */
describe('AskPlannerButton', () => {
  it('sends the question and shows the answer and what changed', async () => {
    api.getPlannerChat.mockResolvedValueOnce({ data: { data: [] } })
      .mockResolvedValue({ data: { data: [answered] } });
    api.askPlanner.mockResolvedValue({ data: { data: { ...answered, status: 'running', answer: null, changes: [] } } });
    api.getPlannerAnswer.mockResolvedValue({ data: { data: answered } });
    open(true);
    fireEvent.change(await screen.findByTestId('planner-chat-input'), { target: { value: 'Put 7001 on Tuesday' } });
    fireEvent.click(screen.getByText('planner_chat.send'));
    await waitFor(() => expect(api.askPlanner).toHaveBeenCalledWith('Put 7001 on Tuesday'));
    expect(await screen.findByText('Moved 7001 to Tuesday.')).toBeTruthy();
    expect(screen.getByText(/planner_chat.moved/)).toBeTruthy();
  });

  it('says it only answers while the board is in Manual mode', async () => {
    api.getPlannerChat.mockResolvedValue({ data: { data: [] } });
    open(false);
    expect(await screen.findByText('planner_chat.manual_note')).toBeTruthy();
  });
});
