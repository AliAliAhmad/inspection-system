# Backlog as the pool's source (option B) — Ali, 2026-12-10: "build B"

## Rule
When `sap_import/Backlog.XLSX` is NEWER than the big IW39 and the guard passes, the
Backlog is the order list:
1. An SAP order in the box (`work_plan_id` NULL) that is NOT in the Backlog leaves the
   pool (the existing stale sweep does it).
2. An order on a live plan day is never removed for absence (already true: scheduled
   orders are never in the sweep). Only CNF/TECO/CLSD closes it (removal rules).
3. `MAN-` hand jobs are never touched (`is_manual_order`, already true).
4. The big IW39 is NOT filtered: last PM, breakdowns, last completion and the removal
   rules' status index still read IW39 + Backlog merged. Only the CANDIDATE list is
   cut down to the Backlog's orders.

## Guard (overlap, not count)
covered = box SAP orders (not MAN-) whose number is in the Backlog (open OR finished
row — a finished row is SAP speaking). B runs when `covered * 5 >= pool * 4` (80%).
Empty box = no evidence -> fall back to A. Below 80% -> A + warning in the log and on
the grey pool line.

## Backlog IW49
`sap_import/Backlog IW49.XLSX`, exact folder + name. When newer than the big IW49, its
operations and hours REPLACE the big file's for each order it lists; other orders keep
the big file's. A broken file is skipped, the sync goes on. Parts feed gets the merged
operations (fresher PR links). Its arrival starts a rebuild.

## Files
- `app/services/backlog_overlay.py` — guard, source mode, Backlog IW49 reader/merge
- `app/services/sap_pool_sync.py` — filter candidates in source mode; merge IW49
- `app/api/sap_sync.py` via `is_backlog_file` — Backlog IW49 triggers a rebuild
- shared `PoolFreshness` type + `utils/pool-freshness.ts` — EN/AR grey line

## Tests (each fails with its rule off)
- missing order leaves at exactly 80%; stays at 79% (guard)
- empty box -> A
- order on a live plan day survives absence
- MAN- job survives
- Backlog IW49 gives lines to an order; older one ignored; broken one skipped
- `Backlog IW49-old.XLSX` does not trigger a rebuild

## Status
- [x] build  - [x] tests (10 new, each verified by breaking its rule)  - [x] full suite alone (1827 passed)  - [x] Change Log  - [ ] commit (needs "commit and push")
