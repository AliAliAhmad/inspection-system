"""The agent names inspectors on tomorrow's inspection lists (step 5b).

Ali, 2026-12-28: "Yes, AI mode only". After the 13:00 lists are made, every row
still UNASSIGNED (no inspector named at all — a person's choice is never
touched) gets one mechanical and one electrical inspector who:
  * are active inspectors of that trade;
  * are not on approved leave that day;
  * work that shift by the roster — the SAME rule the assignments page shows
    (`roster_covers`); with no roster entry, their profile shift decides;
  * have the fewest inspections this week (Monday to Sunday of the list date).

It assigns through `InspectionListService.assign_team`, exactly as a person's
press does: the same checks, the same notices, the same `inspection` jobs on
the background Monday plans (it never moves, merges or deletes those plans).
`assign_team` also fills the other unassigned rows of the same berth, so one
pair is chosen per berth, and every row it filled is written to the ledger.

Undo puts each row back to unassigned (only while it still holds the pair the
agent chose and nothing was submitted), removes the inspection jobs the assign
made, and tells the two men.
"""

import json
import logging
from datetime import timedelta

from app.extensions import db
from app.models import (
    InspectionAssignment,
    InspectionList,
    Leave,
    RosterEntry,
    User,
    WorkPlanJob,
)
from app.services.plan_agent import ledger
from app.services.roster_shift import roster_covers

logger = logging.getLogger(__name__)

TRADES = ("mechanical", "electrical")


def _working(target_date, shift, trade):
    """Active inspectors of `trade` who work `shift` on `target_date`."""
    on_leave = {
        row.user_id
        for row in Leave.query.filter(
            Leave.status == "approved",
            Leave.date_from <= target_date,
            Leave.date_to >= target_date,
        ).all()
    }
    roster = {
        e.user_id: e.shift for e in RosterEntry.query.filter_by(date=target_date).all()
    }
    people = []
    for user in User.query.filter(
        User.is_active.is_(True), User.role == "inspector", User.specialization == trade
    ).all():
        if user.id in on_leave:
            continue
        entry = roster.get(user.id)
        if entry in ("off", "leave"):
            continue
        # No roster entry: the man's profile shift decides. The page shows that
        # shift for a person to judge; the agent cannot, so it reads it.
        if not roster_covers(entry if entry is not None else user.shift, shift):
            continue
        people.append(user)
    return people


def _week_load(target_date):
    """Inspections each man holds in the Monday-Sunday week of `target_date`."""
    monday = target_date - timedelta(days=target_date.weekday())
    load = {}
    rows = (
        InspectionAssignment.query.join(InspectionList)
        .filter(
            InspectionList.target_date >= monday,
            InspectionList.target_date <= monday + timedelta(days=6),
        )
        .all()
    )
    for row in rows:
        for uid in (row.mechanical_inspector_id, row.electrical_inspector_id):
            if uid:
                load[uid] = load.get(uid, 0) + 1
    return load


def _pick(people, load, used):
    """Fewest inspections first; a man not yet used tomorrow before one who is."""
    if not people:
        return None
    return min(people, key=lambda u: (u.id in used, load.get(u.id, 0), u.id))


def _open_rows(inspection_list):
    return [
        row
        for row in InspectionAssignment.query.filter_by(
            inspection_list_id=inspection_list.id, status="unassigned"
        ).all()
        if row.mechanical_inspector_id is None and row.electrical_inspector_id is None
    ]


def _inspection_job_ids(assignment_ids):
    if not assignment_ids:
        return set()
    return {
        j.id
        for j in WorkPlanJob.query.filter(
            WorkPlanJob.job_type == "inspection",
            WorkPlanJob.inspection_assignment_id.in_(assignment_ids),
        ).all()
    }


