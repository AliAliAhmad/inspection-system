"""The AI Planner (Ali, 2026-12-10) — plan and progress: tasks/ai-planner.md.

Hands  = the app's own tested planning tools; only they change the plan.
Head   = an AI model acting as a 30-year terminal maintenance planner; it only
         picks from the moves the hands offer.
Guard  = hard rules checked in code before every move.
Ledger = every change a run made, before and after, so it can be undone.
"""
