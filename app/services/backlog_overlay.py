"""The courier's Backlog.XLSX as a spare key for a late IW39.

Ali, 2026-12-01: "sometimes the IW39 is not read or not updated but this is
updated". `sap_import/Backlog.XLSX` is an IW39 export in IW39's own layout —
every one of IW39_COLUMNS is in it — covering recent orders only (499 rows on
2026-11-29, against IW39's ~19,000). It arrives on its own clock.

THE RULE HE APPROVED: when the backlog is NEWER than the IW39 being used, its
rows are laid over IW39's by order number — a new order is added, a changed
status or text replaces IW39's stale copy.

  * FINISHED rows count too (Ali, 2026-12-01: "CNF orders should not be in job
    plan it should deal with it like what is dealing with the IW39"). A backlog
    row saying CNF/TECO/CLSD replaces IW39's open row, so the order leaves the
    pool and the removal rules handle it on a plan — the same path as IW39.
  * An order MISSING from the backlog: see SOURCE MODE below.
  * IW39 stays the boss. The moment an IW39 newer than the backlog arrives, the
    backlog is not read at all.

It covers a STALE IW39, not a missing or unreadable one: with no IW39 the sync
still skips.

SOURCE MODE (option B, Ali 2026-12-10: "build B")
=================================================
The 2026-12-01 belief that the backlog holds "a few weeks" was wrong: on
2026-12-09 it held 656 rows back to 2025-01-18 and every one of the 237 SAP
orders in the box. So a newer backlog is now THE order list: a box order it does
not list leaves the pool (the sync's ordinary stale sweep does it). Unchanged:
an order on a live plan day is never removed for absence (only CNF/TECO/CLSD
closes it), and a hand job (MAN-) is never touched.

THE GUARD. A half-written export must not empty the pool, so source mode runs
only when the backlog lists at least 80% of the box's SAP orders (open OR
finished row — a finished row is SAP speaking, not silence). Below that, or with
an empty box (no evidence either way), it falls back to the overlay above and
says why in the report, which the grey line on the pool shows.

The IW39 frame itself is NEVER cut down: last PM, breakdowns and the removal
rules' status index still read IW39 + backlog. Only the list of candidates is.

BACKLOG IW49. `sap_import/Backlog IW49.XLSX` is IW49's layout for the same
orders. When newer than the big IW49, its operations and hours replace the big
file's for each order it lists; every other order keeps the big file's lines.

Found by EXACT folder + name. An old `Source file/Backlog.XLSX` from October also
sits on the server; a LIKE match would pick it up.
"""

import logging
import os

from flask import current_app

from app.models.sap_sync_file import SapSyncFile
from app.services.sap_order_parser import IW39_COLUMNS, is_plannable_status, load_iw39

logger = logging.getLogger(__name__)

BACKLOG_FOLDER = "sap_import"
BACKLOG_FILENAME = "backlog.xlsx"
BACKLOG_IW49_FILENAME = "backlog iw49.xlsx"

# Source mode needs the backlog to list this share of the box's SAP orders.
# Kept as a fraction so the test is exact integer maths: covered*5 >= pool*4.
GUARD_NUMERATOR, GUARD_DENOMINATOR = 4, 5


def is_backlog_file(source_filename):
    """Is this one of the courier's two backlog files? (Name only — any folder.)"""
    return (source_filename or "").strip().lower() in (
        BACKLOG_FILENAME,
        BACKLOG_IW49_FILENAME,
    )


def find_backlog_record(filename=BACKLOG_FILENAME):
    """The current `sap_import/<filename>`, or None."""
    from sqlalchemy import func

    return (
        SapSyncFile.query.filter(
            SapSyncFile.is_current.is_(True),
            SapSyncFile.stored_path.isnot(None),
            func.lower(SapSyncFile.source_folder) == BACKLOG_FOLDER,
            func.lower(SapSyncFile.source_filename) == filename,
        )
        .order_by(SapSyncFile.received_at.desc())
        .first()
    )


def file_time(record):
    """When SAP produced the export; when it reached us if the PC did not say."""
    if record is None:
        return None
    return record.captured_at or record.received_at


def is_newer(backlog_record, iw39_record):
    """Strictly newer than the IW39 in use. Equal or unknown -> no."""
    backlog_at, iw39_at = file_time(backlog_record), file_time(iw39_record)
    if backlog_at is None or iw39_at is None:
        return False
    return backlog_at > iw39_at


def _iso(moment):
    return moment.isoformat() if moment else None


def _order_key(value):
    if value is None or isinstance(value, float):
        return ""
    return str(value).strip()


def overlay_open_orders(iw39_frame, backlog_frame):
    """IW39's rows, with the backlog's OPEN rows laid over them by order number.

    Pure: no database, no files. Returns (frame, counts).
    """
    import pandas as pd

    columns = list(IW39_COLUMNS)
    backlog = backlog_frame[columns]
    keys = backlog["Order"].map(_order_key)
    is_open = backlog["System status"].map(is_plannable_status).astype(bool)
    usable = backlog[keys != ""].copy()
    usable_keys = keys[usable.index]
    # A file can list an order twice; the last line wins, as in SAP's own sort.
    usable = usable[~usable_keys.duplicated(keep="last")]
    usable_keys = set(usable_keys)

    iw39 = iw39_frame[columns]
    iw39_keys = iw39["Order"].map(_order_key)
    known = set(iw39_keys)
    kept = iw39[~iw39_keys.isin(usable_keys)]

    merged = pd.concat([kept, usable], ignore_index=True)
    counts = {
        "backlog_rows": len(backlog),
        "backlog_orders_used": len(usable),
        "orders_added": len(usable_keys - known),
        "orders_refreshed": len(usable_keys & known),
        "finished_rows_applied": int((~is_open[usable.index]).sum()),
    }
    return merged, counts


