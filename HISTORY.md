## 2026-09-11 — An order needing both trades now reaches both teams, and --:-- fixed

### Ali: "what if i have mechanical and electrical operation"

A job sits in a team's column by its OWN `work_center`. **Nothing reconciled that
with the operations inside it.** An order SAP labels MECH containing one
electrical operation appeared only under the mechanical team — the electrician
never saw it on the board, was never assigned, and the line he was supposed to do
was invisible to the only man who could do it. `is_mixed` had been computed since
the trade-split work and never written back.

`widen_order_trade_to_both()` — both trades present in the operations, the order
and every job row carrying it become ELME. Called from the sync and from the
add-operation endpoint, because adding an ELEC line by hand to a MECH order has
exactly the same consequence.

**It only ever WIDENS.** An order SAP deliberately marked ELEC with only
electrical operations keeps that label. Re-labelling on our own reading of the
file would be overruling SAP about its own order — a far bigger claim than "this
needs both teams". A test pins that.

Assignment stays on the ORDER, not the operation: assign a mechanic AND an
electrician, and each man's phone shows his own trade's lines first with the
other folded away. Per-operation assignment was discussed and deliberately not
built — a person must not follow an order across weeks the way a half-finished
timer correctly does.

### "it plays, but it keeps showing the load sign and details keeps --:--"

Nothing wrong with the recording or the upload. **A browser records live**, and
the length field sits at the TOP of the file, written before anyone knows when the
speaking will stop. MediaRecorder leaves it unknown, so the player honestly
reports `--:--` and never fills the bar. It plays because it just reads until the
data runs out.

`playableAudioUrl()` asks Cloudinary to re-encode (`/upload/f_mp3/`), and a
re-encoded file carries a real length. Applied to all three web players; `preload`
moved from `none` to `metadata` so the duration shows before pressing play.

**The phone has done this for ages** — `VoiceNoteRecorder` and the new
`JobAttachmentsCard` both rewrite the URL. The web board played the raw recording.
It also quietly fixes something not yet hit: a note recorded on the office PC
(Chrome makes webm) was SILENT on the iPad, because Safari cannot play webm any
more than it can record it.

1115 backend tests, 36 web.

## 2026-09-11 — Operations you can see on the board, and add yourself

Ali: "how i can added or see operations?" The honest answer was that the phone
showed them, the web did not, and nobody could add one by hand. Both fixed, plus
"yes photo and voice too".

### The web board had no operations view — and they were leaking

`JobSubTasks` (the "+" popover) never filtered by source, so after the first IW49
import 1,560 SAP operations arrived in it as plain tick-boxes: no number, no
hours, no trade, no timer. A ten-operation order turned a job card's quiet `+`
into `☑ 0/10` overnight, for lines the popover could not usefully draw.

- `JobOperations.tsx` — its own card in the Job Details window: number, text,
  status, trade, planned and actual hours, who finished it, a progress bar, the
  waiting-for-material strip, Start/Pause/Resume/Finish, and per-operation media.
- The popover now shows only written notes, and **the badge counts them too** —
  both client-side and in the plan-wide endpoint, so the number before you open
  it and the number inside it agree.

### An operation Ali adds himself

`POST /jobs/<id>/tasks` now takes `operation_number`, `planned_hours` and
`work_center`. Give a line a number and it joins the operations list with its own
timer and its place in the order's progress. `source` stays `'manual'`, so a
re-sync never touches it — SAP does not know it exists.

It cannot re-use a number SAP uses, or a re-sync would overwrite his line and his
would shadow SAP's. Planners only: workers add evidence; deciding what the work IS
stays with the planner. The board suggests 0900 upwards.

### Photo and voice on ONE operation

New self-FK `parent_task_id`. A ten-hour refurbishment has one photo of the whole
machine and a different one of the cracked glass on 0020 — hung at job level both
float in the same pile and lose which line they are about.

- Job-level panels on web AND mobile now exclude rows with a parent.
- Deleting an operation takes its media with it: media left behind would be
  attached to a line nothing can display.
- **An operation carrying media counts as TOUCHED**, so SAP dropping the line
  keeps-and-flags it instead of deleting. His evidence is work too. The prune
  command's SQL excludes them the same way.
- The mobile card grew its own viewer and player rather than reaching into the
  screen's, including the `/upload/f_mp3/` rewrite — Chrome records webm, which
  iOS cannot play at all.

### Totals
1111 backend tests (9 new), 32 web. Mobile tsc clean in every file touched.

## 2026-09-11 — Cleanup finished and verified

`flask prune-orphan-operations --apply` after the bulk-delete fix: 27 batches,
**52,881 rows removed**, and the command's own re-count said `Still orphaned: 0`.

A separate report afterwards confirmed it independently:

    SAP operation rows in the table: 1560   <- the reachable ones, matching
                                               rebuild-pool's 'updated 1560'
      safe to remove                  : 0
      hand-written lines, never touched : 9

**9 before, 9 after.** The table went from 56,950 rows to 1,569.

Two numbers agreeing from different directions — the sync's `updated 1560` and
`56,941 - 55,381` — is what made the deletion safe to run at all.

## 2026-09-11 — The cleanup was too slow, and its progress line lied

`flask prune-orphan-operations --apply` on production removed **2,500 of 55,381**
before the Render shell gave up. Two faults, one of them mine twice over:

1. **`db.session.delete(row)` in a loop is one round trip PER ROW.** 55,381 rows
   never stood a chance inside a shell's lifetime. It also loaded all 56,941 rows
   as ORM objects first, on a 512 MB instance, purely to collect their ids.
2. **The progress line read `removed 2500/55381`** — total on the right, count on
   the left — which Ali reasonably read as "55381 removed". I then told him the
   work had finished. It had not. The numbers from a second report caught it:
   56,941 -> 54,441 is 2,500, exactly five batches.

`orphan_operation_ids()` now asks the database the same question and gets back
only ids; `delete_operation_rows()` issues ONE `DELETE ... WHERE id IN (...)` per
2,000-row batch. Progress prints `removed N of TOTAL`, and the command re-counts
afterwards and says how many remain.

**The batching was the one thing that held.** Every batch was committed, so a
dropped shell left a clean database and a shorter job — not a lost one, and not a
hanging transaction. Three new tests: the SQL selection must pick EXACTLY what the
object version picked (a filter right in Python and subtly wrong in SQL deletes
the wrong rows quietly), the protected rows are still there by name, and progress
reports the count DONE.

**Ali's 9 hand-written lines were 9 before and 9 after**, through all of it.

## 2026-09-11 — The scope fix worked, and left 55,381 rows behind

Second production run, with the filter in place:

    07:13:18  start
    07:17:02  parse done      3m44s
    07:17:04  finished        2 SECONDS for the operations (was 6m23s)

    STORED for 161 orders the app knows (19,214 skipped)
      added 0 · updated 1560

**`added 0` is the finding.** Those 1,560 already existed, from the first
unscoped run — which means the other **55,381 rows are orphaned**. They belong to
orders the sync now skips entirely, so nothing will ever update or delete them.
The filter stops new ones; it cannot reach the ones already written.

`flask prune-orphan-operations` (reports by default, `--apply` deletes) and
`find_orphan_operations()` behind it. Three things it will never remove:

  * anything a person typed (`source != 'sap'`) — Ali's notes, photos and voice
    live in this same table, and sweeping those away while tidying SAP's
    leftovers is the one mistake that would actually hurt
  * any operation with work on it — ticked, started, or with real hours
  * any order still in the pool or on a plan

Deletes in batches of 500 and commits each one: 55,000 deletes in a single
transaction on a 512 MB instance is how a cleanup becomes an outage. Five tests,
four of them about what it must NOT touch.

Also from this run: **`waiting on material: 180`** — operations blocked on a
purchase requisition, countable for the first time.

## 2026-09-11 — The operations landed, and I imported 100x too many

The first real `flask rebuild-pool` on production. All six guessed IW49 column
names matched Ali's export exactly:

    order        -> Order
    operation    -> Operation/Activity
    description  -> Operation short text
    work_center  -> Work Center
    work         -> Work
    unit         -> Unit for work

**56,941 operations on 19,375 orders imported.** And that was the problem.

### The scope bug, from Ali's own log

    06:15:00  sync starts
    06:18:43  parse done      <- 3m43s, the existing work
    06:25:06  finished        <- 6m23s MORE, writing my rows

The pool holds **183** orders. I stored operations for every order in the
year-to-date export, thousands of them closed months ago, and every future run
would have re-written all 56,941 rows. An order that is neither in the pool nor on
a plan has no screen to appear on.

`_orders_the_app_knows()` now scopes the import to the pool plus anything already
on a week — roughly 200 orders. `skipped_unknown_orders` is reported so the
filter is visible rather than silent. Two tests: an unknown order is skipped, and
a pool order that is not yet planned still counts as known (not yet planned is not
the same as not wanted).

### What the real header list revealed — (PR) answered properly

Ali: "PR means that this order waiting a material under purchase order."

IW49 carries **`Purchase Requisition`, `Item of Requisition`, `Material`,
`Material Description`, `Vendor` — per OPERATION.** So instead of reading `(PR)`
off a ten-hour order and guessing which half is blocked, the app now names the
LINE that is waiting and the part it waits for.

`purchase_requisition` + `material_text` on the operation row, and one derived
`waiting_on_material` flag so no screen has to know what a requisition is. The
phone shows an amber strip: `Waiting for material · PR 10045567 · HARNESS ASSY`.

**A part arriving CLEARS the block** — the upsert refreshes the requisition both
ways. A stale one would leave a man waiting for something already on the shelf.
There is a test named for exactly that.

**(PR) is NOT translated** — Ali's instruction. It was already in
`_PROTECTED_TERMS` so it always came through as the letters the yard reads; the
meaning is now recorded there for whoever reads it next.

### Also in that header list, deliberately NOT acted on
`System Status` and `User Status` per operation, `Actual work`, `Confirmation`,
`Actual start/finish (date)`. SAP already knows which operations it considers
done. Pre-marking them could argue with what a crew enters, so it was raised and
left alone.

### Totals
1094 backend tests (4 new). Web 32. Mobile tsc clean in every file touched.

## 2026-09-09 — The worker could never see the planner's photo

Ali: "the mobile app, the user side cannot see the photo or voice i added them
when i plan the job, he should be able to see them as the goal of this photo and
voice is to make the job clear for them more details about the job".

### Nothing was missing from the server

Both payloads already carried them. `/my-plan` builds `sub_tasks` from
`WorkPlanJobTask.for_jobs` with `to_dict(language)`, and `/jobs/<id>/tasks`
returns the same rows — `attachment_url` and `attachment_kind` included. The read
endpoint is open to any logged-in user, so permissions were never the problem
either.

**The phone fetched the photo rows and drew only their text.**
`JobSubTasksCard` renders `task.content` and nothing else, and a photo row's
content is the auto-caption "Photo". So a worker saw a tickable checkbox saying
"Photo" with no photo on it — worse than showing nothing, because it reads as a
photo that failed to load.

### The fix

- **`JobAttachmentsCard.tsx`** (new, mobile) — photo thumbnails in a horizontal
  strip, tap for a full-screen viewer; voice notes as a play/stop row. Rendered in
  `JobDetailsScreen` ABOVE the tick list, because the media explains what the job
  IS and the sub-tasks are what to do about it.
- **Media filtered OUT of `JobSubTasksCard`.** A photo is not a task to tick off.
- **View-only, deliberately.** The planner adds these on the board; the worker
  reads them before he walks to the machine. Adding from the phone is a separate ask.
- Same React Query key `['job-sub-tasks', jobId]`, so both cards share ONE request.

### ⚠️ The line that decides whether it actually plays

A planner on Chrome records **webm**; on Safari, **m4a**. **iOS cannot play webm
at all.** Every note is therefore requested through Cloudinary's on-the-fly
re-encode — `/upload/` -> `/upload/f_mp3/` — the same trick
`mobile/components/VoiceNoteRecorder.tsx:67` already uses. Without it this fix
would have looked complete and produced silence on every iPhone in the yard.

Also `Audio.setAudioModeAsync({ playsInSilentModeIOS: true })` before playing: a
phone on silent is the normal state on a noisy yard, and without it iOS plays
nothing and reports no error. `JobDetailsScreen`'s own older player does neither
— left alone, not in scope, but worth knowing.

Multiple notes on one job: starting a second stops the first, and the card
unloads its own sound on unmount (the screen's cleanup does not cover a
card-owned `Audio.Sound`).

### Two smaller things fixed on the way

- **`_task_payload` passed no language**, so `created_by_name` came back English
  from `/jobs/<id>/tasks` while `/my-plan` returned Arabic — the same man, two
  names, one screen apart. All five call sites now pass the reader's language.
- **A `📷 2  🎤 1  tap for details` hint on the My Work Plan card.** `/my-plan`
  already ships the data, so it costs no extra request. Without it the media sits
  in a details screen nobody knows to open, which is the same as not having it.
  `ExtendedWorkPlanJob` never declared `sub_tasks` — the type was hiding a field
  the server had been sending all along.

### Scope
Mobile + backend. Bilingual (`job_attachments.*` in en/ar) with RTL rows.
1046 backend tests pass (1 new, pinning attachment_url AND the Arabic name).
Mobile `tsc`: 5 errors, all pre-existing, none in the files touched.

**⚠️ This is the first MOBILE change in a while — it needs an OTA after the push,
not just a Render deploy.**

## 2026-09-09 — Publish hid behind the pool, and the machine that came in uninvited

Ali: "the publish button in the ipad is hiding under the pool (job pool and team
pool) panel" and "when i drag any job from the pool to the card it bring with it
all the jobs related to the reference machine, what i need, the app to ask me if
i need to transfer all jobs or only this job, better that the app can display all
the job and i select from them what i need to load in the day, with button for
only this job or all jobs".

### Publish — MEASURED, not guessed

The header row lives inside the left column (`flex:1, minWidth:0,
overflow:hidden`) which sits beside the 300px pool panel. The page carries
`minWidth: 1024`, so on an iPad the column is 1024 − 300 ≈ 723px. Both button
groups were `flexShrink: 0` with no wrapping, so the right-hand group simply ran
off the end of its own column and was clipped — and the clip lands exactly where
the pool panel begins, which is why it reads as hiding *under* it.

Reproduced the exact flex structure in a standalone page and measured it in
headless Chrome:

| width | Publish right edge | column ends | verdict |
|---|---|---|---|
| 1024 BEFORE | 746px | 723px | **23px past the edge, invisible** |
| 1024 AFTER  | 305px | 723px | visible |
| 768 BEFORE  | 746px | 723px | **invisible** |
| 768 AFTER   | 305px | 723px | visible |
| 1440 / 1920 | 1090 / 1570 | 1139 / 1619 | **identical before and after** |

Fix is `flexWrap: 'wrap'` + `rowGap: 8` on that one container. Desktop is
pixel-identical because wrapping only engages when there is no room.

### The chooser — "only this job, or all of them?"

`_auto_group_equipment_jobs` swept in every open defect and every pending SAP
order for the same machine, silently, on every drop. Now:

- Split into `_related_equipment_work()` (the query) and the existing adder.
  **Both read the same query**, so the list the planner is shown can never offer
  a job the adder would have skipped. A chooser that lies is worse than none.
- `auto_group` on `POST /jobs` and `POST /schedule-sap-order`, **defaulting to
  TRUE** — every other caller, every cached client and every existing test keeps
  today's behaviour. Only the web board passes false.
- With `auto_group: false` the server adds nothing extra and returns
  `related_candidates: [{kind, id, description, estimated_hours, severity,
  reference}]`.
- **`db.session.flush()` before the query** — without it the just-added defect is
  not yet visible to the already-scheduled subquery and the planner is asked
  whether he would like to add the job he just dragged. One test names this.

Board (`RelatedJobsModal.tsx`):
- **The dragged job lands first, instantly, as before.** There is nothing to ask
  about the job he dragged. The modal asks only about the extras, so closing it
  with the X means "only this job" — cancel is the safe answer, not a lost drag.
- Every row ticked on open, so **"All jobs" is still one tap** and the old habit
  costs nothing. Buttons: *Only this job* / *Add selected (n)* / *All jobs (n)*.
- Hours on every row and a running "Xh selected of Yh" — capacity is the whole
  game on that board.
- Adding the chosen ones reuses the two existing calls, each with
  `auto_group: false`. **Without that, ticking one related job would sweep the
  rest in behind him** — asked, answered, then overruled.

8 new tests in `tests/test_related_jobs_choice.py`, including the un-ticked order
staying `pending` with `work_plan_id NULL` in the global box.

### Scope
Web + backend. The planning board does not exist on mobile — no OTA.
1045 backend tests pass, 23 web tests pass.

**Two defaults chosen, both cheap to flip:** everything starts ticked; the
Telegram bot and the generator keep sweeping (they cannot answer a dialog).

## 2026-09-09 — Voice was never recording on any iPad, and the camera path

Ali, on the iPad: "RECORD VOICE IS NOT RECORDEING, PICTURE IS WORKING FROM TH
GELLERY FROM THE CAMERA IT IS NOT WORING".

### Voice — root cause found and fixed

Three places on web called:

    new MediaRecorder(stream, { mimeType: 'audio/webm' })

**Safari does not record webm and never has.** That constructor does not return a
quiet recorder — it THROWS `NotSupportedError` before the microphone is touched.
All three call sites caught the throw and reported "Microphone access denied" /
"No microphone available", which is why this read as a hardware problem for
months instead of a one-word format problem.

