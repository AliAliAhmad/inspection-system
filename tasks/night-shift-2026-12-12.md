# Night shift 2026-12-12 — board redesign (header B + C, pool card 2)

Branch: `night-shift/board-redesign-2026-12-12` (from `89c5d6d4`, which is on main + production).
Plan: `tasks/board-redesign-and-found-ok.md`. Mockup: https://claude.ai/artifact/3SzzADjXRYfEnc5xaNAPzx
Ali's rules tonight: one step at a time, checks after each, commit as I go, NO push without his words.

## Questions for Ali (top, if any)
- none yet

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
- Height: days now start ~ 52 (app bar) + 44 (top row) + 74 (cards) = ~170 px (was ~244). The rail
  takes 56 px of width.

## Step 3 — pool card option 2 ("late block"): DONE (commit below)
- Left block: how late (`getOverdueHeat` colours, 🔥 for the worst), else NEW, else the priority word.
  Late AND new: the block shows the lateness, a small NEW chip says it arrived (decision).
- Name alone on line 1 (+ ⭐, same pointer/mouse/touch stops), description line 2, `#order · cycle · trade`
  line 3, status line 4 that WRAPS: STARTED, NEW, ✎ by hand, the planner's PRM tag, Not available,
  Parts (all the SAME tag components, so stale-grey / amber "due +x h" / arrived / issued all stay).
- Nothing dropped: the mockup's icons were NOT used — the existing tags carry rules (stale grey etc.)
  that a bare icon would lose. Drag and right-click quick-schedule unchanged.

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
- Result at 1024×768: days start ~30 px higher than before tonight's steps, nothing overlaps, Publish
  visible. 1440×900 and Arabic (rail on the right) checked too. Screenshots: `.playwright-mcp/*.png`
  (untracked, not committed).
- NOT changed, noticed: the existing "Engineers" strip (week pills) under the berth cards takes ~56 px.
