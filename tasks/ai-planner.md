# The AI Planner — a Manual / AI switch on the weekly plan (Ali, 2026-12-10)

## Context

Ali: "i need you to plan this ... the idea is to have an fully ai planner smart, that has a
proffesional experience more than 30 [years] in maintenance, repair, planning in container terminal
eqt and busniss". A switch on the board: **Manual** or **AI**. On AI the planner makes the weekly
plan alone, and every morning checks, tracks and re-aligns it, with nobody pressing anything.

Why now: production 2026-12-10 shows every week since August is a draft, 561 of 566 tracked jobs
`not_started`, and Ali said he cannot be active enough in planning. Built in the REAL app
(`~/Desktop/inspection_system`), switched OFF by default. The demo copy in the H@nd folder is not used.

### Ali's answers (2026-12-10)

| Question | Answer |
|---|---|
| What it plans | Maintenance jobs, people, spare parts, checks/rounds |
| How alone | Fully alone (plans, publishes, re-aligns daily) |
| Daily truth (what was done) | SAP order status + supervisor closes the day + workers' Start/Finish. NOT "assume done" |
| People | Default: only who does which job. Roster proposals / roster writing ONLY when Ali orders it |
| Outside AI | Real AI brain (Claude), real names may be sent |
| Business facts | Minimum machines available per type, vessel/berth schedule, machine importance |
| Vessel schedule | A file through the courier |
| Minimums + importance | The AI works them out; Ali only corrects |
| Talking to it | Telegram bot + a chat panel on the board |
| A job edited by hand in AI mode | The AI never touches it again |
| A job nobody reported on | Treat as NOT done: move it to the next day, every morning, until someone reports |
| Checks / rounds | Assign inspectors to the daily inspection lists; put a machine's inspection and job on one day; new inspection defects enter the plan by severity |
| Weekly run | Friday evening (week starts Sunday) |
| Emails when the AI publishes | Yes, same as a person (planning team + store) |

## The idea in one picture

- **Hands** = the app's own tested tools (`generate_plan`, `place_one`, `make_room`, `apply_change`,
  `fill_missing_supervisors`, must-do stars, locks). ONLY the hands change the plan.
- **Head** = Claude, told to act as a 30-year container-terminal maintenance planner. It reads a
  summary of the week and picks from a fixed list of allowed moves ("tools"). It cannot invent a
  job, a man or a rule.
- **Guard** = hard rules checked in code before every move. The head cannot talk its way past them.
- **Ledger** = every run writes what it changed, the before and after, and why. This gives Undo.
- If the AI key is missing or the AI service is down, the run still happens with the fixed rules
  and the report says "AI head: off".

## What exists and is reused (verified, read-only)

| Need | Existing piece |
|---|---|
| Fill a draft week | `WorkPlanGeneratorService.generate_plan(plan_id, recipe, clear_existing, step, additive)` `app/services/work_plan_generator_service.py:195` (draft only, commits, does not publish) |
| Place one order / split | `place_one` `app/services/place_one.py:450`, `place_split` :531, `staff_one_job` :379 |
| Make room on a day | `make_room(..., protect_job_ids, dry_run)` `app/services/day_ripple.py:71` |
| Swap a man | `crew_change.apply_change` :165, `job_has_started` :32 |
| Supervisors | `week_supervisors.ensure_week_supervisors` :28, `fill_missing_supervisors` :54 |
| What SAP closed | `sap_removal_rules.reconcile_scheduled_orders` :177 (already runs in the nightly sync) |
| Parts | `parts_status.json` via `app/api/parts_status.py`, `sap_stock.current_stock()` |
| Machines down | `eqt_availability.current_list()` :154; `Equipment.criticality_level` |
| Budget per crew | `day_budget.build_week_wallets`, `day_gauges.week_gauges` (built today) |
| Blocked days | `equipment_blackout.blocked_days` |
| Timers | `run_with_context` + `CronTrigger(..., timezone='Asia/Baghdad')` `scheduler_service.py:20, :1141` |
| Tell people | `NotificationService.create_notification(..., title_ar, message_ar)` :122; Telegram `ask.recipients()`, `TelegramClient.send_message`, `dispatcher.handle` |
| Publish | `publish_plan` `app/api/work_plans.py:1029` (status, notices, PDF, emails, points) |