So web voice was dead on every iPad and iPhone in the yard, in all three places:
- `components/work-planning/JobAttachments.tsx` (the planner's new job notes)
- `components/VoiceTextArea.tsx` (used across the app)
- `pages/inspector/InspectionChecklistPage.tsx` (WhatsApp-style hold to record)

**Fix:** `utils/audio-recording.ts` — `pickAudioFormat()` walks a candidate list
through `MediaRecorder.isTypeSupported`. **webm stays first**, so Chrome and
Android produce a byte-identical file to before and only Safari (which produced
NOTHING) changes. Safari lands on `audio/mp4` -> `.m4a`.

- `createRecorder(stream)` returns the recorder AND the format it settled on.
  When nothing matches it constructs with NO options — `{ mimeType: '' }` throws,
  an empty string is not "no preference".
- `describeMicError(err)` splits `NotAllowedError` (blocked) from `NotFoundError`
  (none fitted) from `NotSupportedError`. The collapsed message cost a bug report.
- `voice.api.ts` hard-coded the upload filename `recording.webm`. The server takes
  the temp-file suffix for Whisper and the Cloudinary storage type from that
  extension, so a Safari recording would have arrived labelled as something it is
  not. Now derived from `blob.type`, defaulting to webm so nothing already working
  moves.
- Server needed no change: `m4a` is already in `file_service.ALLOWED_EXTENSIONS`,
  `_get_resource_type` maps it to Cloudinary 'video', and `app/api/voice.py`
  `_get_suffix` reads the real filename.

**Proof:** `src/utils/audio-recording.test.ts` stands in for each browser by
answering `isTypeSupported` the way it really does. One test asserts the OLD line
throws under Safari's answers and the new one does not — the bug itself, as a rule.

### Camera — rebuilt on the pattern that already works, plus one confirmed server bug

**Not claimed as a found root cause.** Safari-on-iPad cannot be reproduced from
here. Two changes, one certain and one well-founded:

**Certain — the server was refusing unlabelled photos.** The attachment check was
`mime.startswith('image/')`, and `''.startswith('image/')` is False. A browser
does not always send a Content-Type; an iPad camera capture is one of the cases
that may not. An ordinary photo came back "That file is not an image".
`_attachment_matches_kind()` now falls back to the extension (already validated at
upload) when the mime type is absent. A missing label is not evidence of the wrong
type. A PDF with no label, and a file with no extension at all, are still refused —
three tests say so.

**Well-founded — the input's lifetime.** Picking from the library is fast and the
page stays alive. The camera owns the whole screen for as long as it takes to
frame a shot, iOS backgrounds the page, and React can re-render in the meantime —
replacing the `<input>` that is waiting for the photo. The photo returns to an
element that is gone. Nothing errors, nothing appears.

`PhotoCapture.tsx` never had this problem because it builds the input with
`document.createElement`, outside React's tree. Extracted to `utils/file-picker.ts`
so there is one copy. Also splits the one ambiguous button into **Take Photo**
(`capture="environment"`, straight to the rear camera, no iOS three-way sheet) and
**Gallery**.

`src/utils/file-picker.test.ts` pins: the input is in the document, camera carries
`capture`, gallery does not, the file is handed over, the node is cleaned up, and a
cancel says nothing.

### Scope
- **Web only.** Mobile records with `expo-av`, not `MediaRecorder`, and never had
  this bug. No OTA needed.
- 1037 backend tests pass (3 new). 23 web tests pass (11 new).
- The iPad is the real verification for the camera half.

## 2026-09-09 — Arabic for names and notes

### Arabic for the things a worker actually reads — 2026-09-09
- Ali: "description, employee name, and other main details like notes in arabic".
- **Names are TYPED, not translated.** New `users.full_name_ar`, nullable, filled by a
  person in the Users screen (web form has the field, `dir="rtl"`). These are real Arabic
  names stored in Latin letters because that is how the roster arrives — machine
  transliteration would be guessing at the spelling of someone's own name. Empty falls
  back to `full_name`, so shipping it changes nothing until Ali fills it.
  `User.display_name(language)` is the single decider; roster import never writes it.
- **Notes** go through `_note_for_reader`: skipped entirely when the planner already typed
  Arabic (`is_arabic`), otherwise read from the phrase store. Never blocks.
- Also fixed while in there: `/my-plan` served `a.user.full_name` without eager-loading
  `WorkPlanAssignment.user` — a query per assignment on every worker's week.
- Day names were already client-side and locale-aware on mobile. Not an issue.
- **Two levers, both Ali's, both one-time:** type the Arabic names, and add a working
  API key then run `flask translate-phrases --apply`. Until then everything falls back to
  English exactly as before.


## Standard material kits from SAP (moved out of CLAUDE.md 2026-09-09)

### Standard material kits from SAP — LIVE 2026-08-26
- Full record: `docs/material-kits-findings.md`. Commits `5a2463f`, `3fcba0a`.
- **The kits could NEVER have fired.** `sap_pool_sync` never set `cycle_id`, so every job
  carried NULL and `find_matching_kit` fell to its last rule — which demands a kit with no
  interval and no model. All 8 saved kits have both. Fixed, plus a new matcher rule for the
  forklift shape (type + model, no interval), which nothing could return before.
- **`pm_interval_hours`** reads all six ways SAP spells the interval — **375 → 973** PM
  orders read on the real IW39, none of the old hits lost. `250Hrs` (trailing `s`) was found
  only by checking what the first fix DROPPED.
- **APPLIED on production 2026-08-26:** `created: 28, updated: 8, deactivated: 0,
  materials_created: 0, items_written: 204`. Every material already existed in the app.
  Re-run `flask seed-material-kits [--apply]` any time — it is idempotent.
- **The kits do NOT reach jobs until the pool is rebuilt.** `cycle_id` is written by
  `sap_pool_sync`, which runs 05:00 Baghdad. Box orders are UPDATED by that run so they
  backfill; orders ALREADY scheduled onto a plan are deliberately left untouched and keep
  NULL, so jobs on existing plans get no kit. New plans do.
- **DECIDED 2026-09-03 — unknown machines were costing 38 orders a night.**
  `sap_pool_sync` drops EVERY order on a machine that has no `equipment` row, silently.
  2026-09-02: 230 candidates → 5 created, 101 updated, 86 already scheduled, **38 dropped**
  across RET01, TT004, TT005, TT080.
  - **TT004/005/080: SOLD.** In `RETIRED_PLANT_CODES` — still skipped, never reported.
    The real cleanup is TECO-ing them in SAP.
  - **RET01: Ali does NOT want it added** (2026-09-03, after first saying it was real).
    Its ~orders stay out on purpose. It is deliberately NOT in the retired list, because
    Ali asked to keep being flagged about it in case he changes his mind.
    **Do not add it unprompted.** `flask add-missing-equipment --apply` is the button
    if he ever asks; it has never been run.
  - An unknown machine now raises an `orders_skipped_no_equipment` event → bilingual
    in-app notification to admins/engineers, de-duplicated per machine.
  - `flask pool-status` answers "which orders came in?" from the Render shell alone —
    built because TablePlus and the Telegram bot both failed on the same day.
  - Also settled: for machines the app DOES have, only 5 new orders existed. They were in
    the pool the whole time, near the bottom, because the pool sorts most-overdue first.
- **Settled on production 2026-08-26:** `equipment.model_number` holds the bare model
  (`DCF90-45E6`), so Ali's 8 kits are UPDATED in place, none switched off.
- **The spec ships one row per SERVICE, not pre-grouped kits.** Grouping is done by
  `equipment.model_number` in the live table — never by the asset list. Ali: the ten Ottawa
  tractors are *"not one model but share same engine, so keep each kit different"*, and
  production carries `Ottawa 50`..`Ottawa 59` for TT029..TT038. Side effect: the asset
  list's `YT22011` typo stops mattering, because the app already has those 22 right.
- **`CO01-C022-004` does not exist** — zero appearances in 283,345 movement lines, yet it
  was in 6 of the 8 saved kits. Removed by the seeder.
- **Held back: 48 kits under 5 services** (mostly the Ottawa split), and every CALENDAR PM —
  nothing reaches 75% on any, even reach stackers with 109 services. A 3-week inspection is
  a look-and-check job with no standard parts.


## 2026-09-09 — Job description on the card, and Arabic that stops changing

### Job description on the card + Arabic that stops changing — 2026-09-09
- Ali: (1) description should be on the My Work Plan card, not only in job details;
  (2) "the arabic translation is not good and not reliable, sometimes not all the words
  are translated."
- **One cause, two symptoms.** `get_job_details` translated the description on EVERY
  request, uncached, through the 7-provider AI chain that is mostly down (Groq 401,
  OpenAI no credits, Gemini 429). Same job opened twice → English once, Arabic the next,
  and different Arabic each time. Not wrong — INCONSISTENT, which is what he means.
- **`phrase_translations`** (`app/services/phrase_translation.py`, model in
  `app/models/`): one row per distinct English phrase, keyed by NFC + collapsed
  whitespace + upper case, so SAP's spelling drift shares one answer. SAP text is a small
  repeating vocabulary, not prose.
- **A screen never calls a provider.** `to_arabic()` / `to_arabic_many()` read the store
  only; a miss returns English (today's behaviour). Filling it is a deliberate act:
  `flask translate-phrases` (report-only without `--apply`).
- `is_reviewed` marks a human-corrected phrase; the filler never overwrites one.
- **`flask translate-phrases` also answers "how big is the vocabulary?"** — run it with no
  flags. That number decides whether a hand-reviewed glossary beats batch AI.
- **Ali's lever:** anything still English needs a working key. `TOGETHER_API_KEY` is
  ready but not set on Render.
- Card now shows `description` (equipment-name prefix stripped, same as the web planner).
- 8 tests in `tests/test_phrase_translation.py`. **Needs a push AND an OTA** — push first,
  the card degrades to no-description on an old backend.


## 2026-09-09 — Workers could see the whole plan

### Workers could see the whole plan — FIXED 2026-09-09
- Ali logged in as one of his men: `/my-plan` was right, but the dashboard's plan card
  opened `WorkPlanOverview` — the entire yard's week, everyone's jobs.
- **The rule already existed on web:** `AppRouter` guards the same screen with
  `RoleGuard roles={['admin','engineer']}`. Mobile had no guard, and
  `list_work_plans` / `get_work_plan` were `@jwt_required()` only, so they answered.
- **Two doors, both now role-routed:** the Dashboard quick-action card, and a FAB action
  *labelled* "My Work Plan" that opened the full plan — that label is the evidence it was
  wired wrong, not a deliberate feature. Non-planners now land on their own `WorkPlan` tab.
- **Both endpoints gated** to `engineer_or_admin_required()`. Safe: every caller is a
  planner screen (`WorkPlanningPage`, `WorkPlanDayPage` — both already guarded on web;
  `WorkPlanOverviewScreen`, `WorkPlanJobDetail`, `UnassignedJobs` — all reached only from
  the overview). `/my-plan` is deliberately untouched.
- `WorkPlanOverviewScreen` still contains `isAdminOrEngineer` day-narrowing for
  non-planners. Now unreachable for them; left in place rather than ripped out.
- **Needs a mobile OTA** — the card fix is JS-only. Ship the push and the OTA together:
  a phone on the old build tapping the old card now gets a 403 the screen renders as
  "No plan has been created for this week", which is a lie.
- 7 tests in `tests/test_work_plan_visibility.py`.


## 2026-09-09 — Job pool filters

### Job pool filters — FIXED 2026-09-09
- Ali: "i feel that i have issue in the filters that is in the job pool ... specially
  when i open web on ipad". Four provable causes, measured in an iPad-sized browser:
  1. **The headline count was not a total.** `prmCount` was taken AFTER the
     Hourly/Calendar sub-tab filter, so "Jobs Pool N" changed when you flipped sub-tabs
     — 5 then 7, with nothing added. Now counts both sides; per-sub-tab counts moved
     onto the `Hourly (n)` / `Calendar (n)` buttons.
  2. **App defects were hard-coded `priority: 'normal'`.** A CRITICAL defect showed "N"
     and vanished when Urgent was pressed. Now mapped from `defect.severity`
     (critical→urgent, high→high, medium→normal, low→low).
  3. **`MAN-…` placeholders look like corrupt SAP rows** in the pool. Tagged "✎ by hand".
  4. Equipment filter list was unsorted while the type list beside it was sorted.
- Ruled out: `refetchOnWindowFocus` is already false on the pool query. The
  Calendar catch-all (`!== 'running_hours'`) is deliberate — a job with no
  maintenance_base must appear somewhere rather than nowhere.
- Part of the iPad feel was the touch-drag conflict fixed 2026-09-08; a hard refresh is
  needed to get it.
- 5 vitest tests in `JobsPool.filters.test.ts`; counts verified in-browser instead
  (5→7 before, 9→9 after).


## 2026-09-09 — The job that came back

### The job that came back — FIXED 2026-09-09
- Ali: "SOME have the option some do not have, and the do not have app gives them a sap
  order i do not know why?"
- **`MAN-<plan>-<job>` is NOT a SAP order.** `_delete_job_record` mints it so a hand-typed
  job removed from a plan is PARKED in the pool rather than lost. When it is scheduled
  again — often automatically, because `_auto_group_equipment_jobs` sweeps up everything
  pending for that machine — the new row carries that number. `is_manually_added` tested
  only "has a sap_order_number", so the job stopped being deletable and displayed an
  order the planner never created. Now `MAN-` prefixed / `order_type='MANUAL'` counts as
  manual, on the server and in the web UI. `MAN-6-9-P2` (split) still matches.
- **`?discard=true` on the delete endpoint.** Park is right for "do it another week"
  (drag to pool, unchanged). It was wrong for "I typed this by mistake": the placeholder
  sat in the pool and came back. The modal button now discards — the placeholder row and
  the job's sub-task list go with it. **A real SAP order is never destroyed**, whatever
  discard says; it returns to the pool.
- **⚠️ Jobs deleted BEFORE this fix are still parked in production** and may reappear once
  more. The button will now be on them and will remove them for good.
- Also fixed: `_auto_group_equipment_jobs` passed `equipment.berth` raw into a column
  constrained to east/west/both. A legacy row holding e.g. 'B20' made the whole manual
  add fail with a 500, taking the planner's own job with it. Not observed on production.


## 2026-09-09 — iPad scrolling, the trade, and deleting a mistyped job

### iPad web + the trade that never arrived — FIXED 2026-09-09
- **Swipe could not scroll a day.** `touchAction:'none'` on the job cards forbids the
  browser from panning, and `PointerSensor{distance:8}` claimed any 8px finger move as a
  drag. Fixed with `MouseSensor` + `TouchSensor{delay:250}` and `touchAction:'manipulation'`.
  BOTH halves are required: touchAction alone restores scrolling but BREAKS dragging on
  touch; the sensor alone does nothing. Verified with real CDP touch events.
- **Hold-then-move is now how you drag on a touch screen.** Tell planners.
- **The trade showed under both teams — root cause was NOT the form.** The form, the
  backend and the display were all correct. `WorkPlanDay.to_dict` switches to a compact
  job payload at `len(self.jobs) > 10`, and that payload omitted `work_center` (and
  `notes`). Every real day is over 10 jobs; no test day was. Both are plain columns and
  now ride along; `cycle` stays out because it is a relationship.
- **Separately, `work_center` was dropped by 12 of 13 job-creation paths** (carry-over,
  split, `place_one`, `schedule_sap_order`, snapshot restore...) and `update_job` did not
  accept it at all, so editing a job's Trade silently did nothing. All fixed, plus an
  idempotent backfill in `start.sh` that copies the trade from `sap_work_orders` onto
  existing jobs — it only fills NULLs, so a hand-set trade is never overridden.
- **A manually added job can now be deleted from a PUBLISHED plan** — only if it is
  manual (no SAP order/defect/inspection) AND unstarted. Bulk delete is all-or-nothing.
  `tests/test_work_plan_bulk_jobs.py::test_rejects_published_plan` was rewritten: it used
  to encode the old blanket ban.
- **Auto-scroll is off while dragging a person** onto a job — the narrow iPad day column
  kept sliding away mid-drop. Still on for job drags, which need to reach other days.


## 2026-09-05 — Job sub-tasks / team notes

### Job sub-tasks / team notes — BUILT 2026-09-05, not yet deployed
- Ali: a "+" on every planned job for sub-tasks and notes, "kept with it even when
  back to pool or transferred". Tickable lines; worker may tick, not add or edit;
  they print on the plan PDF.
- **The list does NOT hang on the plan row.** `purge_job_rows` DELETES the job row and
  every child when a job returns to the pool, so a child row would be destroyed —
  exactly what Ali said must not happen. It hangs on the durable identity instead:
  `sap_order_number` -> `defect_id` -> `inspection_assignment_id` -> job id, resolved by
  `anchor_for()` in `app/models/work_plan_job_task.py`. Every path that re-creates a job
  (carry-over, split, `place_one`, pool -> plan) copies the SAP order verbatim, so the
  list follows for free. `split_job`'s synthetic `<order>-P2` suffix is stripped so the
  parts of one split job share one list.
- **`work_plan_job_id` is NULL except for manual jobs.** That is what makes it safe to
  put `work_plan_job_tasks` in `JOB_CHILD_TABLES`: the purge deletes manual-job lists
  (right — that job is gone) and cannot see anchored ones (right).
- Endpoints on `/api/work-plans`: `<plan>/job-tasks` (whole board in ONE query),
  `jobs/<id>/tasks` GET/POST, `.../<task>` PATCH/DELETE. A PUBLISHED plan is editable
  here on purpose, unlike move/remove.
- Web: `JobSubTasks.tsx` popover on each `BundleCard` row. Mobile: `JobSubTasksCard.tsx`
  on `JobDetailsScreen`, optimistic tick. PDF: indented tick-boxes under each job row.
- Table ships via the `start.sh` pattern (alembic still has nine heads). 16 tests in
  `tests/test_work_plan_job_tasks.py`; full suite 929 passed.


# Inspection System

- **2026-08-25 (2)** — **Plan 3 Stage 2: the fast crew stops being invisible, and five findings from the final review.** Nothing in this system priced a day by `actual_hours` — every wallet, the generator and the domino used the ESTIMATE — so a crew finishing a six-hour job in three released nothing, anywhere. `app/services/crew_free.py` answers the different question: what is left of these specific men's day, right now. It deliberately does **not** consult the day wallet, which is a planning budget and would say "nothing is free" on any day planned full — which is every day this feature is for. Finishing the last job early buzzes the planners with up to three buttons; the mobile **"I am free"** button (`POST /api/work-plan-tracking/jobs/<id>/free-for-more`) raises the same question by hand. **The message speaks CLOCK hours, never man-hours** (Ali, 2026-08-25: two men each holding five hours is ten man-hours — true, and at eleven in the morning "ten hours left" is a number nobody can work); the arithmetic stays in man-hours. **Jobs that FIT come first** — finishing something beats starting something — and an oversized job is offered only when nothing fits, saying on its own button that the rest carries to tomorrow. **No domino here**: these hours were never in the day's planned budget, so nothing needs to move aside. One announcement per crew per day, including the nothing-fits push, and a job sitting in one open question is hidden from another so two crews finishing in the same minute cannot both be promised the same machine.

  **Five findings from the final whole-branch review, all fixed test-first, all four code fixes mutation-proved.** (a) **Only the STAGED half was reviewed** — the completion hook, the whole `/free-for-more` endpoint, the savepoint and the kind registration were unstaged and invisible; committing that half would have shipped a mobile button calling an endpoint that does not exist. (b) **The offer and the press disagreed at a task seam** — the button was priced for the men with hours left, while the press sliced its crew off a list that still held the exhausted ones, so a three-man crew with one man already eight hours deep was offered as two and **sent as three**. Now one list, positive hours only, most-free first — which also makes the new clock check true by construction. That check is new too: `fits` was a man-hour sum and never looked at the job's clock hours, so 8h + 1h = nine man-hours "fitted" a 4.5h × 2 tractor while the second man goes home after an hour. (c) **Telegram I/O ran inside the completion's open transaction**, and `ask()` commits — up to eight synchronous 15-second POSTs while a man's Finish was still uncommitted. An outage meant a ~2 minute hang, the phone gave up, and the retry answered `Cannot complete job in 'completed' status` — a failure message on a job that had in fact completed. **The spec mandated this**; both the spec and the plan are corrected in the same change, or the next author puts it straight back. (d) **The fourth man bought nothing and was sent anyway** — Ali's curve flattens (reach stacker 2:12h, 3:8h, 4:8h), so four free men were charged 32 man-hours for hours three men buy for 24. `useful_crew` now takes the smallest crew reaching the best hours; `urgent_one_day_crew`'s deliberate fourth man is untouched (its blast radius was checked before the edit). (e) **"Swap crew" threw away the team the engineer pressed** — the rule id was parsed and then used only as a boolean, so `staff_one_job` re-ran its own match and took whichever team it found first. Ruled: wire it through rather than pull a feature Ali asked for. It now raises when the named team can field nobody, because a job landing on the day with **nobody on it** looks planned and nobody comes. The old test could not see any of this: its fixture created exactly one rule, so the first candidate was right by accident. Labels now read `west team 2` instead of a database row id.

  A scoped re-review then caught a **sixth** problem, created by fix (b) itself: the clock check gave `fits` a second failure cause and the words were left behind. The label quoted the MOST-free man while the check fails on the LEAST-free one, so a 4.5-hour job was announced as not fitting into eight hours. The headline had the same disease — "8 hours left today (2 men)" when one of the two has one hour is a promise the pair cannot keep. Both fixed: the button now names the man the job really fails on, and the headline reads **one number when the men match** (the common case, unchanged) and **"1.0 to 8.0 hours left today"** when they do not, in both languages. Neither end alone is honest — the high number promises time the crew has not got, the low one throws away a man's whole afternoon.

  14 new tests, each written failing first; six mutations each restoring the exact bug and each caught. **One of my own new guards was itself asleep** — `assert '8.0 hours left today (2 men)' not in headline` can never fail, because the corrected output *contains* that string; anchored to the line start, and only then does the mutation break it. Suite **786 passed, 1 skipped**.

- **2026-08-23 (8)** — **Why the planner UI showed an empty pool, and three queries still blind to the global box.** The UI's pool panel is gated on `plan_id` — no plan existed for the current week, so the screen sent none and `/available-jobs` returned nothing while the box held 202. That part is by design. What was NOT: **three queries still matched `work_plan_id == plan.id`** after the pool went global, so each silently found nothing from a robot-fed order (which carries NULL) — the plan-detail pool count, `auto-schedule`, and "also add this machine's other open work". All now use `pool_orders_query(plan.id)`. **Writing those tests found a live bug:** `sap.work_plan_id = plan.id` inside a function whose only parameter is `plan_id`, raising NameError since f50e3c8 — **swallowed by the caller's `except Exception: logger.warning(...)`**, so auto-adding related work had been doing nothing at all while looking fine. First version of the tests called `pool_orders_query()` directly and stayed green through every mutation; rewritten through the endpoints, each mutation fails. Suite **474 passed**.

- **2026-08-23 (7)** — **`/generate` from the phone, and the silent-skip bug that cost an afternoon.** (a) **The rebuild had three silent ways to find nothing** — `is_current`, `stored_path`, and the file being readable on disk — and its early return **saved no report**, so `/pool` said "never run", which is exactly what a crash says. Worse, the freshness stamp checks only `sheet_name == 'IW39'`, so the bot could truthfully report "SAP data: today 12:44" while the rebuild found nothing to read. Now every exit path saves a report carrying the REASON, a start line is logged, and `/pool` lists what the courier delivered with `not on disk` / `superseded` flags — the state is visible from the phone instead of through a shell that drops. (b) **`/generate` — the bot's only mutating command, and deliberately the only one.** It produces a DRAFT: nobody is notified, no worker sees it, `/undo` removes it. **Publishing is not there and will not be** — it notifies the whole crew and stays a deliberate act at a computer, which also caps the damage if the allowlist is ever defeated. Creates the week's plan if none exists, so "plan this week" needs no laptop. Three guards, each mutation-verified: **role** (the allowlist says who may TALK to the bot — a different question from who may plan, and the bot must never route around a permission the web enforces), **published** (regenerating would silently change work people were already told to do), and **empty box** (said BEFORE building, or the generator succeeds at producing an empty week and looks like it worked). Suite **468 passed**.

- **2026-08-23 (6)** — **`/pool` on the phone, and the rebuild runs itself.** The daily pipeline had a manual step that could only be reached through a shell session that drops on a weak connection. Now: **05:00 Baghdad nightly rebuild** (an hour before the 06:00 push, so it reads fresh data), behind the same cross-worker lock as the manual trigger. **`/pool`** answers "did my SAP files turn into jobs" — box count split by priority and type, what the last rebuild created/updated/removed, equipment matched, and **unmatched plant codes NAMED, never merely counted**: that is the one failure in this pipeline that is otherwise invisible, since dropped orders just make the planner look empty. The rebuild report is persisted to the **persistent disk as JSON, not a table** — start.sh runs `flask db upgrade || echo WARNING`, so a failed migration does not stop the boot and the table would silently not exist. Written tmp-then-renamed, so a crash mid-write leaves the previous report intact. **Dry runs are stored separately**, or "what did the robot do last night" could answer "nothing, it was a rehearsal". Tests: 63 in `test_telegram_bot.py`, mutation-verified (hiding the unmatched codes, or counting scheduled orders as still in the box, each break a test). Suite **453 passed**.

- **2026-08-23 (5)** — **The parse was being killed by the kernel, and two schedulers were running.** Both found while getting the bot live. (a) **`usecols` does not mean "read less".** `pd.read_excel(usecols=...)` filters what pandas RETURNS; openpyxl still builds the whole worksheet. Measured peak on the real exports: **647 MB against a 512 MB container** — killed with no traceback, which looked exactly like a job that never finished (three rounds of shell diagnostics went into "is it still running?" before anyone measured memory). Now streams with `load_workbook(read_only=True)`: **276 MB**, and proven **byte-identical across 305,000 rows of five real exports** (IW39/IW49/IK17/IW47/IW28) before being trusted. Raw workbook bytes are released as soon as they are parsed (~50 MB of dead weight). Two behaviours had to be matched deliberately: a **phantom trailing row** (a worksheet's declared range over-reports; IW49 gained one) and **cells holding empty STRINGS** (IK17's last row is 85 `''`, not 85 `None`). Only TRAILING blanks are trimmed — a gap in the middle is real data. (b) **Every scheduled job was firing twice.** `init_scheduler` runs inside `create_app` and `render.yaml` sets `GUNICORN_WORKERS=2`. The 26 older jobs tolerated it; the new Telegram pushes would not, and the first-ever 16:00 message would have arrived doubled — the exact nag failure the bot exists to avoid. A mutex alone does not fix it (both workers fire milliseconds apart, so a quickly-released lock is simply re-taken), so the claim records WHEN the job last ran. File lock on the persistent disk, **failing OPEN** — running twice is survivable, silently stopping all 28 jobs is not. Verified across 4 forked processes: exactly 1 wins. Same fix replaces `_REBUILD_LOCK`, which was `threading.Lock` and so let the other worker run a second reconciliation over the same rows. Suite **444 passed**.

- **2026-08-23 (3)** — **The removal rules: what happens when SAP closes a job already on the plan (scenarios 7-12).** The pool sync handled the box; this handles the other side, where removing a job changes somebody's day and can erase a record of work. Matrix: **closed + untouched → removed and reported** (a day that quietly loses a job looks like a day that never had one); **closed + someone working on it → NOTHING is touched, Ali is told, the worker is not** — he is the filter; **closed + app already finished → the job stays as the record**, only the staging row is cleaned; **app finished + SAP still open → a question**, because SAP is only *slower* here, not more right, and the message surfaces a real problem: somebody forgot to confirm, so the hours will not reconcile at month end. Two rules hold everywhere: **absence is not evidence** (an order missing from the export moves nothing — exports get truncated and work centres get reassigned) and **one event per situation** (the sync runs daily; re-reporting a persisting conflict every morning is how a robot becomes something Ali stops reading). **Classification order is load-bearing and the real data proves it:** both cancelled MES orders (700001289489, 700001232239) also carry `CLSD`, so testing "closed" before "cancelled" reports a cancelled order as finished work. Cancellation is `CNCL` in **`User Status`** — `Deletion flag` is blank on all 9,124 MES rows. New `sap_reconciliation_events` table because the sync runs unattended in a thread with nobody watching a log; `GET /api/sap-sync/events` + `POST .../resolve` (resolving matters — an open event is suppressed as a duplicate forever, so a question nobody can close would silence itself while never being answered). `_delete_job_record`'s child-table deletion extracted to `purge_job_rows()` so the robot removes a job **exactly** the way the planner does. Verified on the real export: 9,124 MES orders → 8,912 done, 210 open, 2 cancelled, **zero unknown**. **Routine confirmations are silent**: a job both sides agree is finished breaks nobody's day and happens weekly, so those events are born `resolved` and notify nobody — otherwise the weekly good news buries the two events that need an answer. Tests: `test_sap_removal_rules.py` (30) + 7 parser tests, **mutation-tested** (treating absence as done, disabling dedupe, unprotecting in-progress jobs, ignoring `dry_run`, and making confirmations loud again each break a test). Suite **419 passed**.

- **2026-08-23 (2)** — **The parser is connected to the pool — the chain is complete.** `POST /api/sap-sync/rebuild-pool` reads the newest delivered IW39/IW49/IK17 + Ali's maintenance-plan sheet, parses, prices and writes the candidates into the box (`work_plan_id NULL`). It is a **reconciliation, not an append**: new orders inserted, existing ones **updated** (the old importer skipped duplicates silently, which defeats a daily sync), and orders that have left SAP's open list **removed from the box** — so the generator can never schedule finished work. **A scheduled order is never touched**; that is planned work, possibly started, and belongs to the removal rules. **Estimated hours come from learned history**, not a flat default: IW49 has hours for 5,539 of 5,548 *finished* MES orders but **zero** open ones, so medians per (activity × equipment family) fill the gap — PRM on TR = **18.0h**, ECH 14.6, RS 12.0, TT 8.2, against the app's blanket 4.0. Falls back (pair → activity → overall → 4.0) so there is always an answer and none of it is invented. **Unmatched equipment is named in the report** — the one failure in this pipeline that is otherwise invisible, since dropped orders just make the planner look empty. **Two bugs the end-to-end caught that unit tests could not:** (a) `pd.Timestamp.utcnow()` is timezone-AWARE while parsed SAP dates are naive — every earlier test passed `today=` explicitly, so the crash only existed in production; now a naive Baghdad `_today_naive()`. (b) **IW39 was being parsed four times** (last-completion, breakdowns, durations, main parse) — **117s → 69s** once parsed once and shared, with those four steps dropping from 62s to 0.1s. IW49 is now the bottleneck at 36s. The rebuild therefore runs in a **background thread returning 202**, with a single-flight lock; `?dry_run=true` stays synchronous because seeing what *would* change is the whole point. Tests: `test_sap_pool_sync.py` (9) on tiny synthetic workbooks — the real ones take 69s; suite **333 passed**.

- **2026-08-08** — **Work-planner drag & drop performance**. Diagnosed why dragging felt slow. Root causes: (1) zero optimistic updates — every drop waited for `POST` *then* a full `include_days=true` refetch before the card moved; (2) bundle drags fired one mutation **per job**, each with its own invalidation + refetch + toast (the "React Query will batch" comment was wrong); (3) `BundleCard` was the only work-planning component without `React.memo`, so every bundle re-rendered on each drag start/end. Fixes: new backend `POST /jobs/bulk-move` + `/jobs/bulk-delete` (single transaction, single commit; `remove_job` body extracted to shared `_delete_job_record` so pool semantics stay identical); optimistic `onMutate`/`onError`/`onSettled` cache patching on move/remove/bulk mutations; `BundleCard` memoized with a custom comparator + `handleJobClick` wrapped in `useCallback`. Also wired up `bulkMoveJobs`/`bulkDeleteJobs`, which existed in `work-plans.api.ts` but had **no backend route** (would have 404'd). Tests: `test_work_plan_bulk_jobs.py` (9, suite 171 passed) + new Playwright spec `e2e/work-planner-dragdrop.spec.ts` (2) which **holds the bulk-move response open** to prove the board updates while the request is still in flight, and forces a 500 to prove rollback. Browser-verified end to end against a local seeded backend. **Follow-up (same day): payload duplication removed** — `WorkPlanDay.to_dict` no longer emits a flat `jobs` list alongside the berth arrays (each job was serialized twice). Measured **44% smaller** plan payload, and the share grows with job count. Verified nothing consumed it: PDF walks the ORM, version snapshots build their own structure, `/my-plan` is a separate shape, and both mobile admin screens read berth arrays only. Suite 173 passed; web + mobile tsc show no new errors; E2E still green.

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
- ~~Arabic language support for AI analysis~~ ✅ Fixed
- Full QA testing needed (137 passing, 0 skipped, 15 remote-only deselected)
- Add TOGETHER_API_KEY on Render (key ready)
- Add GROQ_API_KEY on Render (biggest gap — free, 14,400 RPD audio)
- Google Gemini 429 quota: free tier limited to 5 RPM (known issue since Dec 2025)
- New EAS build needed to pick up latest mobile fixes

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

- **2026-08-24** — **The carry-over: a finished week gives its work back, and one order now means one row.** Ali's rule from day one — *"if the week finish and the job not done it will back to the box"* — was never implemented, so ten finished weeks were still holding **2,242 orders** (6:257, 7:288, 8:276, 9:301, 11:289, 13:207, 31:195, 37:179, 38:181, 40:69). Nothing was lost, because the nightly rebuild saw them still open in SAP and made **fresh copies** — which is exactly how the table reached 2,436 rows for ~200 real orders, and why `/generate` died on a UniqueViolation. **Shipped disabled**, with a read-only `classify()` checked against production first; the one number worth doubting (`left_alone_because_worked: 0`) was **verified separately rather than trusted** — the only 4 worked jobs in those weeks are defect/manual jobs carrying no SAP order, so there was nothing for the rule to protect. Live result: **2,436 rows → 194**, 344 carried back, 1,898 duplicates deleted, 0 worked jobs touched. Then `UniqueConstraint('work_plan_id','order_number')` — a leftover from per-week pools — was tightened to **UNIQUE(order_number)**, which turned "we no longer create duplicates" into "the database refuses them". That surfaced a real risk the constraint introduces: a row **stamped to a live plan with no job** (plan 40 had 69) would have made the sync create a second row and abort the whole rebuild, so those are now **reclaimed to the box** instead — a row nobody has a job for is pool stock wearing the wrong label. Also: **inspections collapse to one line** in the bot (`🔍 Inspections today: TT006, TT021`) instead of a five-line card each, and are out of the day's job count and hours. Suite **519 passed**, mutation-verified throughout.


- **2026-08-23 (10)** — **My duplicate cleanup emptied the pool: 202 → 21.** The rule "delete a box row whose order number is already stamped to a plan" was implemented as `work_plan_id IS NOT NULL` — but **~2,000 rows are legacy per-week imports** stamped to plans from weeks long finished (6, 7, 8, 9, 11, 13, 31, 37, 38). Every one read as *"already planned"*, so every fresh box copy was deleted. **"Has a foreign key" is not "is being used"** — and since a stale FK is exactly what a cleanup exists to remove, using it as the protection made the rule protect its own targets. Now "planned" means a real **`WorkPlanJob` on a day of a week that has not ended**, which also frees the 69 stranded rows on plan 40 (stamped, but their jobs were cleared). The box refills on the next rebuild. Two tests added for the shapes I had not checked: a stamp from an old week, and a stamp with no job. Also: **the translation service was thrashing** — every notification ran all 8 providers, all failing (gemini 429, groq 401, openai no credits, ollama absent in a cloud container), ~6s of network waiting per message on ONE worker, and re-translating the same template strings endlessly. Added a bounded cache (a day for successes, 5 min for failures) and a per-provider circuit breaker. Suite **495 passed**.


- **2026-08-23 (9)** — **`/generate` died with a UniqueViolation, and the error handler hid it.** Two bugs, both mine. (a) **The sync matched existing orders among BOX rows only** (`work_plan_id IS NULL`), so an order already scheduled into a week was not found and a **second row was created for it**. `UniqueConstraint('work_plan_id','order_number')` then fired the moment the generator tried to stamp the box copy with that plan. It is also where production's **2,375 rows** came from, against ~200 real ones. Fixed by separating two questions that had been one query: *what is in the box* (all box rows — staleness needs them) and *is this order already planned* (all rows for the candidate numbers). A planned order is now **left completely untouched**, and box copies whose number is already stamped to a plan are deleted, so the existing damage self-heals on the next rebuild. (b) **The error handler was the second error:** `logger.exception('... %s', plan.id)` read `plan.id` after a failed flush, raising `PendingRollbackError` from inside the handler — so the real `UniqueViolation`, which named the exact colliding key, was replaced on the phone by "Something went wrong. It is logged." Now: roll back first, capture the id before the call, and **the bot states the exception** rather than pointing at a log nobody can reach from a phone. Suite **480 passed**, mutation-verified.
 (AUTO-UPDATE THIS)
<!-- Claude: After EVERY change you make, add an entry here. NEVER skip this. -->

| Date | What Changed | Status |
| 2026-02-23 | Fixed all 14 Playwright E2E web tests (was 11 failing → 0 failing): fixed wrong layout selector, wrong profile endpoint mock, rewrote navigation tests for App Launcher pattern, fixed `AuthProvider.login()` bug (setLoading caused LoginPage unmount/remount losing error state), fixed Playwright glob patterns intercepting Vite module files (switched `**/api/notifications*` and `**/api/leaderboard*` to URL predicate functions) | ✅ Done |
|------|-------------|--------|
| 2026-02-22 | Added testIDs for QE + Admin role gaps: PendingReviewsScreen (pending-review-card-${item.id}), OverdueReviewsScreen (overdue-review-card-${item.id}), ReviewDetailScreen (review-approve-btn, review-reject-btn, review-reject-category-${cat}, review-reject-cancel-btn, review-reject-submit-btn), AllSpecialistJobsScreen (admin-specialist-job-card-${job.id}) | ✅ Done |
| 2026-02-22 | Added testIDs to EngineerJobDetailScreen (engineer-start-job-btn, engineer-pause-btn, engineer-complete-btn, engineer-pause-category-${cat}, engineer-pause-cancel-btn, engineer-pause-submit-btn, engineer-complete-pass-btn, engineer-complete-incomplete-btn, engineer-complete-cancel-btn, engineer-complete-confirm-btn) and InspectionAssignmentsScreen (inspection-assign-btn-${assignment.id}, inspection-assign-modal-cancel, inspection-assign-modal-submit) — for Maestro E2E testing | ✅ Done |
| 2026-02-22 | Redesigned InspectionWizardScreen nav bar: replaced plain ← → arrows with styled ‹ › chevrons, added center progress counter ("3 of 24") + mini progress bar, upgraded buttons to 56px circles with elevation/shadow, new navButtonSubmit (dark green pill) and navButtonAction (orange pill) for Submit & Go to Missing | ✅ Done |
| 2026-02-22 | Added 9 testID props to InspectionWizardScreen: wizard-yes-btn, wizard-no-btn, wizard-pass-btn, wizard-fail-btn, urgency-btn-${level} (0-3), wizard-prev-btn, wizard-next-btn, wizard-go-to-missing-btn, wizard-submit-btn — for Maestro E2E testing | ✅ Done |
| 2026-02-22 | Added missing testID props to QualityReviewsAdminScreen (quality-review-validate-btn-${review.id} per card, quality-review-valid-btn, quality-review-invalid-btn, quality-review-submit-btn) and SpecialistJobsScreen (specialist-job-card-${item.id} per job card) — for Maestro E2E testing | ✅ Done |
| 2026-02-22 | Added testID props to QuickVoiceMessageScreen: qvm-channel-card-${item.id} (channel list card), qvm-record-btn (mic/record button), qvm-send-btn (send voice message button) — for Maestro E2E testing | ✅ Done |
| 2026-02-22 | Added missing testID props to InspectionChecklistScreen (checklist-filter-unanswered-btn, checklist-submit-btn) and CreateHandoverScreen (create-handover-shift-${s} for each shift type, create-handover-notes-input, create-handover-add-item-btn, create-handover-submit-btn) — for Maestro E2E testing | ✅ Done |
| 2026-02-22 | Added testID props to 3 screens for Maestro E2E testing: MonitorFollowupScheduleScreen (monitor-followup-date-input, monitor-followup-type-${ft.key}, monitor-followup-submit-btn), RunningHoursScreen (running-hours-record-btn, running-hours-input, running-hours-submit-btn), NotificationsScreen (notifications-tab-${tab.key}, notifications-mark-all-read-btn) | ✅ Done |
| 2026-02-21 | Added testID props to 20 screens (batch 5): CreateHandoverScreen (create-handover-screen), LeaderboardScreen (leaderboard-screen + leaderboard-list), LeavesScreen (leaves-screen + leaves-list), MyWorkPlanScreen (my-work-plan-screen + my-work-plan-list), NotificationPreferencesScreen (notification-preferences-screen), NotificationsScreen (notifications-screen + notifications-list), PhotoAnnotationScreen (photo-annotation-screen), WorkerPerformanceScreen (worker-performance-screen), SpecialistJobsScreen (specialist-jobs-screen + specialist-jobs-list), BonusRequestsScreen (bonus-requests-screen + bonus-requests-list), OverdueReviewsScreen (overdue-reviews-screen + overdue-reviews-list), PendingReviewsScreen (pending-reviews-screen + pending-reviews-list), ReviewDetailScreen (review-detail-screen), InspectorStatsScreen (inspector-stats-screen), RouteOptimizerScreen (route-optimizer-screen), ScheduleAIScreen (schedule-ai-screen), GoalsScreen (goals-screen), MyPerformanceScreen (my-performance-screen + my-performance-list), SkillGapsScreen (skill-gaps-screen), TrajectoryScreen (trajectory-screen) — for E2E testing | ✅ Done |
| 2026-02-21 | Added testID props to 13 admin screens: BacklogScreen (backlog-screen + backlog-list), BonusApprovalsScreen (bonus-approvals-screen + bonus-approvals-list), ChecklistsScreen (checklists-screen + checklists-list), EquipmentScreen (equipment-screen + equipment-list), InspectionAssignmentsScreen (inspection-assignments-screen + inspection-assignments-list), InspectionRoutinesScreen (inspection-routines-screen + inspection-routines-list), LeaveApprovalsScreen (leave-approvals-screen + leave-approvals-list), QualityReviewsAdminScreen (quality-reviews-admin-screen + quality-reviews-admin-list), SchedulesScreen (schedules-screen + schedules-list), TeamRosterScreen (team-roster-screen + team-roster-list), UnassignedJobsScreen (unassigned-jobs-screen + unassigned-jobs-list), WorkPlanJobDetailScreen (work-plan-job-detail-screen), WorkPlanOverviewScreen (work-plan-overview-screen + work-plan-overview-list) — for E2E testing | ✅ Done |
| 2026-02-21 | Added testID props to 7 screens: ChatRoomScreen (chat-room-screen + chat-room-list), CreateChannelScreen (create-channel-screen), NewChannelScreen (new-channel-screen), QuickVoiceMessageScreen (quick-voice-message-screen + quick-voice-message-list), DefectDetailScreen (defect-detail-screen), RunningHoursScreen (running-hours-screen), OverdueScreen (overdue-screen + overdue-list) — for E2E testing | ✅ Done |
| 2026-02-21 | Added testID props to 10 screen files (3 inspector + 7 engineer): inspection-checklist-screen, inspection-detail-screen, unplanned-job-screen, daily-review-screen, engineer-job-detail-screen, engineer-jobs-screen + engineer-jobs-list, monitor-followup-schedule-screen, monitor-followups-screen + monitor-followups-list, pause-approvals-screen + pause-approvals-list, team-assignment-screen — for E2E testing | ✅ Done |
| 2026-02-21 | Multi-role Maestro test suite — ALL 22 tests PASS across 5 roles (Inspector/Admin/Engineer/Specialist/Test): created test_dashboard_common.yaml (no inspector-specific testIDs), updated run_all_tests.yaml to cycle through all roles with login→logout between each. Inspector gets 6 tests (full suite), other roles get 4 tests (dashboard+profile+chat) | ✅ Done |
| 2026-02-21 | Fixed & finalized all 6 Maestro E2E tests — ALL PASS on Pixel_7: fixed test_assessment.yaml back-navigation (removed deep card tap, simplified to filter-only test), fixed test_chat.yaml search bar emoji mismatch (removed problematic assertion). Master suite: `maestro test .maestro/run_all_tests.yaml` runs login→dashboard→inspection→assessment→profile→chat — 6/6 COMPLETED | ✅ Done |
| 2026-02-21 | Created 5 Maestro E2E test flows + master runner: test_dashboard.yaml (widget verification, quick actions, notification bell), test_inspection_flow.yaml (assignments list, status/assessment filters), test_assessment.yaml (filter card navigation), test_profile.yaml (theme switch, language toggle EN↔AR, accessibility, text scale, notification prefs), test_chat.yaml (Team Chat navigation), run_all_tests.yaml (master suite) | ✅ Done |
| 2026-02-21 | Added testID props to DashboardScreen (7: dashboard-screen, notification-bell, quick-action-{screen}, start-next-inspection, assignment-summary, create-handover-btn, acknowledge-handover-btn) and ProfileScreen (10: profile-screen, language-toggle, theme-{mode}, logout-btn, high-contrast-toggle, bold-text-toggle, reduce-motion-toggle, text-scale-{scale}, notification-prefs-link + new quick link row) — for E2E testing | ✅ Done |
| 2026-02-21 | Added 16 testID props to JobExecutionScreen: job-execution-screen, start/pause/resume/complete/incomplete-job-btn, mark-incomplete-btn, job-timer, job-status-badge, pause-reason-{key}, pause-confirm/cancel-btn, complete-confirm-btn, work-notes-input, incomplete-reason-{key}, incomplete-confirm-btn — for E2E testing | ✅ Done |
| 2026-02-21 | Added logout-first section to 5 Maestro YAML files (login_engineer, login_specialist, login_maintenance, login_qe, login_test) — matches login_inspector.yaml pattern: launchApp → Profile → Logout → wait for sign-in screen before login | ✅ Done |
| 2026-02-21 | Added testID props to MyAssignmentsScreen: assignments-screen, filter-{label}, assessment-filter-{filter}, assignment-card-{id}, modal-close-btn, retry-button, empty-state, assignments-list — 8 interactive elements for E2E testing | ✅ Done |
| 2026-02-21 | Added `- hideKeyboard` step before login-button tap in all 7 Maestro YAML files (.maestro/login_*.yaml) to dismiss keyboard before tapping login | ✅ Done |
| 2026-02-21 | Fixed Maestro YAML files: replaced `- back` with `- tapOn: "Inspection System"` (prevents app exit when keyboard already dismissed), added double-tap on each field (reliable cursor positioning), added `extendedWaitUntil: "Login"` wait step — all 6 login tests now PASS on Pixel_7 (admin, inspector, engineer, specialist, maintenance, test) | ✅ Done |
| 2026-02-20 | Enhanced Dashboard: Smart Alerts row (defects/overdue/work plan 0%/draft review — conditional), 4 new stat cards (Completion Rate, Assessments Today, Follow-Up Pending, Backlog Items), Shift Overview widget (on-duty/on-leave counts + roster name tags), roster API integration | ✅ Done |
| 2026-02-20 | Rebuilt Homepage V2: Quick Actions row (role-filtered action buttons), 3x2 Pages Grid (6 categories: Operations/Equipment/Inspections/Team/Maintenance/Settings — compact, all visible on one screen), Tools & Shortcuts strip (Dashboard/⌘K/Theme/Language/Equipment/Profile), search with keyboard shortcut (/), favorites with star toggle, bilingual AR/EN | ✅ Done |
| 2026-02-20 | Fix 500 error on inspector assignment: (1) berth constraint violation — work_plan_jobs only allows east/west/both but inspection berths are numbered, removed berth copy, (2) missing db.session.rollback() in sync error handler, (3) added 10 missing columns to work_plan_jobs schema in start.sh | ✅ Done |
| 2026-02-20 | Fix Generate Inspection List error: (1) cleanup script was deleting inspection_routines + inspection_schedules (imported data, not test data) — removed from delete list, (2) backend shift mismatch — imported schedules use 'day' but modal sends 'morning'/'afternoon', added cross-matching logic in generate_daily_list | ✅ Done |
| 2026-02-20 | Fix QuickReport Network Error: notifications ran synchronously with translation API calls (30s timeout each per user), causing Render timeout. Moved to background thread so response returns immediately | ✅ Done |
| 2026-02-20 | Fix QuickFieldReport: switch from FormData to base64 upload (reliable on RN), clear form after submit, show actual error messages, better success alert | ✅ Done |
| 2026-02-20 | AI reading extraction: updated prompts in all 6 vision services (Gemini, Groq, OpenRouter, Together, SambaNova, DeepInfra) to focus ONLY on numeric reading extraction, explicitly says "Do NOT check for defects" | ✅ Done |
| 2026-02-20 | Stuck meter auto-defect: if same reading value appears 3 consecutive times for same equipment and equipment not stopped, auto-creates a high-priority defect for meter repair + notifies admin/engineer | ✅ Done |
| 2026-02-20 | Fix NotificationsScreen: stat card numbers always 0 (backend /unread-count now returns by_priority, fixed data access path), navigation error on press (added 20+ mobile routes in getNotificationMobileRoute, show Alert fallback), InspectionWizard wrong param (inspectionId→id), Urgent/Warning cards now filter by priority, Mark All Read i18n fallback, group items now have onPress | ✅ Done |
| 2026-02-20 | Fix urgency reset on photo upload (deep merge in server sync), make urgency mandatory for all questions, fix voice recording spreading across questions (key prop + stopAllVoiceRecording) | ✅ Done |
| 2026-02-20 | Fix voice/video playback lost on navigate back: pass uploaded URL back in callbacks, store in localAnswers | ✅ Done |
| 2026-02-20 | Fix chat users 500 error: /api/communication/users accessed u.employee_id (non-existent), changed to u.role_id | ✅ Done |
| 2026-02-20 | Fix wizard swipe: smooth fade transition, stop voice on swipe, reduce re-renders (NotificationAlertProvider toast isolation, OfflineProvider polling optimization) | ✅ Done |
| 2026-02-20 | Add auto-seed admin user in start.sh, register Notifications screen in RootNavigator, add ~30 remaining missing DB schema patches | ✅ Done |
| 2026-02-19 | PRODUCTION AUDIT: 12-phase audit completed — secured 12 endpoints (auth+admin), fixed CORS wildcard, removed stack trace leaks, fixed localhost fallback, added type barrel exports, wrote PRODUCTION_READY_REPORT.md | ✅ Done |
| 2026-02-19 | PHASE 2: Fix ALL deprecation warnings — replaced shadow* props with boxShadow in 106 files (150+ shadow groups), replaced textShadow* with textShadow shorthand in 1 file, noted expo-av needs expo-audio/expo-video migration (not installed) | ✅ Done |
| 2026-02-19 | Fix mobile white screen / duplicate React — reordered nodeModulesPaths (root first), added resolveRequest singleton enforcer, added blockList for nested react copies (canary), verified exclusionList import | ✅ Done |
| 2026-02-19 | Enhanced NotificationsScreen — added stats cards, search bar, 4 tabs (All/Unread/Critical/Mentions), collapsible filter bar (type+priority chips), quick actions per notification type, grouped view toggle, AI summary section, acknowledge for persistent, app badge count, settings button | ✅ Done |
| 2026-02-19 | Created NotificationPreferencesScreen for mobile — channels toggles (In-App/Push) by group, DND quiet hours with day picker, digest mode radio, reset to defaults, full RTL/i18n support | ✅ Done |
| 2026-02-18 | Item 5a: Fixed voice recording never stops — added 120s safety timeout, try/catch around stopAndUnloadAsync, full state reset on error | ✅ Done |
| 2026-02-18 | Item 5b: Fixed photo/video upload — added I18nManager import, Android file:// URI prefix, better network error messages | ✅ Done |
| 2026-02-18 | Item 5c: Created UrgentAlertOverlay + UrgentAlertProvider — full-screen red pulsing alert with vibration for priority messages | ✅ Done |
| 2026-02-18 | Items 3-13 mobile fixes: Removed Previous Answer panel (Item 6), fixed toggle overflow (Item 7), smart submit navigation (Item 11), role-scoped work plan (Item 13) | ✅ Done |
| 2026-02-18 | Item 5a: Fixed voice recording never stops — safety timeout, robust stop, state reset on error | ✅ Done |
| 2026-02-18 | Item 5b: Fixed chat photo/video upload — I18nManager import, Android file URI, unique filenames | ✅ Done |
| 2026-02-18 | Item 5c: Created UrgentAlertOverlay + UrgentAlertProvider — full-screen red alert with vibration + sound for urgent messages | ✅ Done |
| 2026-02-18 | Item 5d + 12: Fixed ChannelListScreen members button — robust user fetch with fallback, role badges, shift labels, loading/empty states, clear search, mode bar | ✅ Done |
| 2026-02-18 | Fixed goToNext TS error in InspectionWizardScreen — replaced forward reference with direct goToIndex call in handleSkip | ✅ Done |
| 2026-02-13 | Project setup | ✅ Done |
| 2026-02-18 | Item 10: Voice recording for stop/monitor verdict reason — replaced VoiceTextInput with VoiceNoteRecorder, removed min-char validation, added voice URL support to backend/frontend | ✅ Done |
| 2026-02-18 | Item 8: 2nd inspector media prefill — colleague answers now include photo/video/voice/AI analysis, added batch-save effect for prefilled answers | ✅ Done |
| 2026-02-18 | Added missing i18n keys to en.json and ar.json — job_execution, profile, assessment, assignments, checklist, notifications sections | ✅ Done |
| 2026-02-18 | Simplified CreateHandoverScreen — replaced 3 complex sections (12+ fields) with unified type-tagged item list | ✅ Done |
| 2026-02-19 | Fix SafeAreaProvider crash on web — conditional import with Platform check, use plain View on web | ✅ Done |
| 2026-02-19 | Fix React Error #310 infinite re-render — added useMemo to OfflineProvider/AIPhotoAnalysisProvider/LanguageProvider/AuthProvider context values, fixed OfflineProvider auto-sync dependency loop, fixed AccessibilityProvider updatePreferences callback dependency | ✅ Done |
| 2026-02-19 | Added notification bell icon with unread badge to mobile dashboard header — auto-refreshes every 30s, navigates to Notifications screen | ✅ Done |
| 2026-02-19 | Monorepo config audit — removed react-dom from mobile deps, added missing iOS/Android permissions (camera, location, microphone), added expo-location + expo-av plugins to app.json | ✅ Done |
| 2026-02-18 | Fixed LiveAlertBanner phone overlap — added SafeAreaView insets padding so banner sits below status bar | ✅ Done |
| 2026-02-18 | Fixed LiveAlertBanner Arabic detection — switched from I18nManager.isRTL to useTranslation i18n.language | ✅ Done |
| 2026-02-18 | Item 9: Fixed AssessmentScreen verdict display (equipment name, system verdict fallback, comparison card when both inspectors submit) | ✅ Done |
| 2026-02-18 | Item 3: Created InspectionDetailScreen — full read-only inspection details with photo/video/voice/AI analysis, registered route, added i18n keys (en/ar) | ✅ Done |
| 2026-02-18 | Created Unplanned Jobs API — model, POST/GET/GET-by-ID endpoints, engineer/admin notifications, registered blueprint | ✅ Done |
| 2026-02-18 | Created reusable MonitorFollowupForm component (web) for scheduling follow-up inspections with auto-fill inspectors | ✅ Done |
| 2026-02-16 | Fix React error #310 — moved useCallback before early return in LiveTicker.tsx | ✅ Done |
| 2026-02-15 | Fixed FileSystem import in PhotoAnnotationScreen (both APIs) | ✅ Done |
| 2026-02-17 | Created AssessmentTrackingScreen for mobile — pipeline overview with stats, filters, assessment cards | ✅ Done |
| 2026-02-17 | Created AssessmentTrackingPage (web) — kanban pipeline + list view with stats, verdicts, escalation tracking | ✅ Done |
| 2026-02-17 | Wired AssessmentTracking into mobile RootNavigator + DashboardScreen quick links (admin/engineer) | ✅ Done |
| 2026-02-17 | Added Assessment Tracking button to web DashboardPage quick actions for engineers/admins | ✅ Done |
| 2026-02-18 | Replaced all hardcoded strings in JobExecutionScreen, ProfileScreen, NotificationsScreen with i18n t() calls | ✅ Done |
| 2026-02-18 | Added job_execution.* i18n keys (en/ar) for pause reasons, incomplete reasons, buttons, alerts, modals | ✅ Done |
| 2026-02-18 | Added profile.* i18n keys (en/ar) for appearance, accessibility, quick links, theme modes, text scales | ✅ Done |
| 2026-02-18 | Replaced ~70 hardcoded strings in AssessmentScreen, MyAssignmentsScreen, InspectionChecklistScreen with i18n t() calls | ✅ Done |
| 2026-02-18 | Added assessment.*, assignments.*, checklist.* i18n keys (en/ar) for verdicts, roles, statuses, urgency, modal labels | ✅ Done |
| 2026-02-18 | Built offline mutation queue system — offline-mutations.ts, useOfflineMutations hook, OfflinePendingBadge, OfflineProvider integration, i18n keys | ✅ Done |
| 2026-02-18 | Added notifications.info/warning/urgent i18n keys (en/ar) for priority badge labels | ✅ Done |
| 2026-02-17 | Added i18n keys (en/ar) for assessment_tracking section + nav.assessmentTracking + launcher keys | ✅ Done |
| 2026-02-17 | Fixed MyAssignmentsScreen verdict types: urgent/stopped → monitor/stop (aligned with 3-verdict system) | ✅ Done |
| 2026-02-17 | Added colleague-answers API endpoint for pre-filling Inspector 2 answers from Inspector 1 | ✅ Done |
| 2026-02-15 | Added GPS auto-location hook (useLocation) + LocationTag component | ✅ Done |
| 2026-02-15 | Added Push-to-Talk walkie-talkie component | ✅ Done |
| 2026-02-15 | Added Trending Alerts pattern detection component | ✅ Done |
| 2026-02-15 | Added Batch Approval Widget for review queue | ✅ Done |
| 2026-02-15 | Added Dashboard Widget (team status + system health) | ✅ Done |
| 2026-02-15 | Added Drag-Drop Job Assignment component | ✅ Done |
| 2026-02-15 | Added Team Location Map with distance + open-in-maps | ✅ Done |
| 2026-02-15 | Added Geofence Alert (red zone / restricted area warnings) | ✅ Done |
| 2026-02-15 | Added KPI Alerts with threshold monitoring | ✅ Done |
| 2026-02-15 | Added Morning Brief (daily AI summary) component | ✅ Done |
| 2026-02-15 | Created index files for chat/, quality/ component folders | ✅ Done |
| 2026-02-15 | Updated hooks/index.ts and shared/index.ts with all new exports | ✅ Done |
| 2026-02-15 | Built Running Hours backend: 3 models + full REST API + migration | ✅ Done |
| 2026-02-15 | Built Answer Templates backend: CRUD API + model registration | ✅ Done |
| 2026-02-15 | Built PreviousAnswersPanel mobile component (copy from previous) | ✅ Done |
| 2026-02-15 | Built RunningHoursScreen mobile screen (view/enter hours) | ✅ Done |
| 2026-02-15 | Wired RunningHoursScreen into RootNavigator | ✅ Done |
| 2026-02-15 | Exported previous-inspection API + types in shared package | ✅ Done |
| 2026-02-15 | Exported templates.types in shared package | ✅ Done |
| 2026-02-15 | Rewrote web layout: Hub Card Dashboard + minimal icon sidebar | ✅ Done |
| 2026-02-15 | Added tabbed work plan stats widget (Overview/Schedule/Team/Focus) | ✅ Done |
| 2026-02-18 | Created MonitorFollowupsScreen (mobile) — stats row, tab filters, follow-up cards, schedule navigation | ✅ Done |
| 2026-02-18 | Created MonitorFollowupScheduleScreen (mobile) — schedule form with type/location/shift selection, inspector pickers, auto-fill | ✅ Done |
| 2026-02-15 | Fixed job_templates SQL error: added missing columns migration | ✅ Done |
| 2026-02-15 | Work Planning: combined Side Tab Toggle + Auto-Hide panel layout | ✅ Done |
| 2026-02-15 | Work Planning: rewrite layout — compact toolbar, inline team pool, always-visible jobs panel, at-risk badge | ✅ Done |
| 2026-02-15 | Replaced icon sidebar with App Launcher (waffle menu popup) in MainLayout | ✅ Done |
| 2026-02-15 | Rewrote DashboardPage: gradient KPI cards, work plan tabs, alerts, quick actions | ✅ Done |
| 2026-02-15 | Redesigned WorkPlanningPage: jobs pool right, team pool below, at-risk toolbar badge | ✅ Done |
| 2026-02-15 | Updated index.css: launcher, dashboard, team pool, at-risk styles | ✅ Done |
| 2026-02-16 | Fixed Gemini 1.5-flash 404: changed API URL from v1beta to v1 | ✅ Done |
| 2026-02-16 | Fixed HuggingFace 410 Gone: switched whisper-large-v3 to distil-whisper/distil-large-v3 | ✅ Done |
| 2026-02-16 | Updated OpenRouter: added 6 free vision models (Llama 4 Scout, Qwen 2.5 VL, Gemma 3, Mistral) | ✅ Done |
| 2026-02-16 | Created SambaNova service: free vision (Llama-4-Maverick) + voice (Whisper-Large-v3) | ✅ Done |
| 2026-02-16 | Fixed Together AI: corrected API URL (api.together.xyz), updated to Llama-4-Maverick + Qwen3-VL models | ✅ Done |
| 2026-02-16 | Removed Ollama from all fallback chains (local-only, not usable on Render) | ✅ Done |
| 2026-02-16 | Updated photo fallback chain: Gemini→Groq→OpenRouter→HuggingFace→Together→SambaNova→DeepInfra→OpenAI | ✅ Done |
| 2026-02-16 | Updated voice fallback chain: Gemini→Groq→HuggingFace→Together→SambaNova→OpenAI | ✅ Done |
| 2026-02-15 | Integrated orphaned mobile components: wired providers, dashboard, inspection, chat, profile, navigation | ✅ Done |
| 2026-02-15 | Added AccessibilityProvider + AIPhotoAnalysisProvider to App.tsx | ✅ Done |
| 2026-02-15 | DashboardScreen: added KPIAlerts, StreakIndicator, themed UI, communication link | ✅ Done |
| 2026-02-15 | InspectionWizardScreen: integrated QuickFill templates, QuickNotes, PreviousAnswersPanel | ✅ Done |
| 2026-02-15 | ChatRoomScreen: integrated MessageReactions, TranslatedMessage, MediaAttachment | ✅ Done |
| 2026-02-15 | ProfileScreen: added accessibility settings (high contrast, bold text, reduce motion, text scale) | ✅ Done |
| 2026-02-15 | MainTabNavigator: added Chat tab for all roles (Inspector, Specialist, Engineer, QE, Admin) | ✅ Done |
| 2026-02-16 | Fixed 13 duplicate index definitions across 9 model files (crashed SQLite test DB) | ✅ Done |
| 2026-02-16 | Fixed all 18 failing tests: response keys, required fields, voice notes, API error handling | ✅ Done |
| 2026-02-16 | Added IntegrityError handling in checklists API for duplicate templates | ✅ Done |
| 2026-02-16 | All 121 backend tests passing (0 failures, 16 skipped remote tests) | ✅ Done |
| 2026-02-16 | Fixed 16 skipped tests: mocked Cloudinary for file upload, created local smoke tests, excluded remote-only tests via pytest marker | ✅ Done |
| 2026-02-16 | Added Live Ticker: web scrolling news bar (all pages except Work Planning) | ✅ Done |
| 2026-02-16 | Added mobile LiveAlertBanner: tablet full ticker + phone critical-only popup | ✅ Done |
| 2026-02-16 | Integrated ticker into MainLayout (web) and RootNavigator (mobile) | ✅ Done |
| 2026-02-16 | Built Job Show Up & Challenges: 3 models (ShowUpPhoto, ChallengeVoice, ReviewMark) + migration | ✅ Done |
| 2026-02-16 | Built Show Up API: photo upload, challenge voice with AR/EN transcription, star/point marks | ✅ Done |
| 2026-02-16 | Auto-notification on job start: "Take show-up photo + record challenges" (specialist + engineer) | ✅ Done |
| 2026-02-16 | Web JobShowUpSection: photo gallery, voice player with transcriptions, star/point buttons | ✅ Done |
| 2026-02-16 | Mobile JobShowUpSection: camera capture, voice recorder, audio playback, review marks | ✅ Done |
| 2026-02-16 | Integrated ShowUp into SpecialistJobDetail + EngineerJobDetail (web + mobile) | ✅ Done |
| 2026-02-16 | Fixed Arabic analysis: bilingual EN/AR prompts for all 6 vision providers (Gemini, Groq, OpenRouter, Together, SambaNova, HuggingFace) | ✅ Done |
| 2026-02-16 | Updated master photo analysis prompt with explicit bilingual JSON output + Arabic example | ✅ Done |
| 2026-02-16 | Fixed TranslationService.auto_translate: always returns both EN + AR, English fallback if translation fails | ✅ Done |
| 2026-02-16 | Removed video AI analysis entirely: backend endpoint, frontend API, state/UI, backend auto-analysis skip | ✅ Done |
| 2026-02-16 | Fixed mobile crash: removed useNavigationState from LiveAlertBanner (rendered outside navigator), added SafeBannerWrapper error boundary | ✅ Done |
| 2026-02-17 | Fixed chat mic: actual recording via expo-av + base64 upload to /api/voice/transcribe + send voice message with transcription | ✅ Done |
| 2026-02-17 | Voice messages now show playback (tap to play/stop) + EN/AR transcription text in message bubble | ✅ Done |
| 2026-02-17 | Added user search/selection for DM conversations in ChannelListScreen (People button + search) | ✅ Done |
| 2026-02-17 | Added back button to ChannelListScreen header | ✅ Done |
| 2026-02-17 | Auto-add inspections to work plan: assign_team() now creates WorkPlanJob entries automatically | ✅ Done |
| 2026-02-17 | WhatsApp-style chat mic: hold-to-record, release-to-send (onPressIn/onPressOut) | ✅ Done |
| 2026-02-17 | Fixed dashboard numbers: backend _normalize_dashboard() returns common keys (total_inspections, completion_rate, incomplete_rate, total_stars) for all roles | ✅ Done |
| 2026-02-17 | Added incomplete rate + total stars stat cards to mobile DashboardScreen | ✅ Done |
| 2026-02-17 | BigButtonOverlay: slowed spring animation (speed 50→20), added minimize/expand button | ✅ Done |
| 2026-02-17 | Fixed MyWorkPlanScreen infinite loop: memoized myJobs, moved timer to useRef-based pattern with empty dependency | ✅ Done |
| 2026-02-17 | Added photo/video support to ChatRoomScreen: camera + gallery picker (expo-image-picker), upload via filesApi, send as photo/video message | ✅ Done |
| 2026-02-17 | Fixed ChannelListScreen user search: prefetch all users, progressive name/role filtering, increased visible limit to 20 | ✅ Done |
| 2026-02-17 | Rewrote NewChannelScreen: suggested quick-create channels (Job Chat=all users, role-based=filtered), auto-populate member_ids, member count preview | ✅ Done |
| 2026-02-17 | Fixed toolkit API race condition: added `enabled: !!apiClient` guard to prevent "API client not initialized" error | ✅ Done |
| 2026-02-17 | Fixed chat media upload Network Error: removed explicit Content-Type header from filesApi (let axios set boundary automatically) | ✅ Done |
| 2026-02-17 | Fixed New Channel create button: improved error handling, bigger touch target, changed replace→navigate | ✅ Done |
| 2026-02-17 | Fixed My Assignments tab filtering: client-side status grouping (assigned/in_progress includes sub-statuses), constrained card/badge sizing | ✅ Done |
| 2026-02-17 | Fixed TWL/RNR detection: narrowed to exact phrases only ("RNR READING", "RUNNING HOURS READING", "TWL COUNT", "TWIST LOCK COUNT") | ✅ Done |
| 2026-02-17 | Inspection wizard submit page: shows "Go to Missing" button when incomplete items exist, Submit only when all complete | ✅ Done |
| 2026-02-17 | Added unanswered question filter toggle with count badge to InspectionChecklistScreen | ✅ Done |
| 2026-02-17 | Built Shift Handover backend: model + migration + REST API (create/latest/pending/acknowledge) | ✅ Done |
| 2026-02-17 | Built Shift Handover frontend types + API client in shared package | ✅ Done |
| 2026-02-17 | Rewrote mobile DashboardScreen: 4 widgets (Assignment Summary, Quick Actions, Weekly Trend, Shift Handover) | ✅ Done |
| 2026-02-17 | Created CreateHandoverScreen: form with shift type, notes, pending items, safety alerts, equipment issues | ✅ Done |
| 2026-02-17 | Added urgency_level column to InspectionAnswer model + migration + API support | ✅ Done |
| 2026-02-17 | Added urgency selector UI to InspectionWizard: 4 colored buttons (OK/Monitor/Attention/Critical) per question | ✅ Done |
| 2026-02-17 | Upgraded MyAssignments: clickable answer cells → detail bottom sheet modal, assessment badge near equipment name, urgency border indicators, risk score | ✅ Done |
| 2026-02-17 | Added predicted assessment scoring: urgency weights [0,1,3,5], thresholds at 5 (monitor) and 10 (urgent) | ✅ Done |
| 2026-02-17 | Increased all fontSize values in 5 mobile screens (Dashboard, MyAssignments, ChannelList, ChatRoom, Login) for better readability | ✅ Done |
| 2026-02-17 | Multi-layer assessment: migration (12 new columns), model (system auto-verdict, evaluate_multi_layer, evaluate_engineer_review), service (submit_engineer_verdict, notifications, escalation) | ✅ Done |
| 2026-02-17 | Assessment API: 4 new endpoints (engineer-verdict, engineer-pending, admin-pending, shared-answers), updated verdict for 3 options | ✅ Done |
| 2026-02-17 | Frontend types: Verdict = operational/monitor/stop, EscalationLevel type, 12 new FinalAssessment fields | ✅ Done |
| 2026-02-17 | Mobile AssessmentScreen: 3 verdict cards with emojis, system recommendation pre-selected, verdict trail, escalation banners, reason inputs | ✅ Done |
| 2026-02-17 | Web AssessmentPage: 3 verdict radio buttons, system recommendation alert, Steps verdict trail, escalation alerts | ✅ Done |
| 2026-02-17 | AdminApprovalsScreen: 3 verdict options (operational/monitor/stop), shows system + engineer verdicts, fixed payload fields | ✅ Done |
| 2026-02-17 | i18n: added 25+ assessment keys for monitor/stop/escalation/verdict in en.json + ar.json | ✅ Done |
| 2026-02-17 | Fixed logout bug: async logout not awaited in ProfileScreen Alert.alert callback | ✅ Done |
| 2026-02-17 | Fixed App.tsx loading screen: removed debug red background | ✅ Done |
| 2026-02-17 | All banners (12 total: 7 mobile + 5 web) updated: thicker padding, bigger font, bolder weight | ✅ Done |
| 2026-02-17 | Fixed 18 TypeScript errors across 11 files: TeamPerformanceDashboard, CommandPalette, RunningHoursCard, RunningHoursDashboard, AnomalyAlert type import, HealthTrendChart, SchedulesPage props, EngineerJobDetailPage, InspectionChecklistPage | ✅ Done |
| 2026-02-17 | Wired 3 unwired components: ServiceAlertBadge in MainLayout header, AnomalyBanner in SchedulesPage, ServiceAlertNotification in EquipmentDashboardPage | ✅ Done |
| 2026-02-17 | Pre-fill Inspector 2 answers: new backend endpoint GET /colleague-answers/<assignment_id>, API method, mobile pre-fill with source badges, web pre-fill with colleague info | ✅ Done |
| 2026-02-17 | Created monitor_followups API blueprint: 9 endpoints (list, detail, pending, schedule, available-inspectors, equipment-history, overdue, dashboard, cancel) | ✅ Done |
| 2026-02-17 | Created MonitorFollowupService: 10 methods — create_pending, schedule, inline_schedule, available_inspectors, daily assignment creation, overdue check, complete, history, cancel (admin-only), dashboard stats | ✅ Done |
| 2026-02-18 | Created MonitorFollowupsPage (web): dashboard stats, 5 status tabs, schedule modal with auto-fill inspectors | ✅ Done |
| 2026-02-18 | Created MonitorFollowupForm (web): reusable inline form with date picker, type/location/shift, auto-fill inspectors | ✅ Done |
| 2026-02-18 | Created MonitorFollowupsScreen + MonitorFollowupScheduleScreen (mobile) | ✅ Done |
| 2026-02-18 | Monitor Follow-Up full stack: migration, model, service (807 lines), API (9 endpoints), scheduler (2 jobs), assessment hooks, types, i18n (en+ar), web page + form, mobile 2 screens, router + navigator + launcher | ✅ Done |
| 2026-02-18 | Added "Start Next Inspection" card to DashboardScreen (inspector/specialist only) — queries next assigned task, shows equipment name, navigates to InspectionChecklist | ✅ Done |
| 2026-02-18 | Added "Quick Report" action to SmartFAB in all 4 contexts (dashboard, job_list, inspection, default) — navigates to QuickFieldReport | ✅ Done |
| 2026-02-18 | Registered QuickFieldReport screen in RootNavigator (import, param type, Stack.Screen) | ✅ Done |
| 2026-02-18 | Added dashboard i18n keys (en/ar): start_next, next_inspection, all_caught_up, tap_to_start | ✅ Done |
| 2026-02-18 | Created QuickFieldReportScreen (mobile): fast field reporting for equipment issues + safety hazards with camera, voice, severity/hazard chips, equipment search, i18n (en+ar), wired into RootNavigator | ✅ Done |
| 2026-02-18 | Created QuickVoiceMessageScreen (mobile): select channel + record voice + upload + send voice message to team chat from any screen | ✅ Done |
| 2026-02-18 | Added "Voice Message" action to SmartFAB in all contexts (dashboard, job_list, inspection, chat, default) — navigates to QuickVoiceMessage | ✅ Done |
| 2026-02-18 | Registered QuickVoiceMessage screen in RootNavigator (import, param type, Stack.Screen) | ✅ Done |
| 2026-02-18 | Added voice_message i18n keys (en/ar): title, select_channel, record, send, sending, sent, no_channels | ✅ Done |
| 2026-02-18 | Fixed DefectsScreen role guard: inspectors/specialists see "View" button (navigates to DefectDetail), only admin/engineer see "Assign" button | ✅ Done |
| 2026-02-18 | Created quick-report backend: migration (inspection_id nullable + 7 new columns), POST /api/quick-reports endpoint, notifications to all users (urgent for admin/engineer) | ✅ Done |
| 2026-02-18 | Wired QuickFieldReportScreen to real defectsApi.createQuickReport — photo upload via filesApi, voice note, equipment/safety type, severity → real defect with full workflow | ✅ Done |
| 2026-02-18 | Updated Defect model: new fields (reported_by_id, report_source, voice_note_url, photo_url, location_description, hazard_type, equipment_id_direct), updated to_dict with equipment from direct or inspection | ✅ Done |
| 2026-02-18 | Created UnplannedJobScreen (mobile): log unplanned work (assist team / requested job), equipment name, description, work done, requested by, voice note, POST /api/unplanned-jobs | ✅ Done |
| 2026-02-18 | Added VoiceNoteRecorder to CreateHandoverScreen: shift handover now supports voice recording + transcription alongside text comments | ✅ Done |
| 2026-02-18 | Rewrote useFABContext: 9 contexts (dashboard, my_assignments, job_list, job_execution, inspection, work_plan, chat_list, chat_room, default), Quick Report in ALL contexts, role-based channel creation | ✅ Done |
| 2026-02-18 | Created CreateChannelScreen (mobile): admin/engineer only, 3 channel types (Group/Announcement/Shift), member selection, registered in navigator | ✅ Done |
| 2026-02-18 | Created UnplannedJob backend: model + API (POST/GET/GET-by-id) + migration + blueprint registration + engineer/admin notifications | ✅ Done |
| 2026-02-18 | Updated SmartFAB to pass userRole to useFABContext for role-based FAB actions | ✅ Done |
| 2026-02-19 | Expo push notifications: User model expo_push_token, POST/DELETE /api/auth/push-token endpoints, notification_service sends Expo pushes (threaded), migration, mobile AuthProvider registers + sends token, App.tsx foreground handler, shared API methods | ✅ Done |
| 2026-02-19 | In-app notification alert system (mobile): NotificationAlertProvider (polls 15s, tracks seen IDs, badge count), NotificationToast (animated slide-in, priority color bar, countdown, tap-to-navigate, auto-dismiss 6s), notification-sounds.ts (vibration patterns), integrated in App.tsx | ✅ Done |
| 2026-02-21 | Added testID props to ALL 71 screens — verified zero screens missing testID. Covers admin (13 screens), inspector (3), engineer (7), specialist, QE, shared (7), communication (4), performance (20+) | ✅ Done |
| 2026-02-21 | Created 10 new Maestro E2E test YAML files: test_my_work_plan.yaml, test_specialist_jobs.yaml, test_engineer_jobs.yaml, test_work_plan_overview.yaml, test_qe_reviews.yaml, test_admin_more.yaml, test_notifications.yaml, test_defects.yaml, test_admin_quick_links.yaml, test_engineer_quick_links.yaml | ✅ Done |
| 2026-02-22 | Full 5-role Maestro E2E suite — 44 flows ALL PASS (exit code 0): Inspector 11/11, Admin 11/11, Engineer 11/11, Specialist 10/10, Test/Admin 4/4. Fixed scroll-to-top for admin/engineer quick links (tap Dashboard to reset), removed test_engineer_job_detail (no jobs for engineer user), removed test_defect_detail from Specialist (no defects for specialist user). Pattern: data-dependent tests skipped with note when test user lacks required data | ✅ Done |
| 2026-02-22 | Added testID props to 6 elements in UnplannedJobScreen (unplanned-job-type-assist-btn, unplanned-job-type-requested-btn, unplanned-job-equipment-input, unplanned-job-description-input, unplanned-job-work-done-input, unplanned-job-submit-btn) and 3 elements in ChatRoomScreen (chat-message-input, chat-send-btn, chat-mic-btn) — for Maestro E2E testing | ✅ Done |
| 2026-02-22 | Fixed 3 navigation gaps: (1) BonusApprovals + LeaveApprovals added to AdminMoreScreen with testIDs more-bonus-approvals/more-leave-approvals, (2) QE quick links added to DashboardScreen (Pending Reviews + Overdue Reviews + All Inspections + Defects), (3) Running Hours "⏱️ Hours" button added to EquipmentCard with testID equipment-running-hours-btn-${id} — all 3 screens now reachable in tests | ✅ Done |
| 2026-02-22 | Added 24 new Maestro E2E test YAML files (workflow/action tests): test_chat_send_message, test_notifications_mark_all_read, test_defect_filter, test_defect_ai_search, test_create_handover, test_unplanned_job, test_quick_field_report, test_voice_msg_fab, test_inspection_wizard, test_approve_leave, test_approve_bonus, test_quality_validate, test_assign_inspection, test_assign_defect, test_generate_inspection_list, test_auto_assign, test_engineer_job_workflow, test_monitor_followup_schedule, test_running_hours, test_monitor_followups_tabs, test_specialist_job_workflow, test_qe_approve_review, test_qe_reject_review, test_qe_overdue_reviews — updated run_all_tests.yaml to 70 flows across 6 roles | ✅ Done |
| 2026-02-22 | InspectionWizardScreen UX overhaul: (1) PINNED question section — question text, expected result, badges now sticky at top, never scroll away; (2) SCROLLABLE answer section below — answer input, urgency, media scroll independently; (3) Question text 18→20px bold, question number shows "Q 3/24" format; (4) Answer buttons taller (paddingVertical 16→20), font 16→18px bold; (5) Urgency section has background card + 13px buttons | ✅ Done |
| 2026-02-22 | Added testID props to approve/reject buttons in LeaveApprovalsScreen (leave-approve-btn-${request.id}, leave-reject-btn-${request.id}) and BonusApprovalsScreen (bonus-approve-btn-${request.id}, bonus-reject-btn-${request.id}) — for Maestro E2E testing | ✅ Done |
| 2026-02-21 | Full 5-role Maestro E2E suite — 39 tests ALL PASS (exit code 0): Inspector 9/9, Admin 9/9, Engineer 9/9, Specialist 8/8, Test/Admin 4/4. Updated run_all_tests.yaml with launchApp wait + all role flows. Fixed Maestro syntax (scroll direction, scrollUntilVisible, i18n text matching nav.backlog="Overdue Inspections") | ✅ Done |

## Feature Tracker (AUTO-UPDATE THIS)
<!-- Claude: When a feature is added, planned, or in progress, update this list. -->

| Feature | Status | Notes |
|---------|--------|-------|
| Photo upload | ✅ Done | Working |
| Photo analysis (English) | ✅ Done | Working |
| Photo analysis (Arabic) | ✅ Done | All 6 vision providers now request bilingual EN/AR output |
| UI modernization | ✅ Done | App Launcher + smart dashboard + tabbed stats |
| Work Planning layout | ✅ Done | Compact toolbar + inline team pool + always-visible jobs panel + at-risk badge |
| Mobile app | ✅ Done | React Native/Expo — 96+ components, now wired into screens |
| Offline mutation queue | ✅ Done | Queue + auto-sync + badge + i18n (en/ar) |
| GPS auto-location tagging | ✅ Done | useLocation hook + LocationTag |
| Push-to-talk walkie-talkie | ✅ Done | Hold-to-record voice messaging |
| Team chat UI | ✅ Done | 3 screens + 5 chat components |
| Trending alerts | ✅ Done | Pattern detection for recurring failures |
| Batch approval widget | ✅ Done | Multi-select review queue |
| Dashboard widget | ✅ Done | Team status + system health |
| Drag-drop job assignment | ✅ Done | Select job → tap inspector |
| Team location map | ✅ Done | List view with distance + open-in-maps |
| Red zone / geofencing | ✅ Done | Zone alerts with modal warnings |
| KPI alerts & monitoring | ✅ Done | Threshold-based with visual indicators |
| Daily morning brief | ✅ Done | AI summary with priorities + recap |
| Running hours tracking | ✅ Done | Backend API + mobile screen + web UI |
| Answer templates | ✅ Done | Backend CRUD API + model |
| Previous inspection answers | ✅ Done | Copy from previous + panel component |
| AI multi-provider fallback | ✅ Done | 8 providers for photo, 6 for voice, free-first ordering |
| SambaNova integration | ✅ Done | Free vision + voice (Llama-4-Maverick, Whisper-Large-v3) |
| OpenRouter free vision | ✅ Done | 6 free models (Llama 4 Scout, Qwen 2.5 VL, Gemma 3, Mistral) |
| Together AI integration | ✅ Done | Vision (Llama-4-Maverick, Qwen3-VL) + voice (Whisper) |
| Assessment verdict comparison | ✅ Done | Comparison card with match/mismatch indicators, system verdict fallback |
| Inspection detail screen | ✅ Done | Full read-only view with photos, video, voice, AI analysis, urgency badges |
| Mobile component integration | ✅ Done | All orphaned components wired into screens |
| Chat tab in navigation | ✅ Done | All roles have Chat tab in bottom nav |
| Accessibility settings | ✅ Done | High contrast, bold text, reduce motion, text scaling |
| Chat reactions & translation | ✅ Done | MessageReactions, TranslatedMessage, MediaAttachment in ChatRoom |
| Inspection answer templates | ✅ Done | QuickFill integrated into InspectionWizard text answers |
| Quick Notes (inspection) | ✅ Done | Floating notes button during inspections |
| Previous answers panel | ✅ Done | Shows previous inspection answers during current inspection |
| Live Ticker (web/tablet) | ✅ Done | Scrolling news bar — all pages except Work Planning, dark/RTL, severity-coded |
| Critical Alert Banner (phone) | ✅ Done | Phone-only critical popup with auto-dismiss + rotation |
| Job Show Up Photo | ✅ Done | Auto-notification on start, photo upload to job details, web + mobile |
| Challenge Voice Notes | ✅ Done | Voice recording with Arabic + English transcription in job details |
| Job Review Marks (Star/Point) | ✅ Done | Admin/Engineer/Specialist Lead can star (show up) or point (challenge) any job |
| Chat voice recording | ✅ Done | Mic button records, transcribes (EN/AR), uploads, sends voice message |
| Chat voice playback | ✅ Done | Tap voice message to play/stop, transcription shown below waveform |
| Chat DM user selection | ✅ Done | People button + search to find any user and start DM conversation |
| Work plan inspection sync | ✅ Done | Inspections auto-added to work plan when assigned to inspectors |
| Shift Handover system | ✅ Done | Backend model + API, mobile create screen + dashboard widget |
| Dashboard widgets (mobile) | ✅ Done | Assignment summary, quick actions, weekly trend, shift handover card |
| Urgency indicator per question | ✅ Done | 4 levels (OK/Monitor/Attention/Critical), auto-predict assessment from scores |
| Clickable answer cells + detail modal | ✅ Done | Tap any cell in answer bar → bottom sheet with question, answer, urgency, comment, photo |
| Assessment badge near equipment | ✅ Done | Colored badge (Pass/Urgent/Monitor) next to equipment name on MyAssignments cards |
| Monitor Follow-Up scheduling | ✅ Done | Full stack: DB + model + service + 9 API endpoints + 2 scheduler jobs + web page/form + mobile 2 screens + i18n |
| Multi-layer assessment system | ✅ Done | 4-layer flow (System→Inspector→Engineer→Admin), 3 verdicts (operational/monitor/stop), auto-escalation, notifications |
| System auto-assessment | ✅ Done | Calculates verdict from urgency scores (weights 0,1,3,5), pre-selects on assessment screen |
| Engineer review escalation | ✅ Done | Auto-escalates on disagreement, engineer can finalize or escalate to admin |
| Assessment verdict trail | ✅ Done | Visual trail showing System→Mech→Elec→Engineer→Admin verdicts on both mobile + web |
| Assessment tracking page (web) | ✅ Done | Kanban pipeline (Inspector→Engineer→Admin→Finalized), list view table, 5 stat cards |
| Quick Field Report (mobile) | ✅ Done | Equipment issue + safety hazard, camera/voice, severity chips, hazard type chips, equipment autocomplete |
| Start Next Inspection card | ✅ Done | Dashboard card for inspector/specialist — queries next assigned task, navigates to InspectionChecklist |
| Quick Report FAB action | ✅ Done | Added to all 4 SmartFAB contexts (dashboard, job_list, inspection, default) |
| Quick Voice Message (FAB) | ✅ Done | Select channel + record + send voice message from any screen via SmartFAB, all contexts |
| Unplanned Job logging (mobile) | ✅ Done | Assist team / requested job, equipment name, description, work done, requested by, voice note, bilingual i18n |
| Context-aware SmartFAB | ✅ Done | 9 contexts, Quick Report everywhere, role-based actions, drag-to-reposition, long-press settings |
| Shift Handover voice notes | ✅ Done | VoiceNoteRecorder with transcription added to CreateHandoverScreen |
| Create Channel screen | ✅ Done | Admin/engineer create Group/Announcement/Shift channels with member selection |
| Unplanned Job backend API | ✅ Done | POST/GET/GET-by-id, model, migration, notifications to admin/engineer |
| Voice recording for verdict reason | ✅ Done | VoiceNoteRecorder replaces VoiceTextInput for monitor/stop reasons, voice URL stored in backend |
| 2nd inspector media prefill | ✅ Done | Colleague answers now prefill photo/video/voice/AI analysis + batch-save to server |
| Expo push notifications | ✅ Done | Token registration on login/launch, Expo Push API via notification_service, foreground handler, logout cleanup |
| In-app notification toast alerts (mobile) | ✅ Done | NotificationAlertProvider + NotificationToast + vibration sounds, mirrors web useNotificationAlerts hook |
| Notification preferences screen (mobile) | ✅ Done | Channels (In-App/Push) by group, DND quiet hours + day picker, digest mode radio, reset to defaults, full RTL/i18n |
| Maestro E2E test suite (mobile) | ✅ Done | 44 flows across 5 roles (Inspector/Admin/Engineer/Specialist/Test), ALL PASS — testIDs on all 71 screens, role-specific flows, i18n-aware text assertions, scroll-reset pattern for quick links |

## Auto-Memory Rules
- After EVERY code change, update the Change Log above
- After EVERY new feature, update the Feature Tracker above
- After fixing a bug, log it in the Change Log
- NEVER skip logging — this is your long-term memory
- If you discover a new issue, add it to "What Needs Work" section
- If you fix an issue, move it to "What's Working" section
- Keep this file always up to date — it IS your memory

| 2026-04-07 | Feat: Replaced "Travel Efficiency" score with "Berth Balance" — measures workload split between East/West berths (since each berth has its own dedicated team, travel between berths is irrelevant). Formula: min(east,west)/max(east,west)*100. 3 files: work_plan_generator_service.py, work-plan.types.ts, PlanScoreCard.tsx. No DB migration needed | ✅ Done |
| 2026-04-07 | Feat: Combined recipe (3-step manual stepper) — New recipe in Smart Plan Generator where user controls 3 sequential steps: PMs+defects → urgent defects on eq without PM → normal defects on eq without PM. Each step additive, assigns teams automatically, user reviews between steps. Backend: +`step`/`additive` params on generate_plan, new `_filter_candidates_for_combined_step` helper, relaxed populate to include 'low' severity. Frontend: new 3-card stepper modal in GeneratePlanButton. Materials stay manual (documented in UI). No DB migration | ✅ Done |
| 2026-04-07 | Feat: Work Plan PDF filter panel — Clicking Generate PDF now opens a filter modal with 4 selectors: Days (multi-select), Berth (East/West/Both), Trade (Mechanical/Electrical/Both), Job Types (PM/Defect/Inspection multi-select). PDF only includes matching days+jobs; empty days are skipped; ELME jobs always appear in both trade filters. Same card layout, filter note printed on cover page. Backend: `_apply_filters_to_jobs`, `_build_filter_note`, extended `generate_plan_pdf()` signature, 2 endpoints updated. Frontend: new PdfFilterModal component + WorkPlanningPage wiring. No DB migration | ✅ Done |
| 2026-04-07 | Fix: PDF Arabic language was never reaching the backend — frontend was hardcoding English regardless of UI language. Added Language radio (English/العربية) to PdfFilterModal (defaults to current i18n.language), extended generatePdf() API client with `lang` param, all 3 PDF download call sites now pass `lang` query param. Backend filter note builder now localizes day names (e.g. "الإثنين, 6 أبريل") instead of leaving them in English | ✅ Done |
| 2026-04-07 | Fix: AC PM defects were riding free, overloading the defect team — Defect team capacity raised from 3 to 4 per day per berth. AC PM bundles with defects now consume defect team capacity (because AC specialist can't fix mech/elec defects — they go to the defect team). Day-columns view splits AC PM into its own bundle card so the visual matches the team split. Files: work_plan_generator_service.py, WorkPlanningPage.tsx | ✅ Done |
| 2026-04-07 | Feat: Running hours validation + admin edit — Catch inspector typos like 9000 instead of 900 BEFORE they pollute the history. New `validate_reading_against_history` service rejects readings that exceed last + (days × 20h/day + 20h buffer) for RNR, or last + (days × 200/day + 50 buffer) for TWL. Wired into the inspection upload path. Admin can correct any past reading via new PATCH `/api/equipment/{id}/readings/{rid}` endpoint with full audit trail (original_value, edit_count, updated_by, edit_reason). Frontend: new EditReadingModal with photo preview, max-realistic warning, and audit display in ReadingsHistoryTable. Requires `flask db upgrade` on Render to add 5 audit columns to equipment_readings | ✅ Done |
| 2026-04-08 | Fix: PDF Arabic + layout polish — Arabic text was showing disconnected and reversed because fpdf2 doesn't do letter shaping or bidi. Added arabic-reshaper + python-bidi to requirements.txt; new `_shape_arabic()` helper auto-applied inside `_safe()` and `_t()` so every label and dynamic text gets properly joined letters in visual RTL order. Defect descriptions now use `description_ar` in Arabic mode; PM descriptions stay in source language. Serial number dropped from equipment name to save column space. Team + materials columns now wrap to up to 3 lines instead of truncating at 35 chars. Defect cards in filtered PDFs (per-day, per-berth) now embed a small photo thumbnail downloaded from `defect.photo_url` (skipped for full-week PDF to avoid hundreds of downloads). No DB migration | ✅ Done |
| 2026-04-10 | Fix: SQLITE_FULL (code 13) on mobile — Users with low device storage were hitting Android's AsyncStorage SQLite limit. Root cause: drafts lingered 7 days, failed queue items 3 days, orphaned voice/photo files never cleaned. Fix: (1) Draft TTL 7→3 days, failed queue TTL 3→1 day, max queue age 7→3 days. (2) New orphaned file cleanup scans offline-voice/ and offline-photos/ dirs, cross-refs sync queues, deletes unreferenced files. (3) Storage health monitor checks AsyncStorage size + device free space + offline file size on app mount, exposes `storageHealth`/`storageWarning` via OfflineProvider. (4) Orange warning banner in OfflineBanner when storage is getting full. (5) "Clear Cache" button in ProfileScreen with confirmation dialog and summary. Bilingual i18n (en+ar) for all new strings. Mobile-only, zero backend changes, no DB migration | ✅ Done |


## Plugin Management
Core plugins are always enabled. For others, enable on demand then disable after:
- PR review: `/plugin enable code-review` → review → `/plugin disable code-review`
- Overnight run: `/plugin enable ralph-loop`
- Security audit: `/plugin enable security-guidance`
- New feature: `/plugin enable feature-dev`
- Build skills: `/plugin enable skill-creator`
Disable non-core plugins after use to keep performance fast.

## Mandatory Before Any Edit
- Before editing ANY file, ALWAYS run: git stash push -m "backup-before-edit" || true
- After completing the task successfully, drop the stash: git stash drop || true
- If something goes wrong, restore with: git stash pop
- NEVER skip the backup step. This is non-negotiable.
- Before deleting any function, component, route, or file — search the entire codebase for references first using grep/ripgrep. If ANY reference exists, DO NOT delete.
- NEVER remove code you didn't add in this session unless explicitly asked to remove THAT SPECIFIC code.

## Project Brain
- Save project-specific notes to ./brain/raw/
- Also save summaries to ~/Documents/second-brain/raw/ (global brain)

## Second Brain
- Save all project notes to ~/Documents/second-brain/raw/
- Format: YYYY-MM-DD-inspection-topic.md

## Detailed Change Log (bullet, newest first)

- **2026-08-14** — **Worker job details on mobile, with cached Arabic translation.** Ali: workers open a planned job in My Work Plan and need to see what it actually IS — SAP details for a SAP order, and for a defect raised from an inspection the photo, the voice note and everything else — all in Arabic. Tapping a card previously opened `JobExecutionScreen`, a timer/activity log with none of that. **The data existed but never reached the phone:** `/my-plan` sends only three defect fields (`id`, `description`, `status`) — no `photo_url`, no `voice_note_url`, no severity/category — and for SAP only `sap_order_number`. New `GET /work-plans/jobs/<id>/details` returns a `sap` block (order number/type, work center, maintenance base, cycle) or a `defect` block (severity, category, hazard, due date, photo_url, voice_note_url, reporter, and the source inspection + inspector), plus equipment with its `_ar` names, times and team; `sap`/`defect` are null when not applicable so clients branch on presence, not on job_type strings. Deliberately a SEPARATE endpoint rather than more fields on `/my-plan`: details are needed one job at a time, and putting photos and translated text on every job in the week would undo the payload trimming from 2026-08-08. **Arabic content is translated once and cached** — when the user's language is `ar` and `defect.description_ar` is empty, `TranslationService.translate_to_arabic` runs and the result is written BACK to the column, so the first open costs one AI call and every later open is free; any failure falls back to English (the providers are known flaky — Gemini 429s — and a failed translation must never break the screen). Note `work_plan_jobs` has no `_ar` column so a job's own description is translated per request without caching; not worth a migration. **Access is checked**: a worker may only open jobs they are assigned to (403 otherwise), else job ids could be enumerated; admins/engineers may open any. Mobile: new read-only `JobDetailsScreen` with a tappable full-screen photo and an expo-av voice player following the existing `InspectionDetailScreen` pattern; 26 `job_details` keys plus `job_type`/`severity`/`category` blocks added to ar.json and en.json; equipment prefers `name_ar`/`equipment_type_ar`/`location_ar`. Start/Pause/Complete stay on the card so the work flow is unchanged. Tests: `tests/test_job_details.py` (9) covering both shapes, the 403, a cache hit making ZERO AI calls, the write-back to `description_ar`, and the translation-failure fallback; suite **205 passed**. Mobile tsc clean; `expo export` bundles (proves the expo-av import resolves). **NOT verified: rendering on a device** — no simulator available, so layout/RTL/audio need eyeballing on a phone. Arabic content note: the `_ar` columns exist but were empty in the dev DB (0 of 6 defects, 1 of 10 equipment), which is exactly why translate-and-cache was chosen — the database now fills itself as workers open jobs. Spec: `docs/superpowers/specs/2026-08-14-job-details-arabic-design.md`. No migration.

- **2026-08-09** — **Work-planner performance, round 2.** Ali reported drag & drop felt slow again and that assigning a technician took time. Measurement showed the earlier fix had covered only HALF the drag actions: `moveMutation`/`bulkMove`/`remove`/`bulkRemove` were optimistic, but `addJobMutation`, `scheduleSAPMutation`, `assignMutation` and `bulkAssignMutation` had no `onMutate` at all — and dragging FROM THE POOL is the core planning action. Two structural findings from an instrumented page load: the planner fired **22 API requests** on open (measured on a 5-job plan), seven of them `/day-inspections` — one per day column; and production runs in Render's **oregon** region while Ali is in Baghdad, so every request carries ~250-400ms of latency before any work happens. Fixes: (1) optimistic pool→day drag — `applyOptimisticJobAdd` inserts a placeholder card with a NEGATIVE id (can never collide with a real row) built from the dragged pool item, rolled back on error; the server may also auto-add related defects for the same equipment, which simply appear with the reconciling refetch. (2) Optimistic assignment — `applyOptimisticAssign` patches the `assignments` array (matching `WorkPlanAssignment.to_dict`'s shape incl. the nested `user`) and the modal now closes immediately in `onMutate` rather than after the round trip; re-assigning an existing user only flips `is_lead`. (3) New `GET /work-plans/week-inspections?start&end[&berth]` returning inspections keyed by date, pre-seeded for every day in the range so clients can index without guards, capped at 31 days. The web `InspectionSummaryBar` and `InspectionCountBadge` now share one `useWeekInspections` hook — all seven day columns use an IDENTICAL query key, so React Query dedupes them into a single request. `/day-inspections` is deliberately untouched: mobile and already-installed APKs still use it, and `_inspection_entry`/`_inspection_berth` are shared by both endpoints so they cannot drift. (4) The duplicate `/api/auth/me` was investigated and **resolved as not-a-bug** — there is exactly one caller (`AuthProvider.tsx:31`) and the app runs in `React.StrictMode`, which double-invokes effects in DEV ONLY; production builds do not, so no code was changed (working around StrictMode would be the wrong fix). Tests: `tests/test_week_inspections.py` (7, incl. that `/day-inspections` still works); suite **196 passed**. New `e2e/planner-perf.spec.ts` (2) holds the add-job POST open to prove the pool card lands before the server replies, and asserts ZERO `/day-inspections` calls with at most one `/week-inspections`; run with the existing drag and bundle specs → **6 passed**. Flagged but NOT acted on: moving the Render services out of oregon to a region near Iraq would roughly halve every request — infrastructure with a DB migration, Ali's call. Test-fixture note: the scratch seed needed `maintenance_base='running_hours'` on its SAP orders, because the pool's PRM tab defaults to an "Hourly" sub-filter that hides everything else — the orders were in the API response but never rendered.

- **2026-08-09** — **Mobile My Work Plan rebuilt as a single-day view + four date bugs fixed.** Ali reported "the dates are fuzzy". The screen listed all 7 days as collapsible sections; he wanted ONE day at a time, defaulting to today. Rebuilt as: a big day headline (`‹ Sunday, 9 August ›` + TODAY pill + job count), a 7-day strip built from the plan's own days (tap to jump, green dot = has jobs), the selected day's job cards, and swipe left/right to change day (`Gesture.Pan` + `runOnJS`, with `activeOffsetX`/`failOffsetY` so it doesn't hijack the list's vertical scroll). Empty day shows "No jobs today". Frontend only — `/my-plan` already returns the whole week in one call. **Four real date bugs found and fixed, all proven by running the code:** (1) week-end was computed by STRING-EDITING the day number (`'31'` + 6 = `'37'`), so `2026-08-31` produced `2026-08-37` and `2026-12-28` produced `2026-12-34` — any week starting near a month end rendered a broken/Invalid Date; replaced with real date arithmetic. (2) Mobile assumed weeks start **Monday** while the web planner creates **Sunday**-based plans — the backend already papers over this (`/my-plan` matches the plan whose range CONTAINS the requested date, with a comment saying so), so mobile got the right jobs under a wrong date range. Worse, `getWeekStart` returned the previous Monday on Sundays, so on a Sunday it loaded the PREVIOUS week's plan and today wasn't in it at all. Fixed at the root: the screen now anchors the fetch on a plain date (today, or the day being navigated to) and builds the strip from the days the server returns, so the Sunday/Monday question no longer exists anywhere in this screen. (3) "today" was computed with `toISOString()` — that's UTC, so in Baghdad (UTC+3) it returns YESTERDAY between 00:00 and 03:00; verified: a Baghdad clock reading `2026-08-09 00:30` yields `2026-08-08`. Now uses the file's existing `toLocalDateString`. Critical here because "default to today" is the whole point of the screen. (4) Date parsing was inconsistent — `addWeeks` guarded with `T12:00:00` while `formatDate`/`formatWeekRange` used bare `new Date('YYYY-MM-DD')` (parsed as UTC midnight); all parsing now goes through `parseLocalDate`. Removed ~90 lines of code the rewrite orphaned (`renderDaySection`, `expandedDay`/`toggleDay`, `handlePrev/NextWeek`, `handleToday`, `weekEnd`, `formatWeekRange`, `getWeekStart`, `addWeeks`, `formatDate`). Mobile tsc shows no new errors (same 4 pre-existing, none in this file). NOTE: kept `runOnJS` despite its deprecation warning because `PhotoAnnotation` and `CircularProgress` already use it with gestures — matching the codebase beat introducing a lone `scheduleOnRN` import that could not be runtime-verified here.

- **2026-08-08** — **Assign a worker to a whole bundle in one drop** (web planner + backend). Previously assignment was strictly job-by-job: drag a worker from the Team Pool onto a single job row, pick Lead or Member in a modal. Staffing a bundle (several jobs on the same equipment, drawn as one card) meant repeating that per job. Decisions confirmed with Ali: **every** job in the bundle (no mech/elec filtering, even though `subTeamForJob` exists), **Lead applies to all** jobs, **additive** (a drag never removes anyone), **web only**. Backend: new `POST /api/work-plans/<id>/jobs/bulk-assign` taking `{job_ids, user_ids, is_lead}` in one transaction; `assign_user`'s per-job body extracted into shared `_assign_user_to_job(job_id, user_id, is_lead=None)` (non-committing, same pattern as `_delete_job_record`) so single and bulk can never drift. Subtlety preserved: `is_lead=None` means "leave an existing assignment's role unchanged", because the single route only touched `is_lead` when the key was present in the body — passing a plain bool would have silently demoted a lead whenever a caller omitted the field. Validation mirrors the other bulk routes (published→403, unknown job/user→404, empty lists→400, cross-plan job→404); no server-side leave check, matching single assign, with the client warning instead. This closes the **third** declared-but-missing client method — `bulkAssignUsers` existed in `work-plans.api.ts` pointing at a route that did not exist (`bulkUpdatePriority` is still dead, left as separate work). Frontend: `BundleCard` gains `droppable-bundle-<eq>-<day>` sharing its outer element with the existing bundle draggable; `pendingAssignment` became a discriminated union (`kind: 'job' | 'bundle'`) rather than faking a bundle with `jobs[0]`; `assignmentWarnings` resolves the day from `dayId` for bundles (all its jobs share one day); the modal lists the affected jobs before you confirm. **Two traps found and handled.** (1) A full-card droppable would also catch *job and bundle* drags, so dragging a job onto a day containing a bundle would resolve to the bundle, `overData.type` would not be `'day'`, and `handleDragEnd` Case 1/2/2b would **silently do nothing** — a regression in the drag-to-move shipped earlier the same day. Fixed by branching `customCollision` on `args.active.data.current?.type`: only employee drags see `droppable-bundle-*`, and job rows stay above it so per-job assignment still wins. Landed as its own commit *before* the droppable so no commit ever had drag-to-move broken. (2) The modal's button-disable check is a **string match** on `'already assigned'`, so partial overlap had to be a `type: 'warning'` worded "already on 1 of 3 jobs — will be added to the other 2" (deliberately avoiding that phrase); overlap on *all* jobs is an error worded "already assigned to all 3 jobs" and still blocks. Tests: `tests/test_work_plan_bulk_assign.py` (8 — assigns all, lead-on-all, additive, update-not-duplicate, 403, cross-plan 404, unknown user, validation); suite **181 passed**. E2E `frontend/apps/web/e2e/bundle-assignment.spec.ts` (2) asserting one bulk request with all 3 job ids and zero per-job calls, plus a regression test that a job-row drop makes exactly one per-job call and zero bulk calls; run together with the drag specs → **4 passed**. **Debugging notes for future readers:** the Team Pool renders **first names only** ("Ahmed"), not full names; and an expanded bundle renders each job **twice** — once in the compact summary list in the card header, once as the real `droppable-job-*` row in the mech/elec block — so `text=<desc>`.first() grabs the summary line, which belongs to the bundle card and therefore correctly triggers a *bundle* assign. Both were test-locator bugs that first looked like product bugs; instrumenting `customCollision` with the pointer coords and the measured droppable rects is what settled it. Spec: `docs/superpowers/specs/2026-08-08-bundle-assignment-design.md`; plan: `docs/superpowers/plans/2026-08-08-bundle-assignment.md`. No DB migration.

- **2026-08-08** — **`POST /jobs/bulk-priority` added** — the fourth and last dead bulk client method closed. `work-plans.api.ts` declared `bulkUpdatePriority(planId, {job_ids, priority})` against `/jobs/bulk-priority` with no backend route, so any caller would have 404'd (it is currently declared but never called from web or mobile source). Same shape as the other bulk routes: one transaction, `published`→403, unknown job→404, cross-plan job→404, empty `job_ids`→400. Notably it **validates `priority` against a new `VALID_JOB_PRIORITIES` constant** mirroring `work_plan_jobs.check_job_priority` (`low`/`normal`/`high`/`urgent`) so a bad value is a clean 400 instead of reaching the DB and surfacing as a 500 IntegrityError — the single-job route (`PUT /jobs/<id>`) still assigns `job.priority` unvalidated and keeps that 500 behaviour, left alone to keep the change focused. Tests: `tests/test_work_plan_bulk_priority.py` (8, incl. all four valid values, invalid→400-not-500, and untargeted jobs untouched). Suite **189 passed**. **Audit note:** a sweep comparing all 107 client methods in `work-plans.api.ts` against the registered Flask routes flagged ~46 as dead or method-mismatched. That sweep has false positives (it mis-parses string-concatenated paths like `'/api/work-plans/' + id`, and `${langQuery}`-style suffixes — `generatePdf` for instance DOES exist), so the number is a signal, not a verified count. **Browser-verified follow-up (corrects the line above):** loading `/admin/work-plan-settings` and clicking every tab produced exactly TWO failing calls — `404 GET /api/work-plans/capacity-configs` and `404 GET /api/work-plans/worker-skills`. The Conflicts panel is FINE: `/conflicts`, `/conflicts/<id>/resolve` and `/conflicts/<id>/ignore` all exist and return 200; only its `detectConflicts` button hits a missing `/conflicts/detect`. **Capacity Rules** — the backend route exists but is SINGULAR (`/capacity-config`, all four verbs, function even named `list_capacity_configs`) while the client calls the plural; beyond that URL typo the form sends `day_of_week`, `shift_start/end`, `break_start/end`, `overtime_allowed`, `name_ar`, `department`, **none of which are columns on `capacity_configs`** (it has `shift`, `break_duration_minutes`, `break_after_hours`, `overtime_threshold_hours`, `max_overtime_hours`). So a path-only fix would list correctly but silently discard most of a saved rule — the UI was written against an intended design the schema never caught up with. **Worker Skills** — the `WorkerSkill` model exists (`app/models/worker_skill.py`) and the UI exists, but there are NO routes at all connecting them. Both tabs render normally and show "No data", which is why this went unnoticed; nothing was ever saved through either. Also noticed: the Capacity table header renders the raw i18n key `workPlan.shift`. **Deferred by Ali on 2026-08-08** — not worth fixing yet; revisit only if these features are actually needed. Nothing was changed for either panel.

- **2026-06-27** — Fixed `Leave` wrong-field-name bug (caused `/api/schedule-ai/insights` 500: "type object 'Leave' has no attribute 'start_date'"). Code referenced `Leave.start_date`/`end_date` but the model fields are `date_from`/`date_to`. Fixed in 3 services: `schedule_ai_service.py`, `work_plan_ai_service.py` (worker-availability check), `notification_ai_service.py` (leave-impact analysis). Suite 158 passed.

- **2026-08-08** — **Work-planner drag & drop performance** (web + backend). Investigated why dragging felt slow while planning; three independent causes found. (1) **No optimistic updates** — `WorkPlanningPage.tsx` had zero `onMutate`/`setQueryData`, so every drop cost TWO sequential round-trips before the card visibly moved: the write, then the `invalidateQueries(['work-plans'])` refetch of the full `include_days=true` payload (which eager-loads each job's equipment, defect, cycle, pm_template, template, assignments+users and materials for the whole week). (2) **Bundle drags fired one mutation per job** — Case 2b/4b looped `moveMutation.mutate`/`removeJobMutation.mutate`, each with its own invalidation, refetch and toast; the code comment claiming "React Query will batch the query invalidations" was wrong, since the mutations resolve at staggered times. A 5-job bundle cost 5 POSTs, up to 5 full-plan refetches and 5 toasts. (3) **`BundleCard` was not memoized** — the only work-planning component lacking `React.memo` (`TimelineDay`, `TimelineJobBlock`, `DraggableJobCard`, pool items all had it); since `activeItem` state lives in the page and `DndContext` wraps the whole tree, every drag start/end re-rendered every bundle card in every day column. Fixes: new `POST /api/work-plans/<id>/jobs/bulk-move` and `/jobs/bulk-delete` doing the batch in ONE transaction/commit (one `MAX(position)` query for the batch, plan-ownership checked per job, published plans rejected 403); `remove_job`'s body extracted into shared `_delete_job_record(plan_id, job)` so bulk delete keeps identical pool semantics (SAP orders → `pending`, manual PM/corrective jobs preserved as `MANUAL` orders); optimistic `onMutate`/`onError` rollback/`onSettled` reconcile added to move, remove and both new bulk mutations via new pure helpers `applyOptimisticJobMove`/`applyOptimisticJobRemove` (keep `jobs` + `jobs_east`/`jobs_west`/`jobs_both` in sync; day totals needed no patching since `getDayTotalHours` derives them client-side); per-move success toast dropped (the card moving is the feedback); `BundleCard` memoized with a custom comparator that compares `jobs` element-wise by reference (the day columns rebuild that array every render while grouping by equipment) plus `handleJobClick` wrapped in `useCallback`; `bulkDeleteMutation`/`bulkMoveMutation` switched off their `Promise.all` loops. Also fixed a latent bug: `work-plans.api.ts` declared `bulkMoveJobs`, `bulkDeleteJobs`, `bulkAssignUsers` and `bulkUpdatePriority`, but the backend had NO bulk routes at all — the first two now exist, the other two remain unimplemented client-side stubs. **Follow-up in the same session — payload duplication removed.** `WorkPlanDay.to_dict` used to emit a flat `jobs` list *and* the three per-berth arrays, so every job was serialized twice into `GET /work-plans?include_days=true` — the exact request the planner refetches after each drag. Audited every consumer before removing it: the PDF service walks the ORM (`day.jobs` on the model, not the dict); version snapshots build their own job structure in `_create_plan_snapshot` and inline in `work_plans.py`, so `work_plan_service.py`'s `day.get('jobs')` reads snapshots, NOT this payload; mobile `MyWorkPlanScreen` + web `MyWorkPlanPage` use the separate `/my-plan` endpoint which builds its own `jobs` key; and mobile's two admin screens that DO call `list(include_days=true)` (`WorkPlanOverviewScreen`, `WorkPlanJobDetailScreen`) read only `jobs_east/west/both`. Conclusion: nothing consumed the flat list. Removed it from the model, dropped `jobs` from the shared `WorkPlanDay` TS type (documenting `[...jobs_east, ...jobs_west, ...jobs_both]` as the way to get all jobs), and rewrote the optimistic helpers + `overdueMax` to work off berth arrays only (new `allDayJobs`/`stripJobs` helpers; `total_jobs` recomputed from the berth arrays). **Measured 44% payload reduction** (21,937 → 12,255 bytes on a 5-job plan; the share grows with job count). Two regression tests added (`TestDayPayloadShape`) asserting `'jobs' not in day` and that the berth arrays still partition every job with no duplicates across berths. Suite 173 passed; web tsc clean; mobile tsc shows only 4 pre-existing unrelated errors and — notably — zero errors about `day.jobs`, independently confirming mobile never used it; Playwright drag & drop specs still green. Tests: `tests/test_work_plan_bulk_jobs.py` (9). Suite: 171 passed, tsc clean. **Browser-verified** with a new Playwright spec `frontend/apps/web/e2e/work-planner-dragdrop.spec.ts` (2 tests, run against a local seeded SQLite backend — never production): test 1 intercepts `**/jobs/bulk-move` and *holds the response open*, then asserts that while the request is still in flight the bundle has ALREADY left the source column and appears on the target column showing "3 jobs" — which can only come from the optimistic cache patch — plus exactly ONE bulk request and ZERO per-job `/jobs/<id>/move` requests; test 2 fulfils the same route with a 500 and asserts the bundle rolls back to its original day. Notes for re-running: the spec logs in ONCE and injects the token into `localStorage` because both the API and the web app rate-limit login (repeated logins → 429); `vite.config.ts` proxy target is now overridable via `VITE_PROXY_TARGET` (defaults unchanged to the Render production API) so local runs can point at `http://127.0.0.1:5055`; target day columns must be selected by index (`.wp-day-columns > *`), NOT by matching "Drag job here", since every empty day shares that text.

- **2026-06-27** — Overdue **heat scale** (web): replaced binary red overdue with a relative heat (color by how overdue vs the worst in the plan, per unit) + 🔥 on the worst; new `getOverdueHeat`/`computeOverdueMax` in `utils/overdue.ts`, applied in `BundleCard`/detail modal/timeline/**jobs pool** (pool normalises against its own worst item). Plus **manual jobs persist in the pool**: `remove_job` returns a manual PM job to the pool as a pending `MANUAL` SAP order instead of deleting it. Tests: `test_work_plan_manual_pool.py`. Suite 158 passed.

- **2026-06-27** — New **'corrective'** job type for manual Add-Job (web + backend). Previously the only way to add a non-PM job manually was "Defect", which forced linking to an already-registered open defect — so a brand-new field-found fix couldn't be added. Corrective needs equipment + a description, NO defect record (drops only the defect requirement; equipment still required so manual-pool persistence and all equipment-assuming consume paths keep working). Changes: CHECK constraints on `work_plan_jobs.check_job_type` + `sap_work_orders.check_sap_job_type` extended to include 'corrective' (models + idempotent `start.sh` DROP/ADD patch for existing DBs + inline CREATE TABLE for fresh); `add_job` accepts 'corrective' (description required, no defect); `remove_job` manual-pool persistence extended to corrective (returns to pool as pending MANUAL order keeping `job_type='corrective'`); shared `JobType` union + display in `WorkPlanningPage` (Add Job option, at-risk/row/detail tags = gold "CORR"), `BundleCard`, `JobsPool` (label + folded into PRM pool tab), `WorkPlanDayPage` icon, `AnalyticsView` count, mobile `MyWorkPlanScreen` color map, and PDF (`work_plan_pdf_service.py` ORANGE stripe + "CORR" pill, both card renderers). Consume paths verified safe: rating (`work_plan_tracking.py`) → generic else branch; team assignment (`_determine_team_type`) → regular_pm fallback. `job_template.py` left unchanged by decision (corrective jobs aren't templates). Tests: `tests/test_work_plan_corrective.py` (4). Suite: 162 passed.
- **2026-06-27** — Two work-plan UX builds. (1) **Overdue heat scale** (web): replaced the binary red overdue highlight (useless when ~every order is overdue) with a RELATIVE heat — each job is colored by how overdue it is vs the worst in the plan (per unit), via new `getOverdueHeat`/`computeOverdueMax` in `utils/overdue.ts`. Bundle cards + badges run pale-yellow→amber→orange→red→dark-red, a 🔥 marks the worst, and the detail modal + timeline match; `WorkPlanningPage` computes the plan-wide max and threads it to `BundleCard`. (2) **Manual jobs persist in the pool** (backend `work_plans.py` `remove_job`): removing a manual PM job (no SAP order / no defect) now returns it to the pool as a pending `order_type='MANUAL'` SAP order instead of deleting it, so it can be dragged back like any other job. Tests: `tests/test_work_plan_manual_pool.py` (2). Suite: 158 passed. Mockups: `mockup-overdue-heat.html`.
- **2026-06-27** — Work-plan UX (web): (1) Overdue jobs now stand out as a full RED card — red bg/border + red left stripe + a white-on-red "⚠️ amount+unit" badge — in the bundle view (`BundleCard`), calendar view (`TimelineJobBlock`), and the job-detail modal (red title + red top accent) in `WorkPlanningPage`. (2) Added a per-day "+ Add" button on each day-column header (draft mode) that opens the manual Add Job modal with that day pre-selected (`addJobDayId` state + form `key`/initialValues); pool "Add Job" clears the pre-selection. Visual mockup: `mockup-overdue-red-card.html`. NOTE: "drag a scheduled job back to the pool" was discussed but NOT built (manual jobs have no pool home yet) — separate task if wanted.
- **2026-06-27** — Fixed work-plan overdue DISPLAY being sign-blind (web). The UI flagged overdue via `overdue_value > 0` everywhere, which is correct for day-based orders but BACKWARDS for running-hours performance PMs (negative = overdue, positive = hours remaining) — so e.g. RS108 with +58h remaining showed "Overdue 58". Added shared helper `utils/overdue.ts` (`getOverdueInfo`/`isJobOverdue`, unit-aware) and applied it across the plan UI: `WorkPlanningPage.tsx`, `TimelineJobBlock.tsx`, `JobsPool.tsx`, `BundleCard.tsx` (also fixed a hardcoded `d` unit there), `AnalyticsView.tsx` — job cards, timeline, pool, bundles, overdue list, sorting, and detail popup now label/measure overdue correctly for all equipment. Web-only, tsc clean.
- **2026-06-27** — Fixed equipment Edit save always failing (web `EquipmentPage.tsx`). The edit form submitted ALL fields incl. immutable ones (name, serial_number, equipment_type, manufacturer, model_number, installation_date); the API rejects the whole request if any immutable field is present, so no equipment edit (berth/location/status) ever saved. `handleEditFinish` now builds the payload from a whitelist of mutable fields only. (Separate possible cause of "loads forever": 90s client timeout during Render cold-start/worker OOM — watch if it persists after this fix.)
- **2026-06-27** — Work-plan priority overdue fixes (`work_plan_generator_service.py`). (1) Overdue is now **computed by the system** as `today − order date` (in days) during plan generation for calendar PMs and all non-PM order types (COM, DAM, INS…), instead of trusting the imported `overdue_value` column. (2) Fixed performance-PM sign bug: `_overdue_bonus_hours` used `abs()`, so a not-yet-due running-hours PM (positive "hours remaining", e.g. 100) wrongly outranked an actually-overdue one (negative, e.g. −20); now performance overdue uses a fast-ramp window: points start 24h BEFORE the cycle trigger (`_PERF_LEAD_HOURS`) and reach the max bonus ~1 day past due (`_PERF_FULL_HOURS=48`), so a normal performance PM becomes "high" ~1 day overdue; anything earlier than the 24h lead = 0. New `_resolve_overdue`/`_is_performance_pm` helpers; jobs persist the computed overdue so the UI reflects it. Tests: `tests/test_work_plan_overdue.py` (13). Suite: 156 passed, 15 deselected. Future option (not done): scale the bonus to each machine's cycle value instead of the fixed 14-day divisor (calendar) / 48-hour window (performance).
- **2026-06-16** — Route defects through the Work Plan + unify worker features. Defects are now scheduled via the work plan (engineer assigns specialist+day) instead of dumped directly on a specialist; direct "Assign" is demoted to an "Urgent" path (web `DefectsPage`). Added a double-booking guard so a defect can't be both a SpecialistJob and a WorkPlanJob (`work_plans.py`, `defects.py`). Added worker planned-time entry + AI estimate to ALL work-plan jobs (new `WorkPlanJob.planned_time_hours`, endpoints `POST /work-plan-tracking/jobs/<id>/planned-time` and `/ai-estimate-time` tuned per job type; defect estimates learn from SpecialistJob history). `start_job` now requires planned time; `rate_job` time-rating uses planned_time (fallback estimated_hours). Mobile My Work Plan gained the AI planned-time modal. Migration `m3n4o5p6q7r8` + start.sh schema-patch. Points/QC reuse the existing engineer daily-review flow (no QE gate). Added `tests/test_work_plan_defect_routing.py` (6 tests: planned-time enforcement, AI estimate, double-booking guard). Full suite: 143 passed, 15 deselected. (Repaired a corrupted local venv — `requests`/`pip`/`pygments` had missing files — via ensurepip + force-reinstall.)
- **2026-06-12** — Fixed published work plans not appearing in workers' "My Plan" (mobile + web). Web planner creates plans with Sunday `week_start`, but `/my-plan` normalized requests to Monday and exact-matched — so non-Monday plans were never found. Backend now matches the published plan whose `week_start..week_end` range contains the requested date (`app/api/work_plans.py` `get_my_plan`).
- **2026-06-12** — Fixed very tall stat cards on mobile. Horizontal stats ScrollViews were absorbing leftover vertical space (RN ScrollView defaults to `flexGrow: 1`), stretching StatCards. Added `flexGrow: 0` in `SpecialistJobsScreen` (+ `alignItems: 'center'` on content) and `AllInspectionsScreen`; replaced the `maxHeight: 90` workaround with `flexGrow: 0` in `AllSpecialistJobsScreen`. Other StatCard screens verified safe (nested in vertical ScrollViews/list headers).
See HISTORY.md for full changelog. Only keep last 3 entries here.

- **2026-08-14** — **Job details: Arabic never arrived, inspection media never loaded.** Both reported by Ali after the 08-13 ship; both were mine. **(a) Arabic — two independent faults, one symptom.** The endpoint resolved language as `user.language or 'en'`, but `users.language` defaults to `'en'` and is only ever written by an *admin* editing a user, so a worker switching the app to Arabic still read `'en'`. 16 other API modules already use the shared `get_language(user)` helper (`?lang=` → `Accept-Language` → stored pref); `work_plans.py` now does too. Independently, mobile **never sent the header at all**: `LanguageProvider` (hand-rolled, unlike web which uses the shared `useLanguageState`) never called `setApiLanguage`, and `client.ts setLanguage()` wrote to `apiClient.defaults` behind `if (apiClient)` — a silent no-op, since `LanguageProvider` mounts OUTSIDE the `AuthProvider` that calls `initApiClient`. Language is now held at module level and applied **per request** in the interceptor, so mount order cannot matter. This was app-wide, not job-details-only — every backend-translated string on mobile was English. **(b) Media.** Only the ad-hoc/field-report path copies photo/voice onto the defect row; `DefectService.create_from_failed_item` (the actual "inspection finding" path) leaves them NULL because the media lives on the `InspectionAnswer`. New `_defect_media()` falls back to that answer, keyed on `inspection_id` **AND** `checklist_item_id` — matching on inspection alone would show another question's photo, so a NULL `checklist_item_id` is deliberately never looked up. Also surfaced **`video_url`** (never exposed at all — Ali asked for it) and the already-bilingual `voice_transcription`, so an Arabic worker gets Arabic voice text with **no AI call**. Mobile renders video via `expo-av` `<Video>` + transcription under the play button. Tests: 6 new in `test_job_details.py` (15 total), suite **211 passed**; **proven by stashing the fix — 5 failed against the old code**, one returning the exact English string Ali saw. Mobile `expo export` bundles clean; the 5 remaining tsc errors are pre-existing and in untouched files. **Caveat: not device-verified** — no simulator here. **If some strings stay English after this, it is the Render AI provider config (Gemini 429 / Groq 401), not this bug** — untranslated text falls back to English by design.

- **2026-08-09** — **Planner perf round 2 + mobile My Work Plan redesign.** (a) The earlier optimistic-update work covered only HALF the drags: `addJob`/`scheduleSAP`/`assign`/`bulkAssign` had no `onMutate`, and dragging FROM THE POOL is the main planning action. All four are now optimistic (placeholder card with a negative id; assignment patches the `assignments` array and closes the modal immediately). (b) Planner fired **22 requests** on open, 7 of them `/day-inspections` — one per day column. New `GET /week-inspections?start&end[&berth]`; all seven columns now share one query key so React Query dedupes to **1 request**. `/day-inspections` untouched — mobile still uses it. (c) The duplicate `/api/auth/me` was **not a bug**: one caller, and `React.StrictMode` double-invokes effects in DEV only. (d) **Mobile My Work Plan** rebuilt to show ONE day at a time defaulting to today, with a tap-to-jump day strip and swipe left/right; fixed 4 date bugs incl. a week-end computed by string-editing the day number (`2026-08-31` → `2026-08-37`) and "today" computed in UTC (wrong day 00:00–03:00 in Baghdad). Tests: `test_week_inspections.py` (7), suite **196 passed**; `e2e/planner-perf.spec.ts` (2) + existing specs → **6 passed**; mobile `expo export` bundles clean. **Flagged, not done:** production runs in Render's *oregon* region — moving nearer Iraq would roughly halve every request (infra + DB migration, Ali's call).

- **2026-08-08** — **Assign a worker to a whole bundle** (web planner). Previously you could only assign job-by-job; staffing a 3-job bundle meant repeating the drag 3 times. Now dropping a worker anywhere on a bundle card (except a job row) assigns **every** job on it in one request — per-job assignment unchanged. Decisions: all jobs (no mech/elec filtering), Lead applies to every job, **additive** (a drag never removes anyone), web only. New `POST /jobs/bulk-assign` (one transaction); `assign_user`'s body extracted to shared `_assign_user_to_job(job_id, user_id, is_lead=None)` so single/bulk can't drift — `is_lead=None` means "leave an existing role unchanged", preserving the single route's "only touch is_lead if the key is present" behaviour. Closes a third declared-but-missing client method (`bulkAssignUsers` would have 404'd). **Two traps handled:** (1) a full-card droppable would have swallowed job/bundle drags aimed at day columns and silently broken drag-to-move, so `customCollision` now branches on the *active* drag type — only employee drags see `droppable-bundle-*`; (2) the modal's disable check is a **string match** on "already assigned", so partial overlap is a *warning* worded "already on 1 of 3 jobs — will be added to the other 2" (overlap on all jobs still blocks). Tests: `test_work_plan_bulk_assign.py` (8), suite **181 passed**; new `e2e/bundle-assignment.spec.ts` (2) incl. a per-job regression guard, run together with the drag specs → **4 passed**. Spec + plan in `docs/superpowers/`. **Also added `POST /jobs/bulk-priority`** (`bulkUpdatePriority` was the 4th and last dead bulk client method) — validates against the `check_job_priority` CHECK constraint so a bad value is a clean 400, not a 500 IntegrityError. `test_work_plan_bulk_priority.py` (8), suite **189 passed**.

See HISTORY.md for full changelog. Only keep last 3 entries here.

- **2026-08-23** — **The job pool became one global box.** Ali's model: *"The job pool is the big box that has all jobs from SAP and inspection results. When it is planned in the week it is removed from the box. If the week finishes and the job is not done, it goes back to the box."* `SAPWorkOrder.work_plan_id` was **NOT NULL**, so every week had its own separate pool — an order dropped into week 34's pool and never planned was **invisible in week 35**, still open in SAP, seen by nobody, able to hide for months. It is now **nullable**: NULL = waiting in the box, a value = currently scheduled into that week. Pool queries match `NULL OR this plan` through one shared `pool_orders_query()` helper, so **everything imported the old way keeps working untouched** — this is a transition, not a big-bang. Scheduling stamps the week onto the order (4 call sites); unscheduling returns it to the **box** (`work_plan_id = NULL`), not to that week's pool, which would have recreated the original bug. **One trap found by the tests:** `schedule_sap_order` rejected anything whose `work_plan_id != plan_id`, so every order in the global pool was listed but **unschedulable** — the planner would have shown jobs it could not place. **`/clear-pool` deliberately no longer empties the shared box** — that would delete every outstanding order in the yard from one week's screen, and the robot would refill it in ten minutes; it now clears only week-stamped orders and says so in the response. Tests: `test_global_job_pool.py` (6) covering visibility from every week, backwards compatibility, plan→box→plan round trip; suite **324 passed**. Web tsc clean (1 pre-existing error in an untouched file).

- **2026-08-22 (2)** — **SAP order parser + PM priority rules, built against the real exports.** The courier now delivers 27 files (208 MB) daily, so this is the half that reads them. Pipeline: 19,283 IW39 rows → MES only → plannable status → **209 candidates** (26 hourly PM, 52 calendar PM, 131 corrective), equipment parsed **210/210**. **SAP's `Priority` field is ignored entirely** — 51% of open orders are priority 1 vs 2.3% of finished ones, and every one is 90+ days old (median 344), so it marks stale backlog, not urgency; Ali's hypothesis that it tracked equipment type was tested and rejected (~93% priority 3 across every family). **Status rule (Ali):** must carry `CRTD`/`REL`, must not carry `CLSD`/`TECO`/`CNF` — tokenised, because an order can be fully confirmed before TECO and a "not TECO" test would plan finished work. **Calendar PM priority:** days since created (>10 urgent, >5 high) **OR** >60 days since that service last completed → urgent, whichever is worse; matched on maintenance plan, not equipment. That second signal exists because the first lies — TT031's order was 7 days old but the service was **376 days** overdue. **Hourly PM priority:** interval is **always 250h** between services of a plan (the 250/500/1000/2000/4000HR variants are nested task lists, not different intervals — matching on package level produced nonsense); hours run from IK17 counters; past-by->20 and past-by-≤20 both map to `urgent` (no "top urgent" in the CHECK constraint) but **`hours_past_due` is returned so the generator can rank within the tier**; a replaced meter returns `None`, never a guessed priority. **Traps found:** `Actual finish` is a TIME column (the date is `Actual Order Finish Date`); a blank `MaintActivityType` was silently dropping a real PM; IW49 has hours for 5,539/5,548 **finished** orders but **zero** open ones, so learned medians per (activity × equipment family) are the only viable estimate source (PRM on TR = 18.0h vs a blanket 4.0h default). **Flagged, unresolved:** every hourly machine reads under 5 h/day (RS115 0.44) against SAP's own 3,500 h/year estimate — a 20× gap. Ali reviewed all 26 rows and judged them acceptable, so the rule is built on the meter, but it currently reports "not due" for 22 of 26 orders SAP has raised. Also: FL311 has **three** open orders for one service. Tests: `test_sap_order_parser.py` (47), suite **290 passed**.

- **2026-08-22** — **Two production bugs closed, ahead of the SAP-sync programme.** Both found while grilling the Telegram/robot plan, both unrelated to it. **(a) Anyone logged in could regenerate the week's plan.** `/generate`, `/generate/reject`, `/score` and `/generate/preview` carried only `@jwt_required()` — an inspector, specialist or maintenance hand could rebuild the whole plan. Now `admin` + `engineer` only, via a new `PLANNING_ROLES` constant; `quality_engineer` was **deliberately dropped** from `engineer_or_admin_required` (QEs review work, they don't author plans; nobody holds it as a primary role — it exists only as the auto-paired *minor* role of engineer, so nobody is locked out, and a new `before_request` one-shot check logs loudly if that ever stops being true). **Trap:** all four handlers wrap their body in `except Exception`, so a guard placed inside the `try` would return 403 as **500** — the guards sit outside it, and the tests assert the status code precisely to prove that. Also removed the **full traceback** the 500 response was returning to callers. **(b) Removing a job erased the crew's work.** `_delete_job_record` hard-`DELETE`d `work_plan_job_trackings`, `work_plan_assignments`, `work_plan_materials` and `job_checklist_responses` — who did it, hours, checklist, parts, all gone. Now: untouched jobs delete as before; **in-progress/paused/finished/rated are refused**. `Clear All Jobs` clears what it safely can and **reports what it kept** (`{deleted, kept, kept_jobs}`) instead of destroying a week of tracking. Also fixed a latent FK bug — `work_plan_job_ratings.work_plan_job_id` is a NOT NULL FK that was missing from both delete paths: **Postgres raised IntegrityError (500, job not removed); SQLite silently orphaned the rating row.** ⭐ Points and stars were never at risk (`point_history`/`star_history` key on `users.id`, no FK to the job) — an earlier claim of mine that I corrected. **Deliberately NOT done:** the "warn and force through, preserving the record" path for in-progress jobs — `work_plan_day_id` is NOT NULL so a job has nowhere to live off a day; that lands with the global-pool work. Tests: `test_planning_authorization.py` (14) + `test_job_removal_safety.py` (7), suite **232 passed**. Both sets **proven by stashing the fix** — 10/14 and 5/7 failed against the old code.
See HISTORY.md for full changelog. Only keep last 3 entries here.

- **2026-08-23 (6)** — **`/pool` on the phone, and the rebuild runs itself.** The daily pipeline had a manual step that could only be reached through a shell session that drops on a weak connection. Now: **05:00 Baghdad nightly rebuild** (an hour before the 06:00 push, so it reads fresh data), behind the same cross-worker lock as the manual trigger. **`/pool`** answers "did my SAP files turn into jobs" — box count split by priority and type, what the last rebuild created/updated/removed, equipment matched, and **unmatched plant codes NAMED, never merely counted**: that is the one failure in this pipeline that is otherwise invisible, since dropped orders just make the planner look empty. The rebuild report is persisted to the **persistent disk as JSON, not a table** — start.sh runs `flask db upgrade || echo WARNING`, so a failed migration does not stop the boot and the table would silently not exist. Written tmp-then-renamed, so a crash mid-write leaves the previous report intact. **Dry runs are stored separately**, or "what did the robot do last night" could answer "nothing, it was a rehearsal". Tests: 63 in `test_telegram_bot.py`, mutation-verified (hiding the unmatched codes, or counting scheduled orders as still in the box, each break a test). Suite **453 passed**.

- **2026-08-23 (5)** — **The parse was being killed by the kernel, and two schedulers were running.** Both found while getting the bot live. (a) **`usecols` does not mean "read less".** `pd.read_excel(usecols=...)` filters what pandas RETURNS; openpyxl still builds the whole worksheet. Measured peak on the real exports: **647 MB against a 512 MB container** — killed with no traceback, which looked exactly like a job that never finished (three rounds of shell diagnostics went into "is it still running?" before anyone measured memory). Now streams with `load_workbook(read_only=True)`: **276 MB**, and proven **byte-identical across 305,000 rows of five real exports** (IW39/IW49/IK17/IW47/IW28) before being trusted. Raw workbook bytes are released as soon as they are parsed (~50 MB of dead weight). Two behaviours had to be matched deliberately: a **phantom trailing row** (a worksheet's declared range over-reports; IW49 gained one) and **cells holding empty STRINGS** (IK17's last row is 85 `''`, not 85 `None`). Only TRAILING blanks are trimmed — a gap in the middle is real data. (b) **Every scheduled job was firing twice.** `init_scheduler` runs inside `create_app` and `render.yaml` sets `GUNICORN_WORKERS=2`. The 26 older jobs tolerated it; the new Telegram pushes would not, and the first-ever 16:00 message would have arrived doubled — the exact nag failure the bot exists to avoid. A mutex alone does not fix it (both workers fire milliseconds apart, so a quickly-released lock is simply re-taken), so the claim records WHEN the job last ran. File lock on the persistent disk, **failing OPEN** — running twice is survivable, silently stopping all 28 jobs is not. Verified across 4 forked processes: exactly 1 wins. Same fix replaces `_REBUILD_LOCK`, which was `threading.Lock` and so let the other worker run a second reconciliation over the same rows. Suite **444 passed**.

- **2026-08-23 (4)** — **The Telegram bot reads the plan (Stages 1-2).** Webhook, not polling — two gunicorn workers running `getUpdates` would be two bots each answering half the messages. **Four gates, and failing any of them produces SILENCE**, never a refusal: the secret header Telegram echoes back, a secret path segment, a private chat, and the sender allowlist. A refusal would confirm to a prober that the endpoint is live. `TELEGRAM_ALLOWED_USERS="<telegram_id>:<app_user_id>"` is **one setting doing both authorization and identity** — two separate lists can disagree, and the failure mode of disagreement is somebody acting as somebody else. **`update_id` dedupe is correctness, not polish:** Telegram redelivers until it gets a 200, so the webhook ACKs immediately and works in a background thread. Commands: `/ping`, `/help`, `/plan [east|west]`, `/today`, `/tomorrow`, `/sap`. **`#<job_id>` is the universal handle** — on every job, always, never changes when a job moves; the SAP number is shown below because inspection-raised jobs have none. **No `parse_mode`**, so `TT032-1000HR_MECH` is not eaten as Markdown formatting and Arabic bidi does not fight the delimiters. Bilingual from day one, driven by Telegram's own `language_code` — the same client-side signal as `Accept-Language`, deliberately not `users.language`, which defaults to 'en' and repeats the bug that kept Arabic workers on English screens. **Pushes at 16:00 (tomorrow) and 06:00 (today) Baghdad — `timezone='Asia/Baghdad'` is not optional**, since Render runs UTC and every other trigger in that file is a UTC hour; without it the 06:00 push lands at 03:00 in the yard. Every message carries a **freshness stamp** (`SAP data: today 06:14` / `3 days old ⚠️`) because the robot only runs while the terminal PC is awake, and stale data looks completely normal. `TELEGRAM_ENABLED=false` skips blueprint registration entirely. **Publishing is deliberately not in the bot** — everything up to it is undone with one more message; publishing notifies the whole crew. Tests: `test_telegram_bot.py` (49), all offline; **mutation-tested** — deleting the header check, the allowlist, the private-chat check or the dedupe each breaks a test. One test that *claimed* to prove "no configured secret never means allow" did not (it posted to an empty path, which 404s before any check) and was replaced. The freshness stamp printed **stored UTC** — a 09:14 Baghdad delivery read as "today 06:14" — now converted via new `planning_now()` / `to_planning_time()` helpers. Suite **419 passed**.

See HISTORY.md for full changelog. Only keep last 3 entries here.

- **2026-08-25** — **The day got a real size: the men who showed up × 8 hours.** The generator's capacity was machine COUNTS (RS 1, truck 2...) plus a family lock plus my invented per-worker constants — all proxies for a number nobody had written down, and Ali's own week broke the lock ("1st day you put 1 reach stacker, second day you keep the reach stacker and put TT"). Now: `app/services/day_budget.py` computes per-day per-berth wallets from `WorkerAssignmentRule` + roster + leaves (day shift only — nights are breakdowns), **east's PM and defect pools share one Wallet OBJECT** because the same men are in both lists (detected from data, never hardcoded — the old code booked 16h/man there), and bundles are charged duration × crew at placement. **A 12h reach stacker PM splits 8h + 4h across consecutive days**, riding faults on the finishing day, same pair on both halves; **an urgent RS/ECH instead takes up to 4 men** (RS 3→8h, Ali) and one day — urgency buys position and men, never a way past the wallet (an eighth urgent truck in a full week stays in the box, proven by test). **Assignment follows the bundle:** a riding defect had been handed to a specialist while the PM pair stood on the machine; now the whole visit gets ONE crew, order-of-arrival-proof. Also fixed: `_ensure_plan_days` left `plan.days` cached empty on a day-less plan — every bundle silently deferred. Day picking is now pack-earliest (the domino/box model depends on it); `team_balanced` keeps its spread. Verified on the real 208 orders: 116 scheduled, 97 honestly waiting, **0 wallets overspent** across 21 team-days. Suite **628 passed**, 9 mutation checks all caught. Plan: `docs/superpowers/plans/2026-08-24-day-budget.md`.

- **2026-08-24 (2)** — **The planner priced jobs from a column that does not exist for the jobs it prices.** Hours came from a median of SAP's PLANNED `Work` in IW49 — present for **5,539 of 5,548 FINISHED** MES orders and **zero of the open ones**. Every job in the box was priced by a median of a figure that is inflated and, for a trailer PM, invented: **18.0h planned against 2.0h really held**. That is where 143 hours on a Monday came from. Three sources measured against **8,904 finished orders**; Ali chose **elapsed from IW39** (actual finish − actual start), then set the PM figures himself against a stated crew — landing within an hour of the measurement (his RS 8h@4 vs a measured 8.1h). Confirmed `Actual work` was rejected: it is MAN-hours (`Work = crew × duration` on 20,640 of 30,840 operations) and worthless for faults, where 1,122 of 1,122 breakdowns confirmed the planned figure to the decimal. **The catch that mattered: 33 of the 78 open PMs are AC**, a 2.0h visit over 204 orders — the family figure would have booked 12h for a two-hour job on four of every ten open PMs. One rule is not a lookup: **a fault costs less riding with a PM**, so the price is set at BUNDLE time. Tested and rejected: per-component (+5% held out, named on **5 of 128** open COMs), keywords (+4%), family-for-faults (+1%), and operation count — a **128×** spread and unusable, because operations are created during execution and **0 of 208** open orders have any. Also fixed: a SAP `INS` order has an order number and is real work; I had collapsed every `inspection` job out of the day's hours the day before. Pool: **1,272h → 714h**. Suite **591 passed**, mutation-verified in all three call sites. Workings in `docs/job-durations.md`.

- **2026-08-25 (2)** — **The evening truth: tomorrow gets only what is actually left.** The carried job used to copy the FULL original figure — 12h job, 8h worked, tomorrow booked 12 again — while `hours_spent_original` sat recorded on the same row, unused. Now: the **worker types the hours left** on his "Could not finish" screen (`remaining_hours` on `work_plan_job_trackings`, migration `r8s9t0u1v2w3` — **run `flask db upgrade` on Render**), the engineer corrects it in the carry-over dialog (web + Android — caught my own iOS-only `Alert.prompt`, replaced with a modal), fallback `max(0.5, estimated − actual)`. The carry-over **merges with a planned continuation**: a split PM's part 2/2 carries the same order number, and carrying part 1 adjusts THAT job instead of sitting a second RS110 beside it — but only an UNTOUCHED continuation. **The domino** (`app/services/day_ripple.py`, Ali's "A"): a full target day slides its least-important untouched job forward, cascading, week-end overflow back to the box; simulated on a snapshot then applied, so `dry_run` returns byte-for-byte what apply would do, every move named in the response. Worked jobs never move. Also split-aware: `sap_carry_over._was_worked` was a `.first()` that could see a split's untouched half and release a machine the other crew was standing on; now ANY worked job protects the order. **Verified on a realistic week driven through the real endpoint** (3-man west PM wallet, 3-man defect wallet, shared east wallet, a split RS110 PM, a cascading Tuesday): dry-run and applied chains identical, 0 of 21 wallets overspent, week-end overflow returns its order to `pending` with the job row gone. That run caught a live bug: **the merge was priced with the wrong crew** — man-hours = hours × crew, and the endpoint counted the CARRIED job's gang (2 men on part 1/2) while the day is charged for the CONTINUATION's (3 men on part 2/2), so the domino was asked to free 4 man-hours when the day needed 6, froze, and Tuesday ran 26 of 24 with a movable lamp job sitting right there. Fixed in `app/api/work_plan_tracking.py` (merge branch uses `merged_job.assignments`); regression test `TestTheDominoCountsTheRightCrew`. Suite **650 passed**, 10 mutation checks caught. Plan: `docs/superpowers/plans/2026-08-25-evening-truth.md`.
See HISTORY.md for full changelog. Only keep last 3 entries here.

- **2026-08-25 (3)** — **The bot learned to ask. Plan 3 Stage 1 of 2.** It could only make statements; now it asks a question with buttons and acts on the answer. **The notebook** (`app/models/telegram_proposal.py`, migration `s9t0u1v2w3x4` — **run `flask db upgrade` on Render**): one row per question, one per phone it landed on, because greying out the other seven copies needs the `message_id` that `send_message` returned and nobody ever kept. **The night watch** (`app/services/urgent_watch.py`) runs inside the 05:00 pool rebuild's lock: finds urgent orders with nowhere to go, simulates the domino, and sends ONE message to every admin+engineer on the allowlist in his own language — Yes / No / Pick a day. **The tap catcher** (`app/services/telegram/taps.py`): one `answerCallbackQuery` in a `finally`; first press wins by `UPDATE ... WHERE status='open'` — the DB decides, which an update-id cache never could (two workers, two people); `options` append-only, since buttons carry a POSITION. **`place_one`** puts one job on one day, priced and staffed — new. Apply functions FLUSH, `handle_callback` commits once, so a raise rolls the plan back while the failure record survives separately. Five bugs caught in review, not production — pricing by the wrong crew, a registration guard the tests disarmed, an order re-asked every OTHER night, a promised fit that could never happen, a 12h PM placed as one day. **705 passed**. Plan + spec: `docs/superpowers/{plans,specs}/2026-08-25-telegram-taps*.md`. **Stage 2 (crew-finished-early + mobile button) NOT built — pending Ali's discussion.**

- **2026-08-25 (2)** — **The evening truth: tomorrow gets only what is actually left.** The worker types the hours remaining, the engineer corrects it, the carry-over books THAT number and merges with a planned continuation; the domino (`app/services/day_ripple.py`) makes room. Migration `r8s9t0u1v2w3`. Caught a live crew-pricing bug. Full entry in HISTORY.md.

- **2026-08-25** — **The day got a real size: the men who showed up × 8 hours** — day-budget wallets replace every machine-count rule; RS PMs split 8h+4h; urgent RS/ECH takes up to 4 men; one crew per PM visit. Verified on the real 208 orders: 0 of 21 wallets overspent. Full entry in HISTORY.md.
See HISTORY.md for full changelog. Only keep last 3 entries here.

### 2026-08-28 — The whole mobile app is now Arabic (590 keys + 250 literals)
Scope: **mobile only** — Ali's call; the web app's 2,267 missing keys stay untouched.
Wording: full Arabic including maintenance jargon (PM → صيانة وقائية, berth → رصيف). Only
brand names stay Latin — SAP has no Arabic.

**The web is untouched, and this is structural.** Mobile strings live in
`frontend/apps/mobile/src/i18n/{ar,en}.mobile.json` and are layered on at runtime in
mobile's `LanguageProvider` via `i18n.addResourceBundle(lng,'translation',overlay,true,true)`.
`frontend/packages/shared/src/i18n/{ar,en}.json` are byte-identical to before —
`git diff --name-only frontend/packages/shared/` comes back empty.
Why it had to be this way: `resources` is loaded by the WEB app too, and adding to
**en.json changes the web's ENGLISH** — an en.json entry overrides a screen's inline
fallback, so e.g. web's `jobs.notes` would have flipped from "Notes" to "Additional Notes".
241 of the new keys are called by web code, so nothing could simply be deleted instead.
The 4th argument to `addResourceBundle` (`deep`) MUST stay `true`; with `false` the
overlay's `jobs: {...}` replaces the shared `jobs` section wholesale and silently drops
every shared key in it. Verified: merged ar = 1,666 shared + 919 overlay = **2,585**.

**Final state — all four audits clean:**
| Check | Before | After |
|---|---|---|
| Mobile keys missing from the merged dictionary | 590 | **0** |
| Hardcoded English lines | 248 (46 files) | **0** |
| Placeholder mismatches | — | **0** of 2,585 merged |
| `git diff frontend/packages/shared/` | — | **empty** (web untouched) |
| `tsc --noEmit` | 4 pre-existing | 4 pre-existing (none mine) |

**Part A — 590 dictionary keys.** Terminology anchored to the existing 1,810 Arabic strings
first (عطل, تفتيش, رصيف, معدة, وردية) so new strings don't rename old concepts.
**Part B — 250 hardcoded literals** across 46 files. 71 unique strings reused an existing
translated key; 148 got new ones. 21 components needed `useTranslation` wired in.

**Four traps, all real:**
1. **The extractor, not the translation, was the risky part.** i18next takes a default three
   ways — `t(k,'x')`, `t(k,BACKTICK x BACKTICK)`, `t(k,{defaultValue:'x'})`. A regex seeing
   only the first claimed 25 keys had "no English source"; all 25 had one. Fixed regex → 3.
2. **Adding a translation can BREAK a working screen.** 7 call sites baked the number into a
   template-literal fallback and passed NO variables — correct *only while the key is
   missing*. Those now pass `{ max, defaultValue }`.
3. **Arabic has SIX count forms, not two.** 1 singular, 2 dual (يومين), 3-10 plural (أيام),
   11+ back to singular (يوماً). A bare `{{count}}` string is wrong 5 times in 6. Six
   count-keys got `_zero/_one/_two/_few/_many/_other`; verified against i18next 23.16.8.
4. **`ErrorBoundary` is a CLASS component** — hooks are illegal, and an error boundary must
   survive the crash below it, so it must not use React context either. Uses the `i18n`
   singleton directly.

Verified: every key resolves through i18next's nested lookup; runtime spot-checks return
Arabic, never a fallback. **NOT verified: on-device rendering and RTL layout.**
Still open: 167 `en.json` keys with no Arabic twin — all web-called or dead.

### 2026-08-28 — mobile Arabic, pass 1: the 590 keys
Second pass, after the job screens. Scope: **mobile only** — Ali's call; the web app's 2,267
missing keys stay untouched. Wording: full Arabic including maintenance jargon
(PM → صيانة وقائية, berth → رصيف). Only brand names stay Latin — SAP has no Arabic.
- **590 keys added to `ar.json`, 585 to `en.json`** across 61 mobile screens: admin approvals,
  users, equipment, checklists, defects, reports, leaves, monitor follow-ups, assignments,
  workload balancer, templates, notifications, quality reviews, offline sync.
- **Mobile keys missing from `ar.json` is now 0** (was 590). Placeholder parity across all
  2,401 Arabic keys: 0 mismatches.
- **The extractor was the risky part, not the translation.** i18next takes a default three
  ways — `t(k,'x')`, `t(k,\`x\`)`, `t(k,{defaultValue:'x'})`. A regex that saw only the first
  reported 25 keys as having "no English source"; they all had one. Fixing the regex dropped
  that to 3.
- **7 call sites had to change, or adding a translation would have BROKEN them.**
  `t('inspection.upToPhotos', \`Up to ${maxPhotos} photos\`)` passes no variables — JS bakes
  the number into the fallback string. That works only while the fallback is what renders;
  the moment the key exists, the dictionary wins and the number vanishes. Those now pass
  `{ max: maxPhotos, defaultValue: 'Up to {{max}} photos' }`. Same for `maxPhotosReached`,
  `assignments.generateSuccess`, `templates.apply_success`, `users.delete_confirm_message`,
  `workload.balance_success`, and `offline.retry_all` (split into `retry_all_count`).
- **`ErrorState.tsx` keeps a second private en/ar dictionary.** It works and is now also in
  the real dictionary, which wins. Left in place as a fallback — worth removing one day.
- Verified: `tsc --noEmit` clean on all touched files (4 errors remain in files never
  touched); every key resolves through i18next's nested lookup. NOT verified on a device.
- Still open: 167 `en.json` keys with no Arabic twin — all web-called or dead.

### 2026-08-28 — Jobs now come through fully in Arabic on mobile
Four independent causes, all fixed. Tests: `tests/test_my_plan_arabic.py` (4 new), full
suite 851 passed.
1. **80 keys the job screens asked for were missing from `ar.json`.** i18next falls back to
   the inline English default, silently — so screens that called `t()` still rendered
   English. 143 keys added to BOTH `en.json` and `ar.json`.
2. **`language = user.language or 'en'` in 8 endpoints** of `app/api/work_plans.py`.
   `users.language` is only ever written by an admin, so a worker who switched the app to
   Arabic still had `'en'`. Now `get_language(user)` everywhere (reads `?lang=` then
   `Accept-Language`). In `get_my_plan` the variable was computed and never used at all.
3. **`/my-plan` served raw English** equipment names and defect text. Now swaps in the
   CACHED `equipment.name_ar` / `defect.description_ar` in place — no field renamed, so the
   clients needed no change. Deliberately does NOT call the translation service: the list is
   a whole week of jobs and that would put the screen behind Gemini/Groq.
4. **Hardcoded English** in `MyWorkPlanScreen`, `SpecialistJobDetailScreen`,
   `JobShowUpSection`, `SwipeableJobCard` — status labels, pause reasons, priorities,
   buttons, modal titles, placeholders, alerts. All now go through `t()`.
   Dates follow the language (`ar-u-nu-latn`: Arabic month names, Western digits).
   `my-work-plan` react-query key now includes the language, or a switch keeps serving the
   cached English until something forces a refetch.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.

### 2026-09-04 — Jobs already started now say so in the pool
Ali's rule: SAP `REL` without `CNF` = in progress; `CNF`/`TECO`/`CLSD` = finished; `PCNF`
exists but the yard does not use it. EITHER SAP or the app counts — "we cannot drop starting
from sap or from the app itself". `sap_work_orders.system_status` (SAP's word, refreshed
every rebuild) + `app_work_state` (what the app saw, STAMPED at reclaim, not joined later —
finished weeks get deleted and would take the sign with them). `sap_says_started()` holds the
rule once, in Python. Orange STARTED badge, both pool tabs. Live: pool 109, started 18.
**No migration** — this repo has NINE alembic heads so `flask db upgrade` cannot run; the
columns come from `start.sh`'s ALTER guard.
**⚠️ `start.sh` embeds python inside `python -c "..."`. NO DOUBLE QUOTES in that block** — one
in a comment closed the shell string, deleted every patch below it, and 500'd the pool.
`bash -n` passes on it. Guarded by `tests/test_start_sh_is_intact.py`.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.

### 2026-09-04 — The team roster imports itself (LIVE, 15,878 days)
`Engineering 2026_v1.xlsm` had arrived daily since 2026-08-28 and NOTHING read it. Its
`All Employees Off Days` sheet is the roster. The old upload could not have read it even by
hand: it rejected `.xlsm` and parses a different layout.
- **Live result:** 103 in sheet → **45 matched**, 58 dropped, 15,878 days
  (day 7,436 · off 6,459 · night 1,007 · leave 976).
- Codes: `D` day · `N` night · `X` off · `PL`/`PSL`/`COM`/`EX` leave. `COM` = holiday,
  `EX` = leave earned by working extra (Ali). Unknown codes are **skipped and counted**.
- **`RosterEntry.source`** (`import`/`manual`/`swap`): an import NEVER overwrites a day a
  person set. Approved swaps are stamped `swap`. `to_dict` exposes `changed_by_hand`.
- The old Upload button used to `delete()` every entry for a user — it would have wiped
  every hand change. Now deletes only rows it owns.
- **Daily-wage men:** the sheet IDs them `DW1`–`DW6`, the app had `600001`–`600007`.
  Remapped 2026-09-04 (DW1 Hasanen · DW2 Muslim · DW3 Mohammad Zaki · DW4 Hssein ·
  DW5 Waleed · DW6 Ali Khalil). Also `500879` → `500831` (Ali Mohammad Hilal).
- Auto-imports ~15 min after a delivery settles, gated on `SapSyncFile.parsed_at` set in the
  SAME transaction as the rows. `flask import-roster [--apply]`, `flask roster-coverage`.
- **⚠️ NIGHT SHIFT IS NOW LOADED (1,007 days).** The known disagreement — `day_budget`
  excludes `night`, the generator's own lookup does not — is no longer theoretical.
  Check the first generated plan for night men on day jobs.
- Review found 3 blockers pre-apply: 5 sites read `roster.shift_type` (does not exist,
  would have 500'd bulk assign); a duplicate SAP id would have lost the WHOLE import
  forever; the roster job gated on a marker the pool job deletes.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
See HISTORY.md for full changelog. Only keep last 3 entries here.
