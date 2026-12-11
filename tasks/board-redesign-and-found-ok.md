# Board redesign (header B + C, card 2) + "Check found OK" — plan, 2026-12-12

Ali: "(B+C, AND), 2" and "i need to add a button 'check found ok' for the defect that come from
the team inspection ... when i press it it considered done."
Mockup: https://claude.ai/artifact/3SzzADjXRYfEnc5xaNAPzx (boards HeaderB, HeaderC, Cards option 2).

## 1. Header = B + C (web only)
- Left: a slim dark TOOL RAIL (56 px): Plan (Generate), Machines (Pick by machine), Hints, then
  alert counters PRM / Down / Defects with numbers, More (PDF, Clear, Conflicts, Manual/AI) at the bottom.
- Top: ONE row: week arrows, "Draft · hidden" pill (never wraps), Plan the week, Publish, •••.
- Under it: the two BERTH CARDS (East / West): engineers (day + night, tap = change, the existing
  WeekSupervisorsButton logic), jobs + hours, 7 small load bars (day gauges), the berth's alerts.
  Tap a card = switch berth (replaces the East/West toggle).
- Removed from the screen: the old berth bar row, the Stats row, the always-open health strip
  (health moves into More → Plan stats).
- Files: new `components/work-planning/BoardToolRail.tsx`, `BerthCards.tsx`; `WorkPlanningPage.tsx`
  loses the old rows (the existing buttons' code is reused, not rewritten). EN/AR keys.

## 2. Job pool card = option 2 "Late block" (web only)
- Left block 62 px: big lateness number ("91 h late", "12 days late", "NEW" for new, none = grey).
- Right: machine name + star; description (1 line); `#order · package`; status ICONS (started,
  planner list, not available, parts) with a tooltip each (EN/AR).
- `JobsPool.tsx` card only; same data, same filters, drag unchanged.

## 3. "Check found OK" (backend + web)
- For a defect that came from an inspection (pool Defects tab, or a job on a day with a defect).
- Pool defect: `POST /api/defects/<id>/resolve` with note "Checked — found OK" (+ who, when).
- Day job with a defect: `admin-complete` with that note (it already resolves the defect) →
  green tick on the card.
- Planners only (admin + engineer), checked on the server.

## Bugs fixed first (this session)
- Mark Complete never worked (log name 'admin_completed' refused by the DB CHECK) — fixed + test.
- The board never showed a finished job — `tracking_status` in the payload + green ✓ on the card.
- Transfer / Mark Complete were shown on POOL items and sent the pool id as a plan-job id — hidden there.
- More from the Job Details audit: see the session log.
