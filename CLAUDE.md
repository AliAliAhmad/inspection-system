# Inspection System

## Deployment

**Platform:** Render.com
**Auto-deploy:** From GitHub `main` branch

### Services

| Service | URL/Host | Description |
|---------|----------|-------------|
| inspection-api-o3hz | https://inspection-api-o3hz.onrender.com | Backend API (Flask) |
| inspection-web | https://inspection-web.onrender.com | Frontend Web (React) |
| dpg-d5uepavgi27c7395il90-a | PostgreSQL hostname | Database |

### Running Migrations
1. Go to Render Dashboard
2. Select the API service
3. Open Shell tab
4. Run: `flask db upgrade`

## Tech Stack
- **Backend:** Flask, SQLAlchemy, PostgreSQL
- **Frontend Web:** React, TypeScript, Ant Design
- **Frontend Mobile:** React Native, Expo
- **State:** React Query

## Key Rules
- Keep CLAUDE.md under 8KB. Move completed changelog entries to HISTORY.md.
- Full history in HISTORY.md (read when needed, not every time).
- NEVER commit or push to git without explicit user permission
- Always test locally first
- Support both Arabic (RTL) and English
- Use auto-fix loop: find → fix → verify → repeat
- Always explain what you're changing before doing it

## Current Issues / History
- Arabic analysis was returning English only — FIXED (bilingual prompts on all providers)
- WebSocket (flask-socketio) not installed — non-critical
- UI needs modernization and improvements

## What's Working
- Photo upload working
- Photo analysis working (English only)
- Database connected and healthy
- Deployed on Render (auto-deploy from main branch)
- AI fallback chains: 8 providers for photo, 6 for voice
- SambaNova + OpenRouter API keys configured on Render
- Together AI API key ready to add on Render

## What Needs Work

### Done — full detail in HISTORY.md
- ✅ 2026-08-24 Job hours priced from real elapsed time (`docs/job-durations.md`), pool 1,272h → 714h
- ✅ 2026-08-25 Day budget = day-shift men × 8h per team per berth (`app/services/day_budget.py`)
- ✅ 2026-08-25 Plan 2, the evening truth — carry-over books only remaining hours (`day_ripple.py`)
- ✅ 2026-08-25 Plan 3 Stage 1 — nightly urgent proposal, inline buttons, first press wins
- ✅ 2026-08-25 Plan 3 Stage 2 — the fast crew (`app/services/crew_free.py`), commit `f4aac4d`
- ✅ 2026-08-25 Urgent reach stacker offered at 3-4 men / 8h, falling back to 2 men / 12h

### Job sub-tasks / team notes — BUILT 2026-09-05, not yet deployed
- A "+" on every planned job: tickable sub-tasks/notes that survive a return to the
  pool. Full detail in HISTORY.md. Key fact: the list hangs on `sap_order_number`,
  NOT on the plan row, because `purge_job_rows` deletes the row and its children.
- `app/models/work_plan_job_task.py`, 17 tests in `tests/test_work_plan_job_tasks.py`.
- **Deploy needs:** a Render restart (`start.sh` creates the table) + a mobile OTA.

### iPad web + the trade that never arrived — FIXED 2026-09-09
- Swipe scrolls a day again; **hold-then-move is now how you drag on touch**.
- The trade showed under both teams because `WorkPlanDay.to_dict` goes compact above
  10 jobs a day and that payload omitted `work_center`. Every real day is over 10.
- `work_center` was also dropped by 12 of 13 creation paths and ignored by `update_job`.
  Backfill added to `start.sh`.
- A manually added, unstarted job can now be deleted from a published plan.
- Full detail in HISTORY.md.

### The job that came back — FIXED 2026-09-09
- `MAN-<plan>-<job>` is the app's own placeholder for a hand-typed job parked in the
  pool, NOT a SAP order. Treating it as SAP hid the delete button and showed Ali an
  order he never created. Now recognised as manual everywhere.
- Delete endpoint takes `?discard=true` — "typed by mistake" no longer parks it in the
  pool to be swept back on. Drag-to-pool still parks. A real SAP order is never destroyed.
- **⚠️ Jobs deleted BEFORE this fix are still parked in production** and may return once
  more; the button will now be on them.
- Full detail in HISTORY.md.

### Job pool filters — FIXED 2026-09-09
- Headline "Jobs Pool N" was counted after the Hourly/Calendar sub-tab filter, so the
  total changed when you switched view (5 then 7). Now stable; counts sit on the
  `Hourly (n)` / `Calendar (n)` buttons.
- App defects were hard-coded `priority:'normal'`, so a CRITICAL defect vanished under
  the Urgent filter. Now mapped from `defect.severity`.
- `MAN-…` pool rows tagged "✎ by hand"; equipment filter list sorted.
- Full detail in HISTORY.md.

### Workers could see the whole plan — FIXED 2026-09-09
- The mobile dashboard card (and a FAB action mislabelled "My Work Plan") opened the
  WHOLE yard's week to every role. Web already guarded it to admin+engineer; mobile and
  the API did not. Both doors now role-routed; `list_work_plans` and `get_work_plan`
  gated. `/my-plan` untouched.
- Full detail in HISTORY.md.

### A draft plan is invisible to the crews — WARNED 2026-09-09
- `/my-plan` matches `status == 'published'` only, so an unpublished week shows EVERY
  worker an empty day with no explanation. Cost a morning on 2026-09-09: a man was
  reported as seeing nothing and the plan simply had not been published.
- The board did say `DRAFT` — in 11px grey secondary text, which was there and was
  missed. A red `🔒 NOT VISIBLE TO THE TEAM` tag now sits beside it, but ONLY once
  `week_start <= today`; a draft for next week is just work in progress.
- `flask why-no-plan "<name|username|sap id|employee id>"` answers this from the Render
  shell, walking /my-plan's conditions in order and stopping at the first failure.
  Searches every identity field case-insensitively and suggests near-matches by name.

### Job description on the card + Arabic that stops changing — 2026-09-09
- Descriptions were translated on EVERY request through a mostly-dead AI chain, so the
  same job read differently each time. Now a `phrase_translations` store: translated once
  by `flask translate-phrases`, read-only on every screen, English on a miss.
- `flask translate-phrases` with no flags also reports the vocabulary size.
- **Ali's lever:** anything still English needs a working key — `TOGETHER_API_KEY` is
  ready but not set on Render.
- Card now shows the job description. Full detail in HISTORY.md.

### Arabic for the things a worker actually reads — 2026-09-09
- `users.full_name_ar` — TYPED by a person, never machine-transliterated. Empty falls
  back to the stored name. `User.display_name(language)` decides everywhere.
- Notes read from the phrase store, skipped when already Arabic.
- **Two levers, both Ali's:** type the Arabic names; add an API key and run
  `flask translate-phrases --apply`. Full detail in HISTORY.md.
- **⚠️ gemini-2.5-flash is a THINKING model** — reasoning tokens were charged against
  `maxOutputTokens: max(len*3, 100)`, so it thought until the budget was gone and emitted
  a fragment: `AC Issue -> مشكلة تكي`, `RS109-250HR-... -> RS`. That IS Ali's "not all the
  words are translated". Fixed with `thinkingConfig.thinkingBudget = 0` and a real ceiling.
- `remember()` now REFUSES obvious wreckage (`looks_truncated`). Threshold is 30% of the
  source length — Arabic writes no short vowels so a good translation can be far shorter
  (`General Refurbishment -> تجديد عام` is 43% and correct). It cannot catch a word cut
  mid-way at the right total length; the provider fix is what stops those.
- **`flask review-phrases --suspect` / `--forget`** — 49 rows were written before the fix;
  `--forget` deletes the bad ones so `translate-phrases --apply` redoes them.
- Google Translate (the free last resort) produced GOOD Arabic throughout.
- **⚠️ The yard's vocabulary is now HIDDEN from translators** (`protect_terms` /
  `restore_terms`). Real damage from Ali's run: `(PM)` -> `مساءً` (in the evening) on
  every phrase, `AC` -> `التيار المتردد` (alternating current), `hydr` -> `الماء` (water).
  No provider can know (PM) means Preventive Maintenance HERE. Machine codes
  (`RS109-250HR-MECH`), intervals (`2000HR`, `25/5H`) and trade abbreviations
  (HYDR/HVAC/MECH/ELEC/AC) are masked before sending and restored after — an English
  abbreviation a fitter reads daily beats a confidently wrong Arabic word.
- `review-phrases` also flags rows whose Arabic contains `مساء` / `التيار المتردد` —
  those were stored before protection existed. **`--forget` then `--apply` redoes them.**

### Photo + voice on any job, and Arabic that means what the yard means — 2026-09-09
- Ali: "when i drop a job to a day, i can add a photo, a voice so it can be clear for the
  team. the finding coming from the inspection already has them, but other jobs do not."
- Photo/voice hang on `work_plan_job_tasks` (`attachment_file_id` / `attachment_kind`)
  — the same anchor that already survives a trip through the pool. **The buttons are in
  the JOB DETAILS modal** (`JobAttachments.tsx`), NOT the `+` popover — Ali moved them
  there 2026-09-09. The popover still DISPLAYS attachments; it just cannot create them.
  A **planner** adds them, and an **assigned worker** may add evidence too but still
  cannot write plain sub-tasks.
- Sticking is the storage choice, not a feature: they hang on the SAP order, so move,
  pool round-trip and carry-over all keep them. Three tests say so explicitly.
- **The file id is checked** — must exist, must be one the caller uploaded, must match
  its claimed kind. An IDOR review caught this: an id off the wire is a request, not a
  fact.
- **`DOMAIN_ARABIC` in `phrase_translation.py`** — `(PM)` now reads `(صيانة وقائية)`,
  `AC` -> `تكييف`, `HYDR` -> `هيدروليك`. These are what the abbreviation MEANS HERE, not
  a translation of the letters. **Ali is the authority on every line; correcting one
  corrects it everywhere.** `PR` is deliberately absent — nobody has said what it means.
- Machine codes (RS109) keep their own text: a name is the same in every language.
- **`flask translate-phrases --all`** does the whole vocabulary in one run, committing
  every 10 so a rate limit mid-way loses nothing. **386 of 387 done 2026-09-09**; the one
  refusal is `ECH02-SP-(EMS)TWL INSPECTION_PB`, which is pure code and has nothing to
  translate.
- **`flask fix-phrase "<english>" "<arabic>"`** — Ali's correction, marked reviewed, never
  overwritten by any later run. This is the last mile and only he can walk it: a machine
  renders 'Fifth Wheel bushes' as شجيرات (garden shrubs) and will do so forever.
- `review-phrases` flags the everyday meanings a workshop does not want:
  شجيرات (shrubs), الإرسال (broadcasting, for the gearbox), قضية (a legal case),
  ارتداء (wearing clothes), مساء (the evening), التيار المتردد (alternating current).

### Voice was dead on every iPad — FIXED 2026-09-09
- `new MediaRecorder(stream, {mimeType:'audio/webm'})` **THROWS on Safari**; all three
  web call sites caught it and said "microphone denied". Web voice had never worked on
  an iPad. `utils/audio-recording.ts` picks a supported format — **webm stays first** so
  Chrome is byte-identical; Safari gets `audio/mp4` -> `.m4a`. Server already accepted m4a.
- `voice.api.ts` no longer hard-codes the upload name `recording.webm` — the server picks
  the Whisper suffix and Cloudinary type from that extension.
- Mic errors are now BILINGUAL (`voice.mic_*` keys in en.json/ar.json) — the checklist
  page had a translated message before and must not go backwards for an Arabic crew.
- Camera: the attachment check refused an empty mime type (`''.startswith('image/')` is
  False) — a real, confirmed rejection of ordinary photos, now falling back to the
  extension. The picker moved out of React's tree (`utils/file-picker.ts`, the pattern
  `PhotoCapture.tsx` already used) with separate **Take Photo** / **Gallery** buttons.
  **The input-lifetime theory is unproven — the iPad is the verification.**
- Web only; mobile uses `expo-av` and never had this. Full detail in HISTORY.md.

### Publish hid behind the pool + the machine that came in uninvited — 2026-09-09
- Header row had `flexShrink:0` on both button groups and no wrap, inside a column
  that is 1024-300=723px on an iPad. Publish sat at 746px — 23px past its own column,
  clipped exactly where the pool panel starts. `flexWrap:'wrap'` fixes it; MEASURED in
  headless Chrome at 768/1024 (was invisible, now visible) and 1440/1920 (unchanged).
- **Dropping a job no longer sweeps the whole machine in.** `auto_group` on
  `POST /jobs` + `/schedule-sap-order`, **default TRUE** so nothing else changes; the
  board passes false and gets `related_candidates` back, then shows `RelatedJobsModal`
  — tick-list with hours, *Only this job* / *Add selected* / *All jobs*.
- The dragged job lands FIRST, so cancel = only this job. All rows ticked on open, so
  "all jobs" is still one tap. Follow-up adds also pass `auto_group:false` or the
  planner would be asked, answer, and then be overruled.
- `_related_equipment_work()` is the ONE query behind both the list and the sweep.
- 8 tests in `tests/test_related_jobs_choice.py`. Web+backend only, no OTA.

### The worker could never see the planner's photo — FIXED 2026-09-09
- Server was always fine: `/my-plan` and `/jobs/<id>/tasks` both carry
  `attachment_url`/`attachment_kind`, and the read endpoint is open to any user.
  **The phone drew only `task.content`** — so a photo showed as a tick-box labelled
  "Photo" with no photo, which reads like a failed upload.
- New `mobile/components/JobAttachmentsCard.tsx` (view-only) in `JobDetailsScreen`,
  above the tick list. Media filtered OUT of `JobSubTasksCard`.
- **⚠️ Voice URLs go through `/upload/f_mp3/`** — Chrome records webm, Safari m4a,
  and **iOS cannot play webm**. Plus `playsInSilentModeIOS: true`. Without these two
  the fix looks complete and is silent on every iPhone.
- `_task_payload` passed no language (English planner name on one screen, Arabic on
  the other) — all 5 call sites fixed. `📷/🎤 tap for details` hint on the plan card.
- ✅ **DEPLOYED 2026-09-10** — commit `7886287`, web bundle `index-B9cZgYlV.js`,
  OTA group `1c222b02` on the `preview` channel (runtime 1.0.0). Full detail in HISTORY.md.

### SAP operations + linking a job to an order — BUILT 2026-09-11, NOT PUSHED
- **A live bug is fixed:** typing a real order number onto a manual job silently
  orphaned its notes/photos (they hang on the order number). Proven, then closed in
  `reanchor_job_tasks()` — wired into BOTH the new link endpoint and plain `PUT`.
- `POST /jobs/<id>/link-sap-order`: order must exist, attachments move, order leaves
  the pool, day re-priced with SAP hours ("show both, sap hours win").
- **Operations live in `work_plan_job_tasks`** (`source`, `operation_number`,
  `work_center`, `planned_hours` + own timer). One list holds Ali's typed lines AND
  SAP's operations, as he asked. Order state is DERIVED, never tracked twice.
- ✅ **IW49 COLUMNS CONFIRMED on production 2026-09-11.** All six guesses matched:
  `Order` / `Operation/Activity` / `Operation short text` / `Work Center` / `Work` /
  `Unit for work`. 56,941 operations on 19,375 orders read.
- **⚠️ Operations are stored ONLY for orders the app knows** (pool + on a plan,
  ~200). The first run stored all 19,375 and added 6m23s to a 3m43s sync.
  `skipped_unknown_orders` in the report makes the filter visible.
- **(PR) = waiting on a material under a purchase order** (Ali, 2026-09-11).
  NOT translated, by his instruction — already in `_PROTECTED_TERMS`. IW49 carries
  `Purchase Requisition` PER OPERATION, so the blocked LINE and the part are named;
  `waiting_on_material` flag + amber strip on the phone. A part arriving clears it.
- ✅ **CLOSED, not deferred: there is nothing to pre-mark.** Ali, 2026-09-12: "you will
  not find a open operation and close operation in the same order as we close the order
  after all finish." An order stays open until EVERY operation is done, so an open order
  — the only kind the app plans — has nothing confirmed in SAP, ever. Pre-ticking from
  `System Status`/`Confirmation` was never a feature, it was a blank column.
- **⚠️ THEREFORE the app's ticks and timers are the ONLY record anywhere** that a crew is
  3 operations into a 9-operation order. That makes "a re-sync never resets `is_done`"
  load-bearing, not polite — there is no second copy to restore from. Guarded by
  `test_no_status_or_confirmation_column_is_read`.
- `flask rebuild-pool` runs the sync now instead of waiting for 02:02.
- **Operations are on the WEB board too** (`JobOperations.tsx`, Job Details): number,
  hours, trade, timer, progress, waiting-for-material, per-operation photo/voice.
- **Ali can ADD an operation** — `operation_number` + `planned_hours` + `work_center`
  on `POST /jobs/<id>/tasks`. `source` stays `manual` so a re-sync never touches it.
  Cannot re-use a SAP number. Planners only. Board suggests 0900 upwards.
- **Photo/voice hang on ONE operation** via `parent_task_id`. Job-level panels
  exclude them; deleting an operation takes its media; an operation carrying media
  counts as TOUCHED so SAP dropping it keeps-and-flags instead of deleting.
- **Mixed-trade orders reach BOTH teams** — `widen_order_trade_to_both()` sets the
  order and its job rows to ELME when the operations span MECH and ELEC. Only ever
  WIDENS; an order SAP marked ELEC with only ELEC operations keeps that label.
  Runs on sync AND when an operation is added by hand.
- **Per-operation assignment SHIPPED 2026-09-15** (was deliberately not built; Ali chose
  it from three options with the staleness warning in front of him — see below). Order-level
  assignment is unchanged and still what the phone's trade filter reads.
- **Voice `--:--` fixed** — a browser writes the length field before it knows the
  length, so it stays unknown. `playableAudioUrl()` asks Cloudinary for `f_mp3`,
  which has a real one. Also fixes webm notes being silent on iPads.
- **⚠️ The `+` badge counts WRITTEN NOTES only** — operations arriving in the same
  list turned a quiet `+` into `0/10`. Filtered client-side AND in the plan-wide
  endpoint so the badge and the popover agree.
- ✅ **ORPHANS CLEARED 2026-09-11 13:26.** 55,381 rows from the first unscoped run
  are gone; verified by a fresh count (`safe to remove: 0`) and Ali's 9 hand-typed
  lines were 9 before and after. Table holds 1,560 operations + 9 notes.
  `flask prune-orphan-operations` (reports; `--apply` deletes; `--limit N` bounds a
  run) stays for next time. The first `--apply` removed only 2,500 before the shell
  died — the delete was one round trip PER ROW; now one `DELETE ... IN` per 2,000.
- Confirmed 2026-09-11: scope fix took the operations step from **6m23s to 2s**;
  1,560 operations on 161 orders. `waiting on material: 180` across the yard.
- Re-sync NEVER resets `is_done`/timers. A dropped operation with work on it is kept
  and flagged, not deleted.
- **⚠️ Phase 2 (`TRADE_SPLIT_BUDGET`) SHIPS OFF.** It re-prices every day in every
  week. The numbers are exposed regardless. Do not enable until BOTH `defect_mech`
  and `defect_elec` rules exist per berth — a crew with no rule gets an empty wallet.
- 1090 backend tests. Full detail in `tasks/sap-operations-and-order-linking.md`.

### A hand-typed operation vs. SAP's own numbering — FIXED 2026-09-12
- Ali: "what when i added an ope manually and the sap send the order wiyhout it, or
  the sap and app has different sectin or work center".
- **His line was always safe** — `sync_order_operations` reads only `source='sap'`
  rows, so a sync can never edit or delete one a person typed. That is also what
  made the bug possible.
- **`uq_work_plan_job_task_operation` allows ONE row per number per order** (model
  AND production via `start.sh:902`). So SAP arriving with a number Ali already used
  was not a harmless duplicate — it was an **IntegrityError**, and with ONE commit
  at the end of the function for all ~161 orders, that single order would have lost
  **the whole yard's operations import for that run**.
