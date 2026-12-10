"""SAP stock on hand (mb52) beside the app's own stock — Ali, 2026-12-10.

Courier sheets fill the pages, step 2. His choice "a": SAP's number is SHOWN
BESIDE the typed one and never overwrites it. Checked on production the same
day: 7,808 materials in mb52, 7,798 match an app material by code.

  * Read EXACTLY `sap_import/mb52.XLSX`. An old `mb52 ytd.XLSX` (August) also sits
    on the server and must never be used.
  * Stock = `Unrestricted`, added up over every storage location and batch.
  * Read once per delivered file, row by row, and saved to `sap_stock.json`; every
    later request reads the saved copy. A new file is noticed by its stored path,
    so mb52 arriving never starts a pool rebuild.
  * Older than 3 days -> `stale`, and the page shows it grey. Never raises.
"""

import json
import logging
import os
from datetime import datetime, timedelta

from flask import current_app
from sqlalchemy import func

from app.models.sap_sync_file import SapSyncFile

logger = logging.getLogger(__name__)

SOURCE_FOLDER = "sap_import"
SOURCE_FILENAME = "mb52.xlsx"
CACHE_FILENAME = "sap_stock.json"
STALE_AFTER = timedelta(days=3)

COLUMNS = {
    "material": ["Material"],
    "unrestricted": ["Unrestricted"],
    "unit": ["Base Unit of Measure"],
}


def find_record():
    return (
        SapSyncFile.query.filter(
            SapSyncFile.is_current.is_(True),
            SapSyncFile.stored_path.isnot(None),
            func.lower(SapSyncFile.source_folder) == SOURCE_FOLDER,
            func.lower(SapSyncFile.source_filename) == SOURCE_FILENAME,
        )
        .order_by(SapSyncFile.received_at.desc())
        .first()
    )


def _number(value):
    if value is None:
        return 0.0
    try:
        return float(str(value).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def _code(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def parse(source):
    """{code: [unrestricted, unit, locations]} summed over every line."""
    from app.services.parts_feed import stream_rows

    totals = {}
    for row in stream_rows(source, COLUMNS):
        code = _code(row["material"])
        if not code:
            continue
        slot = totals.setdefault(code, [0.0, None, 0])
        slot[0] += _number(row["unrestricted"])
        slot[1] = slot[1] or (str(row["unit"]).strip() if row["unit"] else None)
        slot[2] += 1
    for slot in totals.values():
        slot[0] = round(slot[0], 3)
    return totals


def _cache_path():
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], "sap_sync")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, CACHE_FILENAME)


def _read_cache():
    try:
        with open(_cache_path()) as handle:
            return json.load(handle)
    except FileNotFoundError:
        return None
    except Exception:
        logger.warning("sap_stock.json unreadable, rebuilding", exc_info=True)
        return None


def _write_cache(payload):
    path = _cache_path()
    tmp = f"{path}.tmp"
    with open(tmp, "w") as handle:
        json.dump(payload, handle)
    os.replace(tmp, path)


def _app_codes():
    from app.models.material import Material

    return {(c or "").strip() for (c,) in Material.query.with_entities(Material.code)}


def current_stock(now=None):
    """What the Materials page shows. Never raises."""
    now = now or datetime.utcnow()
    try:
        record = find_record()
        if record is None:
            return {"available": False, "reason": "no sap_import/mb52.XLSX delivered"}
        cache = _read_cache()
        if not cache or cache.get("source") != record.stored_path:
            path = os.path.join(current_app.config["UPLOAD_FOLDER"], record.stored_path)
            by_code = parse(path)
            file_at = record.captured_at or record.received_at
            cache = {
                "source": record.stored_path,
                "file_at": file_at.isoformat() if file_at else None,
                "by_code": by_code,
                "not_in_app": len(set(by_code) - _app_codes()),
            }
            _write_cache(cache)
        file_at = cache.get("file_at")
        stale = (
            file_at is None
            or now - datetime.fromisoformat(file_at).replace(tzinfo=None) > STALE_AFTER
        )
        return {
            "available": True,
            "file_at": file_at,
            "stale": stale,
            "materials": len(cache["by_code"]),
            "not_in_app": cache.get("not_in_app", 0),
            "by_code": cache["by_code"],
        }
    except Exception as e:  # noqa: BLE001 — a broken file must not break the page
        # Full detail stays in the server log: the message can hold a file path,
        # and this answer goes to any signed-in user (security review, 2026-12-10).
        logger.warning("SAP stock unavailable", exc_info=True)
        return {
            "available": False,
            "reason": f"mb52 unreadable ({type(e).__name__})",
        }
