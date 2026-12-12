# Night shift 2026-12-12 — board redesign (header B + C, pool card 2)

Branch: `night-shift/board-redesign-2026-12-12` (from `89c5d6d4`, which is on main + production).
Plan: `tasks/board-redesign-and-found-ok.md`. Mockup: https://claude.ai/artifact/3SzzADjXRYfEnc5xaNAPzx
Ali's rules tonight: one step at a time, checks after each, commit as I go, NO push without his words.

## MORNING HANDOFF (read this first)

**Completed and verified (branch `night-shift/board-redesign-2026-12-12`, 6 commits, NOT pushed):**
- Header "B + C": tool rail + ONE-line top row + East/West berth cards with engineers. Pool card 2.
- Measured in headless Chrome at 1024x768 (default state: draft, Manual, default panel): days start at
  **268 px, was 422 px -> +154 px for the days.** 1440x900 and Arabic (rail on the right) also checked.
- Every moved control CLICKED, not just looked at: Machines, Check, PRM, Down, Conflicts open; Clear shows
  its preview; Manual/AI opens the switch; Stats toggles the strip; a berth card switches berth; the
  engineers open the picker WITHOUT switching berth; Generate PDF opens its window.
- 1988 backend tests, 176 web tests, web + shared tsc clean.

**Found tonight, OLDER bug, fixed on a SEPARATE branch `night-shift/react19-confirm-boxes` (1 commit):**
- The app runs React 19; antd 5 static dialogs (`Modal.confirm` etc.) do not draw on React 19. **22 confirm
  boxes in 18 files have never opened**: Auto-Schedule (both), Publish and Revise from Actions, and the
  **"switch the board to AI" confirm** (so AI mode cannot be turned on from the board today). Proven in
  the browser: without the fix nothing appears; with it the box appears, twice in a row.
- Fix = antd's own `unstableSetRender` bridge in `src/main.tsx` (no new package). Separate because it
  changes every confirm box in the app — your call.

**Still open / not done:**
- One-line top row measured only in the default state. In AI mode (+AI panel button) or with a day
  expanded (+Collapse) it may wrap to 2 lines (it wraps, never hides).
- The existing "Engineers" strip (week pills, ~56 px) under the berth cards is why the gain is smaller
  than the mockup's. Not touched.
- Switching to AI from the rail could not be tried (the local copy has PLAN_AGENT_ENABLED off).

**DONE 2026-12-12 morning:** Ali said "merge" — the confirm fix is merged into this branch
(tsc 0, 176 web, 1988 backend). Next: "commit and push".

~~Your first small task (2 min):~~ decide the React 19 fix — reply **"merge the confirm fix"** (I fold
`night-shift/react19-confirm-boxes` into the redesign branch) or **"keep it apart"**. Then "commit and push".

## Questions for Ali
- see "first small task" above

## Steps
1. Tool rail + one-line top row
2. Berth cards (East / West)
3. Pool card option 2 ("late block")
4. Browser check at 1024×768 and 1440

## Decisions log
- The existing buttons keep their own modal + query; inside the rail they draw a small icon trigger
  (`useRail()` from `BoardRail.tsx`). One optional render path each, no copies of their logic.
- Rail on the inline-start side (flex row follows the page direction, so it is on the right in Arabic).
- 89c5d6d4 (Job Details fixes + Check found OK) confirmed `live` on Render before the shift started.

## Step 1 — tool rail + one-line top row: DONE (commit below)
- Rail (56 px, dark): Machines, Check week, Clear (confirm + preview kept), Hints, Conflicts | PRM, Down,
  Defects (with counts) | Stats at the bottom. Each is the SAME component as before (own modal/query).
- Top row: week, view, Manual/AI (+ AI panel), ONE status pill ("Draft · 46 jobs", red
  "Draft · team can't see it" only once the week has begun), Generate (draft, not AI), Publish/Revise/
  New Plan, Actions, panel toggle.
- Moved into Actions: Auto-Schedule (weekdays; disabled in AI mode, like the old button was hidden),
  Generate/Regenerate PDF. Download PDF was already there (the duplicate red PDF button is gone).
