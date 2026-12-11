# Night shift — 2026-12-11 (AI planner, steps 3+)

**Questions for Ali (none of them blocked the night):**
1. ANSWERED 2026-12-11: Ali "yes" — the history builds NOW, AI on or off (gate removed). Was: The fleet-history timer writes one row per machine type per day to PRODUCTION. I gated it behind the
   server switch `PLAN_AGENT_ENABLED` (off), so no history builds until you switch the agent on. Do you
   want it to start building now, in Manual mode? (One line to change.)
2. ANSWERED 2026-12-11: Ali "A" — the mail lists EVERY machine, so a machine missing from it is now UNKNOWN (not counted as working in history, counted as not working in fleet warnings, shown as "N not in the mail"). Was: The history counts a machine MISSING from the availability mail as available. Is the mail a full list
   of the fleet, or only the machines that are down?

## MORNING HANDOFF (final, ~02:30)

**Nothing is deployed.** Everything is on branch `night-shift/ai-planner-2026-12-11`, committed, NOT
pushed. `main` = production = `bb73fc2e`. The AI is still switched off on the server.

### Completed and verified (tests, on the branch)
| Step | What | Proof |
|---|---|---|
| 3 | Close the Day: one person answers Done / Not done (+ reason, hours left) per job; web page `/day-close` | 13 tests `test_day_close.py` |
| 3 | One truth per job: SAP > a person > a worker's timer; never assumed; sees through the 19:00 auto-flag | in the same tests + 2 in `test_plan_agent_daily.py` |
| 4 | Morning check (05:40): no-report jobs move to today, a person's "not done" is carried, nothing hand-locked / started / ⭐ is pushed, crews told, Undo | 21 tests `test_plan_agent_daily.py` |
| 4 | A man away today is swapped for a free man of his team (or the job is named) | 3 of those tests |
| 5 | Fleet rules (minimum + importance per type; AI proposes, a person's rule is final), daily history, "FLEET WARNING" in the weekly report, panel in the AI drawer | 13 tests `test_plan_agent_fleet.py` |
| - | An independent review's 4 blocking findings fixed (started jobs wiped, ⭐ pushed out, double planning, a fleet error withdrawing a published week) | tests listed in the log |

Last full run: **`venv/bin/python3 -m pytest -q -p no:warnings` -> 1966 passed, 1 skipped.**
Web: `tsc` clean (web, shared, mobile), `vitest` 168 passed. **No screen was opened in a real browser.**

### Failed / still in progress
- Nothing is left broken. One mistake was caught and fixed on the branch: a migration id clash
  (`c9d0e1f2a3b4` already existed) — renamed to `f4e3d2c1b0a9`, `flask db heads` = one head.
- **Not done (left on purpose):** step 4's urgent orders + parts arrived (they place NEW work on a live
  week); step 5b inspections (touches the Monday inspection plans — CLAUDE.md says ask you first);
  step 6 chat (needs the real AI key); step 7 roster (writes the roster); step 8 (waits for your ship file);
  step 9 predictive (not designed). The phone screen for Close the Day needs an OTA.

