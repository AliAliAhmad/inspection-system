import { describe, expect, it } from 'vitest';
import { rowsFrom } from './AiOrderPanel';

const all = [
  { name: 'claude', label: 'Claude', ready: false, model: 'claude-opus-5-5' },
  { name: 'openai', label: 'GPT', ready: true, model: 'gpt-6.2-sol' },
  { name: 'gemini', label: 'Gemini', ready: true, model: 'gemini-3.8-flash' },
  { name: 'ollama', label: 'Ollama Cloud', ready: false, model: null },
] as const;

describe('rowsFrom', () => {
  it('puts the stored order first, switched on, and the rest after, switched off', () => {
    expect(rowsFrom(['gemini', 'claude'], [...all])).toEqual([
      { name: 'gemini', on: true },
      { name: 'claude', on: true },
      { name: 'openai', on: false },
      { name: 'ollama', on: false },
    ]);
  });

  it('shows every AI even when nothing is stored', () => {
    expect(rowsFrom([], [...all]).map((r) => r.name)).toEqual(['claude', 'openai', 'gemini', 'ollama']);
  });
});