- Now SAP's line is **SKIPPED and named**, never renumbered (a number a crew was
  told must not move by itself) and never overwritten. Self-healing: SAP resends
  the whole file nightly, so clearing the number imports SAP's line by itself.
  `skipped_number_taken_by_hand` in the report; printed by `rebuild-pool`/`pool-status`.
- **The case no code can solve:** SAP's line for the same work usually arrives under
  a DIFFERENT number — same job listed twice, hours double-counted on the progress
  bar. `orders_to_review` names those orders. **This becomes likely the day the IW49
  variant is fixed** and hand-typed orders receive real operations for the first time.
- **An unexplained work centre now shows to EVERYONE** on the phone. `MES-WELD` is
  kept untranslated on purpose, matched neither MECH nor ELEC, and so folded away as
  "for the other trade" for BOTH crews — a line belonging to nobody.
- **`job_operations` + `job_attachments` had NO translations at all** — every string
  on the worker's operations and media cards was falling back to English. Both blocks
  added to `en.mobile.json` and `ar.mobile.json`.
- Mobile `tsc` went 5 errors → 1. Fixed: `navigate('WorkPlan')` typed as unreachable
  (a tab, not a root route — the FAB action from commit `0bb8974`); `colleagueData`
  read in a deps array 130 lines above its own `const` in `InspectionWizardScreen`;
  `EPICard`'s hand-written `t` type; a removed `expo-file-system` option.
- **Punch-list Resolve had NEVER worked** — `defectsApi.resolve(id)` sent no body and
  `app/api/defects.py:108` requires `resolution_notes`, so every tap returned 400. With
  no `onError` the row just stayed put, which reads as a slow network, not a refusal.
  Fixed with a fixed note matching `DefectKanban.tsx:396`, plus a bilingual failure
  message. **A typed note per item is still possible** — the panel already imports
  `Modal`/`TextInput` and has the assign-modal pattern to copy.
- **Mobile `tsc`: 0 errors**, down from 5.
- 1133 backend tests. Web `tsc` clean.
- ✅ **DEPLOYED 2026-09-12** — commits `ff08fb7` + `71832f8`; OTA update group
  `02091deb-492b-4108-99be-ab7d4e379639` on the `preview` channel (runtime 1.0.0,
  both platforms). API verified `{"database":"connected","status":"healthy"}`.

### A 2000-hour service contains the 250-hour one — FIXED 2026-09-12
- Ali: "2000 hrs service is a service that contain the 250 hrs task and addtional tasks".
- RS109 carries both open at once and was priced **12h + 12h = 24h** — a day and a half
  of two men booked for a visit that happens ONCE.
- `contained_packages()` in `job_durations.py` (pure, no imports) + `_discount_nested_packages`
  in the generator. The smaller package is **zeroed, never removed** — both SAP orders
  are real and both must be closed after the visit.
- **It lives in `_price_bundle`, beside the fault ride-along rule**, for the same stated
  reason: a member's price depends on the company it keeps, and nothing knows that until
  a machine's work is grouped onto one day. **The POOL keeps standalone prices** — a
  250HR really is 12h when it is the only thing open.
- **Test is DIVISIBILITY, not size.** The ladder is 250/500/1000/2000/4000 and every step
  is a multiple of the one below — which is WHY they fall due together (at 2,000 hours the
  250 is due for the 8th time). A 300 beside a 2000 keeps its own schedule and its own price.
- **Trades do not nest.** A 2000HR-MECH does not do a 250HR-ELEC's work; zeroing it would
  hide real electrical hours from the day. A silent trade agrees with anything.
- **A package of `None` never nests and never swallows** — calendar PMs, AC inspections,
  `FL327-HOURLY SERVICE`. SAP did not say which package it is.
- **A 0h job reads as a bug**, so the reason is written to the job's `notes` (asserted NOT
  to be in the generator's kwargs, so nothing is overwritten). Already drawn on board,
  phone and PDF, already translated by the phrase store.
- **⚠️ GENERATED PLANS ONLY.** Dragging both orders onto a day by hand still shows 24h —
  the same known divergence as `schedule_sap_order`. Fixing it would mean mutating stored
  hours based on a job's neighbours, which is exactly the kind of state this codebase
  avoids.
- 19 tests in `tests/test_nested_pm_packages.py`. 1152 backend tests.

### INS was priced at double its own measurement — FIXED 2026-09-12
- Ali asked "which word i do not understand?" — and looking for an honest answer found
  this. `FAULT_HOURS['INS']` was **3.0h**; `docs/job-durations.md` measures **1.5h**
  across 372 finished orders.
- **3 of the 4 with-PM figures match the document EXACTLY** (COM 2.0, DAM 1.0, ACD 2.5).
  INS was the only mismatch and was exactly DOUBLE. The document's own summary names
  only three letters as settled — INS is absent and was never confirmed.
- **One number explained two complaints.** At 3.0 an INS cost LESS alone (2.0) than
  riding with a PM, backwards from Ali's rule. At 1.5 it costs more alone, like COM/DAM.
- **The test suite had ENCODED the bug.** `TestAFaultCostsLessWhenThePMTeamIsAlreadyThere`
  asserted `('INS', 3.0, 2.0)` — a class named after the rule, holding a row that breaks
  it. Asserting figures one by one can only confirm what was typed. Now
  `test_riding_along_is_never_dearer_than_its_own_trip` asserts **the rule**, and
  `test_the_measured_medians_are_what_the_table_holds` pins the table to the evidence.
- Impact today is nil — **there are no open INS orders** (78 PRM, 128 COM, 1 DAM, 1 ACD).
- **ANSWERED 2026-09-12: COM = corrective maintenance, ACD = accident** (Ali).
  **No behaviour changed, deliberately.** ACD -> `corrective` was already right. COM ->
  `defect` is WRONG BY NAME AND RIGHT BY BEHAVIOUR: `job_type` is a behaviour bucket, and
  `defect` buys +20 priority and +10 risk in `work_plan_ai_service` plus a duration
  estimated from completed `SpecialistJob` history in `work_plan_tracking`. All three fit
  corrective maintenance. Renaming it moves **128 of 208 open orders** out of all of it at
  once and nothing looks broken — they just rank lower and estimate worse. Pinned by
  `test_com_stays_a_defect_however_wrong_the_word_looks`.
- 1166 backend tests.

### "I choose all related jobs, but not all come" — FIXED 2026-09-13
- Ali: "in drag a job to a day, i get the pop up i choose drag all related job with, but
  not all comming or displaying in the day". **"coming OR displaying" was exactly right —
  there was one of each.**
- **(1) EVERY related DEFECT was refused, always.** The board's confirm sent no
  `equipment_id` and `POST /jobs` requires one (`equipment_id is required for PM, defect,
  and corrective jobs`). Defects are listed FIRST and the web loop awaited inside ONE
  try/catch — so the first refusal left every SAP order behind it unattempted. Fixed:
  `_candidates_payload` stamps `equipment_id` on every row; per-item try/catch in
  `addChosenRelated`, which now NAMES what it could not add.
- **(2) Jobs landed in the MACHINE's berth, not the dropped one.** `schedule_sap_order`
  stored `sap_order.berth` and ignored the column; `add_job` always honoured the client's.
  `WorkPlanDay.to_dict` splits the payload into `jobs_east`/`jobs_west`/`jobs_both` and the
  board draws each separately — so the work WAS in the day and invisible where he looked.
  **It hit the dragged job too:** the optimistic card drew where he dropped, then the
  refetch moved it. Now `_normalize_berth(data.get('berth')) or sap_order.berth` — optional,
  old value as fallback, so any caller sending no berth is unchanged.
- **The sweep needed it too.** `_auto_group_equipment_jobs` takes `berth=` now; without it
  the default `auto_group=True` path re-created the split through the other door.
- **The rule, in one line: a job lands in the column you drop it on.**
- 5 new tests in `tests/test_related_jobs_choice.py`, each verified to fail without its fix.
  1178 backend tests, web+mobile `tsc` clean. Web+backend only, no OTA.

### Operations under the job on the board, and a name per line — BUILT 2026-09-15
- Ali: "is thier a way to be shown also when under the job father with an indent, so i can
  easly assign people". Operations now draw INDENTED under their job card; each row is its
  own drop target.
- **The staleness warning he accepted is engineered away.** `work_plan_operation_assignments`
  carries `work_plan_job_id` — the WEEK's row — and is in `JOB_CHILD_TABLES`, so
  `purge_job_rows` deletes it exactly as it already deletes `work_plan_assignments`. **Two
  clocks on purpose:** the operation + tick + timer hang on the SAP ORDER and survive into
  next week; the NAME hangs on the week and is cleared. Rosters change weekly.
- **Assigning to a line ALSO assigns to the job** — `/my-plan` finds a worker's week through
  `WorkPlanJob.assignments`, so a man placed only on a line would see an empty day.
- **Removing him from the JOB clears his lines** (`_clear_operation_assignments`). The
  reverse is deliberately NOT symmetric.
- **⚠️ NESTED DROPPABLE NEEDED A COLLISION-PRIORITY ENTRY.** The rows sit INSIDE the
  `droppable-job-` element, and `customCollision` checked jobs first — a drop on a line
  would have silently assigned the whole order. `operation-` now ranks above it, employee
  drags only. Pinned by `JobOperationRows.test.tsx` (the id prefix is the contract).
- An **assigned** operation now counts as TOUCHED, so SAP dropping the line keeps-and-flags
  instead of unassigning a man overnight.
- `for_jobs` eager-loads assignees + users, or `to_dict` fired 2 queries PER OPERATION;
  a test asserts ≤3 task queries for 20 operations.
- Operations travel in their **own key** on `/job-tasks` — the `+` badge still counts notes.
- Phone shows who is on each line, his own as a green **You / أنت**.
- 11 tests in `tests/test_operation_assignment.py`, 4 in `JobOperationRows.test.tsx`.
  1189 backend, 40 web.
- ✅ **IW49 FIXED AT SOURCE 2026-09-15 21:37** — the courier's new export carries open
  orders. **Pool coverage 0% → 100%** (180 of 180), 62,205 operations, and **146 orders got
  their trade label from operations** (IW39 fills almost no work centre, so the board's team
  columns changed that morning). `orders_to_review: ['700001896146']` fired for real — that
  order holds both a hand-typed and a SAP operation, and needs Ali's eyes once.
- ✅ **DEPLOYED 2026-09-15** — commit `8eca336`; API verified live by a real restart
  (502 → 200). OTA group `03da0c67-158a-4d1e-b8df-6870f6600b48` on `preview` (runtime
  1.0.0, both platforms). **Check the Render log says `Created
  work_plan_operation_assignments table`** — it is the one thing not verifiable from
  outside.
- **⚠️ UNVERIFIED: the drag on a real iPad.** The priority logic is fixed and tested; whether
  a thin indented row is a comfortable finger target is not something a test can answer.
- **Each crew's section shows only ITS lines** (fixed 2026-09-16). An ELME order is listed
  under BOTH 🔧 MECH and ⚡ ELEC — right — but every line was drawn in both, so an
  electrician read 3 mechanical lines to find his one. `belongsToTrade()`: own trade, plus
  ELME (needs both) and SUPV / unexplained codes (belong to everyone, never to nobody).
- **`minWidth: 0` stopped the letters stacking vertically.** A flex item defaults to
  `min-width:auto` and will NOT shrink below its own text, so everything beside it was
  crushed to a few pixels and wrapped one letter per line. The `overflow:hidden` +
  ellipsis only works once the item is allowed to shrink. All siblings now `flexShrink:0`
  + `nowrap`.
- **RULE A, confirmed by Ali 2026-09-16 ("yes this is how we work"): the order's people are
  the TEAM; a name on a line means that line is HIS; a line with NO name belongs to the
  team.** He had asked whether assigning both levels was "unlogic" — the data could never
  contradict (an operation's list is always a SUBSET of the order's, proven by 4 tests), but
  the SCREEN never said the rule, and a blank line meant neither "team" nor "nobody yet".
  - **The real fault: `JobOperations.tsx` showed NO per-line names at all** — so Job Details
    showed the order's people beside a list of nameless lines, two things that looked
    unrelated. That was the whole confusion.
  - Fixed as WORDING AND DISPLAY ONLY — nothing stored changed, nothing already assigned
    moved. Per-line names in Job Details; `— team` on an unnamed line everywhere (board,
    details, phone); the order's list relabelled **"Team on this job"**.
  - A name is NOT a lock: anyone on the team may still tick any line. It says who is
    expected, not who is permitted.
  - ✅ **DEPLOYED 2026-09-16** — commit `8862df8`; OTA group
    `754203db-b900-4637-9f2f-da59cca02d7f` on `preview` (runtime 1.0.0, both platforms).
- **A hand-typed operation is marked `✎` in purple** — Ali asked whether the day shows
  manual or SAP operations. BOTH. The mark matters because a re-sync can never touch his.
- **A RETRACTED day shows NOTHING from this component** (2026-09-16). A one-line summary was
  tried first (2026-09-15) and was STILL a mess — Ali reported it twice. The arithmetic: a
  column is ~160px, a job row inside an expanded bundle has ~105px left after card/block/row/
  handle, and **a job needing both trades is drawn TWICE**, once under each heading, so three
  become six rows before anything of ours is added. `dayExpanded` defaults to false, so a
  caller that forgets it shows nothing rather than something broken.
- **⚠️ UNDIAGNOSED: what the "mess" actually is.** Hiding our rows is a SAFE REVERT, not a
  diagnosis — a screenshot was requested and not yet seen. The doubled job rows in a narrow
  expanded bundle are pre-existing and may be the real cause.
- **Either of them can tick an operation finished** (Ali, 2026-09-15). `_may_tick` always
  allowed engineers/admins; the board only offered Finish once a timer ran, so a line the crew
  did yesterday could not be ticked. **Mark done** now sits beside Start, and **asks for the
  hours** — finishing an unmeasured line would otherwise record ~0, a confident wrong number
  beside the measured ones. One tick, `done_by_id` says which of them. Also lets anyone correct
  a timer left running overnight (19h clock, 3h work).

### An engineer assigns an inspection team and nobody else sees it — 2026-09-16
- Ali: "haidar ghulam assign inspection for team but for me kept unassigned".
- **ROOT CAUSE FOUND — the word "engineer" in his report was the clue.** The dropdown on the
  ENGINEER's page offered every active inspector, **including men on approved leave for the
  list's target date**. The server refuses those (`<name> is on leave on <date>`), the error
  handler showed only "An error occurred", nothing was written, and the row correctly stayed
  unassigned for everybody else.
  - **The ADMIN page has always got this right** — it fetches roster day-availability and
    marks such men red with "On Leave". The engineer's page never did. That asymmetry is
    exactly why it was engineers who hit it.
  - `/users/for-assignment` does carry `is_on_leave`, but that is a **TODAY** flag and a list
    is usually for tomorrow — and the engineer page never read it anyway (0 uses).
  - Fixed: the engineer page now fetches day-availability for the OPEN list's date+shift and
    renders on-leave men as `🔴 <name> — On Leave`, **disabled**. Safe to disable because the
    roster's conditions are IDENTICAL to the server's (`status='approved'`,
    `date_from <= target <= date_to`), so a greyed man is exactly a refused man.
  - `Collapse` made controlled + `accordion` so only the open list is queried: one request,
    not one per list.
  - Hypothesis (b) RULED OUT from the code: daily generation dedupes asset types via `set()`
    and returns early if the list exists; the 1:05 PM follow-up task creates only
    `status='assigned'` rows, so it cannot produce the unassigned row Ali saw.
- **What IS proven and fixed: the refusal reason was being thrown away.**
  `TeamAssignmentPage.tsx` read `err.response.data.error`, but the API returns
  `message` (`app/exceptions/api_exceptions.py` sets `rv['message']`). So all seven real
  reasons — "X is on leave on <date>", "Assignment cannot be reassigned in current status",
  "User is not an inspector, specialist, or maintenance" — became **"An error occurred"**.
  An engineer seeing that would reasonably think it was a glitch and walk away.
- **Same bug in 30 places / 15 files**: leaves (every manager and modal), bonus requests,
  review detail, pause approvals, create job, engineer job detail. All fixed ADDITIVELY —
  `data?.message || data?.error || fallback` — because `'error':` IS genuinely returned by
  `approvals.py` and `auto_approvals.py`, so the fallback is load-bearing.
- `LoginPage.tsx` and `AiAssistantChat.tsx` deliberately NOT swept — different shapes.
- The read path is innocent: `/lists` has **no per-user filter**, both pages hit the same
  endpoint, and the hard-coded `.limit(50)` is identical for everyone.
- Web only, no OTA — every mobile site already read `message`.
- **No `flask why-unassigned` needed** — the cause is now visible in the UI itself.
- **⚠️ STILL UNVERIFIED against production data.** The chain is proven in code, not yet
  confirmed by the row Haidar actually touched. If a check ever shows `status='assigned'`
  with an `assigned_at`, there is a second bug on the read side.

### A supervisor for a job — BUILT 2026-09-23, phone part still to come
- Ali: "we need to have the option to have supervisor for the job, is it already thier?"
  Partly: `is_lead` is a WORKER who leads, and `WorkPlanJob.engineer_id` existed but
  **nothing in the backend ever read it** (`job_showup.py` touches `EngineerJob`, a
  different model). A pure label.
- **He chose a WATCHER, not a worker** — responsible for the job, doing none of its lines,
  told when it starts and finishes. And **any senior person may supervise**: engineer,
  admin, specialist, maintenance. Inspectors deliberately excluded.
- **⚠️ THE FIELD IS STILL `engineer_id` ON THE WIRE, ON PURPOSE.** Because nothing read it,
  it was free to BECOME this rather than earn a second column beside it — two records of
  one fact is what this codebase keeps refusing. Renaming the payload would break the
  mobile app until an OTA and buy nothing. Only the DISPLAY says "Supervisor". See
  `SUPERVISOR_ROLES` in `app/api/work_plans.py`.
- **THE INVARIANT: naming a supervisor costs a day NOTHING.** He gets no
  `WorkPlanAssignment` row, so he is never counted by `bundle_man_hours`, the day budget,
  `_step_assign`, the board avatars or any "unassigned" count. Two tests pin it. Giving him
  an assignment row would silently turn a watcher into a man the planner thinks is busy.
- **Start/finish notifications did not exist for ANYBODY** — `notify_engineers_for_job`
  fired only on pause. Now called at `/start` and `/complete`, **after the commit** (the
  helper commits, and a notification must never roll back a man's work — same reasoning
  already written into `complete_job`). Planner + supervisor, **deduped**: he is very often
  the same person, and being told twice teaches people to stop reading notifications.
- The web dropdown's roles MATCH `SUPERVISOR_ROLES` exactly — offering people the save
  would refuse is the bug that cost a morning on the inspection assignment page.
- ✅ **His phone: DONE.** `/my-plan` gained `supervised_jobs` + `total_supervised` — a
  SECOND list built in the same loop (the days are already eager-loaded; a separate endpoint
  would repeat the week resolution, the joins and the publish check for nothing). He still
  gets no assignment row.
  - **⚠️ THE SECTION IS NOT TIED TO THE SELECTED DAY TAB, and must not be.** A pure
    supervisor has NO jobs of his own, so `selectedDay` is undefined for him — anything hung
    off it renders nothing, and he opens his phone to a blank screen while watching six
    jobs. It lists the whole week on its own.
  - Smaller payload than a worker's: machine, job, **who is actually on it**, and whether it
    has started. Status comes from `job.tracking` — `WorkPlanJob` has no status column.
  - Purple, matching the 👁 on the board. `أعمال تشرف عليها` in Arabic.
- ✅ **DEPLOYED 2026-09-23** — commits `67e2b00` + `9b28749`; OTA group
  `c2decaaf-7f05-4a39-9cb3-a5ed5c38facc` on `preview` (runtime 1.0.0, both platforms).
