# Lessons Learned

Format: `LESSON: [what went wrong] → [rule to follow]`

---

## 2026-08-14 — Job details shipped without Arabic or media

**LESSON: I wrote `language = user.language or 'en'` in a new endpoint while 16 other
API modules already used the shared `get_language(user)` helper → Before resolving
language, tenancy, permissions, or any other cross-cutting concern in a NEW endpoint,
grep for how existing endpoints resolve it and reuse that helper. A hand-rolled version
of an existing convention is a bug that passes its own tests.**

Why it broke: `users.language` defaults to `'en'` and is only ever written by an admin
editing a user. A worker switching the app to Arabic never changes it. The real signal
is the `Accept-Language` header, which `get_language()` checks first.

---

## 2026-08-14 — Media read from the wrong table

**LESSON: I read `defect.photo_url` and assumed defects carry their own media, without
checking every code path that CREATES a defect → When surfacing a field, find every
write site for it before trusting the read. If some creation paths leave it NULL, the
read needs a documented fallback.**

Only the ad-hoc/field-report path copies media onto the defect row.
`DefectService.create_from_failed_item` — the main inspection path — leaves
`photo_url`/`voice_note_url` NULL because the photo, video and voice live on the
`InspectionAnswer`. So the exact case the user cared about ("jobs from inspection
findings") was the one case with no media.

Corollary: the model comment said `# Quick field report fields` directly above
`voice_note_url` / `photo_url`. The scoping was documented in the schema and I read
past it.

---

## 2026-08-14 — A client "setter" that silently no-ops

**LESSON: `setLanguage()` wrote to `apiClient.defaults` guarded by `if (apiClient)`,
so it did nothing when called before init → A setter that silently no-ops when its
dependency is missing hides ordering bugs forever. Store the value at module level and
apply it at USE time (in the request interceptor), so call order stops mattering.**

Mobile's `LanguageProvider` never called it at all, and it is mounted OUTSIDE the
`AuthProvider` that calls `initApiClient`. Two independent faults with one symptom.
Note the request interceptor's own comment claimed it attached "token + language" —
it only ever attached the token. **When a comment describes behaviour the code does not
have, trust the code and fix the drift.**

---

## 2026-08-14 — Verify a regression test actually regresses

**LESSON: New tests for a bug fix are worthless until proven to fail without the fix →
Stash the fix, run the new tests, confirm they fail with the SYMPTOM THE USER REPORTED,
then restore. 5 of 6 new tests failed against the old code, one returning the literal
English string the user complained about.**

---

## 2026-08-22 — Dialect-branching SQL where the ORM already worked

**LESSON: I hand-wrote `DELETE ... WHERE id = ANY(:ids)` for Postgres with an `IN :ids`
fallback for SQLite, three lines below three existing ORM deletes doing the same job →
Before writing raw SQL, look at the lines immediately around it. If the neighbours use
the ORM, use the ORM. Dialect branching is a smell that you have solved a problem the
framework already solved.**

It broke immediately on SQLite (`near "?": syntax error`) and the fix was to delete my
code and copy the pattern already sitting above it. Simplicity First is not a style
preference — the elaborate version was the one that failed.

---

## 2026-08-22 — "It crashes" depends on which database you're standing in

**LESSON: I reported that deleting a rated job "raises an IntegrityError — a 500 on
screen" based on reading a NOT NULL FK in the model → Before describing runtime
behaviour of a constraint, check whether the constraint is ENFORCED in the environment
you're claiming it for.**

`PRAGMA foreign_keys` is **0** in this test suite, so SQLite silently orphaned the rating
row and returned 200. Postgres in production *does* enforce it and would 500. Both are
bugs, but they are different bugs, and my stash-and-rerun test caught me overstating:
the test expecting a crash saw a cheerful `200`.

Corollary: **the stash-and-rerun discipline paid for itself again.** It did not just prove
the tests were real — it corrected the description of the bug I thought I was fixing.

---

## 2026-08-23 — A security test that could not fail

**LESSON: `test_an_unconfigured_bot_refuses_everything` POSTed to `/api/telegram/webhook/`
with an empty path segment, which 404s in Flask's router BEFORE any auth check runs →
A test that asserts "this is refused" must be shown to FAIL when the check it names is
deleted. Otherwise it proves only that the request did not succeed, which a 404, a typo
in the URL, or a missing fixture all satisfy equally.**

Found by mutating `secret_header_ok` to `return True` when no secret is configured — the
suite stayed green at 45/45. Four other mutations (deleting the header check, the
allowlist, the private-chat gate, the `update_id` dedupe) each broke a test, so the
suite was strong everywhere except the one place it claimed to be strongest.

Corollary: **mutation-test the gates, not the features.** A wrong renderer is
embarrassing; a wrong gate is exploitable, and it is exactly the code that never runs
in the happy path, so ordinary tests never touch it.

---

## 2026-08-23 — Overlapping categories need an explicit classification ORDER

**LESSON: I classified SAP orders as cancelled-or-done by testing "is it closed" first,
because that is the common case → When two categories can BOTH be true of one row, the
order of the tests is part of the specification, not an implementation detail. Establish
it from the data, then write down why.**

Both cancelled MES orders in the real export (700001289489, 700001232239) also carry
`CLSD` in their system status. Testing closed-first would have reported every cancelled
order as finished work — and finished work is exactly what the removal rules refuse to
touch, so the wrong branch is also the one that hides the mistake.

The check ran against all 9,124 MES rows: 8,912 done, 210 open, 2 cancelled, **zero
unknown**. A total that accounts for every row is what makes a classification claim
worth believing.

---

## 2026-08-23 — Adding a column to a shared read broke the sharing

**LESSON: `IW39_COLUMNS` is read once and the frame passed to four consumers, but
`_read_excel` raises `KeyError` when a pre-parsed frame lacks a requested column → When
a module reads a fixed column list ONCE and shares the result, adding a consumer that
needs a new column means extending that list FIRST. Every fixture built from the old
list fails, and the failure surfaces far from the change.**

Adding `User Status` and `Deletion flag` for the removal rules broke all 9 pool-sync
tests with `Usecols do not match columns` — a clear message pointing at a synthetic
workbook, not at the removal rules that caused it.

The strictness was kept deliberately: a missing `User Status` column would silently
disable cancellation detection, and a loud failure on a changed SAP layout is correct
when every downstream number depends on the columns being what we think they are.

---

## 2026-08-23 — `usecols` does not mean "read less"

**LESSON: I wrote `pd.read_excel(..., usecols=15_columns)` and a comment reasoning about
the 15-column FRAME being small, on a 512 MB container → `usecols` filters what pandas
RETURNS, not what the engine READS. openpyxl builds the entire worksheet first. Measure
peak RSS of a parse before assuming a column filter bounds it.**

Measured on the real exports: IW39 + IW49 + IK17 peaked at **647 MB** against a 512 MB
ceiling. The process was killed by the kernel — no traceback, no error, just a log file
that stopped after the startup lines. It looked exactly like a job that never finished,
and three rounds of shell diagnostics went into "is it still running?" before anyone
measured memory.

`openpyxl.load_workbook(read_only=True)` + streaming rows: **276 MB**, byte-identical
frames across 305,000 rows of five real exports.

Corollary: **a silent kill is the worst failure mode to debug.** The parse now runs in a
process that also serves HTTP, so an OOM there takes the API down with it — worth
remembering before adding another heavy step to the same worker.

---

## 2026-08-23 — A fixture that cannot reproduce the bug

**LESSON: I tested "a row of empty STRINGS counts as blank" by writing `''` into a
workbook with pandas and reading it back → BOTH pandas and openpyxl normalise `''` to
None when WRITING a file, so the fixture produced Nones and the test passed even with
the fix deleted. When a bug comes from data you did not create, check that your fixture
can still express it.**

Caught by mutation: removing the `value != ''` check left the suite green at 90/90. The
condition only exists coming IN from SAP's exports, never on a round-trip through a
library that writes them.

Fix was to extract the row-consuming logic (`rows_to_frame`) so it could be fed plain
tuples — the data as it actually arrives, not as a writer would re-encode it.

**Generalisation: if a test's fixture goes through the same library that normalises the
input, the test is checking the library, not the code.**

---

## 2026-08-23 — A test that exercised the helper, not the caller

**LESSON: I "verified" three widened pool queries by calling `pool_orders_query()` directly
→ reverting all three CALL SITES to the old per-plan filter left the suite green, because
the helper was never the thing that was wrong. Test the line you changed, through the
entry point that reaches it.**

Rewritten to go through the endpoints (`/debug/<week>`, `/auto-schedule`,
`/schedule-sap-order`), each mutation then failed — and the third test immediately
exposed a **live NameError**: `sap.work_plan_id = plan.id` inside a function whose only
parameter is `plan_id`.

**It had been broken since f50e3c8 and nobody could see it**, because the caller wraps it
in `except Exception: logger.warning(...)`. "Auto-add the machine's other open work" had
been silently adding nothing for a day. A swallowed exception plus no test through the
caller is a feature that can be entirely absent while looking present.

Corollary: `try/except` around an optional enhancement is reasonable; **doing it without a
test that proves the enhancement actually happens is not.**

---

## 2026-08-23 — The error handler was the second error

**LESSON: `except Exception: logger.exception('failed for plan %s', plan.id)` — reading
`plan.id` AFTER a failed flush raised `PendingRollbackError` from inside the handler →
Roll back FIRST, and capture any identifier you need for the message BEFORE the call that
can fail. A handler that touches the session it is reporting on becomes a second
exception, and the second one is the one the user sees.**

The real cause was a `UniqueViolation` with an exact, actionable message. What reached
the phone was "Something went wrong reading the plan. It is logged." — the outer
catch-all, because the code written to explain the failure had itself crashed.

Corollary, and the second half of the same lesson: **"it is logged" is not a report.** It
confirms a failure, refuses to name it, and sends the reader to a shell. On a private,
single-user tool the exception text IS the useful answer.

---

## 2026-08-23 — Matching on a subset of rows creates duplicates

**LESSON: The pool sync looked up existing orders among BOX rows only
(`work_plan_id IS NULL`), so an order currently scheduled into a week was not found and a
SECOND row was created for it → When reconciling against a natural key, look it up across
ALL rows. Scoping the lookup to the subset you intend to modify silently converts "skip
this one" into "create a duplicate".**

`UniqueConstraint('work_plan_id', 'order_number')` then fired the moment the generator
tried to stamp the box copy with that plan — `/generate` died with a UniqueViolation, and
production had accumulated 2,375 rows where ~200 were real.

The fix distinguishes two different questions that had been collapsed into one query:
**"what is in the box"** (all box rows — needed for staleness) and **"is this order
already planned"** (all rows for the candidate numbers). The sync now also deletes box
copies whose order number is already stamped to a plan, so the existing damage heals on
the next run.

---

## 2026-08-23 — "Has a foreign key" is not "is being used"

**LESSON: My duplicate cleanup deleted any box row whose order number was "already stamped
to a plan" — I implemented that as `work_plan_id IS NOT NULL` → ~2,000 rows are LEGACY
per-week imports stamped to plans from weeks long finished, so every fresh row was deleted
as a duplicate and the pool collapsed from 202 to 21 in one rebuild.**

**When a cleanup asks "is this in use?", define in-use by the thing that would actually
break — here, a real `WorkPlanJob` on a day of a week that has not ended — not by the
presence of a foreign key. A stale FK is exactly what a cleanup is supposed to remove, so
using it as the protection makes the rule protect its own targets.**

Made worse because it was a DELETE: the previous version of this bug (creating duplicates)
was recoverable; this one destroyed rows, and only the nightly rebuild rebuilding them
from SAP made it survivable.

Corollary: **a self-healing cleanup deserves the same suspicion as a migration.** It runs
unattended, every night, against production, and I shipped it the same afternoon I wrote
it, on a rule I had not checked against the real shape of the data — which the
`orders by plan` histogram would have shown in one query.

---

## LESSON 2026-08-25 — A unit test on each half cannot see the seam between them

**What went wrong:** `day_ripple.make_room` was fully tested and correct. The carry-over
endpoint was fully tested and correct. But the endpoint tells `make_room` HOW MANY
man-hours to free, and man-hours = hours × crew — and on a merge the endpoint counted the
crew of the job being *carried* (2 men on part 1/2) while `make_room` prices the job that
will actually be *charged* (3 men on part 2/2). It asked for 4 man-hours when the day
needed 6, so the domino froze and Tuesday ran 26 of 24 with a movable low-priority job
sitting right there. Every unit test on both sides stayed green.

**Rule:** when one component computes a number that a second component spends, write one
end-to-end scenario that measures the RESULT, not the call. Here that meant: rebuild the
wallets after the endpoint returns and assert nothing is overspent. A test that checks
"make_room was asked to free X" can only ever confirm the wrong number was passed
correctly.

**Corollary:** any figure of the form `quantity × multiplier` crossing a module boundary
deserves the question "whose multiplier?" out loud. Two components each holding their own
idea of the crew is the same class of bug as two components each holding their own idea
of "has anyone touched this job" (`_was_worked`, same plan, Task 4).

---

## LESSON 2026-08-25 (2) — A mutation check that cannot fail is not a check

**What went wrong:** across Plan 3 Stage 1 I wrote seven task briefs containing complete,
literal code. Six of them contained a real bug, and every single one was caught by an
implementer or reviewer reading the surrounding code rather than trusting my brief:

1. A plain `dict` where `_assign_from_rule` does `d[k][u] += 1` on unseen keys — KeyError on
   the first man assigned.
2. A stub object missing `.defect`, which `_determine_team_type` dereferences unguarded —
   would have crashed every fault order.
3. `cost = hours * crew` with no AC exclusion — would have started charging the day for
   air-conditioning work that `bundle_man_hours` deliberately excludes.
4. A mutation check asserting `{'inline_keyboard': []}` is falsy. It is TRUTHY — a dict is
   falsy only with no keys — so that check could never fail.
5. A registration guard (`if _APPLY: return`) that an earlier task's own tests disarm, because
   they register a throwaway kind into the same dict and run first alphabetically.
6. `details['order_number'].as_string()` — a JSON-path filter that works on Postgres and not
   on SQLite, where the entire suite runs.

**Rule:** when handed literal code to transcribe, read the real function it calls BEFORE
trusting the snippet. If the two disagree, the real function wins. Say what you changed and
why; never weaken a test to make code pass.

**Rule:** a mutation check is only evidence if you WATCH IT FAIL. Twice in this run a mutation
was "performed" and passed — once because the mutated line was never exercised by the test's
data, once because my premise about Python truthiness was wrong. Both times the honest report
("this did not fail, and here is why") is what found the real gap. A silently-passing mutation
means the test is asleep, not that the code is right.

**Corollary:** the strongest evidence in this whole run came from an implementer reporting a
mutation that did NOT fail. Reward that. A report that only ever confirms expectations is not
telling you anything.

---

## 2026-08-25 — Plan 3 Stage 2 final review

**LESSON: I sent a reviewer a "full diff" that was `git diff --cached` — the STAGED subset.**
Four of the eleven Stage 2 files had never been staged, so the completion hook, the entire
`/free-for-more` endpoint, the savepoint and the kind registration were invisible to the one
gate meant to see everything. → **Before packaging any review, run `git status --short` and
account for EVERY line.** A diff that silently omits files reads exactly like a clean one.

**LESSON: the same bug came back a seventh time, one call frame further out.** Six rounds
closed "the button promises X and the day is charged Y" by making both sides call
`useful_crew`. The seventh instance was not in the function — it was in the ARGUMENT: the
offer counted men with hours left, the press counted everyone on the finished job. → **When
two sides are made to share a function, check they also share its INPUT.** A shared callee
with different arguments is still two answers.

**LESSON: a spec can mandate a bug, and mine did.** The design doc said to put the completion
hook "before `db.session.commit()`". Following it put up to eight 15-second Telegram POSTs
inside a man's open transaction. → **When a review overturns a spec instruction, edit the
spec in the same change.** Fixing only the code leaves the trap armed for the next author,
and the diff then looks like an unexplained deviation.

**LESSON: a test with one fixture row cannot tell a choice from a coincidence.**
`test_swap_crew_hands_it_to_another_team` created exactly ONE assignment rule, so
`candidates[0]` was the pressed rule by accident and passed while the code ignored the
engineer's choice entirely. → **To prove a selection is honoured, the fixture must contain at
least two candidates and the test must pick the one that is NOT first.**

**LESSON: "take the biggest crew the table measured" is not the same as "take the best crew".**
Ali's curve FLATTENS — a reach stacker is 8h at three men and 8h at four — so stepping to the
largest measured point spent a man's whole afternoon for zero. The comment in
`job_durations.py` had said so all along. → **When a lookup table plateaus, ask for the
SMALLEST input reaching the best output.** And read the table's own comments before writing
code that reads the table.

**LESSON: a reviewer that goes idle without reporting has done no work.** Two opus reviewers
analysed this branch and never sent a verdict. The third was dispatched with "Report your
findings in your REPLY — send text" and produced five real findings, three of them blocking.
→ **Put the delivery requirement in the dispatch, not just the analysis requirement.**

**LESSON: fixing the arithmetic and leaving the words behind is still a bug.** My clock-check
fix gave `fits` a second failure cause, but the label still only explained the first — and it
quoted the MOST-free man while the check fails on the LEAST-free one. The engineer was told a
4.5-hour job would not fit into eight hours. → **When a condition grows a new branch, grep for
every sentence that explains that condition and grow those too.** The reviewer found this; the
arithmetic tests could not, because they never read the message.

**LESSON: `assert 'X' not in text` can never fail when the correct output CONTAINS 'X'.**
My own guard asserted `'8.0 hours left today (2 men)' not in headline`, but the fixed output is
`'1.0 to 8.0 hours left today (2 men)'` — which contains it. A green guard guarding nothing,
and the `even = True` mutation sailed through it. → **Anchor negative string assertions** (line
start, full line, regex `^`) **and always mutate them.** This is the same family as the
`{'inline_keyboard': []}` truthiness error earlier in this plan: a premise about strings or
truthiness that was never tested.

**LESSON: one name, two shapes.** `details['free_clock_hours']` held a scalar while the
parameter `free_clock_hours` was a per-man list. → **Never let a value and its container share
a name in the same module.** Renamed to `crew_clock_hours` and `clock_hours_by_man`.

---

## 2026-08-26 — Standard material kits from SAP

**LESSON: an absurd count is the parser confessing, not the data being thin.** My first
pass reported "TT 250HR = 1 job" for a fleet of 22 tractors over 20 months. Instead of
believing it, I printed the distinct description SHAPES my regex had REJECTED — and found
`250H` (no `R`, 30 orders), `500 HR` (a space, 4 orders) and above all `25/5H`
(448 orders, more than half of all tractor PMs). → **When a count is implausible, print
what the filter threw away before you print what it kept.**

**LESSON: prove, then confirm — never infer alone.** `25/5H` looked like it might mean the
250-hour service. Rather than assume, I compared the two groups' consumption: 448 `25/5H`
orders and 30 `250H` orders shared six core materials at six identical quantities, with
nothing in one absent from the other. THEN I asked Ali, who confirmed. → **Evidence turns
a question into a confirmation. A confirmation is cheap; a wrong merge of 448 orders is not.**

**LESSON: know when the data cannot answer, and stop.** Ali's kits are per machine model.
SAP records the model nowhere — checked `Description of technical object`, `Description of
functional location`, `Assembly`, `Maintenance Plan` and `SQ01.XLSX`. I tried deriving it
from which parts each machine consumed; it failed, because at 250 hours both reach stacker
models take the same six items. → **Stopping and asking beat labelling a 14-machine fleet
on a fingerprint that does not separate.** Report the attempt AND why it failed, so nobody
repeats it.

**LESSON: I nearly deleted live work while trimming CLAUDE.md under its 8KB limit.** I cut
a block by pattern, assuming it held only finished `~~struck~~` items — it also held ten
open issues, and 3.6KB vanished. Caught it by comparing byte counts against `git show
HEAD:CLAUDE.md` before writing anything else. → **When trimming a memory file, cut by
explicit line range, ASSERT that every line in the range is finished, and grep for each
live item by name afterwards.** A memory file is the one place where a silent deletion is
never noticed later.

**LESSON: before building a feature, check the chain that DELIVERS it end to end.** The
material kits were the visible job. But `find_matching_kit(equipment_id, job.cycle_id)` is
the only route a kit reaches a job, and `sap_pool_sync` never set `cycle_id` — so every one
of Ali's 8 saved kits had been unreachable since the day he made them. Seeding better kits
would have changed nothing at all. → **Trace the whole path from data to screen before
writing the first line.** Ask "what reads this, and does it get what it needs?" The answer
was one grep: `grep -n "cycle_id" app/services/sap_pool_sync.py` returned nothing.

**LESSON: the fix that gains 598 rows can still lose 12, and only a diff finds them.** After
teaching the parser five spellings I compared old-parser hits against new-parser hits and
found **13 orders the old one caught and the new one refused** — `RS119-250Hrs`, with a
trailing `s`, which `HR?\b` rejects because `s` is a word character. Net was already hugely
positive, so nothing would have looked wrong. → **When replacing a matcher, always print
the set difference BOTH ways.** "It finds more" is not the same as "it lost nothing".

**LESSON: a comment listing past mistakes is a checklist, not a monument.** The `fields`
dict in `sap_pool_sync` carries a comment naming four things "computed by the parser and
then thrown away, which quietly disabled four things in the planner". `cycle_id` was the
fifth, sitting right there, still thrown away. → **When you find a comment that names a
class of bug, look for the next instance of that class before moving on.**

**LESSON: when the source data and the app disagree about a fact, the app wins — and the
grouping belongs where the app's own rows are.** I first grouped the kits by the asset
list's model column. Production then showed the asset list calling ten Ottawa tractors one
model while the app calls them ten, and calling 22 Terberg tractors two models while the app
calls them one. Both directions wrong, in one dry run. → **Ship the RAW rows and do the
grouping against the live table** — especially when the grouping key is the same string the
consumer will compare. A kit that cannot be found then cannot be created.

**LESSON: "SKIPPED, something else already claims this key" is a safe refusal that still
loses data.** The seeder refused to overwrite one kit with another, which was right — and
quietly discarded 40 real services while doing it. → **A refusal is only complete when the
report says what was lost.** Better still, remove the situation that causes it.

**LESSON: counting `t()` calls does not prove a screen is translated.** The job screens
called `t()` 200+ times and still showed English, because `t('jobs.severity', 'Severity')`
falls back to the second argument, silently, when the key is missing from `ar.json`. 80 of
the keys the job screens asked for did not exist. → **Audit the KEYS against the dictionary,
never the call sites.** A key present in `en.json` but absent from `ar.json` is invisible in
code review and invisible at runtime — it just looks like English.

**LESSON: a language read from the wrong place is worse than no language at all.**
`/my-plan` did `language = user.language or 'en'` — a column only an admin ever writes — and
then never used the variable. The same wrong line appeared in **8** endpoints; 6 of them did
use it, so they were quietly English too. → **Language comes from the request
(`get_language(user)`), not from a stored column.** When you fix a line like this, grep for
it across the file before assuming it is one bug.

**LESSON: adding a translation can BREAK a working screen.** Seven call sites read
`t('key', `Up to ${max} photos`)` — no variables passed, JavaScript baking the number into
the fallback. That renders correctly *only because the key is missing*. The moment the key
exists, i18next serves the dictionary and the number disappears. → **Before adding any key,
check whether its fallback is a template literal.** If it is, the call site must pass the
variable in the same edit.

**LESSON: get the extractor right before trusting what it says is missing.** My first regex
matched only `t(k, 'x')` and reported 25 keys as having no English source anywhere. All 25
had one — in `t(k, \`x\`)` or `t(k, {defaultValue:'x'})` form. → **When a scan reports
something surprising ("these have no source at all"), suspect the scan before the code.**

**LESSON: Arabic is not singular/plural — it has six count forms.** `"قبل {{count}} يوم"`
renders "قبل 5 يوم", which is wrong; 3-10 takes أيام, 2 takes the dual يومين, 11+ goes back
to singular يوماً. → **Any Arabic string containing `{{count}}` needs
`_zero/_one/_two/_few/_many/_other` variants**, and must be verified against the real i18next
(`node -e` with the actual json) — not assumed.

**LESSON: a hook cannot go in every component, and the compiler is the only thing that knows.**
Bulk-adding `const { t } = useTranslation()` broke two ways: `ErrorBoundary` is a CLASS (hooks
illegal — and an error boundary must not use context either, since it renders after a crash),
and a naive "insert after the first `{`" landed inside multi-line destructured PARAMETERS.
→ **Never bulk-edit JSX without running `tsc --noEmit` after every pass.** It caught 19
out-of-scope `t` calls and then caught my fix for them.

**LESSON: `cd` persists between Bash calls.** A heredoc appending to `lessons.md` ran from
`frontend/apps/mobile` and silently created a second lessons.md there. → **Use absolute paths,
or `cd` to the project root, in every write.** A file that lands in the wrong directory reports
success.

**LESSON: a shared i18n file is a shared BEHAVIOUR change, and English is not the safe half.**
Adding Arabic to the shared `ar.json` was the obvious risk. The quiet one was `en.json`: an
entry there overrides a screen's inline English fallback, so the WEB's English text changes
too — `jobs.notes` would have flipped from "Notes" to "Additional Notes" on web. →
**When only one app should get new strings, put them in that app and layer them on with
`i18n.addResourceBundle(lng, 'translation', overlay, /* deep */ true, true)`.** `deep: true`
is not optional — `deep: false` replaces a whole namespace and silently drops its shared keys.
Prove the other app is untouched with `git diff --name-only <shared path>` returning empty.

**LESSON: a test that fails at 01:00 and passes at 13:00 is a real bug, not a flake.**
Four passing tests went red with no code change — the clock had crossed midnight Baghdad
while the server was still on yesterday's UTC date, so `/my-plan` looked for a plan
containing the wrong day and returned an empty week. → **When a time-dependent test flips,
find out WHICH hour it flipped at before calling it flaky.** And pin the fix with a MOCKED
date: `utcnow()` and `planning_today()` agree 21 hours a day, so a live-clock test passes
against the bug almost every time it runs.

**LESSON: a silent `continue` is a data-loss bug wearing a counter as a disguise.**
`if not equipment_id: skipped += 1; continue` dropped every order on 4 unknown machines,
38 a night, for weeks. The count was written to a report whose only reader was a Telegram
bot that had gone quiet. → **When code discards input, ask "who is told?" — not "is it
counted?"** Route it to a channel that survives until a human looks, and separate DELIBERATE
exclusions from unknown ones, or the alert becomes noise and gets skimmed.

**LESSON: `bash -n` does not check code embedded inside a shell string.**
`start.sh` runs its schema patches inside `python -c "..."`. A comment I added contained a
quoted phrase, which closed that shell string early and silently deleted every patch below
it — including an ALTER TABLE. The app then booted against a column that did not exist and
the job pool 500'd in production. `bash -n start.sh` PASSED, because the result was still
valid bash. → **When one language is nested inside another, check each layer.** Extract the
inner code and `compile()` it (`tests/test_start_sh_is_intact.py`), and never put a double
quote inside a double-quoted heredoc-less block.

**LESSON: a fact must not depend on the thing it outlives.**
"Was this job started" was going to be computed by joining back to the WorkPlanJob on the old
week — but finished weeks are cleanup targets, so deleting them would have silently erased
the sign from every half-done job. → **If a fact must survive its source, COPY it at the
moment you still have it** (`app_work_state` is stamped on reclaim, not looked up later).
A test that deletes the source and asserts the fact survives is what proves it.

**LESSON: check the input's FRESHNESS, not just its presence.**
Four rounds of "nothing new in the pool" were spent inside the app. The answer was that the
file had never been read: the courier delivered at 13:05 and the only reader was a 05:00
cron. The delivery timestamp was in the FIRST query of the investigation and I read it as
"the file is there" instead of "the file is two days old". → **For anything that should
update on a schedule, ask "when did it last change?" before "is it there?"**

**LESSON: a field that does not exist can sit unnoticed behind an empty table.**
Five call sites read `roster.shift_type`; `RosterEntry` only has `shift`. They were all
guarded by `if roster and roster.shift_type ...`, and `roster` was always None because the
roster table was empty — so the attribute was never reached. Filling that table would have
500'd the bulk-assign endpoint. → **When a feature FILLS a table that was empty, grep every
reader of that table before shipping.** Dormant code wakes up with the data.

**LESSON: never let one bad row lose the whole batch AND mark the batch done.**
A duplicate SAP id in the roster sheet violated `UniqueConstraint(user, date)`, so the commit
raised and every row was lost — while the scheduler had already recorded its claim BEFORE the
work, so the file was never retried. A duplicate survives every daily save, so it would have
failed silently every night. → **Record "done" in the SAME transaction as the work**, and
merge or report duplicate keys rather than letting the database refuse them.

**LESSON: a fix that is correct and unusable is still broken.**
Closing the upload-button hole added one SELECT per (user x date) — ~38,000 round trips on a
free-plan database for one button press. The endpoint would never have returned. → **After
fixing a loop, count the queries it now makes.** Preload the set once, outside the loop.

LESSON: A `catch { message.error('No microphone available') }` renamed a format
error into a hardware error, and web voice stayed dead on every iPad for months
→ Never collapse an error into a guessed cause. Switch on `err.name` and say the
real reason. The message a person reads is a diagnostic tool, not decoration.

LESSON: `new MediaRecorder(stream, {mimeType:'audio/webm'})` THROWS on Safari —
it does not degrade → Never hard-code a media format. Ask
`MediaRecorder.isTypeSupported` and keep the previously-working format FIRST so
browsers that already worked produce an identical file.

LESSON: `''.startswith('image/')` is False, so a photo with no Content-Type was
refused as "not an image" → A missing label is not evidence of the wrong type.
Validate on the mime type WHEN THERE IS ONE, fall back to the extension, and
refuse only when both are unhelpful.

LESSON: An `<input type=file>` rendered by React can be replaced by a re-render
while the iOS camera is full-screen, so the photo returns to an element that is
gone → Build camera inputs with `document.createElement`, outside React's tree.

LESSON: Replacing a translated message with a more precise English one is a
regression for an Arabic crew → When improving any user-facing string, check
whether the old one went through `t()`. Precision never outranks being readable.

LESSON: Chrome cannot verify a Safari fix → When the failing environment is out
of reach, simulate its API answers in a unit test. It proves more than a browser
click-through and stays as a regression test.

LESSON: "The Publish button is hiding under the pool panel" was not a z-index or
stacking problem — the button had overflowed its own column and was clipped at
exactly the panel's edge → When something looks like it is BEHIND another element,
measure its rectangle against its container before reaching for z-index. 23px past
the edge and "underneath" look identical to the person reporting it.

LESSON: A convenience that acts without asking (sweeping every job for a machine
onto a day) becomes a bug the moment the user has an opinion → When adding a
"choose" step to an automatic behaviour, keep the automatic path as the DEFAULT on
the server and let the one caller that wants to ask opt out. Every other caller,
cached client and test then stays correct for free.

LESSON: A chooser built from a second, similar query will eventually disagree with
the thing that acts → Have the list and the action read ONE query. A chooser that
offers a job the adder would skip is worse than no chooser.

LESSON: Follow-up adds after a chooser must also opt out of the automatic
behaviour, or the first tick re-triggers the sweep → the user is asked, answers,
and is then overruled by his own answer.

LESSON: "The user cannot see the photo" was not a permissions or payload problem —
the data arrived and the component drew only the text field → When something is
invisible, check the RENDERER before the API. Confirm what the payload contains
first; it reframes the whole search.

LESSON: A photo rendered as a tickable checkbox labelled "Photo" is worse than
showing nothing, because it looks like a failed upload → When a list holds mixed
kinds of row, filter by kind and render each where it belongs.

LESSON: Browsers do not agree on audio format — Chrome records webm, Safari m4a,
and iOS cannot play webm at all → Never hand a recorded URL straight to a mobile
player. Ask the CDN to re-encode (`/upload/f_mp3/`). And set
`playsInSilentModeIOS: true`: a phone on silent is the normal state on a yard, and
iOS plays nothing while reporting no error.

LESSON: A TypeScript interface that omits a field the server sends makes real data
unreadable, and the error looks like the data is missing → When a field "does not
exist on type", check whether the API sends it before assuming it must be fetched.

LESSON: A durable anchor (hanging attachments on the SAP order number) is also a
RENAME HAZARD — changing the number orphaned everything attached → When identity
is derived from a mutable field, every writer of that field must re-anchor. Close
the plain update too, not only the new front door.

LESSON: A strict column reader that RAISES on a missing column turns a guessed
header name from "imports nothing" into "the whole sync dies" → When you do not
have the real file, match columns loosely, make every field optional, and report
the headers actually seen so the guessing can end.

LESSON: A re-sync that refreshes rows must never reset what a person did.
`is_done`, timers and actual hours are evidence; description and hours are SAP's
→ Split every upsert into "what the source owns" and "what a human owns".

LESSON: When the user asks for a VISIBILITY change, do not silently ship the
CAPACITY change that follows from it → Build it, test it, ship it behind a flag
that defaults off, and say so. Re-pricing every day of every week while nobody is
watching is not a side effect a deploy should have.

LESSON: A year-to-date SAP export holds ~100x more rows than the app can ever show
— 56,941 operations across 19,375 orders while the pool held 183 → Scope an import
to the records that have a screen to appear on. Measure the sync time before and
after: mine went from 3m43s to 10 minutes and the log said so plainly.

LESSON: Guessing column names was the RIGHT call because the guesses were made
survivable — optional, loosely matched, and reported → When you cannot see the
input, design so a wrong guess costs one message instead of an outage. All six
guesses turned out correct, but that was luck; the tolerance was the engineering.

LESSON: The real header list was worth more than the feature it unblocked. IW49
carries Purchase Requisition, Material, Confirmation and System Status PER
OPERATION → When you finally see a real data source, read the WHOLE schema. Ali's
"(PR)" question was answered properly by a column, not by a glossary entry.

LESSON: A status flag imported from an external system must refresh in BOTH
directions. A requisition that is cleared when the part arrives, but only ever
written when present, leaves a man waiting for something already on the shelf.

LESSON: A scope filter added after a bad import stops NEW rows but cannot reach
the ones already written — they belong to records the new code skips entirely, so
nothing ever updates or deletes them → Every time you narrow an import, ask what
the previous width already wrote, and ship a cleanup with the filter.

LESSON: "added 0 · updated 1560" was the tell. The number that mattered was the
one that did NOT appear → Read an import report for what is missing, not only for
what it reports.

LESSON: A cleanup that shares a table with the user's own work is the dangerous
kind. Write the tests for what it must NOT delete first, and batch the deletes —
55,000 in one transaction on a small instance is how a tidy-up becomes an outage.

LESSON: `db.session.delete(row)` in a loop is one database round trip per row, and
55,381 of them do not fit inside a remote shell's lifetime → For bulk removal use
one `DELETE ... WHERE id IN (...)` per batch, and select ids in SQL rather than
loading every row as an object to read its id.

LESSON: A progress line reading `removed 2500/55381` was read as "55381 removed",
and I then told the user it had finished → Print `removed N of TOTAL` in words, and
have a long-running command RE-COUNT when it ends and state what remains. Never
infer completion from a message scrolling past; verify with a fresh query.

LESSON: When a safety filter is rewritten from Python objects into a SQL WHERE
clause, test that BOTH select the same rows → A filter that is right in Python and
subtly wrong in SQL deletes the wrong rows quietly.

LESSON: Adding a new KIND of row to a shared table silently changes every screen
that reads it — 1,560 SAP operations turned a job card's quiet "+" into "0/10"
overnight → When a table grows a new kind, walk every existing reader and decide
what each should now show. Filter in BOTH the client and the batch endpoint, or
the badge and the thing it counts will disagree.

LESSON: Media attached to a parent line rather than the whole job needs the parent
to count as "touched" for every cleanup rule → Otherwise the row holding a
person's photo is treated as disposable by a sync that only checks timers.

LESSON: A card that owns a media player must own its cleanup too. Reaching into
the screen's player through callbacks looks tidier and leaves the sound playing
when the card unmounts on its own.

LESSON: A value computed for one purpose and never written back leaves a hole
elsewhere — `is_mixed` was calculated for the trade split and never applied to the
job's work_center, so mixed orders stayed invisible to half the crew → When you
derive a fact, ask which OTHER screen is still deciding without it.

LESSON: When reconciling our reading of an external file against that system's own
label, only ever WIDEN. Re-labelling an order because its lines look different is
overruling SAP about its own data; making it visible to one more team is not.

LESSON: A browser-recorded audio file has NO duration — the length field is written
before the recording stops → Never play a MediaRecorder file directly. Ask the CDN
to re-encode. The symptom is a player that works but shows --:-- forever, which
reads as "broken upload" and is not.

LESSON (2026-09-12): I designed a whole fix — a derived API flag, a web Tag, a
mobile chip, bilingual strings, five tests — for "SAP sends a number Ali already
typed, so two rows share it". A unique index made two such rows impossible; the
real behaviour was an IntegrityError that rolls back the entire operations import
for every order in the run. I had read `work_plan_job_task.py` twice that week and
not seen line 213. → BEFORE designing around "what happens when X is written
twice", WRITE THE TEST THAT WRITES IT TWICE. Reading the code that writes tells
you the intent; only attempting the write tells you what the database permits.

LESSON (2026-09-12): I reported the blast radius of that crash as "a duplicate row
inflates a progress bar, not a wallet" after grepping which services read
`planned_hours`. That part was right and worth doing — but I had already told Ali
a story about duplicates before checking whether duplicates could exist. → Check
what the schema FORBIDS before explaining what a bad row would DO.

LESSON (2026-09-12): INS was priced at 3.0h while Ali's own measurement document
said 1.5h, and it sat there for weeks under a test class literally named
"TestAFaultCostsLessWhenThePMTeamIsAlreadyThere" whose table encoded INS costing
MORE with a PM. The test asserted the NUMBERS, so it could only ever confirm
whatever was typed in. → When a module has a stated RULE, assert the rule, not
just the values it currently produces. A parametrised list of figures is a
transcription check; `riding <= alone` is the thing you actually believe.

LESSON (2026-09-12): I had been calling this "possible misread of Ali's brackets"
in CLAUDE.md for weeks — a vague worry nobody could act on. It took FIVE MINUTES
to settle once I compared the code against docs/job-durations.md. → A "⚠️ confirm
this" note with no evidence attached is a debt, not a record. Either spend the
minutes to make it a specific claim, or say plainly what you would have to read
to find out.

LESSON (2026-09-12): Ali said COM means "corrective maintenance", and the app maps
COM to job_type 'defect'. The obvious move was to rename it. Tracing what the
label actually DOES showed 'defect' buys +20 priority, +10 risk and a duration
estimated from real history — all correct for corrective maintenance — so the
rename would have silently de-prioritised 128 of 208 open orders with nothing
appearing broken. → A label that looks wrong is not evidence it IS wrong. Find
every branch that reads it before renaming it, and if the behaviour is right,
write the reason into a TEST — a comment does not stop the next tidy-up.

LESSON (2026-09-13): Two endpoints created jobs and chose the berth DIFFERENTLY —
add_job honoured what the client sent, schedule_sap_order overwrote it with the
machine's own. Nothing looked broken because both values are valid; the job just
appeared in a different column from the one the planner dropped on, and
WorkPlanDay.to_dict draws each column separately. → When two endpoints create the
same row, diff the field lists, not the behaviour. A field one of them silently
decides for itself is invisible until a user says "it is not where I put it".

LESSON (2026-09-13): A loop of `await mutateAsync(...)` inside ONE try/catch means
the first failure abandons every item after it. Combined with a payload that was
always refused, and that item being FIRST in the list, "add all" reliably added
nothing. → Per-item try/catch in any bulk action, and name what failed. A count
("added 2") does not tell a user which one is missing.

LESSON (2026-09-15): I nested a new droppable inside an existing one and it would
have silently done the wrong thing — the board's customCollision priority list
matched `droppable-job-` before anything inside it, so a drop on an operation row
would have assigned the whole order. No error, no warning, just the wrong action.
→ Before adding a droppable INSIDE another, read the collision-detection function
first. Nesting only works if the priority list is told which target is meant, and
the failure mode is a silent wrong action, not a crash.

LESSON (2026-09-15): Ali picked per-operation assignment from an options list that
warned him names would go stale across weeks. The right response was not to accept
the trade-off he agreed to — it was to look for a design without it. Hanging the
assignment on the WEEK's job row instead of the order removed the whole problem,
using a pattern already in the codebase. → When a user accepts a drawback, treat it
as permission to proceed, not as permission to stop engineering. Check whether an
existing pattern already solves it before shipping the compromise.

LESSON (2026-09-16): Text rendered one letter per line in a narrow column, and I
had already written overflow:hidden + textOverflow:ellipsis on it. The rule was
not being ignored — it could never apply, because a flex item defaults to
min-width:auto and refuses to shrink below its own content, so the SIBLINGS got
crushed instead. → When an ellipsis "does not work", the bug is almost never the
ellipsis. Check that the item is allowed to shrink (minWidth:0) before touching
the overflow rules at all.

LESSON (2026-09-16): I built the trade filter for the WORKER'S phone and never
applied the same rule to the planner's board, so an ELME order listed under both
MECH and ELEC drew every line in both places. The logic already existed, in
another file, for the other platform. → When a rule is written for one platform,
ask immediately where the same data is displayed elsewhere. "Apply to both
platforms" is not only about new features; a filter is a feature too.

LESSON (2026-09-16): Ali reported the retracted day was "a mess". I reasoned
about widths from the code, shipped a summary line, and he reported it again. I
then fixed the vertical letters — a real bug, but not his bug — and he reported
it a THIRD time. Each fix was plausible and none was diagnosed. → Two reports of
the same symptom means stop fixing and start LOOKING. Ask for a screenshot. A
picture of a layout problem costs one message and ends the guessing; three
confident inferences cost three deploys and the user's patience.

LESSON (2026-09-16): Ali asked whether assigning a team to the order AND to an
operation would "conflict". I tested the DATA — no contradictory state is
reachable — and told him it was fine. He came back saying it still felt unlogic,
and he was right: Job Details showed the order's people beside a list of lines
with no names on them, so the two looked unrelated. A blank cell said neither
"the team" nor "nobody yet". → "Consistent" and "understandable" are different
properties, and only one of them has tests. When a user says a design feels
wrong, do not answer with the data model — go and look at what the screen
actually says.

LESSON (2026-09-16): The API returns its reason in `data.message`, and 30 error
handlers across 15 files read `data.error` — so every real refusal ("X is on
leave on 2026-09-17") was replaced by "An error occurred". A user then cannot
tell a refusal from a glitch, and walks away believing the action succeeded.
→ When adding an error handler, check the shape the API ACTUALLY returns, once,
and grep for the other handlers. A wrong field name in a catch block is invisible
until the day something legitimately fails.

LESSON (2026-09-16): I fixed those 30 sites with a regex whose capture group did
not include the variable prefix, so `err?.response?.data?.error` became
`err?.response?.data?.message || response?.data?.error` — a reference to an
undefined `response`, i.e. a crash inside the error handler, on the exact path
that only runs when something has already gone wrong. I caught it only because I
printed one line before trusting the loop. → For any mechanical multi-file
replace, DRY RUN FIRST and read the before/after of real lines. A regex that
looks right and a regex that is right differ by one capture boundary.

LESSON (2026-09-16): Ali's report said "when any ENGINEER assign team ... kept
unassigned". I spent the first half of the investigation on caching, filters,
pagination and duplicate rows. The word "engineer" was the actual clue: the admin
page fetched roster availability and marked men on leave, and the engineer page
never did — so the same gesture succeeded for one role and was silently refused
for the other. → Read the user's sentence for the DISCRIMINATOR. When a report
names a role, a screen, or a device, that word is usually not incidental detail —
it is the difference between the path that works and the path that does not.

LESSON (2026-09-23): I hung the supervisor's "jobs you watch" section off the
selected day tab — the natural place, since that is how the worker's screen is
built. But a PURE supervisor has no jobs of his own, so the day tabs are empty,
selectedDay is undefined, and he would have opened his phone to a blank screen
while watching six jobs. It would have worked perfectly for anyone who also does
work, and failed silently for exactly the people the feature is for. → When
adding a view for a NEW kind of user, check the case where they have none of the
OLD thing. The empty-of-everything-else user is the one the feature exists for,
and every scaffold built around the old user is undefined for them.

LESSON (2026-09-23): Ali widened who may SUPERVISE to include specialists and
maintenance, but `get_job_details` and every write endpoint gate on
PLANNING_ROLES = ('admin','engineer') or an assignment row — and a supervisor has
neither. Making his card tappable without checking would have given exactly those
people a 403 on the one job they are responsible for. → When a new role is added,
grep every permission gate BEFORE building the screen that role will use. A role
that exists in one validator and not in the others is a feature that works for
everybody except its intended user.

LESSON (2026-09-23): Asked what a supervisor should be allowed to do, the answer
was already written in CLAUDE.md — "the app's ticks and timers are the ONLY record
anywhere that a crew is 3 operations into a 9-operation order". That one sentence
decided it: he may photograph, he may not tick. → Before offering a design opinion,
re-read the project's own notes for a constraint that already settles it. A
recorded reason beats a fresh judgement, and it keeps decisions consistent across
months.

LESSON (2026-09-23): The supervisor feature passed every test and was
unreachable for nearly every real job. The field lived only in the "Add Job
Manually" window, and Job Details hid the whole card unless the job ALREADY had a
supervisor — so a job with none showed nothing to click. I had tested by creating
jobs by hand, the one path where the field existed. → Test a new field on the
jobs the user actually has, not the ones that are easiest to create. In this yard
that means a SAP order or a generated job; a hand-typed job is the exception.
Also: a display that renders only when the value is set can never be used to SET it.

LESSON (2026-09-24): Ali chose "any engineer or admin approves" and "in the
Approvals page" in the same round of questions — and the Approvals page is
`@admin_required()` on the server and `roles: ['admin']` in the menu and router.
Built as answered, an engineer would have been told he may approve with nowhere to
do it. → When two answers each depend on an existing screen or permission, check
that they are compatible BEFORE building, and bring the conflict back as one
question. Opening a door for a new role also means enforcing the narrower scope on
the SERVER (list, counts and every write), never only by hiding tabs.

LESSON (2026-09-24): "Has this job started?" had an existing answer
(`job_work_state`) that reads only the job's tracking row — but the operation
timers were designed NOT to touch that row. Reusing it as-is would have let a
planner swap a man off in the middle of a running line. → Before reusing a
predicate for a new decision, check every place the fact it claims to know can be
recorded. Two records of "work happened" means the check must read both.

LESSON (2026-09-24): I told Ali a supervisor "can photograph what he finds" after
widening the SERVER permission (`_may_attach`) — the phone had no add-photo button
for anyone. He only learned it because he asked what the phone shows. The same day
the phone was drawing Start/tick buttons for the supervisor that the server refused.
→ A permission is not a feature until a screen offers it. Before saying a user
"can" do something, find the button on the device he uses. And let the server tell
the client what this reader may do (`can_*` flags from the same functions the
endpoints use), so the screen can never offer what the server will refuse.

LESSON (2026-09-24): Ali said "I cannot assign a supervisor" on the web board —
the box existed, was live, and was the LAST section of Job Details, under an
operations list of 10+ lines. I had tested that it rendered, never where. → A new
control goes where the user already looks for that kind of thing (the supervisor
beside the team), not at the bottom where there was room. "It's on the page" is
not "he can find it" — check the position on a real, long job.

LESSON (2026-09-24): Ali reported filters "not working, I don't know why" — the
biggest cause was not a filter at all. Flask-Limiter keyed on get_remote_address
behind Render's proxy with no ProxyFix, so the whole company was ONE client with
200 requests/minute; any screen 429'd at random and got blamed on whatever the
person touched. → When a complaint is "random errors across many screens", suspect
a SHARED resource (rate limit, pool, cache key) before the individual screens.
Check what request.remote_addr actually is behind the host's proxy.

LESSON (2026-09-24): Three separate server crashes today came from code reading a
column that does not exist (`User.employee_id`, `equipment.equipment_number`,
`InspectionAssignment.scheduled_date`). SQLAlchemy only fails when the line RUNS,
so a filter nobody used, or a list that happened to be empty, hid them for months.
→ Every filter and serialiser branch needs one test that EXECUTES it with a row
present; an empty-table test proves nothing about the attribute access.



LESSON (2026-09-29): A helper widened the plan lookup from "starts on this date"
to "contains this date" to fix the phone, and I accepted it on the tests it wrote —
which only had Ali's own plans in them. Production also holds background plans the
inspection generator creates on a DIFFERENT week convention (Monday), and "contains"
matched those. Ali saw last week's 24/26/27 as this week. → Before loosening how a
record is FOUND, list every code path that CREATES that record (grep the model's
constructor) and test the lookup with all of them present, not just the one the fix
is about. Loosening a match is a change to every caller, not only the one that asked.


LESSON: (2026-11-25) The Edit tool on a .py file in this repo triggers a formatter hook that
rewrote ALL of `place_one.py` (quotes, wrapping) — a 353-line diff for a 4-line change,
against the surgical-changes rule. → After every edit to a .py file, run `git diff --stat`
before moving on; if the count is far above the change, rebuild the file from
`git show HEAD:<path>` plus only the intended lines.

LESSON: (2026-11-25) A copied rule had a TEST guarding the copy (`JobsPool.filters.test.ts`
tested the web's own MAN- rule). → When moving a rule to its single home, move its test cases
with it; the old caller's test should then check only that it reads the result.

LESSON: (2026-11-25) start.sh held a one-time go-live step ("set every user's password to
their SAP id") that ran on EVERY boot for 9 months, wiping every password people chose. →
Anything meant to run once goes in a `flask <command>` run by hand, never in start.sh. A
boot script may only build schema; it must never set a password or create a user.

LESSON: (2026-11-25) My guard test for "start.sh sets no password" checked only the ORM forms
(set_password, User), and a raw-SQL `UPDATE users SET password_hash` reset sailed past it;
the live deploy log showed it. → A guard must forbid the DATA being written (the column, the
table), not one way of writing it. And read the real deploy log after a fix — it catches what
the test author did not think of.

LESSON: (2026-11-25) In zsh, `for f in $F` does NOT split a space-separated list, so my
"backup, overwrite, restore" loop backed up nothing and erased three files of my own
uncommitted work (re-applied from the transcript; nothing was pushed). → Never overwrite a
file on the strength of a backup I have not VERIFIED exists and matches. Do backup-overwrite-
restore in one Python script that asserts each copy before touching the original.

LESSON: (2026-11-25) A "proof" test for the 6h ceiling passed on the OLD code too (3 men:
27 > 24 either way). → A test written to prove a change must be shown to FAIL on the old code
before it counts as proof; pick numbers where old and new give different answers.

LESSON (2026-11-25): Hourly overdue was stored positive by the sync but read as negative by the web and the generator, so badges never showed and tests pinned the wrong sign → when a number has a sign convention, test the READER with the value the real WRITER produces (feed the writer output into the reader), not with hand-typed values.

LESSON (2026-11-25): `git stash push -- <file>` on a file with NO changes stashes nothing, and the following `git stash pop` popped an OLD unrelated stash (backup-before-pdf-redesign) into the tree → never use stash as a scratch backup; copy the file to the scratchpad and check `test -s` before reverting it.
LESSON: A scheduled task crashed nightly for 8 months unseen — `run_with_context` only LOGS failures, and the first wrong column name hid four more behind it → after fixing one error in a scheduled task, read every model name in the whole function against the model files, and test it by capturing the task from a fake scheduler and asserting no "failed" line is logged.

LESSON (2026-12-04): I chained "run tests; commit; push" in one step and pushed while the run said "1 error" (a one-off flake, clean on 2 reruns) → run the full suite on its own, READ the result, and only then commit and push. Never in the same command.

LESSON: Settings B read a whole model whose production table was built by an older migration (missing `value`); Generate 500'd for everyone → before shipping code that reads a rarely-used table, compare the model with the migration that really created it, and select only the columns you need.
LESSON: 23 GET pages crashed on open for months (wrong field names, ambiguous joins) and no test opened them → keep tests/test_no_get_route_crashes.py green; a new GET route must open without a 500 against seeded rows.
LESSON: the nightly star job caught every per-user error as a warning, so engineers silently got zero stars for months → a loop that swallows per-user errors must be covered by a test that asserts the saved rows, not just that the run finished.

LESSON: The start.sh boot `python -c` block was 461 bytes under Linux's 131,072-byte limit for one argument; adding a few lines made the new server fail to start ("Argument list too long", exit 126) and I did not check the deploy before moving on. → New schema goes in a migration only, never in the start.sh boot block; after every push, confirm the new route answers (not just /health) before starting the next step.

LESSON: I named a new migration by hand (c9d0e1f2a3b4) and an OLD migration file already used that revision id, so the chain became a loop; I committed before reading `flask db heads`. → Before writing a migration, grep `migrations/versions` for the chosen id; run `flask db heads` and READ it (must be exactly one head) BEFORE committing.
- LESSON: `eas update` bundles the files ON DISK, not the commit — with another session's uncommitted phone work in the folder it would have shipped that too → send every OTA from a clean `git worktree` of the pushed commit (copy node_modules with `cp -a`; a fresh pnpm install there resolves differently).
- LESSON: SD/SN standby (2026-12-02) was taught to only 2 of the screens that show a man's shift, so an SN man read as a plain N everywhere else for a month → when a new meaning is added to an existing value, grep EVERY reader of that value (web + phone) in the same change, and add a guard test that fails on a new reader that ignores it.
- LESSON: In a right-to-left layout Android FLIPS `textAlign: 'right'` on plain Text (not on TextInput), so my Arabic labels sat on the left; types and tests were green → look at every new phone window once in Arabic after a restart, and leave Text alignment to the layout.