def fill_lists(run, target_date, author_id):
    """Name inspectors on every unassigned row of `target_date`'s lists.
    Returns facts for the report; never raises."""
    from app.services.inspection_list_service import InspectionListService

    facts = {"assigned": [], "no_one_free": [], "errors": 0}
    try:
        load = _week_load(target_date)
        for inspection_list in InspectionList.query.filter_by(
            target_date=target_date
        ).all():
            used = set()
            free = {
                trade: _working(target_date, inspection_list.shift, trade)
                for trade in TRADES
            }
            while True:
                rows = _open_rows(inspection_list)
                if not rows:
                    break
                first = rows[0]
                mech = _pick(free["mechanical"], load, used)
                elec = _pick(free["electrical"], load, used)
                if mech is None or elec is None:
                    facts["no_one_free"].append(
                        {
                            "shift": inspection_list.shift,
                            "rows": len(rows),
                            "missing": "mechanical" if mech is None else "electrical",
                        }
                    )
                    break
                before_open = {r.id for r in rows}
                jobs_before = _inspection_job_ids(before_open)
                try:
                    InspectionListService.assign_team(
                        first.id, mech.id, elec.id, author_id
                    )
                except Exception as error:  # a check refused it: name it, do not loop
                    db.session.rollback()
                    logger.warning(
                        "plan agent inspectors: assign refused (%s)",
                        type(error).__name__,
                    )
                    facts["errors"] += 1
                    break
                filled = [
                    r.id
                    for r in InspectionAssignment.query.filter(
                        InspectionAssignment.id.in_(before_open),
                        InspectionAssignment.status == "assigned",
                        InspectionAssignment.mechanical_inspector_id == mech.id,
                        InspectionAssignment.electrical_inspector_id == elec.id,
                    ).all()
                ]
                new_jobs = sorted(_inspection_job_ids(filled) - jobs_before)
                ledger.record(
                    run,
                    "inspect_assign",
                    reason=f"{inspection_list.shift} list {target_date.isoformat()}",
                    after={
                        "assignment_ids": filled,
                        "pair": [mech.id, elec.id],
                        "job_ids": new_jobs,
                        "date": target_date.isoformat(),
                    },
                )
                db.session.commit()
                for uid in (mech.id, elec.id):
                    used.add(uid)
                    load[uid] = load.get(uid, 0) + len(filled)
                facts["assigned"].append(
                    {
                        "shift": inspection_list.shift,
                        "rows": len(filled),
                        "mechanical": mech.full_name,
                        "electrical": elec.full_name,
                        "berth": first.berth,
                    }
                )
                if first.id not in filled:  # assign did not take: never spin
                    break
    except Exception as error:
        logger.warning(
            "plan agent inspectors failed (%s)", type(error).__name__, exc_info=True
        )
        db.session.rollback()
        facts["error"] = type(error).__name__
    return facts


def undo_assign(action, plan, result):
    """Ledger Undo for "inspect_assign". Registered in ledger._UNDO."""
    from app.api.work_plans import purge_job_rows
    from app.services.crew_change import job_has_started
    from app.services.inspection_list_service import InspectionListService
    from app.services.notification_service import NotificationService

    after = json.loads(action.after) if action.after else {}
    pair = after.get("pair") or []
    for row_id in after.get("assignment_ids") or []:
        row = db.session.get(InspectionAssignment, row_id)
        if (
            row is None
            or [row.mechanical_inspector_id, row.electrical_inspector_id] != pair
        ):
            continue  # a person changed it since: his choice stands
        try:
            InspectionListService.unassign_team(row_id)
            result["inspections_unassigned"] = (
                result.get("inspections_unassigned", 0) + 1
            )
        except Exception:
            db.session.rollback()
            result.setdefault("inspections_kept", []).append(row_id)
    for job_id in after.get("job_ids") or []:
        job = db.session.get(WorkPlanJob, job_id)
        if (
            job is not None
            and job.job_type == "inspection"
            and not job_has_started(job)
        ):
            purge_job_rows(job)
    for uid in pair:
        try:
            NotificationService.create_notification(
                user_id=uid,
                type="inspection_assigned",
                title="Inspection assignment withdrawn",
                message=f"Your inspection assignment for {after.get('date')} was taken back.",
                title_ar="سُحب تكليف الفحص",
                message_ar=f"سُحب تكليفك بالفحص ليوم {after.get('date')}.",
                related_type="inspection_assignment",
            )
        except Exception:
            logger.warning(
                "plan agent inspectors: undo notice to %s failed", uid, exc_info=True
            )


def report_lines(facts):
    """(english lines, arabic lines). Facts only — names are the app's own."""
    en, ar = [], []
    for item in facts.get("assigned") or []:
        en.append(
            f"Inspectors for tomorrow's {item['shift']} list ({item['rows']} machines): "
            f"{item['mechanical']} + {item['electrical']}."
        )
        ar.append(
            f"المفتشون لقائمة الغد ({item['shift']}، {item['rows']} معدات): "
            f"{item['mechanical']} + {item['electrical']}."
        )
    for gap in facts.get("no_one_free") or []:
        en.append(
            f"No free {gap['missing']} inspector for tomorrow's {gap['shift']} list — "
            f"{gap['rows']} machines still unassigned."
        )
        trade_ar = "ميكانيكي" if gap["missing"] == "mechanical" else "كهربائي"
        ar.append(
            f"لا يوجد مفتش {trade_ar} متاح لقائمة الغد ({gap['shift']}) — "
            f"{gap['rows']} معدات بلا تكليف."
        )
    if facts.get("errors"):
        en.append(
            f"{facts['errors']} assignments were refused by the app's checks — assign by hand."
        )
        ar.append(f"رفضت فحوص التطبيق {facts['errors']} تكليفات — كلِّف يدوياً.")
    return en, ar