- **He can TAP a watched job** (Ali, 2026-09-23). `get_job_details` refused anyone who was
  neither admin/engineer nor ASSIGNED — and a supervisor is deliberately neither, so a
  maintenance-role supervisor would have tapped his own job and been told "You are not
  assigned to this job". Now `assigned or supervises`. Not a widening of powers: enumeration
  is still impossible because `engineer_id` is set by a planner and cannot be guessed into.
- **⚠️ WHAT HE MAY DO, AND THE LINE:** look at everything, **and add a photo or voice note**
  (Ali confirmed the widening 2026-09-23). He may **NOT tick and may NOT run a timer**, and
  that is not caution — a tick is the worker's record of his OWN work and, since SAP holds no
  partial progress for an open order, **it is the only record anywhere** that a crew is 3
  operations into a 9-operation order. A supervisor ticking makes it stop meaning "the man
  did it".
  - `_may_tick` (tick, timer) UNCHANGED — planners or the assigned team.
  - `_may_attach` (photo, voice) = `_may_tick(...) or job.engineer_id == user.id`. Only
    `add_job_task` uses it; `update_job_task` and `job_task_timer` stay on `_may_tick`.
  - The existing second guard in `add_job_task` (non-planner must supply
    `attachment_file_id`) already keeps him to evidence — he cannot write sub-tasks or
    operations. Nothing new was needed for that.
  - Verified by wrongly widening `_may_tick` and watching both NOT-tests fail.
- **Any job can have a supervisor now** (Ali, 2026-09-23: "any job should have supervisor").
  Until then the field existed ONLY in the "Add Job Manually" window — almost no real job goes
  through it; everything comes from SAP or the generator. Job Details SHOWED the supervisor
  but could not change it, and **the whole card was hidden unless the job already had one**
  (`difficulty || engineer_name || engineer_id` — now `|| isDraft`). A loop with no way in.
  The server was always ready: `PUT` has accepted `engineer_id` since the field existed.
  - Inline `Select` in Job Details, the same shape as the Berth transfer beside it.
  - **Draft only — Ali's choice.** He was offered a narrow exception for this one field (it
    changes no hours, no assignment, nothing a crew sees) and kept "published means frozen"
    whole. `test_a_published_week_still_refuses` pins it. **Name supervisors before
    publishing.**
- **Deliberately NOT built: "mark job done" and reassignment for a supervisor** — the first
  is a worker's or planner's call, the second is planning and he may not be a planner.
- **Deliberately NOT built: the 685 MES-SUPV operations stay team lines.** Ali chose a
  named watcher (option A), not "supervision is a line someone owns" (option B). Linking
  them is a small addition on top of per-operation assignment if he ever wants it.
- 32 tests in `tests/test_job_supervisor.py`; the dedupe and the tick boundary both verified
  by breaking them. 1231 backend, 55 web, both `tsc` clean.
- ✅ **TAP + PHOTO DEPLOYED 2026-09-23** — commit `a772c5c`; OTA group
  `6135ecb8-6d35-400f-9bcb-5ff8b4c2361f` on `preview` (runtime 1.0.0, both platforms).
  The first `eas update` FAILED with `Asset processing timed out`; a plain retry worked.
  Worth knowing: a failed OTA leaves the pushed commit live with no phone half.
- Plan: `tasks/supervisor-on-a-job.md`.

### Changing a crew on a PUBLISHED week, and a supervisor asking — DEPLOYED 2026-09-24
- Ali: "how the supervisor can change the employee already assigned to a job, is the plan
  should be in edit mode or no issue if in publish mode???" then "this need the admin or the
  planner approval". Who can plan: **engineers and admins** (`PLANNING_ROLES`).
- **Before:** every assignment door refused a published plan, so one name change meant
  **Revise → the whole week turns draft → it vanishes from EVERY phone** (`/my-plan` reads
  published only) until re-published. The same trap as 2026-09-09.
- **His five answers:** (1) a planner changes the crew of a published job directly, only while
  nobody has started it; (2) a non-planner supervisor only ASKS; (3) any engineer or admin
  approves, first press wins; (4) in the Approvals inbox + a notification — **engineers now
  enter the inbox, crew changes ONLY**; (5) a job that starts while a request waits cancels it.
- **All the rules live in `app/services/crew_change.py`** so the direct swap, the approval and
  the auto-cancel cannot disagree.
- **⚠️ "STARTED" READS TWO RECORDS.** A line's timer does NOT touch the job's tracking row (by
  design, `job_task_timer`), so tracking alone would say "not started" while a man is 3h into
  line 0010. `job_has_started()` = tracking worked OR a line running now OR a line started/ticked
  **on or after this job's day** — lines hang on the SAP order and outlive the week, so a
  carried-over order half done last week must not lock this week's crew for ever.
- **⚠️ THE INBOX TYPE FILTER IS ENFORCED ON THE SERVER** (`_approver()` in `approvals.py`), in
  list, counts AND bulk-action. Hiding tabs would have let an engineer POST `{"type":"leave"}`.
  Test `test_engineer_cannot_approve_a_leave`; verified by breaking it.
- The four doors (`assign_user`, `unassign_user`, operation assign/unassign) use
  `assert_crew_editable`. `bulk_assign_users` stays **draft-only** — a bundle drop is planning.
  On a published week the server now **refuses a man on leave that day** (the board's leave check
  was browser-only) and **tells** the added/removed man, Arabic written by us.
- A replacement **inherits the lead role**. The removed man's LINES are cleared and deliberately
  NOT handed over — Rule A: an unnamed line is the team's.
- `/start` and a line timer's start/finish cancel pending requests and tell the supervisor; a
  plain tick is caught when a planner presses Approve (re-checked, saved as `cancelled`).
- Table `work_plan_crew_change_requests` (in `start.sh` + `JOB_CHILD_TABLES`).
- Web: Job Details has **+ Add a person** and remove on a published plan (the drag stays
  draft-only); Approvals shows **Crew change**; My Work Plan shows **Jobs you watch** with
  **Ask to change crew** (menu now also for `maintenance`). Phone: `CrewChangeCard` in Job
  Details, shown only when the server says `can_request_crew_change`.
- **Fixed on the way:** removing a man in Job Details left his name on screen until reopened.
- 30 tests in `tests/test_crew_change.py`. 1261 backend, 55 web, web+mobile `tsc` clean.
  **Deploy needs:** push (Render restart creates the table) + a mobile OTA.
- ✅ **DEPLOYED 2026-09-24** — commit `95b9758`; OTA group
  `44c39d2a-bb74-492c-ae84-e8ddb509ea35` on `preview` (runtime 1.0.0, both platforms).
- Plan: `tasks/crew-swap-on-published.md`.

### Supervisor on the phone, done properly + changeable on a published week — DEPLOYED 2026-09-24
- Ali asked what a supervisor sees on the phone. Checking found TWO gaps in what was already
  shipped, and he said "fix both, and make supervisor changeable until job starts".
- **Gap 1 — he was shown buttons he may not use.** Start/Pause/Finish and the tick box were
  drawn for everyone; the server refused him (`_may_tick`) with an error. `get_job_details`
  now returns **`can_tick`** and **`can_attach`** from the SAME functions the endpoints use;
  `JobOperationsCard` / `JobSubTasksCard` take `readOnly`.
- **Gap 2 — "he may add a photo or voice note" was server-only.** `_may_attach` allowed it
  since 2026-09-23, but the phone had NO add button for anyone (JobAttachmentsCard is view-only).
  New `mobile/src/components/JobEvidenceButtons.tsx`: 📷 camera/gallery, 🎤 record (2-min cap,
  .m4a), upload to `/api/files/upload` then `jobSubTasksApi.add(...)` — the web's two steps.
  Shown when `can_attach`, so the **assigned crew gets it too**.
- **Supervisor on a published week:** `update_job` accepts a body of **exactly
  `{engineer_id}`** on a published plan while `job_has_started()` is false. Any other field
  alongside it → the old refusal (test `test_every_other_field_stays_frozen`). Both the new and
  the old supervisor are told. This REVERSES the 2026-09-23 "draft only" — Ali's call; the old
  pinned test was replaced, not deleted silently.
- Web Job Details Supervisor dropdown now shows on a published plan too.
- 1266 backend tests, web 55, web+mobile `tsc` clean. **Needs push + OTA.**
- **⚠️ UNVERIFIED on a device:** camera, gallery, microphone permission and the upload.
- ✅ **DEPLOYED 2026-09-24** — commit `8692520`; OTA group
  `724a9e82-0b75-4be7-bbb8-b9669339d155` on `preview` (runtime 1.0.0, both platforms).

### Names on the board: Ali.K.A.A, not Ali — DEPLOYED 2026-09-24 (commit `c3dbe7a`, web bundle `index-DWR8OHUj.js`)
- Ali: "the job pool shows only the employee first name which make me confuse, please add
  the first name and the family name letter, example ali.k.a.a".
- `frontend/apps/web/src/utils/short-name.ts` → `shortName()`: first name whole, then the
  first letter of every other part (`Ali Kadhim Abbas Ahmed` → `Ali.K.A.A`; Arabic works).
  6 tests in `short-name.test.ts`.
- Replaced every `.split(' ')[0]` on the planning board (12 places): team pool, leave
  summary, lead names on cards, calendar blocks, inspection bar, drop warnings. Dashboard
  greeting / profile / users page untouched — not the board.
- Pool name gets `minWidth:0` + ellipsis so a long one cannot push the week dots off; the
  tooltip already shows the whole name. Web only — the phone shows full names.

### Supervisor box moved up + drag-and-drop supervisor — 2026-09-24, NOT PUSHED
- Ali could not find where to assign a supervisor. It was live but the LAST section of Job
  Details, below the operations list, photos, hours and berth. Moved to just above "Team on
  this job", label now purple `👁 Supervisor`. Web only.
