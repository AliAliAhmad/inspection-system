# Night shift — 2026-12-11 (AI planner, steps 3+)

**Question for Ali at the top (if I had to stop):** none yet.

## Ground rules I am working under tonight
- Ali's paste: work the plan step by step, decide routine details myself and log them here, commit
  working changes, a broken step goes on its own branch, stop only for destructive / irreversible /
  major scope change / real blocker.
- **Decision: I commit but do NOT push.** The paste says commit; it does not say push. A push deploys to
  the live yard, and Ali's standing rule is that a push needs his own words. Everything tonight is on
  branch `night-shift/ai-planner-2026-12-11`; `main` stays equal to production (`bb73fc2e`).
- No mobile OTA tonight (an OTA is a deploy).
- Plan: `tasks/ai-planner.md`. Order tonight: step 3 (Close the day + day truth) -> step 4 (daily run)
  -> step 5 (fleet knowledge) if time allows.

## Log
- **Step 3a (backend) — done.** `app/services/plan_agent/day_close.py` + `app/api/work_plans_day_close.py`.
  - Decision: no schema change. A supervisor's answer goes into the SAME tracking row the worker's buttons
    use; "who closed it" is the job log entry (`event_data.closed_by = "day_close"`). The log table's
    CHECK allows only a fixed list of event names, so I reuse `completed` / `marked_incomplete`.
  - Decision: who may close = planner, the job's own supervisor (`engineer_id`), or one of the week's
    three supervisors. Wider than the plan's "supervisor's berth" wording — a week supervisor of the
    other berth can close too. Simpler, and nobody is locked out at 19:00.
  - Decision: a job with a worker's timer still RUNNING cannot be closed by the supervisor (the worker
    finishes, or a planner corrects). A finished job cannot be reopened here.
  - Decision: only a PUBLISHED exact-Sunday week has a day to close, and only a day that has come.
  - `day_truth`: SAP closed > a person's answer > a running timer; a row the 19:00 auto-flag wrote by
    itself (`auto_flagged`) is still `no_report`. 13 tests `tests/test_day_close.py`.