- The 52 px health strip now opens with Stats (rail), together with the stats row.
- Hints in the rail turns AI hints on and opens the drawer (the on/off switch is gone from the bar).
- Kept the existing rules: Generate draft-only + hidden in AI mode; Clear disabled in AI mode.

## Step 2 — berth cards: DONE (commit below)
- `BerthCards.tsx` + pure `utils/berth-cards.ts` (3 tests) replace the berth bar row.
- Per card: jobs (berth + 'both', no inspections — same rule as the old East/West count), hours,
  "N no crew", a bar per day from the day gauges (worst crew colour; HIDDEN when there are no team
  rules — never a row of zeros), the engineers: that berth's day engineer + the night one (one night
  slot for the yard). Tapping the engineers opens the SAME picker (`WeekSupervisorsButton` got a
  `trigger` prop). Tapping the card switches berth.
- Decided NOT to show PRM / not-available counts per berth: those lists match by machine name, not
  berth, so a per-berth number would be invented. They stay on the rail, yard-wide.
- The yard-wide "⚠ N unassigned" tag is replaced by the per-berth "N no crew".
- "✕ Collapse" (an expanded day) moved to the top row.
- The rail takes 56 px of width (day columns ~95 px at 1024).

## Step 3 — pool card option 2 ("late block"): DONE (commit below)
- Left block: how late (`getOverdueHeat` colours, 🔥 for the worst), else NEW, else the priority word.
  Late AND new: the block shows the lateness, a small NEW chip says it arrived (decision).
- Name alone on line 1 (+ ⭐, same pointer/mouse/touch stops), description line 2, `#order · cycle · trade`
  line 3, status line 4 that WRAPS: STARTED, NEW, ✎ by hand, the planner's PRM tag, Not available,
  Parts (all the SAME tag components, so stale-grey / amber "due +x h" / arrived / issued all stay).
- The mockup's icons were NOT used: the status row uses the EXISTING tags (they carry rules like the
  stale grey that a bare icon would lose). Drag and right-click quick-schedule unchanged.
- Review fix: the priority stripe/letter is gone from the card; when the block shows lateness or NEW, an
  "Urgent"/"High" tag is shown on line 3 (normal/low show nothing there).

## Step 4 — real browser check (headless Chrome, private copy): DONE
- How: `scratchpad/localrun/serve.py` = the app in TESTING config (no scheduler, no outside calls),
  a throwaway SQLite file, made-up data; web dev server proxied to it. Production never touched.
- Found and fixed in the browser (tests could not see any of these):
  1. Top row still wrapped (81 px) at 1024 → shorter date ("Dec 6 – 12"), Manual/AI moved to the rail
     (opens the same switch), Actions icon-only, "Generate", pill "Draft · hidden" → ONE row (49 px).
  2. "8 no crew" slid under the engineers on the berth card → moved under the numbers.
  3. Day cards broke machine names inside words ("Termin al", "RS11 2") → one line, the CODE never cut,
     the rest ends in "…", full name on hover.
  4. Arabic: an English name on the pool card was cut at its START, hiding RS109 → `dir="auto"`.
- Result at 1024×768 (measured, `.wp-day-header` top): 268 px now, 422 px on `89c5d6d4` -> +154 px.
  Nothing overlaps, Publish visible. Busy day (inner scrollbar): name padding 4 -> 2 px so "ECH02" fits
  (box was 38 px, code 39). Stats no longer pinned to the rail bottom (it was cut at 768 px). 1440×900 and Arabic (rail on the right) checked too. Screenshots: `.playwright-mcp/*.png`
  (untracked, not committed).
- NOT changed, noticed: the existing "Engineers" strip (week pills) under the berth cards takes ~56 px.

## You lose (for the handoff)
- Rail-hidden: Manual/AI is one tap away (rail), its "AI runs this board" / "overruled" tags show inside
  that pop-up, not on the bar. The AI-hints on/off switch is gone: hints stay ON (they were on by default).
- The yard-wide "⚠ N unassigned" tag -> per-berth "N no crew". The 52 px health strip -> behind Stats.
- Auto-Schedule and Generate/Download PDF -> inside Actions (gear icon).
- Pool card: the priority letter/stripe -> a priority word only when the block shows lateness or NEW.
