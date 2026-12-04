# Pick by machine (Ali, 2026-12-04)

Mockup approved: https://claude.ai/artifact/BPn4dpMbPoSoRPteJJrfkx
Ali: "build it. Make it perfect, reliable … easy to mark as must do".
Answers: breakdowns over 30 days (the sync's existing window); "everything not
done should be kept" (hand jobs too).

## What it is
Board berth bar → **Pick by machine** → pop-up:
1. Machine types (Equipment.equipment_type_2 or the letters of equipment_type),
   each: machines, open orders, hours, stopped / waiting parts / working counts.
2. Machine cards (small number tiles): orders · hours · breakdowns (30 d) ·
   days since last PM; status chip; PRM tag; "N chosen".
3. One machine: open orders grouped PM / Defects / Corrective with tick boxes
   (already-starred ones start ticked), "+ Add a job by hand" row.
Apply → ⭐ must-do marks for ticked, removes stars that were unticked.
Generate already places ⭐ first (must-do step 2).

## Data (all already on the board, one new)
- Orders: `getAvailableJobs({plan_id})` (no berth) — the SAME pool the board shows.
- Status: EQT availability (stopped), parts-status (waiting), last-pm, prm-overdue.
- NEW: breakdowns per machine — the sync already computes
  `build_breakdown_index` (BDM orders, 30 days) and throws it away. Save it
  nightly like last_pm.json → `GET /api/breakdowns`.

## Server
- `app/services/breakdown_counts.py` (save/load json) + 2 lines in sap_pool_sync.
- `app/api/breakdown_counts.py` GET /api/breakdowns (planners).
- `work_plans_must_do.py`: POST `/<plan>/must-do/bulk` {add:[], remove:[]} one
  commit; POST `/<plan>/must-do/manual` {equipment_id, description, job_type,
  estimated_hours} → SAPWorkOrder `MAN-<plan>-H<hex>` (order_type MANUAL,
  work_plan_id=plan, pending) + ⭐ mark, one commit.
- FIX: the nightly stale delete removed hand-typed (MAN-) pool rows after their
  week ended (carry-over sets work_plan_id NULL, then "not in SAP" deletes it).
  Stale delete now skips manual orders.

## Web
- `utils/machine-picker.ts` (pure: build types → machines → orders) + tests.
- `components/work-planning/MachinePicker.tsx` (button + modal, 3 steps), EN/AR.

## Verify
Backend tests: bulk add/remove, manual job + mark, permissions, manual row
survives the sync's stale delete (fails on old code), breakdowns save/load.
Web tests for the pure helper; web tsc; full backend suite alone.