def guard(backlog_orders, pool_orders):
    """May the backlog be the order list? Pure.

    `backlog_orders`: every order number in the backlog (any status).
    `pool_orders`: the box's SAP order numbers (hand jobs already left out).
    """
    pool = set(pool_orders)
    covered = len(pool & set(backlog_orders))
    result = {"pool_orders": len(pool), "covered": covered, "share_needed": "80%"}
    if not pool:
        result.update(passed=False, why="the pool is empty, nothing to compare")
    elif covered * GUARD_DENOMINATOR >= len(pool) * GUARD_NUMERATOR:
        result.update(passed=True, why="backlog lists enough of the pool")
    else:
        result.update(
            passed=False,
            why=f"backlog lists only {covered} of {len(pool)} pool orders",
        )
    return result


def _pool_sap_orders():
    """The box's SAP order numbers, hand jobs left out."""
    from app.models import SAPWorkOrder
    from app.utils.manual_jobs import is_manual_order

    rows = SAPWorkOrder.query.with_entities(
        SAPWorkOrder.order_number, SAPWorkOrder.order_type
    ).filter(SAPWorkOrder.work_plan_id.is_(None))
    return {number for number, kind in rows if not is_manual_order(number, kind)}


def apply_backlog(iw39_frame, iw39_record):
    """Lay a newer backlog over IW39 and decide the mode. Never raises.

    Returns (frame, report, source_orders). `source_orders` is the set of order
    numbers the backlog lists when SOURCE MODE is on, else None. It is kept out
    of the report on purpose: the report is saved and served to the board.
    """
    record = find_backlog_record()
    report = {
        "used": False,
        "backlog_file_at": _iso(file_time(record)),
        "iw39_file_at": _iso(file_time(iw39_record)),
    }
    if record is None:
        report["reason"] = "no sap_import/Backlog.XLSX delivered"
        return iw39_frame, report, None
    if not is_newer(record, iw39_record):
        report["reason"] = "backlog is not newer than IW39"
        return iw39_frame, report, None

    try:
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], record.stored_path)
        with open(path, "rb") as handle:
            backlog_frame = load_iw39(handle.read())
        merged, counts = overlay_open_orders(iw39_frame, backlog_frame)
        keys = backlog_frame["Order"].map(_order_key)
        backlog_orders = {k for k in keys if k}
        check = guard(backlog_orders, _pool_sap_orders())
    except Exception as e:  # noqa: BLE001 — a broken spare key must not stop the sync
        logger.warning("Backlog overlay skipped: %s", e)
        report["reason"] = f"backlog unreadable: {type(e).__name__}: {e}"[:300]
        return iw39_frame, report, None

    report.update(counts, used=True, reason="backlog is newer than IW39", guard=check)
    if check["passed"]:
        report["mode"] = "source"
        source_orders = backlog_orders
    else:
        report["mode"] = "overlay"
        source_orders = None
        if check["pool_orders"]:
            report["warning"] = check["why"]
            logger.warning("Backlog NOT used as the order list: %s", check["why"])
    logger.info("Backlog overlay: %s", report)
    return merged, report, source_orders


def apply_backlog_operations(hours_by_order, operations_by_order, iw49_record):
    """Lay a newer Backlog IW49 over the big IW49, order by order. Never raises.

    Returns (hours_by_order, operations_by_order, report). An order the backlog
    IW49 lists takes ITS hours and operation lines; every other order keeps the
    big file's. A broken or older file changes nothing.
    """
    from app.services.sap_order_parser import parse_operation_hours, parse_operations

    record = find_backlog_record(BACKLOG_IW49_FILENAME)
    report = {
        "used": False,
        "file_at": _iso(file_time(record)),
        "iw49_file_at": _iso(file_time(iw49_record)),
    }
    if record is None:
        report["reason"] = "no sap_import/Backlog IW49.XLSX delivered"
        return hours_by_order, operations_by_order, report
    # No big IW49 at all: the backlog's lines are better than none.
    if iw49_record is not None and not is_newer(record, iw49_record):
        report["reason"] = "backlog IW49 is not newer than IW49"
        return hours_by_order, operations_by_order, report

    try:
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], record.stored_path)
        with open(path, "rb") as handle:
            raw = handle.read()
        ops, ops_report = parse_operations(raw)
        if not ops:
            raise ValueError(f"no operations read: {ops_report}")
        hours, _ = parse_operation_hours(raw)
    except Exception as e:  # noqa: BLE001 — a broken spare file must not stop the sync
        logger.warning("Backlog IW49 skipped: %s", e)
        report["reason"] = f"backlog IW49 unreadable: {type(e).__name__}: {e}"[:300]
        return hours_by_order, operations_by_order, report

    merged_ops = dict(operations_by_order)
    merged_ops.update(ops)
    merged_hours = dict(hours_by_order)
    merged_hours.update(hours)
    report.update(
        used=True,
        reason="backlog IW49 is newer than IW49",
        orders=len(ops),
        orders_new_to_iw49=len(set(ops) - set(operations_by_order)),
    )
    logger.info("Backlog IW49: %s", report)
    return merged_hours, merged_ops, report
