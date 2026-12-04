# Knot 4 — UX picks per topic (Ali, 2026-12-04)
Ali: go topic by topic, pick ideas, then build them ALL one after another.
Each topic: MOVE its routes out of app/api/work_plans.py first (own checked step), THEN build.

## 1. Crew -> work_plans_crew.py (6 routes) — ✅ MOVED + BUILT 2026-12-04 (A, B in Job Details, not on the circle)
- A. Make lead with one tap (server already accepts is_lead change)
- B. Swap a man by dropping on his circle (keeps his role)
- C. Waiting crew-change request badge on the job card, approve/refuse there

Guiding rule (Ali, 2026-12-04): every idea must make planning EASY, EFFECTIVE and REALISTIC.

## 2. Jobs on a day -> work_plans_jobs.py (15 routes) — ✅ MOVED + BUILT 2026-12-04 (A, B)
- A. "Move to…" (day + East/West) and "Back to pool" inside Job Details — no drag needed
- B. Undo for 6 s after a move / back-to-pool
- (C. day cost while dragging — later, measure drag speed first)

## 3. Bulk actions -> work_plans_jobs_bulk.py (4 routes) — ✅ MOVED + BUILT 2026-12-04 (B, C, A)
- B. Select all jobs of a machine (tap its name) or of a day+berth (tap the header)
- C. Priority button in the multi-select bar (server bulk-priority exists, web never calls it)
- A. "Spread from <day>": fill each day up to its real budget (6 h a man), then the next; name any job left unplaced

## 4. Tasks -> work_plans_tasks.py (8 routes) — ✅ MOVED + C BUILT 2026-12-04; B + A HELD (shift end times? / DB field + OTA)
- B. Running timer pauses itself at shift end (roster-aware: night/SD/SN); next morning "Still on line X?" Resume / It was done
- C. Planned vs real hours per operation, red when >30% over
- A. One-tap "why it stopped" reason (parts / crane / permit / machine busy / other) — phone needs OTA

## 5. Generation -> work_plans_generation.py (9 routes) — picked A, B, C (build A -> B -> C)
- ✅ BUILT 2026-12-04 — A. After Generate: list what it could NOT do (no crew / left in pool) with the reason + Fix button (server already counts jobs_without_worker; web never shows it)
- ✅ BUILT 2026-12-04 — B. "Why here?" on each generated job (overdue reason, rule/team, lead)
- ✅ BUILT 2026-12-04 (+ Reject fix) — C. Lock a job or a day so Generate/Regenerate never moves, re-crews or deletes it — needs a DB field: show Ali first

## 6. SAP import / pool -> work_plans_sap_import.py (5 routes) — ✅ MOVED + A, B, C BUILT 2026-12-04 (C = opt-in switch, whole-machine drag not built)
- A. 📦 "Parts not here" (PR/PO) on pool cards from parts_status.json; grey "parts: unknown", never a silent block. FIRST read last night's parts numbers; if unknown is too common, tell Ali before building
- B. "Ready to plan" filter: hide parts-blocked + stopped machines, with "N hidden — show"
- C. One card per machine in the pool (expand to orders); dragging one order must work exactly as today

## 7. My plan (phone) -> work_plans_my_plan.py (1 route) — ✅ MOVED + B CODE BUILT 2026-12-04 (OTA NOT SENT); A + C HELD
- A. "Can't start" button with reason (machine not here / no parts / no crane / no permit / other) -> planner notified, job marked on board
- B. From 18:00 the phone shows Tomorrow first (machine, berth, crew, lead)
- C. Morning summary push at his shift start — roster-aware (night/standby/leave get none or the right time)
(Already done, not re-built: phone says "No work plan has been published for this week")

## 8. Checklist -> work_plans_checklist.py (3 routes) — WAITING: Ali runs the count in TablePlus
- Found: no web or phone screen calls the job checklist routes (getJobChecklist / submitChecklistResponse / completeJobChecklist unused)
- Options: A+B = safety checklist on phone + required items block Finish; C = retire the unused routes