- **Drag-and-drop supervisor** (Ali: "make the supervisor assign also like the team assign
  drag and drop"): the Lead/Member pop-up has a third button, **👁 As Supervisor** — a PUT of
  `engineer_id` per job (`supervisorMutation`), never an assignment row. Disabled for
  inspectors (SUPERVISOR_ROLES) and for a man already WORKING on the job ("watches, not one of
  the workers"); on a bundle it covers only the jobs he is not working on, and says so. Shows
  "replaces: X" when a job already had a supervisor. Drag is draft-only as before; on a
  published week use the Job Details dropdown.

### GitHub checks were red on every push — FIXED 2026-09-24, NOT PUSHED
- "Web Frontend — Typecheck, Build & Deploy Guard", "Security Audit" and "Nightly" failed in
  ~12s on EVERY run since at least 2026-09-16: `Error: No pnpm version is specified.`
  `pnpm/action-setup@v4` needs a version and there is no root package.json. Added
  `with: version: 10` to all three (playwright.yml already had it).
- Running the guard's steps locally BEFORE pushing found the next failure it would have hit:
  `roles.test.ts` expected 5 roles; `maintenance` was added (5e402d6) and the test never was.
  Updated to 6. Shared 98 tests, web tsc, web build all pass locally.
- **⚠️ Still red, NOT fixed: `playwright.yml`.** `work-planner-dragdrop.spec.ts` logs in to
  `http://localhost:3001` and the workflow never starts a backend (`ECONNREFUSED ::1:3001`).
  Needs a backend service in CI or the spec skipped there — a decision, not a one-liner.
- None of these ever blocked Render; they only meant the safety checks checked nothing.

### Filter audit, web + phone — DEPLOYED 2026-09-25 (commit `8c21cc6`, OTA `366ffc9b`)
- Ali: "some of the filters ... are not working ... shows error or nothing showing ... check all
  the filter ... and fix the ones not working". Three read-only audits traced every filter
  screen → param → server; ~60 real faults. Full list: `tasks/filter-audit-2026-09-24.md`.
- **The two behind "error, I don't know why":** (1) the rate limiter keyed on the address and
  Render's proxy made EVERYONE one address — the company shared 200 req/min (login 5/min), any
  screen 429'd at random. Now per user (`rate_limit_key`, access OR refresh token) +
  ProxyFix x_for=1; login per address+email (`login_rate_limit_key`) — the yard is one Wi-Fi
  address, so per-address alone still locked everyone out at shift start. (2) User search
  filtered on `User.employee_id`, which does not exist — EVERY search was a 500.
- **Hidden crashes found on the way:** monitor follow-up lists (`equipment_number`), Overdue ageing
  (`scheduled_date`) — both columns that do not exist.
- **Missing routes the screens called:** /leaves/pending, /materials/reservations,
  /notifications/analytics, /notifications/groups, /performance/*?user_id=, running-hours export.
- **Mobile load-more replaced the list** on 9 screens → `usePagedList` (useInfiniteQuery).
- Mobile week overview never showed web plans (Sunday vs Monday) → range match.
- `0 || fallback` sorted urgent/critical as normal in 3 places → `??`.
- ~95 new tests. 1361 backend, 61 web, 98 shared, both `tsc` clean. **Needs push + OTA.**
- **Deploy order: push, wait for /health 502→200, THEN the OTA** — the phone now sends comma
  lists and calls routes the old server does not have.
- **Open for Ali:** equipment restrictions (screen types ≠ DB types, and nothing reads them);
  Daily Review Day/Night does not change the job list; performance AI reads monthly rows never
  written.

### Admin sets a new password from Edit User — DEPLOYED 2026-09-25 (commit `8c21cc6`)
- Ali asked for a user's password. Passwords are stored HASHED and can never be read back, so
  the fix is SETTING a new one. `PUT /api/users/<id>` always accepted `password` (admin only)
  but the Edit User window had no box, and the server had no length check.
- Web + phone Edit User: optional "New Password" (hidden input, `autoComplete="new-password"` so
  the browser does not paste the ADMIN's saved password). Empty = unchanged; min 6 on the server
  too. Not stripped (a space is a real character). 4 tests in `tests/test_admin_sets_password.py`.

### Board showed last week's background plan (24, 26, 27) — DEPLOYED 2026-09-29 (commit `dda791c`, OTA `90b2ad91`)
- Ali: "why the current week planning showing only 24,26,27 date?" Caused by the 2026-09-24
  filter audit: `list_work_plans` was widened to "any plan CONTAINING week_start" so the phone
  (asking Monday) found Sunday plans. But the inspection-list generator makes background
  MONDAY-start plans (`inspection_list_service.py:391`, `inspection_assignments.py:30`) with days
  only on list dates. Web asked Sunday 27 → got the background Mon 21–Sun 27 plan.
- Fixed: server back to EXACT week_start; the phone now asks for the SUNDAY (as the web does).
- **⚠️ Still true, untouched:** those background Monday plans exist and hold the inspection jobs.
  The board hides inspection jobs (InspectionSummaryBar), so they are invisible — but they are
  real rows in a second "week" nobody sees. Ask Ali before merging or deleting them.

### Knot report fixes 1, 2, 3, 5 — DEPLOYED 2026-11-25 (main `4c60f6c`, 3 commits from `aaaa742`)
- Live check: /health 502 at 00:53, 200 at 00:54, database connected; login + work-plans routes answer.
  **Not yet seen:** the Render log lines for the 7 columns and the sample admin. No OTA needed.
- **Knot 1 FIXED — a night man is never staffed onto day work** (Ali: "he is in the night and
  the day work is for the morning shift"). The generator had its own 70-line copy that skipped
  only off/leave. Now ONE rule, `day_budget.unavailable_by_date`, used by the wallet, the
  generator and place_one. Test fails on the old code (verified).
- **Knot 2 FIXED — role lists written once** in `app/utils/roles.py` (`PLANNING_ROLES`,
  `SUPERVISOR_ROLES`, `CREW_ROLES`); `/users/for-assignment` uses `CREW_ROLES`. The web's two
  copies became one `SUPERVISOR_ROLES`. `tests/test_roles_single_source.py` fails on a 5th copy
  or a web/server mismatch (verified by breaking both).
- **Knot 3 FIXED — "hand-typed job" decided by the server only.** `app/utils/manual_jobs.py`;
  every job (full AND compact) and pool order carries `is_manual`; the web reads it.
- **Knot 5 — guard only.** `tests/test_schema_is_built_somewhere.py`: a model table/column that
  no migration and no start.sh line creates fails the build. Moving start.sh into migrations
  stays a later decision.
- **✅ FIXED — 7 model columns nothing created** (all from commit `b977943`, 2026-02-10):
  `inspection_routines.frequency`, `job_template_checklists.question_ar/fail_action/fail_action_ar`,
  `equipment_restrictions.is_permanent`, `scheduling_conflicts.resolution/is_ignored`. Migration
  `u1v2w3x4y5z6` adds each ONLY if missing (production may hold some); flags default FALSE so old
  rows stay in `is_ignored == False`; `frequency` left NULL (web reads it as 'daily'). Downgrade is
  a no-op on purpose. `KNOWN_GAPS` is now empty. 5 tests in `tests/test_migration_seven_columns.py`.
  **⚠️ Run on SQLite only — not yet on Postgres.** After deploy, check the log for `... ADDED` /
  `already present` lines, and that `flask db upgrade` printed no WARNING.
- **✅ FIXED (Ali chose A + C) — SECURITY: `start.sh` reset every user's password to their SAP id
  on EVERY boot** (since commit `00317b9`, 2026-02-21, a one-time go-live step never removed),
  and recreated `admin@company.com / admin123`. Now start.sh sets no password and creates no
  user; the sample admin is DISABLED on boot only while it still has `admin123`. New staff
  unaffected: `import_team` already gives SAP id + must_change_password. 5 tests in
  `tests/test_start_sh_never_touches_passwords.py` run the REAL boot block; 4 fail on the old one.
  The deploy that carries this boots with the NEW start.sh, so the old reset never runs again.
  Passwords already reset to SAP ids stay that way until each person changes theirs.
- **Deploy log 2026-11-25 confirmed:** 6 of the 7 columns were really MISSING in production
  (`frequency` already present) — conflicts, restrictions and template checklists had been
  failing. `admin@company.com` still had `admin123` and was DISABLED on boot.
- **Second reset found in that log, FIXED (not yet pushed):** `start.sh:404` set
  `sara@company.com` to `sara123` by raw SQL on every boot (since `daa22ef`, 2026-02-07). It
  slipped past the guard, which checked only `set_password(`/`User(`. Removed; the guard now
  also refuses `password_hash`, `generate_password_hash`, `UPDATE users`, `INSERT INTO users`.
  Ali: sara is not a real person — start.sh now disables it on boot while it still has
  `sara123`, the same rule as the sample admin (one loop over both sample accounts).
- **Noticed, not fixed:** every `python -c` step in start.sh builds the full app and starts the
  31-job scheduler (4 times per boot); "Created <table> table" prints on every boot even when
  the table exists.
- **Residual, not fixed:** an already-logged-in session is not cut when an account is disabled —
  `get_current_user()` does not check `is_active`. `flask seed-admin` (manual only) still makes
  `admin@inspection.com / Admin1234`. `run.py` / `seed_data.py` are local-dev only.
- **Knot 4 (split `work_plans.py`) — OPTION C, Ali 2026-11-25.** New work-plan features go in
  their OWN file; before changing a topic still in `work_plans.py`, MOVE it out first as its own
  checked step, then change it. Never move and change together. **After every move, tell Ali the
  progress** (topics / routes out of 122 / lines left). Map, checks and progress table:
  `tasks/split-work-plans.md` — READ IT before touching `work_plans.py`.
- 1390 backend tests pass; web 61 + web/mobile tsc clean.

### SAP order number on the board and in Job Details — 2026-11-25
- Ali: "why the SAP order number is not showing in the PRM orders ... even the defect from sap",
  then "when i double click over the job on pool or day its card shows No SAP order number".
- **Job Details read only `sap_order_number`; a pool order carries `order_number`** — so EVERY
  pool order said "No SAP Order Number". Now `sapOrderNumber()` (`utils/sap-order-number.ts`)
  reads either, and the window says WHY there is none: hand-typed / inspection defect (grey)
  vs really missing (red).
- Pool card lost the number in the 2026-02-09 sidebar redesign (`193ab97`); the day card never
  had it. Both now show a grey `#7000…` line for every SAP order, faults included.
- A day job with no number is real: "Copy from previous week" drops it ON PURPOSE
  (`work_plans.py:4398`). Not changed. Web only; `work_plans.py` untouched (knot 4: 0/14).

### Generator placed work on days already over — FIXED 2026-11-25, NOT PUSHED
- Ali: "today i start a new plan but the plan schedule jobs for the past days it is unlogical".
  `_step_distribute` took EVERY day of the week. Now only days >= `first_placeable_date()`
  (Baghdad today; today itself still counts). Test fails on the old line (verified).
- **Changed same day: the automatic plan starts TOMORROW** (Ali: "it start from today he should
  start from tommorrow"). `first_placeable_date()` = Baghdad today + 1. Only the generator uses it;
  Telegram urgent / place_one can still put work on today. Generating on the last day of the week
  places nothing (tested, no crash).
- Tests plan fixed past weeks, so `tests/conftest.py` freezes `first_placeable_date` to
  2000-01-01 for every test; a test about past days sets its own date.
- **Not checked:** the older `auto_schedule` and `/ai/auto-schedule` routes in `work_plans.py`
  may have the same habit. Jobs ALREADY placed on past days this week are not moved.

### A day is planned to 6 real hours a man, not 8 — 2026-11-25, NOT PUSHED
- Ali: "i feel that we are over planing jobs in the day" → crews don't finish; a man does
  "about 6 hours" after travel, breaks, permits, waiting. Teams are 3-4 men.
- He chose "keep 2h spare": ORDINARY placement fills to men x `PLAN_HOURS_PER_MAN` (6); LONG
  jobs (big-PM split, urgent big crew) still use men x `MAN_HOURS_PER_DAY` (8).
  `Wallet.remaining_for_ordinary()`; `_wallet_fits(..., long_job=)`.
- **Work bigger than a whole 6h day gets an EMPTY day with the full shift** — without that rule a
  2-man PM + riding fault (13 > 12) was planned on NO day at all (caught by 2 existing tests).
- **⚠️ "8" means two things:** the BUDGET (now 6 for ordinary work) and the SHIFT CLOCK (still 8:
  when a job splits, urgent 3-4 men / 8h). Changing both broke 42 tests — a reach stacker's 8h
  first day could never fit a pair. Kept apart on purpose.
- **Not changed:** Telegram urgent / make-room (`place_one`, `urgent_watch`, `day_ripple`) and
  `crew_free` still use the full 8h. The board's "how full is this day" display still shows x 8.
- 3 tests re-sized to the new arithmetic (same rule tested); 2 new. 1396 backend tests.

### Overdue hours never showed on hourly PMs — FIXED 2026-11-25, NOT PUSHED
- Ali: "the PRM overdue hrs for the hourly base service is not showing".
- **Two opposite signs.** The nightly SAP sync (`_priority_for`) stores hours PAST the service as a
  POSITIVE number; the phone and 4 server readers agree. The web (`utils/overdue.ts`) and the
  generator's `_overdue_bonus_hours` read positive hours as "still to go". So the board hid every
  hourly badge, and the generator gave a PM 400h past due NO overdue bonus.
- Fixed the two readers, not the writer: positive = overdue for days AND hours. The 24h lead
  window is kept, mirrored (negative = hours still to go; the sync never stores those today).
- `tests/test_work_plan_overdue.py` was re-signed (it pinned the old sign); new
  `utils/overdue.test.ts`. Both new tests fail on the old code (verified).
- **⚠️ Not checked against production data:** an hourly order whose meter cannot be read is stored
  with NO overdue figure, so it shows no badge by design. Old Excel imports (if any) used negative.

### One due rule for both PM clocks — 2026-11-25, NOT PUSHED
- Ali: overdue = (since last service) − (interval − 10% compliance range). Hourly = hours run
  (IK17 since the plan's last IW39 finish date), due at **225h**. Calendar = days since the plan's
  last finish, due at **interval × 0.9** (3-week → day 19, monthly → day 27). Never mixed: one
  plan, one clock. `due_point()`, `calendar_interval_days()`, `calendar_days_overdue()` in
  `sap_order_parser.py`; used in `_priority_for`.
- Calendar intervals are read from the NAME (SAP does not export IP24; plan file's Interval is
  empty): 3-Week(s) → 21, Inspection AC System → 30, MECHANICAL INSPECTION on TR → 30. Anything
  else keeps the OLD number. A known-not-due calendar order stores **0**, not None.
- Generator now KEEPS the sync's stored number for calendar PMs (was: today − Basic start date).
  Priority tiers unchanged — a badge and a priority can now disagree.
- **Not done, Ali's answers:** SV "MECHANICAL KM SERVICE" is by KILOMETRES (needs km readings +
  interval); WBO "MECHANICAL RH SERVICE" is running hours but **IK17 has NO WBO readings** — do
  not flip it to hourly in the plan file until the courier exports them.
- **Courier (planned, not built):** per order, SAP's own overdue + unit + sign; app takes the
  higher. Watch: the sample export is "YTD" — on 1 January every plan would lose its last finish.
- 25 tests in `tests/test_due_point_rule.py`; the 5 behaviour tests fail on the old code. 1424 pass.

### The planner's PRM overdue list — ✅ DEPLOYED + VERIFIED 2026-11-25 (commit `40da84a`)
- Courier file `Source file / PRM_Overdue.xlsx` (planner's PM-MES-WEEK mail; spec
  `SERVER_PRM_OVERDUE.md`, delivered through the courier the same day). `app/services/prm_overdue.py`
  parses it (exact folder+name, NEVER `LIKE`: `_` is a wildcard, so `%PRM_Overdue%` matched the
  spec .md); `GET /api/prm-overdue` in its own `app/api/prm_overdue.py`, PLANNING_ROLES only.
  New upload REPLACES the list; header-only = nothing overdue; `available:false` = never delivered.
  Parsed once per file (in-memory, keyed by id+sha), stamps `parsed_at`. No schema change.
- Web: header button "PRM overdue (n)" → list with "Plan mail received …" + stale warning (> 8 days);
  red "PRM overdue 91 h" tag on pool cards, day cards and Job Details (`PrmOverdue.tsx`), matched
  by the plant code at the start of the equipment name. Ali: BOTH numbers side by side — the
  app's own badge is untouched. Phone: later (needs an OTA).
- **Section 5 (spec):** on 2026-11-25 the endpoint must return TT058 91, TT059 51, TT055 47,
  TT054 20, TT021 6. ✅ **Passed on production** 2026-11-25 18:21 UTC via `current_list()` in the
  Render shell: available, week 46, mail 2026-11-22 22:27, not stale, exactly those 5 rows.
- 14 tests `tests/test_prm_overdue.py`, 3 `PrmOverdue.test.ts`. 1438 backend, 72 web, 98 shared.
- **v2 file (2026-11-26) ✅ DEPLOYED + VERIFIED, commit `70326c0` — prod returned `True 46 16 5`:** PC now sends EVERY hourly row of the mail + column J
  `Due (h)` in SAP's sign (-91 = overdue, +12.82 = to go). Rows carry `due_hours`,
  `is_overdue`; payload `overdue_count`; sorted most negative first. J wins over E; a v1 file
  (no J) still reads as all overdue. Board: red `PRM -91 h`, amber `PRM due +12.82 h`, badge
  counts late only. PC's check: week 46 = 16 rows, 5 overdue. 20 backend tests, 5 web.
- **Generator uses the MORE LATE number (Ali chose A, 2026-11-26, DEPLOYED `d770e9c`).** Hourly PM:
  `max(app's overdue_value, planner's hours late)`, matched by ORDER NUMBER
  (`prm_overdue.late_hours_by_order()`). Can only raise, never lower. A stale (> 8 days) or
  broken list gives nothing. Calendar PMs never touched.
- **Winner leads the machine's day (Ali, 2026-11-26, DEPLOYED `d770e9c`).** Hourly + calendar PRM on one
  machine still go on the same day; `_winner_first` orders them: an OVERDUE hourly PRM first
  (most hours late first), otherwise the higher score (= the more overdue). Order only — the
  group's day is still set by its most urgent member. 32 tests in `test_prm_overdue.py`.
- **Score ties break by lateness (Ali OK, 2026-11-26, DEPLOYED `a3dbc06`).** The score caps at 100 and every
  urgent hourly PRM hits 100 once due, so TT058 (91h) tied TT021 (6h) and ties fell to DB order.
  `_urgency_key`: score, then overdue hourly PRM first (most hours late), then most days late. Used
  by `_step_bundle` AND `_apply_recipe_ordering` (it re-sorted by score alone). 37 tests.

### Rule 1 — oldest last PM breaks ties — BUILT 2026-11-27, NOT PUSHED
- Ali (grilled): fewer breakdowns, no machine forgotten, the APP decides. Among jobs with the SAME
  score, the machine with the OLDEST last FINISHED PM (PRM only; a fault fix is not a visit) goes
  first. LAST tie-break, after hours-late and days-late, so overdue/urgent can never lose to it.
  No PM on record -> first; no machine / no plant code -> last; no list at all -> old order.
- `build_last_pm_by_machine` (IW39) -> nightly sync saves `uploads/sap_sync/last_pm.json`
  (`app/services/last_pm.py`, persistent disk, no schema change); report key `last_pm.oldest`
  shows how far back IW39 reaches. Generator `_stamp_last_pm` + 4th element of `_urgency_key`.
  Also reaches `crew_free` (it uses `_step_bundle`). `GET /api/last-pm`; grey line in Job Details.
- **Left open:** machines with NOTHING open (app-made check visits = a later decision); no day limit.
- Code from the equipment NAME, else its SERIAL (the sync matches by either).
- **Effect not measured yet:** real ties are mostly not-overdue jobs of one priority. After deploy +
  one sync, count tied bundles and which pool machines have NO PM on record (they go first).
- 16 tests `tests/test_last_pm_rule.py` (4 fail on the old generator; 1 guards an IW39 with no PMs, which crashed the sync), 4 `LastPm.test.ts`.
  Plan: `tasks/rule1-oldest-last-pm.md`. Rule 2 (availability mail): PC note `tasks/pc-note-eqt-availability.md`.

### Availability on the board + the parts rule's brain — BUILT 2026-11-28, NOT PUSHED
- **Rule 2, shown only:** `app/services/eqt_availability.py` reads `Source file / EQT_Availability.xlsx`
  (courier, daily from the planners' mail; first file 2026-11-27: 185 machines, 11 not available,
  every reason OTHER — the mail gives status only). Parked = available (Ali). Stale > 3 days.
  `GET /api/eqt-availability` (PLANNING_ROLES). Web: dark "Not available" tag on pool/day cards +
  Job Details, header button with the stopped list (`EqtAvailability.tsx`). Planner skips NOTHING yet.
- **Parts rule, decisions only:** `app/services/parts_status.py` — pure functions, NOT connected.
  ME5K order->PR->PO, ME5A PR Deletion Indicator, ME2L `Still to be delivered (qty)`=0 -> received.
  Stopped (mail) + waiting -> hold the MACHINE; working + waiting -> hold the ORDER; no fresh mail ->
  order only; PR vanished with no PO seen / PO not in ME2L -> UNKNOWN (never a silent block).
  Wiring waits for the bites reader (ME2L ~27k lines, ME5A ~23k). Memory: courier-parts-files.
- Tests: 12 `test_eqt_availability.py`, 26 `test_parts_status.py`.

### Parts hold, steps 1-2 (SHADOW) — BUILT 2026-11-28, NOT PUSHED
- Plan `tasks/parts-hold-plan.md`; Ali OK'd a/b/c/d all YES. `app/services/parts_feed.py` reads ME5K
  (by name), ME5A, ME2L row by row from disk, keeping only PRs/POs of known orders. Chain: IW49
  operation PR+item (parser now keeps `requisition_item`) + ME5K (remembered in `parts_links.json`,
  400 days) -> ME5A PO/deleted -> ME2L still-to-deliver. Decision c = `whole_po_state` (no PO item ->
  any open line keeps it waiting). Saves `parts_status.json`; report key `parts` + memory mark
  `parts status built`. NOTHING reads it yet — steps 3 (board) and 4 (generator hold) wait for one
  night's shadow numbers: `me5k_prs_not_on_iw49`, `pos_by_line_count`, waiting/check/clear.
- 24 tests `tests/test_parts_feed.py`. 1544 backend.

### × on a person's circle removes him from the job — 2026-11-29, NOT PUSHED
- Ali: hover the 2-letter circle (blue member / gold lead, letters = first 2 words of the name)
  -> see-through red ×, click removes. iPad: 1st tap shows ×, 2nd removes. Removed at once,
  "<name> removed — Undo" for 6s (Undo re-adds with the same lead/member role). Server refusal
  (published job already started) puts him back and shows its reason. Job card circles only.
- `components/work-planning/AssigneeCircle.tsx` (used by `BundleCard.tsx`), `circleUnassignMutation`
  in `WorkPlanningPage.tsx`, i18n `crew_circle.*` EN/AR. 7 tests `AssigneeCircle.test.tsx` (incl. a press never drags the job: board uses Mouse+TouchSensor).
- Undo does NOT bring back his operation-line names (server clears them; lines read "team").
- **Unverified on a real iPad / browser** — tests only.

### Drop a person on a bundle: PRM for all, other jobs by his trade — 2026-11-29, NOT PUSHED
- Ali: a mechanic dropped on a bundle went on EVERY job. Rule (his choice): PRM (`job_type 'pm'`) ->
  everyone; other jobs -> his trade (`user.specialization`) or a job needing both; no trade on the
  profile -> all. ASSIGNMENT only; where jobs sit on the board is unchanged (his words).
- `components/work-planning/bundleAssignRule.ts` (`defaultBundleJobIds`; the trade helpers moved
  here from BundleCard so the MECH/ELEC boxes and the rule agree). Lead/Member pop-up = tick list,
  saves only ticked jobs. 3 tests `bundleAssignRule.test.ts`. A single-job drop is unchanged.
- A non-PRM job with no work centre (and not a defect) counts as BOTH -> everyone gets it.

### PRM + Not available buttons moved to the berth bar — 2026-11-29, NOT PUSHED
- `PrmOverdueButton` / `EqtAvailabilityButton` now sit right after East/West Berth (were in the top
  header). Same buttons, same lists. Web only.

### Related jobs landed as lone cards, then became a bundle — FIXED 2026-11-29, NOT PUSHED
- The instant (optimistic) card of each related SAP order chosen in the pop-up carried no
  `equipment_id`, and the day groups bundles by `equipment_id`, so each showed alone until the
  refetch. `addChosenRelated` now passes the candidate's `equipment_id` + machine name. Web only.

### The supervisor's sheet — new work plan PDF — 2026-11-30, NOT PUSHED
- Ali: blank pages, PRM task lists he didn't want, no per-person view. Mockup approved
  (artifact 7t4riLgH7pTUVcDgm8uREB). `app/services/work_plan_sheet_pdf.py` (`build_sheet_pdf`):
  per WORKING day (empty days never printed), per berth a table Machine|Job|Type|SAP order|Hrs|
  Crew(* lead)|Start ☐|Done ☐|Remarks grouped by machine, then WHO DOES WHAT (person, jobs, hours);
  footer supervisor/signature/time + Page n of N. Auto page break OFF, one `_room_for()` rule.
- Tasks OFF by default; `tasks=operations,notes` + `task_job_types=pm,defect,corrective` (PDF window,
  EN/AR). Used by generate-pdf, download-pdf, pdf/day. Old card layout still in
  `work_plan_pdf_service.py`, unused — remove after a week, with Ali's OK.
- PDF window gained "COM / other" (unticking any type used to drop every COM job).
- 12 tests `test_work_plan_sheet_pdf.py` (read the real PDF back with pdftotext), 3 `PdfFilterModal.test.tsx`.

### Hours bars on the team-pool cards — 2026-11-30, NOT PUSHED
- Ali chose option B (mockup U7JoA7K643uQ5tgXQCG9g1): one tiny bar per plan day (full = 8 h shift) +
  average over his WORKING days (not off/leave; 0 h days count). Green ≤6 h, orange ≤8, red >8.
  Hours = estimated_hours of every job he is on that day. Hover = each day + average.
- `utils/crew-hours.ts`, `components/work-planning/DayHoursBars.tsx`, on `DraggableTeamMember`.
  Before this nothing on the board showed hours per person (the badge counts JOBS). 6 tests. Web only.

### New SAP files read as soon as they can be — 2026-11-30, NOT PUSHED
- Ali: "why the read do not happen when just received?" TWO causes.
- **Bug:** `run_with_context` gave EVERY job a one-hour run-once window, so the */5 delivery check ran
  once an HOUR (new orders up to an hour late; explains the odd 01:25 rebuilds). It now takes
  `window_seconds`; the delivery check uses 120. **Same bug, NOT fixed (outside task):** `check_red_zone`
  (every 30 min → really hourly) and the hourly `check_backlog` / `send_review_reminders` (may skip runs).
- **Rule:** rebuild as soon as BOTH IW39 and IW49 are newer than the last rebuild (`sap_set_is_complete`,
  `last_rebuild_time`); the 15-min quiet stays as fallback. Only files the rebuild reads
  (`feeds_the_rebuild`: IW39/IW49/IK17/ME5A/ME2L, ME5K, maintenance plan) restart the wait — the
  Biometric HR file, Close Orders, EQT, PRM_Overdue no longer delay it or trigger stale rebuilds.
- 9 tests in `tests/test_sap_sync.py`, each verified to fail without its fix.

### Team pool: who is working on a day + name search — 2026-11-30, NOT PUSHED
- Ali: "filter for whom working in specific day or tomorrow, also search on a name". Team pool tab only.
  Day picker: Whole week / Today / Tomorrow / each plan day. WORKING = rostered (not off, not on leave);
  free men included. Today/Tomorrow disabled outside the plan week (roster only loaded for that week).
  Search: full name, Arabic name, short name (Ali.K.A.A), username, staff id; NFC + case-insensitive.
  Empty groups hidden while filtering. `utils/team-pool-filter.ts`, 3 tests, EN/AR `team_pool_filter.*`.

### Job pool: Started (REL) filter — 2026-12-01, NOT PUSHED
- Ali: "a function for the REL order status in the job pool". Row of buttons under Priority:
  All / Started (REL) / Not started. Reads the server's `started` flag (REL without CNF, or a
  worker pressed Start in the app) — the same rule as the orange STARTED tag. App defects count as
  not started. `matchesStartFilter()` in `JobsPool.tsx`, 3 tests in `JobsPool.filters.test.ts`. Web only.

### Backlog.XLSX as a spare key for a late IW39 — 2026-12-01, finished orders NOT PUSHED
- Ali: "sometimes the IW39 is not read or not updated but this is updated". `sap_import/Backlog.XLSX`
  is IW39's own layout, recent orders only (499 rows on 2026-11-29). `app/services/backlog_overlay.py`:
  when it is NEWER than IW39 (captured_at, else received_at), ALL its rows replace/add by order
  number. Finished rows (CNF/TECO/CLSD) leave the pool and go through the removal rules, like IW39
  (Ali, 2026-12-01). An order MISSING from it keeps IW39's row. No IW39 at all -> sync still skips. Exact folder+name — an
  old `Source file/Backlog.XLSX` (Oct) is never used. Its arrival starts a rebuild (`feeds_the_rebuild`).
- Report key `backlog`; `GET /api/pool-freshness` (own file, planners only) -> grey line under the
  pool header: "Updated from Backlog … · IW39 from …" or "From IW39 …" (Baghdad time).
- 12 tests `tests/test_backlog_overlay.py` (finished-row closing + freshness gate verified by breaking
  them), 4 `utils/pool-freshness.test.ts`. 1581 backend, 107 web, 98 shared.
- **Option B — the Backlog IS the order list (Ali, 2026-12-10: "build B"), NOT PUSHED.** The
  "few weeks" belief was wrong: 2026-12-09 it held all 237 pool orders back to 2025-01-18. When newer
  than IW39 AND it lists >= 80% of the box's SAP orders (`guard()`, overlap not count, finished rows
  count, MAN- left out), a box order it does not list leaves the pool via the stale sweep. Below 80%
  or empty box -> old overlay + warning (log + grey pool line). Planned jobs: only CNF/TECO/CLSD
  closes them, as before. IW39 frame is NEVER cut (last PM, breakdowns, removal index) — only the
  candidates. `sap_import/Backlog IW49.XLSX` (exact name) newer than IW49 replaces lines + hours per
  order it lists; parts feed gets the merged lines; its arrival starts a rebuild.
  Report keys `backlog.mode` / `guard` / `warning` / `dropped_not_in_backlog` / `iw49`.
  Plan `tasks/backlog-as-source.md`. 10 new tests (each rule broken -> a test fails). 1827 backend.