### The first small task for you
Answer the two questions at the top of this file (a one-word answer each is enough), then tell me
"review the night branch" — I will walk you through it before anything is merged or pushed.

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
- **Step 3b (web screen) — done.** `frontend/apps/web/src/pages/shared/DayClosePage.tsx`, route
  `/day-close`, menu entry "Close the Day / إغلاق اليوم" for admin, engineer, specialist, maintenance.
  Shared API `getDayClose` / `closeDayJob` + types. EN/AR `day_close.*`.
  - Decision: one page for everyone; the SERVER decides what each person sees (a worker who supervises
    nothing gets an empty list and the page says so). The menu shows it to the four roles a supervisor
    can have (`SUPERVISOR_ROLES`), not to inspectors.
  - Decision: "Done" is ONE tap; "Not done" opens a small window (reason required, hours left prefilled
    with the job's estimate, optional note). Future dates are disabled in the date picker.
  - Not built tonight: the PHONE screen (needs an OTA = a deploy, held).
  - Not verified: never opened in a real browser. tsc clean (web, shared, mobile), vitest 168.
  - Full backend suite after step 3: **1932 passed, 1 skipped**.
- **Step 4 (the morning check) — done.** `app/services/plan_agent/daily.py`, timer
  `plan_agent_daily_tick` (minutes 5/20/35/50, `daily_due` = from 05:40 Baghdad, once a day, AI mode
  only, stops after 2 failures), `POST /agent/run {"kind": "daily"}` runs it now. Undo for its moves.
  - Decision (Ali's own, 2026-12-10): a job nobody reported on is NOT done and is MOVED to today. I move
    the SAME job row (nobody touched it, so there is nothing to keep) and wipe the 19:00 machine guess.
  - Decision: a job a PERSON answered for (not done / partly) keeps his answer on its day as the record;
    the remaining hours are carried exactly like the planner's existing carry-over route does it (merge
    into a planned continuation of a split service, else a copy with the same crew + supervisor,
    `WorkPlanCarryOver` row, room made with `make_room`). I re-implemented it instead of calling the
    route, because that route is tied to a daily-review id and an engineer's request. Same rules, same
    fields — note for a later knot: two copies of the carry rule now exist.
  - Decision: NEVER moved: a person's lock (`lock_source` human or NULL), a running timer, a job a planner
    already carried. Generate's must-do lock IS the agent's to move (an unfinished ⭐ job must still get done).
  - Decision: the crews whose jobs land on today get ONE notice each ("your plan for today changed").
  - Decision: the morning check runs synchronously from "Run now" (no AI call in it, one request).
  - NOT done in step 4 (moved to later steps): the plan's items 2-4 — urgent orders with no day, a man
    who is on leave today, parts that arrived. Each needs its own rules and tests; tonight's step is
    the part Ali asked for first ("check, track and align").
  - Tests: 12 `tests/test_plan_agent_daily.py`; 3 rules broken one by one -> each fails.
  - Full backend suite after step 4: **1944 passed, 1 skipped**.
- **Step 5 (fleet knowledge) — backend done.** Migration `f4e3d2c1b0a9` (2 tables, only if missing),
  `app/models/plan_agent_fleet.py`, `app/services/plan_agent/fleet.py`, routes `GET /agent/fleet`
  (planners) + `PUT /agent/fleet/<type>` (admin), AI head tool `propose_fleet_rule`, weekly report
  "FLEET WARNING" lines, Undo + failed-head take-back for fleet rules, daily history timer.
  - Decision: machines are matched to the availability mail by the FIRST WORD of their name, upper-case.
  - Decision: history timer `record_fleet_availability` runs at 09:10 and 15:10 Baghdad WHATEVER the
    Manual / AI switch says — the history is what the planner learns from, so it must start building as
    soon as this ships. Append-only, one row per type per day, nothing written without a fresh mail.
  - Decision: a day that would take a type below its minimum is REPORTED loudly, not enforced by moving
    jobs. Which job gives way is a judgement call (importance rank, overdue) — left for the head / a person.
  - Decision: "AI works them out" (Ali) -> the head proposes min + importance per type with a reason; a
    PERSON's rule (`source` human) is final and the AI cannot change it; max 40 per run.
  - Not built: a board screen for the fleet rules (the API is there; the AI planner drawer is the natural
    place — next).
  - Full backend suite after step 5: **1953 passed, 1 skipped**. `flask db heads` -> one head.
- **Mistake caught and fixed:** my first migration id `c9d0e1f2a3b4` was ALREADY USED by an old file
  (`a1b2c3d4e5f6_add_checklist_item_equipment_types.py`), so `flask db heads` reported a loop. I had
  committed (78910d89) before reading it. Renamed to `f4e3d2c1b0a9` in the next commit; never pushed, so
  production never saw it. Lesson written to `lessons.md`.
- **Step 5 screen — done.** `FleetRulesPanel.tsx` inside the AI planner drawer (shown only in AI mode):
  each machine type with its size, machines down, minimum + rank to edit, "Set by a person" / "Proposed
  by AI" tag, Save per row. Shared `getFleet` / `setFleetRule`. EN/AR `fleet_rules.*`. tsc clean, vitest 168.
  Decision: the panel lives in the AI drawer because the rules only matter to the AI planner; the drawer
  shows only in AI mode, so in Manual mode nobody sees it (fine — the API is still there).
- **Review fixes (independent review at ~01:40) — done, 1963 passed, 1 skipped.**
  1. The 19:00 auto-flag turns EVERY unfinished job into `incomplete` + `auto_flagged` — a started one
     too. `day_truth` now reads it by what happened: `started_at` set, or an operation line run / ticked
     on or after the job's day -> PARTLY (carried, the worker's record kept); nothing touched -> NO
     REPORT. A running timer is recognised by its reason, not by "source = worker". Before the fix the
     morning check would have wiped a started job back to `pending`.
  2. `make_room` now shields EVERY locked job (a person's, a ⭐ must-do, the agent's); every crew whose
     job slid to a later day or back to the pool is told (crews read BEFORE the slide, because a pooled
     job is deleted); the report counts what went to the pool; a failed check says what it could NOT
     put back instead of "everything was put back".
  3. No order on two jobs: a no-report job whose order is already on today's week (Friday's weekly run
     collects last week's unfinished work) is not moved; a person's carry merges into a continuation,
     or is skipped when the order is already planned and nothing can be merged into.
  4. `week_risks` can no longer withdraw a published week (own try); a machine that is down AND has its
     repair planned is counted once; the fleet migration has a run-twice test; the history timer now
     waits for `PLAN_AGENT_ENABLED` (question 1 at the top).
  - Noted, not changed: "Done" in Close the Day stores the ESTIMATE as actual hours (as admin-complete
    does). Any future real-hours learning must leave out rows whose log says `closed_by: day_close`.