### Gaps found (each one shapes the design)

1. `generate_plan` clears generated jobs WITHOUT checking work state (`_clear_generated_jobs` :505).
   So the agent runs it ONLY on a draft week with no work recorded. Mid-week it uses `place_one` /
   `make_room` only.
2. `make_room` does not read `locked`, and a hand move does not set `locked`. So: in AI mode a hand
   edit sets `locked`, and the agent always passes every locked job in `protect_job_ids`.
3. No screen lets one person close a day. Supervisors cannot mark "not done" at all (web has only a
   per-job "Mark Complete"). A new "Close the day" screen is needed.
4. Urgent / crew-free proposals can only be applied by a Telegram tap. The agent calls the same
   placement tools directly instead.
5. No system user (unattended code borrows the first admin). No settings table. No tool-calling AI
   code. No availability history (only the latest EQT file is kept).
6. Carry-over is a manual route tied to a review id (`work_plan_tracking.py:1152`). Its core is
   moved into a service function first (move only, same behaviour), then the agent calls it.
7. `locked` has ONE meaning today but would get three (Ali's lock, the generator's own must-do
   lock at :2113, a hand edit in AI mode). New column `work_plan_jobs.lock_source`
   (`human` | `must_do` | `agent`, NULL = old rows = human). The agent may move only its own
   `agent` / `must_do` locks; a `human` lock is never touched. Undo removes the agent's jobs
   whatever their lock.
8. The 19:00 auto-flag (`_auto_flag_jobs` :2116) writes `incomplete / time_ran_out` and
   `not_started` BY ITSELF (`auto_flagged=True`). That is the machine guessing, not a person
   reporting — the day truth reads such rows as "no report".
9. When SAP closes an untouched job, `_handle_closed` :251 DELETES the job before morning. So the
   SAP truth is read from `SapReconciliationEvent` rows (`job_removed`,
   `job_completion_confirmed`), not from the job.
10. `mark_incomplete` :583 accepts only `in_progress` / `paused` / `pending`; after auto-flag a job
    is `not_started`. "Close the day → Not done" needs that status accepted too.

## What gets built — 9 steps, each its own commit and its own "commit and push"

### Step 0 — Foundations (no behaviour yet)
- Tables (migration + the same lines in `start.sh`, "only if missing"):
  `plan_agent_settings` (one row: `mode` manual|ai, `auto_publish`, weekly day/hour, daily hour,
  `roster_level` 1|2|3, changed_by, changed_at), `plan_agent_runs` (plan, kind weekly|daily|chat,
  started/ended, status, head_used, report_en, report_ar, summary JSON),
  `plan_agent_actions` (run, seq, tool, job/order ids, before JSON, after JSON, reason, undone_at).
- One system user "Planning Agent" (stamps the rows it writes; random unusable password; cannot
  log in; covered by the "start.sh never touches passwords" guard). Its role is a NEW value
  `system`, not `engineer` / `admin`, so it never lands in planner notification lists, supervisor
  pickers or crew lists (`app/utils/roles.py` lists are unchanged; a test proves it is in none).
- `work_plan_jobs.lock_source` (gap 7).
- "Run now" answers at once and works in a background thread (an AI loop outlives a web request);
  the board polls the run's status. Memory is logged at the start and end of each run (512 MB box).
- `PLAN_AGENT_ENABLED` in `app/config.py` (default false) = master off switch on the server.
- New `app/api/work_plans_agent.py` (own file): `GET/PUT /api/work-plans/agent/settings` (PUT admin
  only), `GET /api/work-plans/<id>/agent-runs`, `POST /api/work-plans/<id>/agent/run` (admin),
  `POST /api/work-plans/agent-runs/<run>/undo` (admin).
- Board: `PlanModeToggle.tsx` (AntD Segmented Manual | AI) next to `ViewToggle` (:2871); the old
  switch at :3289 is relabelled "AI hints". AI mode shows a banner and disables Generate,
  Auto-Schedule and Clear (they would fight the agent). Dragging stays allowed and locks the job.