### Roster SD / SN = standby + Day pills on the team pool — 2026-12-02, NOT PUSHED
- Ali: the courier's roster has `SD` (stand by day) and `SN` (stand by night). Before, both were
  "unknown codes": the day was skipped, and a skipped day reads as available on the profile shift.
- His choice (option 1): a standby man WORKS the shift and gets normal jobs. `SD` -> shift 'day',
  `SN` -> 'night', plus new `roster_entries.standby` (bool, default FALSE). Migration
  `v2w3x4y5z6a7` (only if missing) + the same column in start.sh. Every reader of `shift` unchanged.
- `parse()` keeps `days` as before and adds `standby_days`. `/roster/week` sends `standby: [dates]`
  beside `entries`; `/day-availability` sends `standby` per available man.
- Team pool card: **Day pills** (`components/work-planning/DayPills.tsx`, `utils/day-pills.ts`) replace
  the status dots and hours bars. White = day, navy 🌙 = night, light purple = SD, dark purple 🌙 +
  ring = SN, stripes = off, red ✕ = leave; fill = his hours (green/orange/red), average kept. EN/AR
  letters. `DayHoursBars` deleted (unused).
- Roster page: `N` is now navy (was purple); purple only for `SD` / `SN 🌙`.
- The old manual Upload button reads SD/SN the same way (Ali: "1 yes"). An approved shift swap
  CLEARS standby on both days (Ali: "2 clear"). Not checked in a real browser yet.
- A roster file already read is not read again: standby shows from the NEXT courier roster.
  Check its report: `unknown_codes` must no longer list SD/SN. Phone `TeamRosterScreen.tsx` untouched.
- 13 tests `tests/test_roster_standby.py` (12 fail on the old code), 7 web. 1594 backend, 111 web, web+shared tsc clean.

### Team pool groups fold — 2026-12-02, NOT PUSHED
- Ali: too much scrolling to find a name. He chose "fold the groups" (mockup 9DKiFLi98QYqM6YcSmC8cv).
  Click a group name to open/close it; a closed group shows "N men · K on nights". Open all / Close all.
  Nothing saved yet -> first group open; the browser remembers (`localStorage` `wp.teamPool.openGroups`).
  A search or day filter opens every group still shown, so a match never hides. Cards unchanged.
- `utils/team-pool-folds.ts` (6 tests), EN/AR `team_pool_filter.*`. Web only. 117 web tests, tsc clean.

### Team pool filters hid everyone — FIXED 2026-12-03, NOT PUSHED
- Ali: "when i use east, west, mech elect ... all employee or users disappear". Caused by the fold
  (845317d): Mech/Elec/East/West did not count as a filter, so the groups left on screen stayed
  CLOSED. Now any filter opens every shown group and hides empty ones (as search/day already did).
- East/West still means "already on a job at that berth" (since 7601750) — early in a week that
  is almost nobody. The pool now SAYS so instead of going blank (`team_pool_filter.nobody_on_berth`).
- Web only. tsc clean, 117 web tests. Not checked in a real browser.

### Job pool Defects tab: a defect with no trade vanished — FIXED 2026-12-03, NOT PUSHED
- Mech / Elec hid a defect with no work centre and no category under BOTH buttons (only All showed
  it). Now it shows under both. `matchesTradeFilter()` in `JobsPool.tsx`, 2 tests in
  `JobsPool.filters.test.ts`. Web only. 119 web tests, tsc clean.

### Home berth per man — team pool East / West — 2026-12-03, NOT PUSHED
- Ali: East / West in the team pool showed nobody. It meant "already on a job at that berth"; a man
  had no berth of his own. His choice: give each man a berth. `users.home_berth` = east / west / both
  / NULL (migration `w3x4y5z6a7b8`, only if missing, + same column in start.sh).
- Empty or both = shows under BOTH buttons (Ali: "1 both"). Only the home berth counts — a West man
  on an East job does NOT show under East (Ali: "2 only home berth"). `matchesHomeBerth()` in
  `utils/team-pool-filter.ts`.
- Set it on the web Users page (Add/Edit + a column). Admin only, server refuses other values.
  Phone Edit User NOT changed (Ali: "3 web").
- 4 tests `tests/test_user_home_berth.py`, 3 web. 1598 backend, 122 web, 98 shared, tsc clean.
- **Deploy needs:** push; Render restart adds the column. Check the log for `Added users.home_berth`.
  Until berths are filled in, East and West both show everyone.

### Auto plan keeps men on their home berth — 2026-12-03, NOT PUSHED
- Ali: "nothing assign normal, only the auto plan or the generate, will go through the home berth;
  manual i can assign any one to any berth". Drag-and-drop is UNCHANGED.
- `app/utils/home_berth.py` `home_berth_allows()`: man at both / not set -> anywhere; job at both /
  no berth -> anyone; else must match. Used in `_assign_from_rule` (generator AND place_one) and
  `_score_workers_for_job`. A rule naming a West lead for an East team now SKIPS him (successor /
  pool / unassigned) — check the Worker Assignment Rules once berths are set.
- 3 tests `tests/test_auto_plan_home_berth.py` (2 fail with the rule off, verified). 1601 backend.

### Knot 4 move 2: Generation → `work_plans_generation.py` — 2026-12-04, NOT PUSHED
- Start of the approved UX plan (`tasks/knot4-ux-picks.md`, 13 topics). Move only, no behaviour
  change: 9 routes, same URLs and names. Routes photo identical (860). 1611 backend.
- ✅ DEPLOYED `c982539`.

### Generation A: Generate says what it could NOT do — 2026-12-04, NOT PUSHED
- The result bar showed only "N jobs could not be scheduled" — no names, and jobs left with NO
  crew were never shown. Now a red "N jobs with no crew · N stayed in the pool — see list" opens
  `GenerationGapsModal.tsx`: each crewless job (machine, day, berth, reason) with **Fix** → Job
  Details; each unplaced job with its SAP number (copyable) and "Week full".
- Server: `_step_assign` returns `crewless_jobs` (reason `no_rule` / `nobody_free` / `no_workers`);
  `generate_plan` summary adds `crewless_jobs` + `unscheduled_items`. Nothing placed differently.
- 4 tests `tests/test_generate_reports_what_it_could_not_do.py`, 2 web. 1615 backend, 124 web.