- **Step 4 leftover 1 of 3 — a man away today — done.** `swap_away_men()` in the morning check: a man on
  today's job who is off / on leave / on nights today (`day_budget.unavailable_by_date`, the generator's
  own rule) is taken off; a free man of the SAME team (rule match like `staff_one_job`), working today,
  home berth allowed, with no other job today, takes his place and his lead role (same trade preferred).
  No free man -> he is still taken off and the job is named "add someone". Started jobs and a person's
  locked jobs are not touched. Both men are told (published week). Undo restores the crew. 3 tests.
  - Decision: a person's hand-locked job with a man away is left alone and NOT reported (his lock = his
    call). Could be reported later if Ali wants.
  - Not done: leftovers 2 (urgent orders with no day) and 3 (parts arrived). Both PLACE new work on a
    live week; they need the same care as tonight's review. Left for the next session.
- **2026-12-11 (day, Ali: "continue to have fully smart AI planner") — the AI head in the morning check.**
  `app/services/plan_agent/head_daily.py` `advise_day()`, called by `run_daily()` after the rule steps.
  Tools: `move_job` (a not-started job to another day this week), `place_order` (an open pool order onto
  a day this week: urgent work, parts arrived), `planner_note`. Guard in code: only jobs/orders it was
  given, only today..end of week, never started, never a person's lock, never past the crew's FULL shift
  (men x 8 h, from `day_gauges`), max 10 changes a morning, each change in the ledger (Undo: moves back,
  placed jobs purged + order back to pending). A half-finished morning KEEPS its checked changes and the
  report says it stopped early. A placed job no crew could take is named "NO CREW". 7 tests.
  - Known limit: a job too big for one crew-day (e.g. a reach-stacker service, 24 man-hours vs a 2-man
    day of 16) is refused — the morning AI cannot split across two days yet (`place_split` exists).
  - This covers step 4's leftovers 2 + 3 (urgent orders, parts arrived) through the AI, not by fixed rule:
    without an AI key, nothing is placed in the morning.
- **Security review of the morning AI, FIXED:** (1) the AI's `move_job` refused only a PERSON's lock —
  it could move a ⭐ must-do or an agent-pinned job; now ANY lock is refused (same rule as the morning
  rules' shield). (2) AI-written words (reasons, notes — weekly and daily) reached planners' notifications
  and Telegram unchanged; now `report.clean_ai_text()` removes links, e-mail addresses and phone-like
  numbers (SAP order numbers kept), and every AI line is labelled "the AI says:". 2 tests. Suite 1976 passed.
- **Second security review of the text cleaner, FIXED:** numbers were kept by SHAPE (6-14 digits), so a
  phone number written without spaces passed; now a digit run stays ONLY if it is a real SAP order of this
  plan or the pool (`known_order_numbers`), and `+...` / `00...` always go. Links were caught by a short
  list of endings; now text is NFKC-normalised and ANY host-like word (`x.yy...`) goes. 5 new asserts.
- **Third security review of the text cleaner, FIXED:** a phone number split by "/" or other marks
  ("0770/123/4567") passed — now any 7+ digits with anything but letters between them is ONE number,
  kept only if it is a known order (digits compared) or an ISO date; "[.]", "(.)", " dot " are turned
  back into dots before the link check; the allowed-numbers list is passed to `daily_report` as an
  argument and never put into the stored summary. 3 more asserts.
- **Fourth security review of the text cleaner, FIXED:** text is joined onto one line BEFORE the checks
  (a number could hide across a line break); a date is kept only if it is a DAY OF THIS PLAN (its digits
  are in the allowed set), never by shape. 3 asserts. Suite 1976 passed. Still recommended to Ali: send the
  AI's free-text note to the app only, not Telegram (his decision pending).

- 2026-12-11: Ali chose "app only" — AI note + reasons never go to Telegram; 2 tests (fail when broken). Suite 1978 passed.

- 2026-12-12: security review #5 — AI reasons cleaned once at entry (ledger/summary/fleet note hold clean words); word-by-word allowlist (7+ digits in a word unless a known number; dot + letters of any script). 2 tests. Suite 1980 passed. Committed, NOT pushed.