### Step 1 — Weekly run with the fixed rules (`app/services/plan_agent/weekly.py`)
For next week, Friday 18:00 Baghdad (settable):
1. Create the week if missing (as the agent user), `ensure_week_supervisors`.
2. Hold list: orders waiting for parts (fresh parts files only; stale files hold nothing, as today)
   and machines blocked. Passed to the generator through ONE new optional argument
   `hold_orders=` (default None = today's behaviour).
3. `generate_plan` (draft, no work recorded — guard). Then `fill_missing_supervisors`.
4. Check: crewless jobs → `staff_one_job`; days over budget (gauges) → `make_room`; conflicts.
5. Publish when `auto_publish` is on, exactly as a person's publish: status + in-app notices +
   PDF + the emails to the planning team and the store (Ali: "same as a person"). The only
   difference: no leaderboard points for the agent.
6. Report EN + AR (template) to planners: in-app notification + Telegram. What was planned, what
   stayed in the pool and why (parts, no room, no crew), what it could not solve.
- `guard.py`: never move a started job (`job_has_started`); never touch a locked job or day; never
  past men x 8 h; max moves per run; any exception → undo the run's actions and stop, report it.
- `ledger.py`: writes before/after per action. **Undo** replays them backwards; a job started since
  is skipped and named; a "plan changed" notice goes out (sent notices cannot be unsent).

### Step 2 — The head: Claude as the senior planner (`plan_agent/brain.py`, `persona.py`)
- New package `anthropic` (needs Ali's yes — given by approving this plan). Key
  `ANTHROPIC_API_KEY`, set by Ali on Render; never printed or stored in code. The `claude-api`
  skill is read before writing this file. Real price shown from the official page before run 1.
- Tool calling. Tools = the allowed moves only: `star_must_do`, `hold_order(reason)`,
  `prefer_day(order, day)`, `move_job`, `return_to_pool`, `set_crew`, `swap_man`, `note`.
  Every tool call goes through `guard.py`; a refused call is told back to the head with the reason.
- Two passes: BEFORE generate (what must be done first, what to hold, quiet/busy days) and AFTER
  (fix gaps the rules left). Capped rounds and capped tokens per run.
- `persona.py`: the standing brief — 30 years in terminal equipment maintenance; rules of thumb
  (never take the fleet below the minimum, do heavy PM on quiet ship days, join work on one machine
  into one stop, overdue safety items first, parts before promises), plus the yard's own facts
  from CLAUDE.md (PM packages nest, 6 h a man, home berth, Rule A).
- Writes the weekly report in EN + AR in plain words, with the reason for each unusual choice.

### Step 3 — "Close the day" + one truth per job (`plan_agent/day_truth.py`)
- New screen (web first, phone later by OTA): the day's jobs for a supervisor's berth; each row
  ✅ Done / ❌ Not done + reason (the five existing `incomplete_reason_category` values) + hours left.
  Uses the existing `admin-complete` and `incomplete` logic; `mark_incomplete` is opened to the
  job's supervisor and planners (today only workers can call it).
- "Not done" is accepted from `not_started` too (gap 10), for supervisors and planners only.
- `day_truth(job)` → `done` | `partly` | `not_done(reason)` | `no_report`, from, in order:
  SAP closed the order (read from `SapReconciliationEvent`, gap 9) → supervisor's close →
  worker's Start/Finish. Never "assumed done". A row the 19:00 auto-flag wrote by itself
  (`auto_flagged`) counts as `no_report`, not as a person's word (gap 8).

### Step 4 — Daily run (`plan_agent/daily.py`), 05:40 Baghdad, after the 05:00 SAP sync
1. Read yesterday's truth. `not_done` / `partly` → carry over to the best next day (service
   function from gap 6 + `make_room`). `no_report` → Ali's choice: treated as NOT done and moved
   to the next day, every morning, until someone reports. The report counts them per supervisor
   ("12 jobs: nobody reported") and the supervisor gets a reminder at shift end.
   **Known cost, accepted by Ali:** while nobody reports, the whole day rolls forward daily and
   pushes later work out; the report says so in its first line.
   A test proves a job carried by the daily run is not planned a second time by Friday's weekly
   run (the generator also collects last week's unfinished trackings as `carry_over`).
2. Urgent orders with no day → `place_one` / `place_split` after a dry `make_room`.
3. A man now on leave / off / nights → `apply_change`; lead kept.
4. Parts: a part arrived → the held job is planned; a part still missing for a job in the next
   2 days → moved later, reason written.
5. Moves on a published week tell the affected men. Report EN + AR every morning.

### Step 5 — Fleet knowledge (the "business" part)
- New table `fleet_availability_days` (date, equipment_type, total, available): one row per type
  per day, written from each EQT file — history starts the day this ships.
- New table `plan_agent_fleet_rules` (equipment_type, min_available, importance_rank, source
  ai|human, note). The head proposes both numbers from fleet size, history and its experience;
  a small screen shows them and Ali corrects; a human row is never overwritten by the AI.
- Guard check: on no day may planned long work + machines already down take a type below its
  minimum. Importance rank breaks ties and decides who gets the crew when there is not enough.

### Step 5b — Checks / rounds (inspections)
- New inspection defects enter the weekly and daily plan by severity (the generator already takes
  open defects as candidates; the daily run adds yesterday's new ones — source:
  `work_plans_inspections_view.py` "new defects").
- One stop: when a machine has an inspection and a job in the same week, the head gets
  `prefer_day` for that pair (the board's "do both in one visit?" hint becomes a rule).
- Inspectors on the daily inspection lists: the agent assigns from inspectors who are working
  that day (roster + leave, the same check the assignments page uses).
- **Read fully before coding this step, and stop to ask Ali if it differs:** the inspection
  lists live on background MONDAY-start plans (`inspection_list_service.py:391`), which CLAUDE.md
  says not to merge or delete without asking. The agent only ASSIGNS on them; it never moves,
  merges or deletes those plans.

- **Read 2026-12-28 — it differed, so Ali was asked.** Facts: the generator already plans open defects
  by severity (95/75/50/25, 2 h each), but the AI head saw SAP orders only; the morning check never added a
  new defect; inspection lists are made at 13:00 for TOMORROW only, so Friday cannot know next week's
  inspections; `assign_team` also fills the other unassigned rows of the same berth, notifies, and writes
  `inspection` jobs into the Monday plans (as a person's assign does).
- **Ali's answers 2026-12-28:** (1) new defects mid-week: critical + high placed by the morning check, medium
  and low wait for Friday; (2) one visit: after 13:00, move a later job of a machine on tomorrow's list to
  tomorrow (not started, not locked, room for the crew); (3) inspectors: the agent fills unassigned rows, AI
  mode only, mech + elec working that shift, not on leave, fewest inspections this week.
- **Build:** 1a `head.py` shows defects as `D-<id>` (star / hold; never hold critical/high), generator holds
  `D-<id>`, morning head ignores them; 1b `plan_agent/defects.py` in the morning run (created after the week's
  plan was made, cap 5, first day with room, crew by the rules, Undo = removed); 2 + 3 a new afternoon run
  `plan_agent/afternoon.py` (`one_visit.py`, `inspectors.py`), timer from 13:15 Baghdad once a day, Undo
  unassigns and removes the inspection jobs it caused.
- **BUILT 2026-12-28, not pushed** — all three parts, 15 tests. Detail in CLAUDE.md.

### Step 6 — Talking to it
- Board: `AgentPanel.tsx` (drawer): the run timeline (what, why, Undo) and a chat box.
- Telegram: free text from an allow-listed planner goes to the same chat handler
  (`dispatcher.handle` falls through to it when the text is not a command).
- Orders become real, stored things, not memory: "RS109 Monday" → must-do + prefer day; "leave TT05
  this week" → hold; "why is X on Tuesday?" → answered from `plan_reason` + the ledger;
  "plan the roster too this week" → sets `roster_level` for that week.

### Step 7 — Roster on order only
- Level 2: the agent writes proposals ("move Ahmed to day, Tue") a planner approves.
- Level 3: the agent writes `RosterEntry` rows with `source='agent'`; the courier import treats
  them like `manual` (never replaced). Default stays level 1.

### Step 8 — Vessel / berth schedule (waits for the courier file)
- Needs from Ali: one sample file, its exact folder + name, who makes it. Then an exact-name reader
  (like `sap_stock.py`) marks each day busy / normal / quiet per berth; the head and guard use it.
- Until then the agent runs without it and the report says so.

## What Ali must do himself
- Put `ANTHROPIC_API_KEY` and `PLAN_AGENT_ENABLED=true` on Render (after step 2 is deployed).
- Send one vessel-schedule sample file (for step 8).
- Supervisors close the day (step 3). Without it the daily run reports "nobody reported" and
  carries those jobs.

## You lose / Could break
- **You lose:** in AI mode the Generate, Auto-Schedule and Clear buttons are off; a hand-moved job
  is locked for the week.
- **Could break:** the agent publishes and moves jobs on a live week by itself. Guards: master
  switch off by default, Manual by default, locked and started jobs never move, every run has
  Undo, every change is told to the men it touches. Data leaves the server to the AI service
  (job texts, machine numbers, real names) — Ali's choice. AI calls cost money per run.
- **Touches data / login / production:** 5 new tables, 1 new generator argument, 1 system user,
  1 new package, 2 env vars, `mark_incomplete` permission widened to supervisors.

## Noticed, not in this plan (reported only)
- `auto_flag_day_shift` / `auto_flag_night_shift` triggers have no timezone → they fire at UTC
  hours (19:00 UTC = 22:00 Baghdad).
- `_clear_generated_jobs` deletes tracking rows of generated jobs without checking work state.

## How it is proved
- Backend tests per step (each rule broken → a test fails): mode + permissions; weekly run fills,
  holds a parts-waiting order, publishes, sends no email; a locked job and a started job never
  move; a hand edit in AI mode locks; undo restores jobs + crews and skips a started job; head
  tool calls are refused by the guard when illegal; no-key fallback; day truth order (SAP >
  supervisor > worker, never assumed); daily run carries, places an urgent, swaps a man on leave;
  fleet minimum is never broken; chat order becomes a stored must-do.
- The AI is faked in tests (no real calls). One real call is made by hand after Ali sets the key.
- Schema tests (`test_schema_is_built_somewhere.py`), full backend suite run alone, web vitest + tsc.
- First live use: Ali switches to AI on a week, presses "Run now", reads the report, tries Undo.

## Time
About 9 working days: step 0 half a day · 1 one day · 2 one and a half · 3 one · 4 one ·
5 one · 5b one · 6 one · 7 half · 8 half (after the file arrives). Ali sees a real weekly AI plan
after step 2.

## Logging
CLAUDE.md Change Log after every step; `tasks/ai-planner.md` holds this plan and progress;
a note in `~/Documents/second-brain/raw/`.


---

## Progress (kept current — this is the memory of the work)

- **2026-12-10 Step 0 BUILT, not pushed.** Tables + `lock_source` + `PLAN_AGENT_ENABLED` + settings /
  runs routes + board button + hand-edit lock on 13 doors. 14 backend tests, 3 web.
- **Moved out of step 0 into step 1:** the agent's system user (the `users.role` CHECK allows six roles —
  do not alter it on production; find the safe way), "Run now", Undo.
- **Step 1 must also:** refuse Generate / Clear / Telegram `/generate` on the server in AI mode;
  ask Ali how a planner overrides a PUBLISHED AI week (moves are refused on a published plan today).
- **Do not set `PLAN_AGENT_ENABLED=true` on Render before step 1 is deployed.**

## Step 9 — Predictive maintenance (Ali, 2026-12-10: "turn our maintenance to predictive maintenance")

Goal: the planner warns that a machine is likely to fail BEFORE it does, and plans a check or a part
ahead of the breakdown. Not designed yet — ask Ali before building. Data the app already has:
running hours per machine (IK17 → `running_hours_readings`), breakdown history (`breakdowns.json`,
IW39 BDM orders), last PM per machine (`last_pm.json`), inspection findings and repeat defects,
parts consumed per order (mb51 261), machine availability history (step 5, starts when it ships).
Open questions for Ali: which failures matter most; what "a prediction" should trigger (an inspection,
a must-do job, a parts request); how he wants to judge whether a prediction was right.

- **2026-12-10 Step 1 BUILT, not pushed.** Weekly run (rules only), ledger + Undo, Run now, timer,
  server refusals, publish moved to `app/services/plan_publish.py`. No robot user (rows carry the admin
  who switched to AI). STILL OPEN for Ali: how to override a PUBLISHED AI week by hand (moves are refused
  on a published plan). Next: step 2 — the AI head (needs `anthropic` + `ANTHROPIC_API_KEY`; read the
  `claude-api` skill first; show the price page before the first real call).

- **2026-12-10 23:55 — Step 0's deploy had FAILED to start** (start.sh boot block over Linux's 131,072-byte
  argument limit; Render kept the old version live). Fixed locally: AI lines removed from start.sh, size
  guard test added. Step 0 + step 1 ship together in the next push. RULE: schema in migrations only.

- **2026-12-11 Step 2 BUILT, not pushed.** AI head: star / hold / note before Generate, guard in
  `head.py`, `anthropic==1.17.0`. No real call made yet (fake AI in tests). NOT in step 2 (moved to the
  daily run, step 4): the head moving jobs, swapping men, fixing gaps after Generate. Next: step 3,
  the supervisor's "Close the day" screen + `day_truth`.
- Step 2 review fixes (2026-12-11): a head that does not finish (error, refusal, cut off, out of time)
  takes its stars back, so "AI head: off" is true; one 480 s clock for the whole conversation, requests
  STREAMED with a 240 s timeout and 1 retry (well under the 30-min "stuck run" limit); all open jobs are
  sent (cap 400) and the report says when not all were read; the brief no longer claims what INS means.
- **Known, not fixed:** (1) a star the head sets is stored under the admin's user id, so the board shows
  it as his and step 4 cannot tell the two apart — needs `created_by` = agent marker or a `source` column;
  (2) "no people's names sent" is true for the FIELDS, not for names typed inside a job's free text;
  (3) NO REAL CALL has been made: parameter names were checked against the installed SDK, not against the
  service. First real call must be a no-write smoke test (made-up jobs, a handler that changes nothing).
- **Deploy check for step 2:** it adds no route, so curl proves nothing. Confirm the commit is `live` in
  Render's deploy list (a failed pip build would leave the old code serving).

- **Night 2026-12-11 (branch `night-shift/ai-planner-2026-12-11`, not pushed):** step 3 (Close the Day +
  day truth), step 4 (morning check + away-man swap), step 5 (fleet rules + history + warnings + panel),
  review fixes. Left: step 4 urgent orders + parts arrived, 5b, 6, 7, 8, 9. Full detail and decisions:
  `tasks/night-shift-2026-12-11.md`.

- **2026-12-12 Several AIs BUILT, not pushed.** Ali: Claude, GPT, Gemini, Ollama Cloud; he sets the order (c).
  `brain.py` talkers + chain, `head_providers` column, `PUT /agent/providers`, `AiOrderPanel.tsx`. Next AI only
  when one fails before any tool ran. Model names = env settings; Ollama has no default. No real call made yet:
  the first real call per AI should be the no-write smoke test (made-up jobs, a handler that changes nothing).
- **2026-12-30 Close the Day on the phone BUILT, not pushed (step 3's phone half).** `DayCloseScreen.tsx`, button on
  My Work Plan + admin More. Same server routes as the web. Needs push then OTA. Next: plan for step 6 (chat).
- 2027-01-01 Step 6 BUILT (not pushed): talking to the planner — board 'Ask the planner' + Telegram plain words; chat.py reuses the morning guard; moves this week + stars next week, AI mode only; Undo via the drawer. 8 + 2 tests.
