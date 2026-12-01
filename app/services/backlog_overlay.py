"""The courier's Backlog.XLSX as a spare key for a late IW39.

Ali, 2026-12-01: "sometimes the IW39 is not read or not updated but this is
updated". `sap_import/Backlog.XLSX` is an IW39 export in IW39's own layout —
every one of IW39_COLUMNS is in it — covering recent orders only (499 rows on
2026-11-29, against IW39's ~19,000). It arrives on its own clock.

THE RULE HE APPROVED: when the backlog is NEWER than the IW39 being used, its
OPEN orders are laid over IW39's — a new order is added, a changed status or
text replaces IW39's stale copy. It never closes or removes anything:

  * Only rows the parser's own `is_plannable_status` calls open are used. The
    file also carries finished orders ('REL  CNF ...'); those are dropped here,
    so a closed backlog row can never stand in for an IW39 row that is open.
  * An order MISSING from the backlog keeps IW39's row. The backlog covers a
    few weeks, so absence means nothing — the same reason the removal rules
    ignore absence.
  * IW39 stays the boss. The moment an IW39 newer than the backlog arrives, the
    backlog is not read at all.

Using the backlog's FINISHED rows to take work off early is a separate decision
Ali has not made. Until he does, this module must keep throwing them away.

It covers a STALE IW39, not a missing or unreadable one: with no IW39 the sync
still skips. Running on 499 rows alone would make the stale sweep empty the pool.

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


def is_backlog_file(source_filename):
    """Is this the courier's backlog file? (Name only — any folder.)"""
    return (source_filename or "").strip().lower() == BACKLOG_FILENAME


def find_backlog_record():
    """The current `sap_import/Backlog.XLSX`, or None."""
    from sqlalchemy import func

    return (
        SapSyncFile.query.filter(
            SapSyncFile.is_current.is_(True),
            SapSyncFile.stored_path.isnot(None),
            func.lower(SapSyncFile.source_folder) == BACKLOG_FOLDER,
            func.lower(SapSyncFile.source_filename) == BACKLOG_FILENAME,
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
    usable = backlog[is_open & (keys != "")].copy()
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
        "backlog_open_rows": len(usable),
        "orders_added": len(usable_keys - known),
        "orders_refreshed": len(usable_keys & known),
        "finished_rows_ignored": int((~is_open).sum()),
    }
    return merged, counts


def apply_backlog(iw39_frame, iw39_record):
    """Lay a newer backlog over IW39. Never raises.

    Returns (frame, report). The report always says whether the backlog was
    used and, if not, why — a grey note on the board reads it.
    """
    record = find_backlog_record()
    report = {
        "used": False,
        "backlog_file_at": _iso(file_time(record)),
        "iw39_file_at": _iso(file_time(iw39_record)),
    }
    if record is None:
        report["reason"] = "no sap_import/Backlog.XLSX delivered"
        return iw39_frame, report
    if not is_newer(record, iw39_record):
        report["reason"] = "backlog is not newer than IW39"
        return iw39_frame, report

    try:
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], record.stored_path)
        with open(path, "rb") as handle:
            backlog_frame = load_iw39(handle.read())
        merged, counts = overlay_open_orders(iw39_frame, backlog_frame)
    except Exception as e:  # noqa: BLE001 — a broken spare key must not stop the sync
        logger.warning("Backlog overlay skipped: %s", e)
        report["reason"] = f"backlog unreadable: {type(e).__name__}: {e}"[:300]
        return iw39_frame, report

    report.update(counts, used=True, reason="backlog is newer than IW39")
    logger.info("Backlog overlay: %s", report)
    return merged, report