## 9. Job templates -> work_plans_job_templates.py (11 routes) — WAITING: same TablePlus count
- Generate uses PM templates, not job templates. Options: A standard parts kit on a PM (needs Ali's IW3M kit sheet), B "Save as template" from Job Details, C retire if 0 jobs_from_templates

## 10. Settings -> work_plans_settings.py (14 routes) — ✅ MOVED + B BUILT 2026-12-04; A + C HELD
- A. Editable day budget (6 h ordinary / 8 h long) — small settings table, SHOW ALI FIRST
- B. Machine blocked on dates (equipment restrictions really used; Generate skips it)
- C. Certified skills — after Ali names the certificates

## 11. AI -> work_plans_ai.py (20 routes) — ✅ MOVED 2026-12-04 (keep all, just move)

## 12. Inspections view -> work_plans_inspections_view.py (3 routes) — ✅ MOVED + A, B, C BUILT 2026-12-04
- B. Unassigned inspections in red on the day bar; tap -> who is free (leave-aware)
- A. Same-machine warning when a job lands on a machine with an inspection that day
- C. "N new defects from yesterday's inspections" -> opens them in the pool

## 13. Admin tools -> work_plans_admin_tools.py (3 routes) — ✅ MOVED + A, B BUILT 2026-12-04
- A. Safer "Clear week": preview what goes; started jobs kept unless ticked
- B. "Check this week": duplicates, unstarted past-day jobs, crewless jobs, each with Fix

## Build order (approved plan): Generation, Crew, Jobs, Bulk, Pool, Tasks, My plan, Settings, Inspections, Admin, AI, then Checklist/Templates after the count.
Full plan: ~/.claude/plans/zippy-mixing-sutherland-of-fe2e6497-9d1f-4a31-93f0-b8e2bb0d8a83.md

## Overnight run (Ali, 2026-12-04 ~01:30): "commit and push, continue all the other one by one also do the commit and push after each one without asking i will be sleeping"
- Commit + push after EACH step (move, then build) without asking. Verify /health after each push.
- HOLD for Ali (do not build/ship while he sleeps): new DB tables/columns beyond those he approved
  (Settings A day-budget table), and the mobile OTA (`eas update`) — build phone code, do not publish.
- Skip items that need his answer: Checklist/Templates (TablePlus count), Settings C (which certificates),
  Pool A only if last night's parts numbers can't be read.

## Morning report (overnight run ended 2026-12-04 ~03:15 Baghdad)
Built + pushed (each verified: route photo identical for moves, full backend suite, web tsc/vitest):
- Moves: generation, crew, jobs, bulk, pool, tasks, my-plan, settings, inspections, admin, AI.
  Knot 4 now 12 of 14 topics · 97 of 111 routes · work_plans.py 2,368 lines (was 7,617).
- Generation A/B/C (+ Reject fix), Crew A/B/C, Jobs A/B, Bulk B/C/A, Pool A/B/C, Tasks C,
  My plan B (phone code only), Settings B, Inspections A/B/C, Admin A/B.
Changed from the plan (on purpose, explained in CLAUDE.md):
- Crew A/B in Job Details, not on the 16 px circle (a click there already removes a man).
- My plan B: a Tomorrow CARD; the phone still opens on today (night men).
- Pool C: an opt-in switch, OFF by default; whole-machine drag not built.
- Inspections B: red count + link to the assignments page (who-is-free picker not built).
Bugs found and fixed on the way: Reject removed nothing; bulk bar unreachable; restriction types the
DB refused; cleanup deleted part 2 of every split PM.
WAITING FOR ALI:
- Checklist + Job templates: run the TablePlus count, then decide (A+B safety gate, or retire).
- Tasks B + My plan C: the real shift START and END times (day / night).
- Tasks A + My plan A + Settings A: need new DB fields/table — OK to add?
- Settings C: which certificates matter (HV, crane, welding…)?
- Phone OTA for My plan B (eas update) — not sent.
- Courier: ME5K / ME5A / ME2L not refreshed since 2026-11-27 (parts tag is grey until they are).
- Noticed: clear_all_jobs deletes children by hand, not with purge_job_rows (possible FK error on Postgres).