### Generation B + C + the Reject fix — 2026-12-04, NOT PUSHED
- **Bug fixed:** the generator knew its own jobs by `ai_confidence`, a column never created — so
  **Reject removed 0 jobs** while saying it removed them, and every Re-generate piled up. Ali OK'd
  three new columns on `work_plan_jobs` (migration `x4y5z6a7b8c9` + start.sh, only if missing):
  `ai_confidence` (Generate's stamp), `plan_reason` (JSON codes), `locked` (bool).
- **B "Why here?"**: Job Details card `JobWhyHere.tsx` — overdue (and whether the planner's list
  set it), priority/score, the crew source (rule berth/team/number, same-visit crew, by score, or
  nobody) with the men and lead. Worded in EN/AR by `utils/plan-reason.ts`.
- **C 🔒 Lock**: switch in Job Details, 🔓/🔒 per day in the day header (drafts), 🔒 on the card.
  `POST /<plan>/jobs/<job>/lock` + `/<plan>/days/<day>/lock` in `work_plans_generation.py`
  (planners only). `_clear_generated_jobs` skips locked jobs — clear_existing included.
- **Behaviour change Ali accepted:** Re-generate now REPLACES its own earlier jobs, edited or not —
  lock what you edited. Jobs made before this deploy carry no stamp and are never removed.
- 5 tests `tests/test_generation_stamp_reason_lock.py`, 3 web. 1620 backend, 127 web.
- **Deploy:** push; Render restart adds the columns — check the log for `Added work_plan_jobs.locked`.

### Knot 4 move 3: Crew → `work_plans_crew.py` — 2026-12-04
- Move only: 6 routes, same URLs/names, route photo identical. Next: Crew A/B/C.

### Crew A/B/C — 2026-12-04 (overnight run)
- **A ★ Make lead** + **B ⇄ Replace** live in Job Details → "Team on this job", NOT on the 16 px
  circle: a click on the circle already means "remove" (Ali's × of 2026-11-29), so a second action
  there would turn a slip into a removed man. Tell Ali this changed from the plan.
- `POST /<plan>/jobs/<job>/lead` makes ONE lead (setting is_lead never cleared the old lead — a job
  could have two). `POST .../replace` uses `crew_change.apply_change` (new man keeps the role; old
  man's operation lines cleared; both told on a published week). Both obey `assert_crew_editable`.
- **C**: `GET /<plan>/crew-change-requests/pending`; card shows purple "⇄ N"; Job Details shows
  `CrewRequestBanner.tsx` with Approve / Refuse through the same approvals bulk-action.
- 7 tests `tests/test_crew_lead_replace_pending.py`, 2 web. 1634 backend, 129 web.

### Knot 4 move 4: Jobs on a day → `work_plans_jobs.py` — 2026-12-04
- Move only: 15 routes, route photo identical. New guard `tests/test_moved_modules_resolve_every_name.py`
  reads every moved file for names it never imports. Next: Jobs A/B.

### Jobs A/B — 2026-12-04 (overnight run)
- **A**: Job Details (draft) has **Move to day** (a day picker) and **↩ Back to pool** (parks the job,
  same as dragging it to the pool) — no drag needed on the iPad.
- **B**: every move (single drag, bundle drag, Move to day) shows "Moved. Undo" for 6 s; Undo
  bulk-moves each job back to the day it came from (`utils/move-undo.ts`, 2 tests). The bundle
  drag's old "Moved N jobs" toast was dropped — the Undo message replaces it. Back to pool keeps a
  confirm instead of Undo (putting a parked order back is a different action). Web only.

### Knot 4 move 5: Bulk → `work_plans_jobs_bulk.py` — 2026-12-04
- Move only: 4 routes, route photo identical. Next: Bulk B, C, A.

### Bulk B/C/A — 2026-12-04 (overnight run)
- **Found: the bulk bar could not be reached.** `toggleJobSelection` was never wired to any card, and
  Select All sat INSIDE the bar that only shows once something is selected — so "Move to Day" and
  bulk delete were invisible. **B** opens it: ☑ on each day header (that day's column) and
  "☑ Select all jobs of this machine this week" in Job Details.
- **C**: Priority… in the bar → the existing `bulk-priority` route (never called before).
- **A**: "Spread from <day>" in the Move window → new `POST /<plan>/jobs/bulk-spread`
  (`spread_jobs` in `work_plans_jobs_bulk.py`): each job goes on the first day whose (berth, team)
  wallet still has room under men x 6 h (`hours_plannable`, the generator's own ceiling); work already
  on a day counts; nothing is overfilled; a job that fits nowhere stays put and is NAMED. No team
  rules -> refuses (no budget to measure). Draft only. 4 tests `tests/test_bulk_spread.py`.

### Knot 4 move 6: Pool → `work_plans_sap_import.py` — 2026-12-04
- Move only: 5 routes, route photo identical. Next: Pool A (parts), B, C.
- Checked: the 36 "stranded" orders in the 22:27 UTC sync came from Ali's own Clear jobs (3x, week
  2026-11-29) — the sync healed them. Not a bug.

### Pool A + B — 2026-12-04 (overnight run)
- **A 📦**: `GET /api/parts-status` (own file `app/api/parts_status.py`, planners only) reads the
  nightly `parts_status.json`; pool cards show "📦 Parts · 27 Nov" (waiting, orange) or "Parts?"
  (unclear), with the PR/PO numbers on hover. **Grey when the ME5K/ME5A/ME2L files are > 3 days old.**
  Checked first (last sync): 24 orders, 15 waiting, 9 clear, **0 unknown** — so not noise. **But the
  parts files are from 2026-11-27** (6 days): the courier has not sent fresh ME5K/ME5A/ME2L since.
- **B ✅ Ready to plan** in the pool: hides parts-waiting orders and machines marked not available,
  "N hidden — show". Stale files never hide anything. Nothing is held for the generator (that is
  parts-plan step 4, still Ali's call).
- 4 tests `tests/test_parts_status_api.py`, 2 web. 1675 backend, 133 web.

### Pool C — group by machine — 2026-12-04 (overnight run)
- "▦ Group by machine" switch in the pool, **OFF by default** (browser remembers it,
  `wp.pool.groupByMachine`). On: a machine with 2+ orders is one row "RS109 · 4 orders · 26 h" that
  opens to show the SAME draggable cards — dragging one order is unchanged. Not built: dragging the
  whole machine at once (a new drop type on the board; needs Ali on a real iPad). `utils/pool-groups.ts`.

### Knot 4 move 7: Tasks → `work_plans_tasks.py` — 2026-12-04
- Move only: 8 routes, route photo identical. Next: Tasks C. B (timer stops at shift end) and A
  (why it stopped) HELD for Ali: B needs the real shift end times, A needs a new DB field.

### Tasks C — planned vs real hours — 2026-12-04 (overnight run)
- Job Details: "took 4.5h" turns **red "(+50%)"** when a line ran more than 30% over its planned hours
  (it was always green). Board rows show "3.0h → 4.5h", red when over. `utils/hours-verdict.ts`, 3 tests.
  Web only. **Held for Ali:** Tasks B (timer stops at shift end — needs the real shift end times) and
  Tasks A (why it stopped — needs a new DB field + phone OTA).

### Knot 4 move 8: My plan → `work_plans_my_plan.py` — 2026-12-04
- Move only: `/my-plan`, route photo identical. A freeze-the-date test must now patch
  `app.api.work_plans_my_plan.get_planning_today`.

### My plan B — Tomorrow card on the phone — 2026-12-04, CODE PUSHED, **OTA NOT SENT**
- From 18:00 the phone shows a "🌅 Tomorrow" card (machine · berth · crew · ★ lead, tap to open
  tomorrow). Changed from the plan on purpose: the screen still OPENS ON TODAY — at 19:00 a night man
  needs tonight's work, and the phone cannot tell reliably which shift he is on tonight.
  `tomorrowPreview()` in `packages/shared/src/utils/tomorrow-preview.ts`, 3 tests. Mobile tsc clean.
- **Needs an OTA to reach phones** (held overnight by Ali's rule). Held too: My plan A (Can't start —
  needs a DB field) and C (morning push — needs the shift start times).

### Knot 4 move 9: Settings → `work_plans_settings.py` — 2026-12-04
- Move only: 14 routes, route photo identical.

### Settings B — machine blocked on dates — 2026-12-04 (overnight run)
- An equipment restriction of type **blackout** (start/end dates or permanent) was saved and read by
  nothing. Generate now leaves those days out for that machine (`app/services/equipment_blackout.py`);
  blocked all week -> stays in the pool, reason "Machine blocked" in the Generate gaps list.
- **Fixed on the way:** the restrictions screen offered 5 types; 4 (maintenance_window,
  limited_access, concurrent_limit, gap_required) are refused by `check_restriction_type`, so saving
  one failed. Only blackout is offered now. 4 tests `tests/test_equipment_blackout.py` (the 2 Generate
  ones fail with the rule off, verified). **Held:** Settings A (editable 6/8 h — needs a settings
  table) and C (certified skills — Ali names the certificates).

### Knot 4 move 10: Inspections view → `work_plans_inspections_view.py` — 2026-12-04
- Move only: 3 routes, route photo identical.

### Inspections A/B/C — 2026-12-04 (overnight run)
- **B**: the day's inspection bar and count badge show "N not assigned" in red (no inspector named);
  opened, a red "Assign inspectors →" goes to /admin/assignments. NOT built: picking who is free from
  the bar itself — the assignments page already does that, leave-aware.
- **A**: dropping a pool job on a day where that machine also has an inspection shows "RS109 also has an
  inspection on Tue — do both in one visit?" (info only; uses the bars' own week queries).
- **C**: `GET /api/work-plans/inspection-defects/new` (in `work_plans_inspections_view.py`, planners only):
  defects inspections found since yesterday (yard time), still open, worst first. Berth bar button
  "🔍 New defects (N)" lists them. 3 tests `tests/test_new_inspection_defects.py`. 1714 backend.

### Knot 4 move 11: Admin tools → `work_plans_admin_tools.py` — 2026-12-04
- Move only: 3 routes, route photo identical.

### Admin A/B — 2026-12-04 (overnight run)
- **A safer Clear week**: `clear-jobs/<week>?preview=1` answers what WOULD happen (deletes nothing); the
  confirm shows "Will clear N jobs … Kept: X with work recorded, Y locked". **🔒 locked jobs are never
  cleared now** (the lock's promise). Context: Ali pressed Clear 3x on 2026-12-03 22:03-22:05 UTC.
- **B 🩺 Check week**: `GET /<plan>/health` (in `work_plans_admin_tools.py`) — orders on 2+ jobs, unstarted
  jobs on days already over, jobs with nobody on them; each row opens the job.
- **Bug fixed on the way:** "cleanup duplicates" deleted PART 2 OF EVERY SPLIT PM (a split shares one
  order number on purpose). Split parts are never duplicates now — in the cleanup and the check.
- **Noticed, not fixed:** `clear_all_jobs` deletes children by hand (tracking, assignments, materials,
  ratings) instead of `purge_job_rows`; a job with operation names or a crew-change request could hit a
  foreign-key error on Postgres. Not seen in production yet.
- 4 tests `tests/test_clear_week_preview_and_lock.py`.

### Side panel resizable + pool filters fold — 2026-12-04, NOT PUSHED
- Ali: "the section that has the job pool and the team I need to be able to adjust the width, also
  make the job pool filters foldable". Grab strip on the panel's inner edge (260-720 px, double-click
  = 300, remembered `wp.panelWidth`, RTL-aware) — `utils/panel-width.ts` (2 tests). Pool: search stays,
  the rest folds under "▸ Filters (N on)" (`wp.pool.filtersOpen`, open by default). Web only.

### Lead by post when the rule's lead is not free — 2026-12-04, NOT PUSHED
- Ali: "a rule failing plan is to go based on the seniority position"; "ladder ok". Rule's named
  lead/successor first (unchanged); else the crew's highest post (L1 Workshop Superintendent, L2
  supervisors, L3 foremen, L4 technicians/welders, L5 juniors/assistants/tire man); tie -> earliest
  start date. Engineers/planners/store/fuel have no level and never win it.
- `users.position / position_level / service_start_date` (migration `a7b8c9d0e1f2` + start.sh), filled
  from the courier's `Engineering 2026_v1.xlsm` sheet **Policy** by SAP ID inside the existing
  `import_roster_after_delivery` (savepoint: a failure never costs the roster). Ali allowed the sheet.
  Lead fallback at the end of `_assign_from_rule` (Generate + Auto crew). Users page "Post" column.
- **Fills on the NEXT courier delivery** (today's file is already marked parsed). 5 tests
  `tests/test_lead_by_post.py`. 1801 backend, 142 web, tsc clean.

### ⭐ Must-do, step 4 of 4 (auto crew on drop) — 2026-12-04, NOT PUSHED. FEATURE DONE.
- `POST /<plan>/jobs/<job>/auto-crew` (`replace` swaps the crew; line names cleared like any removal)
  uses `place_one.staff_one_job` = Generate's rule (named lead, home berth, off/leave/nights) + berth
  supervisor if none; obeys `assert_crew_editable`. `GET .../crew-check` = crew away on the job's day.
- Board: after a pool drop or SAP schedule a notice that STAYS: [Auto crew] [Leave empty]; after a
  single day->day move: empty -> same notice, men away -> "2 of 3 off" [Keep crew] [Pick new crew].
  Bulk/bundle moves do not ask (one notice per job would flood). EN/AR.
- 6 tests `tests/test_auto_crew.py`. 1796 backend, 142 web, web + mobile tsc clean.
- **Lead:** only the rule's NAMED lead (or successor) becomes lead, exactly as Generate — a rule with no
  named lead gives a crew with no lead.

### ⭐ Must-do, step 3 of 4 (supervisors this week) — 2026-12-04, NOT PUSHED
- `app/services/week_supervisors.py`: East/West day + Night slots on the week (engineers/admins only),
  a new week copies last week's on first GET; `fill_missing_supervisors` gives a job WITHOUT one its
  berth's (west->West, else East); a hand-set one is never touched. Generate calls it after
  `_step_assign`. GET/PUT `/<plan>/supervisors` in `work_plans_must_do.py`. Night stored only.
- Board: `WeekSupervisorsButton.tsx` in the berth bar ("👁 East: X · West: Y" -> 3 selects). EN/AR.
- 5 tests `tests/test_week_supervisors.py`. 1790 backend, 142 web, tsc clean.

### ⭐ Must-do, step 2 of 4 (Generate uses the stars) — 2026-12-04, NOT PUSHED
- `_stamp_must_do` tags candidates from `work_plan_must_do` (Generate AND preview). `_apply_recipe_
  ordering`: ⭐ bundles before everything. `_check_capacity`: ⭐ = `long_job` (8 h a man); filler 6 h.
  Placed ⭐ job: `locked=True` (Re-generate AND Reject leave it) + `plan_reason.must_do`. Unplaced ⭐:
  reason `must_do_no_room`, listed first. 5 tests `tests/test_must_do_generate.py` (4 fail on b341041).
- Note: the app prices a PM by its measured package (250HR = 4.5 h), not the order's own hours.

### ⭐ Must-do, step 1 of 4 (marks only) — 2026-12-04, NOT PUSHED
- Ali: "i choose what i will do this week so you add". Plan (grilled): `.claude/plans/zippy-mixing-…md`.
  ⭐ marks go FIRST in Generate (step 2), weekly supervisors (step 3), auto crew on drop (step 4).
- Step 1: table `work_plan_must_do` (order number OR defect id, per week) + `work_plans.supervisor_
  east/west/night_id`; migration `z6a7b8c9d0e1` + start.sh. Routes in own file `work_plans_must_do.py`
  (GET/POST/DELETE `/<plan>/must-do`, planners only, draft or published). Pool card ☆/★ (tap never
  drags), "⭐ N must-do · H h" filter button. `utils/must-do.ts` (3 tests). Nothing READS the marks yet.
- 6 + 2 backend tests. 1780 backend, 141 web, web + shared tsc clean.

### Phone update sent — 2026-12-04 (Tomorrow card, My plan B)
- OTA group `894aed1f-a7ff-4d03-811b-79cc9d336f03` on `preview` (runtime 1.0.0, both platforms), from
  commit `d1d13fc`. Mobile tsc clean. Carries all shared-package changes since `dda791c`.

### Knot 4 moves 13 + 14: Job templates + Checklists — 2026-12-04, NOT PUSHED. KNOT 4 DONE.
- Read-only shell count: 0 job templates, 0 template checklists, 0 checklist answers, 0 jobs from a
  template. Moved ONLY (no behaviour change): `work_plans_job_templates.py` (11), `work_plans_checklist.py`
  (3). Routes photo identical (869). **14 of 14 topics · 111 of 111 routes · 1,725 lines** (from 8,036).
- Switching them off (option C, retire) is a separate step and Ali's call.

### 43 columns production never had — BUILT 2026-12-04, NOT PUSHED (Ali: "yes, add the missing columns")
- Found by a read-only check in the Render shell (model columns vs information_schema): 43 columns in
  15 tables built by the Feb migration in an older shape. Only `equipment_restrictions.value` had
  actually crashed (Generate). Would crash on first use: Split job + restore version
  (`work_plan_versions.change_type`), leave settings screens, capacity rules, worker skills, template
  checklist `question`, machine blocks.
- Migration `y5z6a7b8c9d0` + the same list in start.sh (`ADD COLUMN IF NOT EXISTS`): NULL-able, model
  default as server default, no DB foreign keys. equipment_restrictions type check now allows the old
  AND the model's types (incl. `blackout`). 7 tests `tests/test_migration_43_columns.py`. 1751 pass.
- A 2nd read-only check found 13 OLD-named NOT NULL columns holding the same facts (question_text,
  start_date/end_date, earned_*, change_amount, requested_days, annual_entitlement, year,
  remaining_days, leave_type_id). Copied old -> new ONLY where new is empty (never overwrites an app
  edit), then made NULL-able so saves work. `annual_allowance` gets no default so the real
  entitlement is copied in. 10 tests. 1754 pass. After deploy: check the log for
  `43-column patch applied` and `old-name columns copied and relaxed` with no `not added/relaxed`.

### Engineer stars + EPI — FIXED 2026-12-04, NOT PUSHED
- The nightly 11 PM star job failed for EVERY engineer (`no property "plan_date"`), caught per user
  and logged as a warning — so engineers have had NO daily stars, and the leaderboard EPI for an
  engineer crashed. Same names in both files: `plan_date`/`day_id`/`job.status`/`reviewer_id`/
  `review_date`/assignment `job_id`.
- Meaning now: a job is finished when its TRACKING says `completed` (a job has no status; 'verified'
  never existed). Star 2 = his review OF that day is `submitted`. EPI timeliness = review submitted
  on the day it covers (night-shift reviews done after midnight count late).
- Past days are NOT back-filled; stars start from tonight's run. 8 tests `tests/test_stars_and_epi.py`
  (5 fail on the old code). 1744 backend pass.

### 23 pages that crashed on open — FIXED 2026-12-04, NOT PUSHED
- Live: daily-review AI panels 500'd (2026-12-03 19:26 UTC). A crawl of every GET route as admin found
  the rest. Causes: names that never existed (`reviewed_by_id`, tracking `date`/`shift`, `day_date`,
  `day_id`/`plan_id`, `WorkPlanJobAssignment`, `lead_id`/`team_member_ids`), `defects.equipment_id`
  (now the defects.py rule: inspection OR equipment_id_direct), job<->tracking and leave<->user joins
  that named no link, Decimal maths, and `/api/users/<id>` missing `get_current_user` (admin-or-self
  check now runs; it 500'd for everyone before). `User.hire_date` does not exist -> the code's own
  0-months fallback.
- `tests/test_no_get_route_crashes.py` opens every GET route with real ids; fails on the old code
  (23 routes). `tests/test_daily_review_ai_routes.py` reaches the deep branches. 1736 backend pass.
- **Not fixed, reported:** `POST /api/performance/interventions/reduce-workload` reads an assignment
  `status` that does not exist (changes data -> Ali's call); `GET /api/materials/reports/export` is
  an empty `pass`. (Stars/EPI: fixed, see above.)
  POST routes and production-only missing columns are not covered by the crawl.

### Generate crashed (500) — FIXED 2026-12-04, NOT PUSHED
- Caused by Settings B last night: `blocked_days` loaded the whole `EquipmentRestriction` model, and
  production's `equipment_restrictions` was built by the 2026-02-10 migration — it has NO `value`
  column and its check allows only time_window/skill_requirement/capacity_limit/certification_required/
  safety/operational/other. Now it selects only equipment_id/start/end/is_permanent. Test drops `value`
  and fails on the old code (verified). 1724 backend pass.
- Blackout save: fixed by the 43-column migration (type check + `value`).

### Knot 4 move 12: AI → `work_plans_ai.py` — 2026-12-04
- Move only: 20 `/ai/` routes (Ali: keep them all, just move). Route photo identical.
- Left: Checklist (3) + Job templates (11) — waiting on Ali's TablePlus count; week plan stays.
- One-off flake in a full run before the Admin commit (1 error, not reproduced in 2 reruns).

### Pick by machine — 2026-12-04, NOT PUSHED
- Ali: a button on the board -> machine types -> machine cards -> one machine's open orders, tick,
  Apply = ⭐ must-do; "+ add a job" when SAP has no order. Mockup BPn4dpMbPoSoRPteJJrfkx approved.
  Plan `tasks/pick-by-machine.md`. Berth bar "Pick by machine" (`MachinePicker.tsx`,
  `utils/machine-picker.ts`, 7 tests). Orders = the SAME `/available-jobs` pool, both berths.
- Cards: orders · hours · breakdowns (BDM, 30 days — Ali OK) · days since last PM; status from the
  EQT mail. A missing/old list shows grey "Status unknown" / "–", never green or 0.
- Apply sends ONLY changed rows (`POST /<plan>/must-do/bulk`, one commit) — a star on a job already
  on a day is never touched. `POST /<plan>/must-do/manual`: a `MAN-<plan>-H…` pool job, starred.
  `GET /<plan>/machine-picker`: every machine (0-order ones too) + breakdowns.
- Sync now saves `breakdowns.json` (`app/services/breakdown_counts.py`); fills on the NEXT sync.
- **FIXED (Ali: "everything not done should be kept"):** the nightly stale sweep deleted hand-typed
  `MAN-` pool jobs once their week ended (carry-over put them in the box, not in SAP -> deleted).
  Now skipped. Generate also keeps a hand job's TYPED hours (was re-priced by the table).
- 16 tests `tests/test_pick_by_machine.py` (sync fix, hours, breakdown save each fail when undone).
  1817 backend + 1 teardown error (`test_rebuild_returns_immediately`, passes alone), 152 web,
  web+shared tsc clean. No OTA. **Not checked in a real browser yet.**
- Types grouped by the app's type CODE (`equipment_type`); the typed name is only the label.
  A machine missing from a fresh EQT mail shows "Status unknown", never green.
- Differs from the mockup: hand job type PM/Corrective only (a parked "defect" would be lost), a
  trade box added, "Already on Tue" dropped (the pool hides placed jobs). Hand job saves on Add.
- A hand job typed by mistake: no pool delete button — drag it to a day, then delete "typed by
  mistake". Stars are per week: a kept hand job is unstarred next week.

### Courier sheets fill the pages — step 1: IK17 -> Running hours — 2026-12-10, NOT PUSHED
- Ali: "can the sheets from courier update what it is applicable ... so it become the tools data".
  His rules: (2b) a sheet fills only what is EMPTY, a person's entry is kept; (3b) typing stays
  allowed, but **history is never changed**. Order chosen for reliability: IK17 -> mb52 stock (Ali:
  "a" = show SAP and typed side by side) -> mb51 movements -> Close Orders Bulk.xlsx (Ali: it IS the
  robot's order-closing sheet; men + hours per order).
- `app/services/ik17_readings.py`, called by the nightly rebuild after the parts step: adds IK17
  readings to `running_hours_readings` ONLY dated after the machine's newest reading (any source),
  never edits/deletes. Backward meter (swap) -> skipped + named (`running_hours.backward`). Future
  dates skipped; last reading of a day wins. Never raises. Stored `source='meter'` +
  `notes='SAP IK17'` (CHECK constraint allows only manual/meter/estimated — no schema change);
  screens show "SAP IK17", not the admin whose id it carries. 8 tests `tests/test_ik17_readings.py`.
- ✅ DEPLOYED `bb9a18d6`.
- **Meter swap FIXED (Ali: "fix meter swap"), ✅ DEPLOYED `dd616784` + OTA `ccdb857d-6f39-4ede-842b-acf4dcd47065` (preview).** A lower reading was refused for everyone,
  so a replaced meter froze the machine. Now accepted ONLY with `meter_replaced: true`: note
  "Meter replaced (old meter X h)", no spike alert, `ServiceInterval` next/last shifted by the drop so
  "hours to service" is unchanged. Without the tick: still refused, message says how. Web: tick box on
  the full form (EN/AR `meter_swap.*`); phone: "Was the meter replaced?" Cancel / Yes (**needs OTA**).
  IK17 import carries on from the new low reading by itself.
- **Security review fix:** a person typing the note `SAP IK17` would have hidden their name behind
  "SAP IK17" — now refused on both `POST /running-hours` and `/running-hours/bulk-update`.
- **Noticed, not fixed:** `bulk-update` has no "lower than last" check at all; the route-crash test
  flaked once on `/api/inspections/debug/ai-photo-test` (calls a live AI service; passes alone).
- 13 tests `tests/test_ik17_readings.py` (each new rule broken -> a test fails). 1839 backend + that 1
  flake, 154 web, web/mobile/shared tsc clean.
- mb52/mb51 headers confirmed on production 2026-12-10 (exact names `mb52.XLSX`, `mb51 ytd.XLSX`;
  old `mb52 ytd.XLSX` Aug and `MB51 Historie.XLSX` Sep must be ignored). mb51 last arrived 2026-11-27.

### Courier sheets step 2: mb52 -> SAP stock on the Materials page — 2026-12-10, ✅ DEPLOYED `e47ec6af`
- Security review fix: a broken mb52 no longer sends the raw error (could hold a server path) to the
  page — fixed text `mb52 unreadable (<ErrorType>)`, full detail in the server log only.
- Ali chose "a": SAP's stock is SHOWN BESIDE the typed `current_stock`, never written over it.
  Production check 2026-12-10: 7,808 mb52 materials, 7,798 match an app material code.
- `app/services/sap_stock.py`: exact `sap_import/mb52.XLSX` (never the Aug `mb52 ytd.XLSX`);
  `Unrestricted` summed over storage lines/batches; read once per delivered file (keyed by stored
  path) into `uploads/sap_sync/sap_stock.json`, so mb52 never starts a pool rebuild; stale > 3 days;
  never raises. `GET /api/sap-stock` (own file, any signed-in user, like /api/materials).
- Web Materials page: "SAP stock" column (orange "≠ typed" when they differ, grey when stale, "–"
  when SAP says nothing — never a fake 0) + grey line with the file date and SAP materials not in the
  app. EN/AR `sap_stock.*`. `utils/sap-stock.ts`. Materials NOT in the app are not created.
- 7 tests `tests/test_sap_stock.py`, 3 `sap-stock.test.ts` (each rule broken -> a test fails).
  1847 backend, 157 web, web/shared tsc clean. Web only, no OTA.

### Courier sheets step 3: mb51 -> parts arrived / given to the job — 2026-12-10, NOT PUSHED
- Ali: "build step 3". `parts_feed.read_mb51`: exactly `sap_import/mb51 ytd.XLSX` (never the old
  `MB51 Historie.XLSX`; found by exact name, NOT the LIKE finder). 101-102 per PO = arrived day,
  261-262 per order = given to the job; reversals net out; other movements ignored; only POs/orders
  the app knows are kept, row by row. Runs in the nightly parts step, saved in `parts_status.json`
  (`arrived_on` per part, `issued_by_order`, `mb51_at`). **Dates only — never changes a status.**
  Its own try: a broken mb51 = "not known", the parts status still saves.
- Route: `mb51_stale` is SEPARATE — an old mb51 greys only the new green tags, never the orange one.
- Pool card: green "📦 Arrived · 8 Dec" (all parts in per ME2L, none given out = plannable), green
  outline "📦 Issued · 9 Dec"; orange tag's tooltip now says "PO … arrived …". `partsBadge()`;
  `partsState()` (Ready-to-plan filter) unchanged. EN/AR `parts_tag.arrived/issued/*`.
- 6 backend tests (`TestMb51` + stale split), 3 web. Each rule broken -> a test fails. 1853 backend,
  web/shared tsc clean. Web + backend only, no OTA. mb51 last delivered 2026-11-27 -> grey until fresh.

### Planning made easier — list agreed 2026-12-10 (Ali: "make the planing eaiser and effective")
- Order: 5 gauge -> 3 real-hours count -> 1 parts hold in Generate -> 4 weekly plan score -> 2 "Can't start"
  button (needs OTA). **6 (publish: reminder / auto-publish / started week always visible) PARKED by Ali
  until the others are done — ask A/B/C again then.**
- **5 Crew fuel gauge — BUILT 2026-12-10, NOT PUSHED.** The board had NO day-vs-budget display (only a
  ">10 h" warning blind to head-count). Now under each day header, per crew of the open berth:
  "PM crew 9 / 12 h" + bar; green < men x 6 h, orange up to men x 8 h, red past it. Same wallets as
  Generate/Spread (`app/services/day_gauges.py` on `build_week_wallets`); one-team berth = one row;
  a 'both' job counts on east; no team rules -> nothing drawn. `GET /<plan>/day-gauges`
  (`app/api/work_plans_day_gauges.py`, planners only). Web `DayGauge.tsx`, `utils/day-gauge.ts`,
  EN/AR `day_gauge.*`. 6 backend tests `tests/test_day_gauges.py`, 5 web. Not seen in a real browser.

### TO DO — one real week on the board (Ali, 2026-12-10: "keep this in the to do list ... i need to be more active in it")
- **Production facts 2026-12-10:** every plan since August is DRAFT (none published); weeks 22 + 29 Nov hold
  0 jobs; no plan exists for 6 Dec; 561 of 566 tracked jobs `not_started`; 3 jobs + 19 operations have a
  believable real duration. Ali: a, b, c, d all true (paper/Excel still used; plan feels wrong/slow; crews
  and supervisors do not use the phone). **So real-hours learning (idea 3) and the weekly score (idea 4)
  have no data — do not build them until a week really runs.**
- Proposed, NOT approved, waiting for Ali: (1) started week always visible to crews (publish option C);
  (2) supervisor "Close the day" screen: each job Done / Not done + reason; paper via the existing
  supervisor sheet PDF; Ali reports each wrong Generate result as an exact case.
- Parked behind it: parts hold in Generate (idea 1), "Can't start" button (idea 2).
- **A second session is building a Manual / AI planning agent on a DEMO COPY** at
  `~/Documents/Busniss/H@nd/product/maintenance-hub-ai/` (copied at `f3c36ab2`, no .git, no .env, no
  CLAUDE.md). Plan `~/.claude/plans/fluffy-giggling-nova.md`. Never edit the copy from here; moving it
  into this repo is a separate decision and must follow this file's rules.

### The AI Planner — Manual / AI switch (Ali, 2026-12-10) — plan + progress: `tasks/ai-planner.md`
- Ali: "a button that i make manul or ai ... he make the plan and everything by himself"; an expert of
  30 years in terminal equipment maintenance; **goal: move to PREDICTIVE maintenance** (to add as step 9).
  His answers (fully alone; daily truth = SAP + supervisor day close + workers, never assumed; a job nobody
  reports on moves to the next day; hand edit in AI mode = never touched again; real names may go to
  Claude; weekly run Friday evening; emails as a person; chat on board + Telegram) are in the plan file.
- Design: HANDS = existing planning tools only; HEAD = Claude picking from allowed moves; GUARD = hard
  rules in code; LEDGER = before/after per action (Undo). 9 steps, one commit each.
- **Step 0 BUILT 2026-12-10, NOT PUSHED (no behaviour yet):** tables `plan_agent_settings` / `_runs` /
  `_actions` + `work_plan_jobs.lock_source` (human | must_do | agent, NULL = human) — migration
  `b8c9d0e1f2a3` + start.sh. `PLAN_AGENT_ENABLED` (env, default OFF) is the server master switch; the
  board button does nothing while it is off. `app/services/plan_agent/mode.py` (`ai_mode_on`,
  `note_hand_edit`), `app/api/work_plans_agent.py` (`GET/PUT /agent/settings` — PUT admin only,
  `GET /<plan>/agent-runs`). In AI mode a hand edit locks the job — `note_hand_edit` in: add job,
  schedule SAP order, PUT job, move, bulk-move (moved jobs only), bulk-priority, bulk-assign,
  bulk-spread, assign, unassign, make lead, replace, auto-crew. NOT hooked: delete, tasks/notes,
  must-do stars, supervisors strip. Web:
  `PlanModeToggle.tsx` beside the view toggle; AI mode hides Generate + Auto-Schedule, disables Clear;
  old "AI" button renamed "AI hints". 11 tests `tests/test_plan_agent_foundations.py`, 3 web.
- **⚠️ STEP 0's DEPLOY FAILED TO START (2026-12-10 20:32 UTC, `eac39354`), Render kept `f3c36ab2` live — no
  outage.** `./start.sh: line 16: /usr/local/bin/python: Argument list too long` (exit 126): the boot
  `python -c "..."` block was 130,611 bytes, 461 under Linux's 131,072-byte limit for ONE argument; the
  AI planner lines made it 133,453. The migration had already run fine (3 tables CREATED,
  `lock_source` ADDED). Fix: those lines are out of start.sh again (the migration is enough — `flask db
  upgrade` runs first on boot); `test_no_start_sh_python_block_is_too_long_for_linux_to_start` guards
  the size. **RULE: new schema goes in a MIGRATION only; never add to the start.sh boot block.**
  **Open for Ali:** the block is still 461 bytes from the limit — moving it into a .py file is the real
  fix (a change to the production boot script: his call).
- Review fixes in step 1: the timer never re-plans a week an admin UNDID (only Run now does); a run left
  `running` > 30 min (server restarted) counts as failed and no longer blocks its week; each ledger
  action is committed at once and a crash sweeps the jobs Generate had already saved; `/ai/auto-schedule`
  is refused in AI mode too; the real parts reader is tested against a real file.
- **Tell Ali before the first real run:** "Plan this week now" on production is the first real publish
  since August — crew phones + emails to the planning team and the store. The board has no switch for
  `auto_publish` yet (API only).
- **Changed from the plan:** the agent's system user moves to step 1 — `users.role` has a DB CHECK of six
  roles, so a new `system` role would mean altering that rule on production. Decide the safe way there.
- **Deploy needs:** push (restart creates the tables; check the log for `Added work_plan_jobs.lock_source`
  and `AI planner tables ensured`). **Do NOT set `PLAN_AGENT_ENABLED=true` yet:** until step 1 ships the
  button would say "The AI planner runs this board" and hide Generate while nothing plans.
- **Step 1 BUILT 2026-12-10, NOT PUSHED — the weekly run, fixed rules (no AI head yet).**
  `app/services/plan_agent/weekly.py`: EXACT-Sunday week (never the overlapping Monday inspection
  plans) -> hold orders waiting for parts (fresh files only; a ⭐ order is never held) -> the app's own
  `generate_plan(..., hold_orders=)` -> publish like a person minus points -> ledger -> report EN/AR
  (in-app to planners + Telegram). Skips a published week and a week with work recorded. A crash undoes
  itself and leaves a `failed` run. `ledger.py` = before/after per action; **Undo** removes the run's
  jobs (back to pool), sets the week to draft, keeps + names started jobs; only the newest run can be
  undone. Timer `plan_agent_weekly_tick` every 15 min -> `weekly_due` (default Fri 18:00 Baghdad, once a
  week, stops after 2 failures). Routes: `POST /agent/run` (admin, AI mode, background thread, 202),
  `POST /agent-runs/<id>/undo`. Server now REFUSES Generate / Reject / Auto-schedule / Clear and Telegram
  `/generate` + `/undo` in AI mode (Clear preview stays open). Web `AgentRunsButton.tsx` (drawer: Plan
  this week now, reports, Undo), shown in AI mode.
- **Publish moved out of `work_plans.py`** (move only): `app/services/plan_publish.py`
  `publish_work_plan(plan, user_id, send_email, award_points)`. `work_plans.py` 1,725 -> 1,634 lines.
- **No robot user:** the agent's rows carry the admin who switched to AI (`agent_author_id`), so the
  "plan creator" notices still reach a person; the run log says it was the agent.
- 18 tests `tests/test_plan_agent_weekly.py` (6 rules broken one by one -> each fails). Note: 2 orders can
  be 4 jobs — a long service is split over two days.
- **Step 2 BUILT 2026-12-11, NOT PUSHED — the AI head (Claude).** Before Generate, the head reads the
  open SAP orders (number, machine, text, priority, overdue, hours, parts, a person's stars, machines down)
  and may do THREE things through strict tools: `star_must_do`, `hold_order`, `planner_note` (EN + AR,
  appended to the report under "Planner's note"). It places nothing and crews nothing — Generate does.
  Moving jobs / swapping men by the AI comes with the daily run (step 4).
  - `plan_agent/brain.py` `converse()`: official `anthropic==1.17.0` SDK (new dependency, + httpx2 etc;
    no existing pin changes), `client.beta.messages.create`, model `claude-opus-5-5`, effort `high` set by
    name (the model's default is `medium`), thinking left on (cannot be disabled on this model), NO forced
    `tool_choice` (it 400s), `fallbacks="default"` + beta `server-side-fallback-2026-07-01`, 6 rounds max,
    a refusal / max_tokens answer stops BEFORE its tools run. Key = env `ANTHROPIC_API_KEY`, read by the SDK.
  - `plan_agent/head.py` = the guard: only order numbers it was given; never hold a person's star; not
    both star and hold; max 12 stars / 30 holds; a reason required; every star + hold in the ledger; Undo
    removes the head's stars, never a person's. `advise_week` never raises — no key / error / refusal =
    fixed rules, report says "AI head: off".
  - `plan_agent/persona.py` = the standing brief (30-year terminal planner + the yard's own rulings).
  - Sent to the AI: orders, machine names, job texts. NO people's names in this step.
  - 13 tests `tests/test_plan_agent_head.py` with a fake AI (no real call has been made yet).
  - **Before the first real call:** show Ali the price from the official pricing page (skill table, cached
    2026-11-03: Opus 5.5 $4 in / $20 out per million tokens). Ali sets `ANTHROPIC_API_KEY` on Render.
- ✅ Step 2 DEPLOYED `d66d2276` (Render deploy list: `live`, 2026-12-10 21:36 UTC). No key set, so no call.
- **Security review after the push (prompt injection), FIXED 2026-12-11, NOT PUSHED:** job texts come
  from SAP and are typed by people, so a text could try to steer the AI. Now: the data is fenced in
  `<week_data>` and both the brief and the message say texts are data, never instructions; **in code the
  head can never hold `urgent` / `critical` work** (`NEVER_HOLD_PRIORITIES`); the note in the report is
  labelled "written by the AI, not checked by a person". 2 new tests. **Open for Ali (the review also
  suggested it):** should a week where the AI starred or held something wait for a person's OK before it
  is published? He chose "fully alone"; `auto_publish` off already gives that, but has no board switch.
- ✅ First security fix DEPLOYED `afcc39d0`. **Second security review, FIXED 2026-12-11, NOT PUSHED:**
  (1) "urgent" was read from the score's label only — now `may_be_held()` reads THREE fields (score label,
  SAP priority, defect severity; any one says no); (2) one order on two rows (split service) let the last
  row decide — `strictest()` gives every row the strictest answer, over ALL rows before the cut; (3) a job
  text could close the `<week_data>` fence — `fenced()` escapes every `<` and `>`. 3 new tests.
- ✅ Second security fix DEPLOYED `bb73fc2e` (live 2026-12-10 21:55 UTC). **`main` = production = `bb73fc2e`.**
- ✅ **Night branch DEPLOYED `6fde8834`** (live 2026-12-11 21:01 UTC; log: `fleet_availability_days: CREATED`,
  `plan_agent_fleet_rules: CREATED`). Security fix #5 `399397a2` ✅ DEPLOYED with `7eff4335` (live 21:22 UTC). **`main` = production = `7eff4335`.**
- **NIGHT SHIFT 2026-12-11 — branch `night-shift/ai-planner-2026-12-11`, COMMITTED, NOT PUSHED** (Ali's
  paste: commit as you go; a push needs his own words). Log + decisions: `tasks/night-shift-2026-12-11.md`.
- **Step 3 BUILT (night branch): Close the day + one truth per job.** `plan_agent/day_close.py`:
  `day_truth(job, sap_closed)` = SAP closed the order > a person's answer > a running timer; a row the
  19:00 auto-flag wrote by itself (`auto_flagged`) is still `no_report`; never "assumed done".
  `close_job()` writes the SAME tracking row the worker's buttons use (no schema change); the job log
  entry carries `closed_by: "day_close"`. Who may close: planner, the job's supervisor (`engineer_id`),
  or a week supervisor. Only a PUBLISHED exact-Sunday week, only a day that has come; a running timer
  or a finished job cannot be overwritten. Routes `GET /api/work-plans/day-close`,
  `POST /api/work-plans/day-close/jobs/<id>` (`work_plans_day_close.py`). Web page `/day-close`
  (`DayClosePage.tsx`, menu "Close the Day"). 13 tests `tests/test_day_close.py`. Phone screen NOT built
  (needs an OTA). Not seen in a browser.
- **Step 4 BUILT (night branch): the morning check.** `plan_agent/daily.py` `run_daily()`: for each job on
  YESTERDAY of a published week — done -> nothing; no report -> the SAME job moves to today (Ali's choice),
  19:00 guess wiped; a person's not done / partly -> his answer stays, the rest is carried like the
  planner's carry-over (merge into a split service's other half, else a copy with crew); running timer /
  hand lock / already carried -> left alone. One notice per man moved; report counts "no report" per
  supervisor. Timer `plan_agent_daily_tick` (from 05:40 Baghdad, once a day). Undo: moves back, carried
  copies removed. **Two copies of the carry rule now exist** (route + `_carry_answered`) — a later knot.
  NOT yet: urgent orders, a man on leave today, parts arrived. 12 tests `tests/test_plan_agent_daily.py`.
- **Step 5 BUILT (night branch): fleet knowledge.** Migration `f4e3d2c1b0a9`: `fleet_availability_days`
  (append-only daily history per machine type, from the availability mail, timer 09:10 + 15:10 Baghdad,
  runs in Manual mode too) + `plan_agent_fleet_rules` (min available + importance rank per type; source
  ai|human; a person's rule is final). `plan_agent/fleet.py`; head tool `propose_fleet_rule`; weekly report
  "FLEET WARNING" when planned maintenance + machines down leave a type below its minimum (reported, not
  enforced). Routes `GET /agent/fleet`, `PUT /agent/fleet/<type>` (admin). 9 tests `test_plan_agent_fleet.py`.
- Night review fixes: the 19:00 auto-flag marks started jobs too — `day_truth` reads `started_at` + line
  timers, so a started job is PARTLY (carried), never wiped; make_room shields every locked job; crews of
  slid / pooled jobs are told; no order planned twice across the week boundary; a fleet-check error can
  never withdraw a published week. **Real-hours learning must leave out `closed_by: day_close` rows**
  ("Done" stores the estimate as actual hours).
- **AI in the morning check BUILT (night branch, 2026-12-11).** `plan_agent/head_daily.py`: after the rules,
  the AI may `move_job` (not started, this week), `place_order` (pool order, this week), `planner_note`.
  Guard in code: given ids only, today..week end, never started / a person's lock, never past the crew's
  full shift (`day_gauges`), max 10 a morning, all undoable. Cannot split a job over two days yet. 7 tests
  `tests/test_plan_agent_head_daily.py`. Without a key nothing extra happens.
- **AI words stay in the app (Ali, 2026-12-11: "now only app").** The AI's note and its reasons
  show on the board / in-app notice only. Telegram gets the code's facts ("AI moved job #312 to
  2026-12-14 — the reason is in the app."). `send_to_planners(telegram_en=, telegram_ar=)`.
- **For step 1 (decisions + debts):** the agent's user; "Run now" + Undo routes; refuse Generate / Clear /
  Telegram `/generate` on the SERVER in AI mode (today only the web hides them); **a published week refuses
  hand moves (`move_job`, PUT job), and the agent publishes — so on an AI week a planner cannot drag at
  all: ask Ali how he wants to override a published AI week.**

### Job Details buttons that did not work — ✅ DEPLOYED 2026-12-12 (`89c5d6d4`, live)
- Ali: "transfer between berth and the mark complete ... not working ... check if more things not working".
- **Mark Complete NEVER worked:** `admin-complete` logged `'admin_completed'`, refused by the DB CHECK
  `check_valid_log_event_type` -> 500 every press. Now `'completed'` + `admin_completed: true`.
- The board never showed a finished job: `tracking_status` now in both job payloads (tracking
  eager-loaded) and a green ✓ (n/m) on the day card. Job Details shows "Completed" instead of the button.
- **From the POOL, Job Details wrote to ANOTHER job:** the pool item's id (SAP order / defect id) was
  used as a plan-job id by Transfer, Mark Complete, operations, photos, supervisor, team, lock,
  materials, notes, link SAP, move, Remove from plan. A pool item's window is now read-only with
  "drag it onto a day to plan it" (EN/AR `job_details.in_pool`). Transfer itself works on day jobs.
- Materials list emptied itself after an add (read `data`, server sends `materials`); compact payload
  (every real day, > 10 jobs) had no materials -> added. Equipment "N/A" -> falls back to `equipment_name`.
  Notes save errors now shown; pool SAP orders keep their real type; Move to day waits for the server.
- 3 tests `tests/test_mark_complete_from_job_details.py`. 1983 backend, 168 web, tsc clean.
- **Noticed, not fixed:** `link-sap-order` has no published-week check; `POST /api/defects/<id>/resolve`
  lets any signed-in user resolve a defect (only technicians are limited).
- Plan for the board redesign (header B + C, card 2) + "Check found OK": `tasks/board-redesign-and-found-ok.md`.

### "Check found OK" for an inspection defect — ✅ DEPLOYED 2026-12-12 (`89c5d6d4`, live)
- Ali: "we repair without noticing that it is a defect from inspection, so when i press it it considered done".
  His answers: CLOSED in one press (not 'resolved'); Job Details only; optional note; admins + engineers.
- `POST /api/defects/<id>/found-ok` (`app/api/defects.py`): only a defect with an `inspection_id`, not
  already closed; note = "Checked — found OK[: typed words]" (NFC, 500 max); every plan job for that
  defect is marked done (tracking completed + log 'completed' {found_ok}). Engineers may close a defect
  ONLY through this button (the plain close stays admin-only).
- Web: `components/work-planning/FoundOkButton.tsx` in Job Details (pool or day), EN/AR `found_ok.*`.
- 5 tests `tests/test_defect_found_ok.py`, 2 `FoundOkButton.test.tsx`. 1988 backend, 170 web, tsc clean.

### Board redesign: tool rail + berth cards + pool card 2 — ✅ DEPLOYED 2026-12-12 (`1c6d643f`, live, with the React 19 confirm fix)
- Ali chose header "B + C" and card 2 (mockup https://claude.ai/artifact/3SzzADjXRYfEnc5xaNAPzx).
  Branch `night-shift/board-redesign-2026-12-12`; notes `tasks/night-shift-2026-12-12.md`.
- `BoardRail.tsx`: dark 56 px rail (Manual/AI, Machines, Check week, Clear, Hints, Conflicts | PRM,
  Down, Defects with counts | Stats). The SAME components draw an icon trigger via `useRail()`.
- Top row is ONE line at 1024 px: short date, view, status pill ("Draft · hidden" red only once the
  week began), Generate, Publish/Revise, Actions (icon; holds Auto-Schedule + PDF now), panel.
- `BerthCards.tsx` + `utils/berth-cards.ts`: East/West cards — jobs, hours, "N no crew", a bar per day
  from the day gauges (hidden without team rules), day + night engineers (same picker). Tap = berth.
  PRM / availability stay yard-wide on the rail (matched by machine name, not berth).
- Pool card: lateness block + name alone + wrapping status row (same tags, nothing dropped).
- Day cards: machine CODE never cut, rest ends in "…". Health strip opens with Stats.
- Checked in headless Chrome at 1024×768, 1440×900 and Arabic (private copy, testing config, fake data).
- Measured at 1024×768: days start at 268 px (was 422 on `89c5d6d4`). Every moved control clicked.
- **⚠️ Found: antd static dialogs do not draw on React 19 — 22 `Modal.confirm` boxes never opened**
  (Auto-Schedule, Publish/Revise in Actions, the switch-to-AI confirm). Fix (`unstableSetRender` in
  `src/main.tsx`, no new package). Ali 2026-12-12: "merge" — merged into the redesign branch.
- 6 new web tests (BoardRail 3, berth-cards 3). 176 web, 1988 backend, tsc clean. Web only, no OTA.

### Translation 404 + follow-up task crashes — FIXED 2026-12-12, NOT PUSHED
- Production log 8-12 Dec: every translation first called `gemma-3-4b-it`, which Google's API answers 404
  (Gemma 3 retired there). Removed from `translation_service._translate_gemini` and from
  `openai_service._call_gemini_text` (the AI inspection report). Gemini 2.5 Flash was already doing the work.
- `create_followup_assignments` / `check_overdue_followups` logged FAILED every run: the service returns a
  plain count, the scheduler called `.get()` on it. The work was always saved; only the log line crashed.
- 4 tests `tests/test_followup_and_translation_fixes.py` (follow-up ones fail on the old scheduler). 1992 pass.
- **AI inventory (2026-12-12):** 24 AI features mapped; no shared provider router. Noticed, not fixed: Groq
  vision models `llama-3.2-11b/90b-vision-preview` likely retired; work-plan "natural query" calls a missing
  `ReportService.analyze_report_text`; dead AI code paths (classify-job, handover transcribe, video).

### AI planner: Claude, GPT, Gemini or Ollama Cloud — BUILT 2026-12-12, NOT PUSHED
- Ali: "i need also to use ollama cloud models, gpt, gemini, claude"; he chose "c" (he sets the order in the
  AI drawer) and OK'd the column. `plan_agent_settings.head_providers` (migration `d7e8f9a0b1c2`, only if missing).
- `plan_agent/brain.py`: one loop, one "talker" per AI. Claude request unchanged. GPT = Responses API (OpenAI
  docs: GPT-6 needs it for tools), `previous_response_id`. Ollama Cloud = Chat Completions at `<host>/v1`.
  Gemini = REST, key in a HEADER, its answer sent back unchanged (thought signatures).
- **Next AI only if one FAILS before any tool reached the guard.** A refusal / cut-off is an answer (stops).
  One clock for the whole chain. Non-Claude tool arguments are schema-checked BEFORE the guard.
- Model names are env settings: `PLAN_AGENT_CLAUDE_MODEL` (claude-opus-5-5), `PLAN_AGENT_OPENAI_MODEL`
  (gpt-6.2-sol), `PLAN_AGENT_GEMINI_MODEL` (gemini-3.8-flash), `PLAN_AGENT_OLLAMA_MODEL` (NO default — Ollama is
  off until set). `PUT /api/work-plans/agent/providers` (admin). Drawer: `AiOrderPanel.tsx`, EN/AR `ai_order.*`.
- **⚠️ GEMINI_API_KEY / OPENAI_API_KEY / OLLAMA_API_KEY already exist for photos + translation.** With no
  Anthropic key, the planner would run on the next AI in the order once PLAN_AGENT_ENABLED is on. Untick any
  AI you do not want BEFORE switching the planner on.
- A skipped AI is NAMED in the weekly + morning report ("Claude failed (AuthenticationError); Gemini did the
  work") — error TYPE only. Whole numbers sent as 3.0 are accepted as 3. SDK names checked by inspect.signature.
- conftest removes every AI key in every test. 26 tests `tests/test_plan_agent_providers.py` (backup rule and
  argument check each broken -> tests fail; migration run twice). 2018 backend, 178 web, tsc web/shared/mobile
  0. NO REAL CALL yet, nothing opened in a browser. Smoke test per AI (no-write handler) before first real use:
  Gemini integer/lowercase-type handling, GPT high effort inside 240 s, price page for each.
- ✅ DEPLOYED `09c48543` (live 2026-12-25 19:05 UTC, log `head_providers: ADDED`). `PLAN_AGENT_ENABLED=true`
  set 19:14 UTC (Ali); board still Manual. Smoke test in the Render shell (`PYTHONPATH=/app python /tmp/smoke.py`,
  made-up week, nothing saved): Gemini HTTP 503 (busy), GPT 429 `credit_balance_exhausted`, Ollama no model,
  Claude no key (Ali: add later).
  `PLAN_AGENT_OLLAMA_MODEL=glm-5.4` set 2026-12-25 20:00 UTC. **Re-test 2026-12-28: Ollama glm-5.4 WORKS** — end_turn,
  4 tool calls, 0 refused, 7,923 in / 25,936 out tokens, 138 s (limit 240). Gemini still 503, GPT still 429. Ollama did
  NOT hold the parts-waiting order (the code's parts hold does that anyway). Board still Manual.

### AI planner step 5b — inspections — ✅ DEPLOYED `8afedb28` (live 2026-12-29 19:04 UTC)
- Ali's answers: new critical+high defects go in from the morning check (medium/low wait for Friday); after
  13:00 a later job of a machine on tomorrow's list moves to tomorrow; the agent names inspectors (AI mode only).
- **1a** `head.py`: the AI sees inspection defects as `D-<id>` (severity sent), may star/hold them; never holds
  critical/high (`may_be_held`). Generator `hold_orders` matches `D-<id>`. Morning head ignores `D-` rows.
- **1b** `plan_agent/defects.py` in `run_daily`: open critical/high inspection defects created after the week was
  planned (newest done weekly run, else week start) and not on the week; first day with room (`_fits`), not a
  blackout day, crew by `staff_one_job`, max 5 a morning, ledger "place" (Undo removes), crew told.
- **2 + 3** new run kind `afternoon` (`plan_agent/afternoon.py`), timer `plan_agent_afternoon_tick`, due from
  13:15 Baghdad once per day when tomorrow's lists exist, AI mode only. `one_visit.py`: a machine's later jobs
  move together or not at all (skip locked/started/split/crew away/blackout/no room), ledger "move".
  `inspectors.py`: unassigned rows only, mech + elec inspectors, not on leave, roster covers the shift
  (shared `app/services/roster_shift.py`, also used by `/roster/day-availability`), fewest this week; through
  `assign_team` (fills the berth, notifies, syncs Monday-plan inspection jobs). Undo = `unassign_team` + removes
  those inspection jobs + tells the men. i18n `plan_agent.kind_afternoon` EN/AR.
- 22 tests `tests/test_plan_agent_inspections.py` (4 rules broken -> tests fail). Afternoon run hangs on the
  exact-Sunday week (draft too) so Undo is on the board; no week = nothing assigned; no change = `skipped`;
  no roster entry = profile shift decides. 2074 backend pass (+1 known flake, passes alone), web 183, tsc clean.
- **Noticed, NOT fixed:** `assign_team` docstring says it checks the shift but does not
  (`inspection_list_service.py:240`); the board's auto-assign skips only roster `off`
  (`inspection_assignments.py:1065`); a person's `unassign_team` leaves the synced inspection job on the Monday
  plan; the generator's defect dedupe is per plan, so an unfinished defect is planned again next week.

### Close the Day on the phone — ✅ DEPLOYED `42032e92` (live 2026-12-30 04:21 UTC) + OTA `7930b0ef-0c63-4fc4-a106-5577fbca7912` (preview)
- **OTA sent from a clean worktree of the commit** — the Mac's folder holds the login work, and `eas update` bundles the DISK.
- Ali chose "2 than 6". New `mobile/src/screens/shared/DayCloseScreen.tsx` (route `DayClose`): same answers as the
  web `/day-close` — ✅ Done in one tap, ❌ Not done -> reason chips + hours left (0-99, empty allowed) + note (NFC).
  ‹ › day arrows back from today, never forward (`stepDay` in `packages/shared/src/utils/day-step.ts`, 3 tests).
  All / East / West, counts. Ways in: top of My Work Plan (admin/engineer/specialist/maintenance, not inspectors)
  and admin More. No server change; the server still decides who sees which jobs. 4 new `day_close.*` words EN/AR.
- Checks: mobile tsc 0, web tsc 0, shared 107, web 183, `tests/test_day_close.py` 13. **Not tapped on a real phone.**

### Roster code `L` = leave — ✅ DEPLOYED `b9f0ece0` (live 2027-01-01 07:22 UTC)
- Ali: "L is leave". The courier's roster had 56 `L` cells skipped as unknown (men looked free on a day at home).
  `'L': 'leave'` in `SHIFT_CODES` (`app/services/roster_import.py`); test `test_l_is_leave` (fails without it).
- Checked: January 2027 DID arrive — file at 2026-12-31 20:20 UTC had 396 date columns (2026 + 31 Jan days),
  created 1,178 days for the 45 matched men. 58 of 103 SAP ids are not app users (skipped by design).
- Takes effect on the courier's NEXT roster file (the current one is already marked read).

### SD / SN shown on every roster screen + "Roster from the courier" line — ✅ DEPLOYED `b9f0ece0` + OTA `39081f96-a374-4fcd-98d1-986d8867afdb` (preview)
- Ali: Hassan (SAP 500807) is SN 1-4 Jan but showed as N. The DATA was right (night + standby=True, checked in the
  Render shell); only 2 screens read the standby mark since 2026-12-02. Now also: phone Team Roster
  (`TeamRosterScreen.tsx`, phone night is navy now — purple = standby), web Dashboard "(SN)", web + phone inspector
  pickers "Standby" (admin AND engineer `TeamAssignmentPage`). One helper `rosterCode()`
  (`packages/shared/src/utils/roster-code.ts`, 3 tests). **Board team-pool pills now print `SN` / `SD`** — an SN pill
  showed only 🌙 like a plain night and the navy/purple colours are too close (likely what Ali saw).
- Guard `apps/web/src/utils/roster-standby-guard.test.ts`: every screen calling `rosterApi.getWeek/getDayAvailability`
  must read `.standby` in code (comments ignored) or be listed with a reason (EmployeePool: leave only). Verified by
  breaking it.
- Team pool grey line: "Roster last changed by the courier: <when> · covers to <day>", orange when fewer than 7 days of
  roster are left or no file ever came. NOT "file is old": a file sent again unchanged is answered `already_have` and
  keeps its old `received_at`, so age would warn falsely. Same reason `L` lands on the next CHANGED roster file. `GET /api/pool-freshness` now carries `roster` (`roster_freshness()` in `app/api/pool_freshness.py`; covers_to =
  last COURIER day, a hand-typed later day does not count). 4 tests in `test_backlog_overlay.py`. EN/AR `roster_code.*`.
- One filename hint: `COURIER_FILENAME_HINT` in `roster_import.py`, used by the timer, `flask import-roster` and the line.
- **Needs push + phone OTA** (phone roster + picker). Not seen in a browser or on a phone yet.

### AI planner step 6 — talking to the planner — ✅ DEPLOYED `cc3e3dd4` (live 2027-01-01 08:27 UTC)
- Ali chose 1a 2b 3b. Board: **Ask the planner** button (`AskPlannerButton.tsx`) beside the AI drawer, shown whenever
  `PLAN_AGENT_ENABLED` is on — in Manual mode too, where it only answers. Telegram: plain words (not a /command) go to
  the planner ONLY when they are not a command the bot knows (bare `today` / `plan east` still answer as before; an
  unknown `/word` is still "I do not know that one"); "⏳ thinking" first, the full answer after (1a: chat answers
  only — weekly/morning reports stay app-only).
- `app/services/plan_agent/chat.py`: one run of kind `chat` per question (`RUN_KINDS` already had it — no schema
  change). Facts: this week's jobs with their stored `why` (`plan_reason`) and the crew's short names (Ali,
  2027-01-01: "yes names" — the weekly head still sends none), the week's ledger, the pool (weekly head's `pool_view`, 80 max), machines down, the person's
  last 6 questions (24 h). Dates written "Tue 5 Jan": `clean_ai_text` removes any 7+ digit run by design. Fenced like the weekly head; answer cleaned line by line (`clean_ai_text`).
- 2b: tools `move_job` (the morning check's guard `head_daily._Morning`, unchanged: not started, not locked, today..week
  end, crew's full shift; the guard gets only jobs from today on) and `star_must_do` (a pending pool order, on NEXT week's plan via `ensure_week`; refused when
  next week is published). Max 5 changes a question. Manual mode: every tool refused with the reason. Undo (admin) from
  the AI drawer, as for any run — a chat that changed something becomes the newest run, so it holds the Undo button
  until undone. On a published week the moved job's crew is told. The drawer lists a chat only when it changed the
  plan; question-only chats stay the asker's. 3b: `engineer_or_admin_required`; only the asker may read an answer.
- Routes in `work_plans_agent.py`: `POST /agent/chat` (202, background thread — an answer can outlive the 120 s web
  timeout), `GET /agent/chat` (my last 20), `GET /agent/chat/<id>`. One open question per person (15 min).
- Security review fixes (same day, before the push): `generate` / `undo` in Telegram run only WITH "/" ("undo the move
  of 7001" goes to the planner); AI mode re-read fresh before every change; the answer is cleaned line by line AND
  whole (a phone number split over lines); a star only for an order the planner was shown.
- 17 tests `tests/test_plan_agent_chat.py` (each rule broken -> a test fails), 2 web.
- ✅ **DEPLOYED `bcf57fd3`** (live 2027-01-01 08:41 UTC): a second review found the whole-text check could be fooled (two full numbers merged with
  a split one into one mark). Now: if the line-by-line result and the one-line result disagree in ANY way, the
  stricter one-line version is sent. Test `test_full_numbers_beside_a_split_one_cannot_hide_it` fails on `cc3e3dd4`;
  `test_a_normal_answer_keeps_its_lines` proves ordinary answers keep their lines. 19 chat tests. EN/AR
  `planner_chat.*`; run label reuses the existing `plan_agent.kind_chat` ("Your order" / "أمرك").
- **Not tried with a real AI yet** (only Ollama glm-5.4 works today). Web + backend only, no phone update.

### AI assistant bubble repaired + the 80% warning — ✅ DEPLOYED `0cddf927` (live 2027-01-01 14:15 UTC)
- Bubble answered "an error occurred" to everyone: OpenAI shut its Assistants API on 2026-08-26 (log: 404). Now
  `app/services/assistant_chat.py` uses the planner's AIs and order (`brain.converse`, no tools, effort low, 80 s for
  the whole chain because the browser gives up at 90 s, max 3 questions at once: 1 process, 8 threads). No plan data.
  Nothing stored: the page sends its last 8 messages. Dead `AssistantService` + `OPENAI_ASSISTANT_ID` removed.
- PM Templates "generate with AI" uses the same route; while it was dead it silently filled in a ready-made list.
- `check_red_zone` (job past 80% of planned hours) crashed on Postgres (`json ~~ text`), so the planner was never
  warned. The "already warned?" check is now done in Python; the notice has Arabic. Goes to the plan's creator only.
- Security review before the push: too-long messages refused, text cut before tidying, one open question per person,
  Claude cut off at the limit (`hard_stop`, bubble only; the planner's request is unchanged).
- 19 tests (`test_assistant_chat.py`, `test_red_zone_warning.py`). No real AI call made yet. Web + backend, no OTA.
- **Noticed, not fixed:** `useAIInsights.ts` (Profile page) holds made-up insights as fixed text.

### Keyboard over the box + honest job hours — BUILT 2027-01-01, NOT PUSHED
- Ali: the keyboard "covers the working area"; "sometimes it did not work"; a finished job "did not count the actual
  time". He approved four fixes "with the 5 minute rule".
- **Keyboard:** Android edge-to-edge no longer shrinks windows. `components/common/KeyboardLift.tsx` is now the OUTER
  view of every pop-up with a typing box (45) and of the whole navigator (`RootNavigator`, Android only), so full pages
  lift too; tabs hide while typing. Android does not report a keyboard CHANGING height (numbers -> letters), so mixed
  pop-ups keep `KEYBOARD_SWAP_ROOM`. **New pop-up with a TextInput = use KeyboardLift + `keyboardShouldPersistTaps`.**
- **Typed hours:** `parseHours` / `parseWorkedHours` (`packages/shared/src/utils/finish-time.ts`): `1,5`, `٢`, `١٫٥`; a
  wrong or empty number now says so (Start did nothing, silently). A late suggestion no longer wipes what he typed.
- **Finish:** one `FinishJobModal` for My Work Plan, Job Execution and the big buttons. Shows what the clock counted;
  under 5 min or still paused = tick "this time is right" or type the real hours. The rule is on the PHONE only (an old
  app still finishes). `/complete` takes `actual_hours` (0.01-99) + `time_confirmed`; typed hours count, and the
  'completed' log keeps `hours_source` typed | clock | not_measured + `clock_hours`. Old records untouched.
- **Mark Complete (web, `MarkCompleteButton.tsx`):** asks the real hours; empty = the worker's clock, else NULL "not
  measured" (it saved the ESTIMATE as actual). A clock stopped by the evening check stays stopped. A finished job in Job
  Details shows its real hours and who typed them.
- Tests: 23 `tests/test_honest_job_hours.py` (all fail on the old code), 10 `finish-time.test.ts`, 4
  `MarkCompleteButton.test.tsx`. 2103 backend, 194 web, 120 shared. Real app run on an emulator, EN + AR, pretend server.
- **Needs push, then phone OTA.** Not tried on a real phone; web button not seen in a browser.
- **Found, NOT fixed:** `LiveAlertBanner.tsx:42` (phone) and `LiveTicker.tsx` (web) hold MADE-UP alerts;
  `day_close.py:177` still saves the estimate as actual; bottom-tab icons show as empty boxes;
  the separate defect jobs (Specialist/Engineer Job Detail) have no 5-minute rule.

### Still open
- **PARKED by Ali 2026-12-28 (do NOT build):** (1) WhatsApp to technicians (no WhatsApp code exists; needs Meta
  business account + templates, paid per message; or reuse Hassan AI). (2) App writes back toward SAP by filling the
  robot's `Close Orders Bulk.xlsx` (needs a download route + courier change + a person's check; writes into SAP).
  Board stays Manual; AI mode not switched on.
- **SAP sync is at 97% of server memory (2026-11-27).** Render Starter = 512 MB (limit 537 MB).
  The 14:06 UTC in-process sync peaked at 519 MB. `flask rebuild-pool` in the shell starts a SECOND
  app copy (+141 MB) and is OOM-killed silently (prints `starting`, no `status:`). Do NOT use it
  until fixed; the nightly 02:02 in-process run still fits. Fix = bigger plan (Ali's call) or a
  leaner IW39 read.
  **Ali chose the leaner read (no extra cost), plan `tasks/bites-reader-plan.md`.** Step 0 (BUILT,
  NOT PUSHED): `_MemoryLog` marks memory now/peak after each sync step -> log lines
  `SAP pool sync memory:` + report key `memory_steps`. Read the 02:02 log to find the heavy step.
  Suspect: openpyxl loads the whole shared-strings list of all 144 columns; IW49 is opened twice.
  **MEASURED 2026-11-28 (3 runs): peak 332 / 367 / 309 MB, all ok.** Fresh worker: IW39 +69 MB,
  IW49 +31, IK17 +8. The 519 MB was a worker already swollen by a day of requests, not the sync.
  Bites reader is no longer urgent; build it with the parts files (ME2L would add ~80 MB).
  **Both log errors FIXED 2026-11-28, NOT PUSHED** (`tests/test_scheduler_two_fixes.py`, 4 tests, fail
  on the old code with the exact production errors): `send_review_reminders` night half lacked the
  `timedelta` import (night reminders never sent); `check_daily_completion` work-plan half had FIVE
  wrong names (plan_date, day_id, job_id, job.status, 'verified') — specialists/maintenance never got
  the 3-pt daily bonus since March. Inspection jobs skipped there (inspectors paid once, from lists).
  Past days NOT back-paid.
  PC note for missing/stale SAP files: `tasks/pc-note-missing-sap-files.md` (ME5K new; MB51 etc daily).
- **Watch these two first when Stage 2 goes live** (final review, knowingly not fixed).
  (1) A worker's Finish still waits on Telegram — one 15s POST per planner, after the
  commit now, so his work is safe and the transaction is closed, but the phone still
  waits. Fix is a background thread if it is ever felt. (2) `expires_at` is LOCAL
  midnight compared against `datetime.utcnow()`, so buttons stay alive ~3h past Baghdad
  midnight and can place a job on a day already over. Pre-existing Stage 1 pattern.
- **`job_has_started()` day boundary (2026-09-24, known, not fixed):** `since` is the job's
  day at LOCAL midnight, `started_at`/`done_at` are UTC. A line TICKED done 00:00-03:00
  Baghdad time on the job's day is not counted. Running/paused lines are always caught by
  status, so the gap is one finished line, nothing else touched, in the small hours. Same
  shape as the `expires_at` residual above.
- **Three smaller Stage 2 residuals, all deliberate.** A press re-checks neither the
  men's shift nor whether they have picked up other work since; a FAILED swap leaves
  that crew unaskable for the rest of the day; `exclude_orders` matches only a bundle's
  first member (over-suppresses, which is the safe direction).
- **`schedule_sap_order` diverges from the generator**: no re-pricing, no capacity check,
  staffs nobody. `place_one` replaces that behaviour for the bot; the endpoint is otherwise
  untouched. **Berth IS now handled** (fixed 2026-09-13, see below).
- **The 2000HR has its own price: 18h with 2 men** (Ali, 2026-09-12). `PM_BY_PACKAGE`
  in `job_durations.py`. RS109 with both open: **48 man-hours → 36**, and the same
  36 whether or not the 250HR order happens to be open. The crew curve is NOT stretched
  over it — 3 men still get 18h until measured. **Only the reach stacker's 2000HR is
  known**; every other family/package falls back to the ordinary figure, which
  under-prices on purpose.
- `pm_interval_hours` MOVED from `sap_order_parser` to `job_durations` (one
  implementation, re-exported so both import paths work) — reading the package is a
  pricing question, and a second regex would forget the `25/5H` case.
- ✅ **ACD alone is 3h** (Ali, 2026-09-12) — was 2.0, cheaper than riding with a PM,
  the same shape of error INS had. **All four fault letters now obey the rule** and all
  four are in `test_riding_along_is_never_dearer_than_its_own_trip`, verified by breaking
  each one in turn. No exceptions carried.
- **ECH with 4 men uses the 3-man figure (7h)** until Ali gives the real number.
- **Rank WITHIN urgent.** 40 of 133 SAP orders are urgent and 33 more are high, so the
  label has stopped sorting anything. The numbers to rank by are already stored:
  `overdue_value` (days for calendar PMs and correctives, hours past 250 for hourly).
- **~2,000 legacy `sap_work_orders`** stamped to plans 6-38. Invisible to the box but
  they broke one cleanup already. `UniqueConstraint('work_plan_id','order_number')` is a
  leftover from per-week pools — one order should mean one row.
- **Removal-rule recipients:** all 8 admins+engineers today; Ali is meant to be the
  filter. Undecided.

### Other
- Full QA testing needed (496 passing)
- Add TOGETHER_API_KEY on Render (key ready)
- GROQ_API_KEY returns 401 and OPENAI has no credits — Arabic notification text
  falls back to English (cached + circuit-broken now, so it is quiet, not fixed)
- Google Gemini 429 quota: free tier limited to 5 RPM (known issue since Dec 2025)
- ~~New EAS build needed~~ ✅ Done — Build 934e89de (Android APK, preview profile)

## How to Run Locally
- Backend: `cd backend && flask run --debug`
- Frontend: `cd frontend && npm run dev`
- Local URL: http://localhost:5000 (API) / http://localhost:3000 (Web)

## Context for AI
- This is a bilingual inspection system for the Middle Eastern market
- Primary markets: Iraq, Lebanon, UAE, Saudi Arabia, Jordan
- Part of Tellham Group business
- Owner: Ali


## Change Log
See HISTORY.md for full changelog. Only keep last 3 entries here.
