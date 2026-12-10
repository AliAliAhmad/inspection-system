"""IK17 meter readings -> the Running hours page (Ali, 2026-12-10: "OK step 1").

The courier's IK17 is SAP's own meter readings. The nightly rebuild already reads
it for PM priority; this adds those readings to `running_hours_readings`, so a
machine nobody inspected still shows its hours.

ALI'S RULES
  * The sheet fills only what is empty (2b): a SAP reading is added only when the
    machine has NO reading of any kind on that date. A person's reading is never
    replaced.
  * History is never changed (3): rows are only ADDED, never edited or deleted,
    and never dated before the machine's newest reading — the past stays as is.
  * Typing stays allowed (3b): the page is unchanged.

RELIABILITY
  * A reading LOWER than the last one kept (a meter swap: TT033 8,974 -> 3,161)
    is skipped and named in the report. A person decides.
  * A reading dated after today is bad data and skipped.
  * Two readings on one day: the last of the day is used.

Stored as source='meter' (a CHECK constraint allows only manual/meter/estimated,
and IK17 IS the meter) with notes = SAP_NOTE, which is how the screens tell a SAP
reading from a person's.
"""

import logging
from datetime import date, datetime

from app.extensions import db

logger = logging.getLogger(__name__)

SAP_NOTE = "SAP IK17"


def _day(value):
    return value.date() if isinstance(value, datetime) else value


def plan_readings(meter_index, equipment_by_code, existing, today):
    """Which IK17 readings to add. Pure: no database.

    meter_index: {plant code: [(taken_on, reading), ...]} oldest first.
    equipment_by_code: {plant code: equipment id}.
    existing: {equipment id: {"latest_day": date|None, "latest_hours": float|None}}.
    Returns (to_add [(equipment id, day, hours)], report).
    """
    to_add, backward, unknown = [], [], 0
    for code, readings in meter_index.items():
        equipment_id = equipment_by_code.get(code)
        if not equipment_id:
            unknown += 1
            continue
        # Last reading of each day wins.
        by_day = {}
        for taken_on, reading in readings:
            by_day[_day(taken_on)] = float(reading)
        have = existing.get(equipment_id) or {}
        latest_day = have.get("latest_day")
        last_hours = have.get("latest_hours")
        for day in sorted(by_day):
            hours = by_day[day]
            if day > today:
                continue
            if latest_day is not None and day <= latest_day:
                # Never into the past — which also covers "a reading already
                # exists that day", since that day is on or before the newest.
                continue
            if last_hours is not None and hours < last_hours:
                backward.append(
                    {
                        "machine": code,
                        "date": day.isoformat(),
                        "sap_hours": hours,
                        "last_kept": last_hours,
                    }
                )
                continue
            to_add.append((equipment_id, day, hours))
            latest_day, last_hours = day, hours
    report = {
        "added": len(to_add),
        "machines_not_in_app": unknown,
        "skipped_backward": len(backward),
        "backward": backward[:50],
    }
    return to_add, report


def _existing(equipment_ids):
    from app.models.running_hours import RunningHoursReading

    out = {}
    if not equipment_ids:
        return out
    rows = (
        db.session.query(
            RunningHoursReading.equipment_id,
            RunningHoursReading.recorded_at,
            RunningHoursReading.hours,
        )
        .filter(RunningHoursReading.equipment_id.in_(equipment_ids))
        .all()
    )
    for equipment_id, recorded_at, hours in rows:
        if recorded_at is None:
            continue
        day = recorded_at.date()
        slot = out.setdefault(
            equipment_id,
            {"latest_day": None, "latest_hours": None, "_at": None},
        )
        at = recorded_at.replace(tzinfo=None)
        if slot["_at"] is None or at > slot["_at"]:
            slot.update(_at=at, latest_day=day, latest_hours=hours)
    return out


def import_ik17_readings(meter_index, author_id, today=None, dry_run=False):
    """Add tonight's IK17 readings. Commits its own rows. Never raises."""
    from app.models import Equipment
    from app.models.running_hours import RunningHoursReading
    from app.services.sap_pool_sync import _equipment_lookup

    try:
        if not meter_index:
            return {"added": 0, "reason": "no IK17 readings"}
        if author_id is None:
            return {"added": 0, "reason": "no user to stamp SAP readings with"}
        today = today or date.today()
        if isinstance(today, str):
            today = date.fromisoformat(today[:10])
        lookup = _equipment_lookup(set(meter_index))
        ids = set(lookup.values())
        scrapped = (
            {
                row.id
                for row in Equipment.query.filter(
                    Equipment.id.in_(ids), Equipment.is_scrapped.is_(True)
                )
            }
            if ids
            else set()
        )
        lookup = {code: eid for code, eid in lookup.items() if eid not in scrapped}
        to_add, report = plan_readings(
            meter_index, lookup, _existing(set(lookup.values())), today
        )
        if not dry_run and to_add:
            db.session.add_all(
                RunningHoursReading(
                    equipment_id=equipment_id,
                    hours=hours,
                    recorded_at=datetime.combine(day, datetime.min.time()),
                    recorded_by_id=author_id,
                    source="meter",
                    notes=SAP_NOTE,
                )
                for equipment_id, day, hours in to_add
            )
            db.session.commit()
        if report["skipped_backward"]:
            logger.warning(
                "IK17 readings skipped (meter went backwards): %s",
                report["backward"][:10],
            )
        logger.info("IK17 readings: %s added", report["added"])
        return report
    except Exception as e:  # noqa: BLE001 — must never stop the pool rebuild
        db.session.rollback()
        logger.warning("IK17 readings import failed: %s", e)
        return {"added": 0, "reason": f"failed: {type(e).__name__}: {e}"[:300]}
