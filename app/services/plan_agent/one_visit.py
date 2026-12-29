"""One visit: a machine's job joins its inspection day (AI planner step 5b).

Ali, 2026-12-28: "Move job to tomorrow". Inspection lists are made at 13:00 for
TOMORROW only, so this runs then. A machine on tomorrow's list that also has
maintenance work LATER in the same published week gets that work moved to
tomorrow — one trip to the machine instead of two.

A machine's jobs on a later day move ALL TOGETHER or not at all (moving half
would make two visits). Nothing moves when any of them:
  * is locked (a person's, a ⭐ must-do, the agent's own) or has started;
  * is one half of a split service (its order is on another day too);
  * has a man who is not working tomorrow (off, leave, nights);
or when the machine is blacked out tomorrow, or the crew has no room in its
FULL shift tomorrow (the morning head's own `_fits`).

Each moved job is one ledger "move" action, so the existing Undo puts it back.
"""

import logging
from collections import defaultdict

from app.extensions import db
from app.models import InspectionAssignment, InspectionList, WorkPlanAssignment
from app.services.plan_agent import ledger

logger = logging.getLogger(__name__)

MAX_MOVES = 10


def inspected_machines(target_date):
    """Equipment ids on any inspection list for `target_date`."""
    return {
        row.equipment_id
        for row in InspectionAssignment.query.join(InspectionList)
        .filter(InspectionList.target_date == target_date)
        .all()
        if row.equipment_id
    }


def _tell(jobs, day):
    from app.services.notification_service import NotificationService

    people = {
        a.user_id
        for a in WorkPlanAssignment.query.filter(
            WorkPlanAssignment.work_plan_job_id.in_([j.id for j in jobs])
        ).all()
    }
    date = day.date.strftime("%Y-%m-%d")
    for uid in people:
        try:
            NotificationService.create_notification(
                user_id=uid,
                type="work_plan",
                related_type="work_plan",
                related_id=day.work_plan_id,
                title="Your job moved to join an inspection",
                message=f"A job of yours moved to {date}, the day its machine is inspected. "
                "Open your plan.",
                title_ar="نُقل عملك ليتزامن مع فحص",
                message_ar=f"نُقل أحد أعمالك إلى {date}، يوم فحص المعدة. افتح خطتك.",
            )
        except Exception:
            logger.warning(
                "plan agent one visit: notice to %s failed", uid, exc_info=True
            )
    return len(people)


def join_inspections(run, day):
    """Move later work of tomorrow's inspected machines onto `day` (tomorrow, a
    day of a published week). Returns facts; never raises."""
    from app.services.crew_change import job_has_started
    from app.services.day_budget import unavailable_by_date
    from app.services.day_ripple import job_cost_man_hours
    from app.services.equipment_blackout import blocked_days
    from app.services.plan_agent.head_daily import _fits

    facts = {"moved": [], "skipped": 0, "no_room": 0, "told": 0}
    try:
        plan = day.work_plan
        machines = inspected_machines(day.date)
        if not machines:
            return facts
        away = set(
            unavailable_by_date(plan.week_start, plan.week_end).get(day.date, set())
        )
        blocked = blocked_days(machines, {day.date})
        orders_by_day = defaultdict(set)
        for d in plan.days:
            for job in d.jobs:
                if job.sap_order_number:
                    orders_by_day[job.sap_order_number].add(d.id)
        moved_jobs = []
        for later in sorted(
            (d for d in plan.days if d.date > day.date), key=lambda d: d.date
        ):
            groups = defaultdict(list)
            for job in later.jobs:
                if job.job_type != "inspection" and job.equipment_id in machines:
                    groups[job.equipment_id].append(job)
            for equipment_id, jobs in sorted(groups.items()):
                if len(moved_jobs) + len(jobs) > MAX_MOVES:
                    facts["skipped"] += 1
                    continue
                if (
                    (equipment_id, day.date) in blocked
                    or any(j.locked or job_has_started(j) for j in jobs)
                    or any(
                        len(orders_by_day.get(j.sap_order_number, ())) > 1
                        for j in jobs
                        if j.sap_order_number
                    )
                    or any(a.user_id in away for j in jobs for a in j.assignments)
                ):
                    facts["skipped"] += 1
                    continue
                befores = {
                    j.id: {"day_id": j.work_plan_day_id, "position": j.position}
                    for j in jobs
                }
                fits = True
                for job in jobs:  # one by one, so the second sees the first's hours
                    if not _fits(plan, job, day, job_cost_man_hours(job)):
                        fits = False
                        break
                    job.work_plan_day_id = day.id
                    db.session.flush()
                    db.session.expire_all()  # the gauges read the days afresh
                if not fits:
                    for job in jobs:
                        job.work_plan_day_id = befores[job.id]["day_id"]
                    db.session.flush()
                    db.session.expire_all()  # the gauges read the days afresh
                    facts["no_room"] += 1
                    continue
                for job in jobs:
                    ledger.record(
                        run,
                        "move",
                        job_id=job.id,
                        order=job.sap_order_number,
                        reason="joins its machine's inspection day",
                        before=befores[job.id],
                        after={"day_id": day.id, "ripple": []},
                    )
                db.session.commit()
                moved_jobs.extend(jobs)
                machine = jobs[0].equipment.name if jobs[0].equipment else ""
                facts["moved"].append(
                    {
                        "machine": machine,
                        "jobs": len(jobs),
                        "from": later.date.isoformat(),
                        "to": day.date.isoformat(),
                    }
                )
        facts["told"] = _tell(moved_jobs, day) if moved_jobs else 0
    except Exception as error:
        logger.warning(
            "plan agent one visit failed (%s)", type(error).__name__, exc_info=True
        )
        db.session.rollback()
        facts["error"] = type(error).__name__
    return facts


def report_lines(facts):
    en, ar = [], []
    for item in facts.get("moved") or []:
        en.append(
            f"{item['machine']}: {item['jobs']} jobs moved from {item['from']} to "
            f"{item['to']}, its inspection day — one visit."
        )
        ar.append(
            f"{item['machine']}: نُقل {item['jobs']} أعمال من {item['from']} إلى "
            f"{item['to']}، يوم فحصها — زيارة واحدة."
        )
    if facts.get("no_room"):
        en.append(
            f"{facts['no_room']} machines could not join their inspection day: no room "
            "for the crew."
        )
        ar.append(
            f"{facts['no_room']} معدات لم يمكن ضمّها إلى يوم فحصها: لا متسع للفريق."
        )
    return en, ar
