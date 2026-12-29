"""New inspection defects in the middle of the week (AI planner step 5b).

Ali, 2026-12-28: a CRITICAL or HIGH defect an inspection finds after the week
was planned goes into this week at once, from the morning check. Medium and low
wait for Friday's plan, where the generator already takes every open defect.

What counts as "new" is a STATE, not a clock window, so a skipped or failed
morning loses nothing and a second run places nothing twice:
  * found by an inspection, still open, severity critical or high;
  * reported after this week's plan was made (the newest finished weekly run,
    else the week's first day) — older ones were Friday's to place;
  * not already on a job of this week.

Placement: the first day from today on whose crew still has room in its FULL
shift (the morning head's own `_fits`), not a day the machine is blacked out.
The crew comes from the department's rules (`staff_one_job`). At most
MAX_A_MORNING a morning. Every job is one ledger action ("place"), so Undo
removes it. Nothing here raises past `place_new_defects`.
"""

import logging
from datetime import datetime, time, timedelta

from app.extensions import db
from app.models import Defect, WorkPlanAssignment, WorkPlanDay, WorkPlanJob
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent import ledger

logger = logging.getLogger(__name__)

MAX_A_MORNING = 5
SEVERITIES = ("critical", "high")
HOURS = 2.0  # the generator's own estimate for a defect repair
_RANK = {"critical": 0, "high": 1}


def week_planned_at(plan):
    """UTC moment this week's plan was made: the newest finished weekly run,
    else the week's first day at midnight Baghdad (UTC+3)."""
    run = (
        PlanAgentRun.query.filter(
            PlanAgentRun.work_plan_id == plan.id,
            PlanAgentRun.kind == "weekly",
            PlanAgentRun.status == "done",
        )
        .order_by(PlanAgentRun.started_at.desc())
        .first()
    )
    if run is not None and run.started_at is not None:
        return run.started_at
    return datetime.combine(plan.week_start, time.min) - timedelta(hours=3)


def new_defects(plan):
    """Critical / high inspection defects reported since the week was planned
    and not on any job of it, worst first then oldest first."""
    on_plan = {
        row[0]
        for row in db.session.query(WorkPlanJob.defect_id)
        .join(WorkPlanDay)
        .filter(WorkPlanDay.work_plan_id == plan.id, WorkPlanJob.defect_id.isnot(None))
        .all()
    }
    rows = Defect.query.filter(
        Defect.inspection_id.isnot(None),
        Defect.status.in_(("open", "in_progress")),
        Defect.severity.in_(SEVERITIES),
        Defect.created_at >= week_planned_at(plan),
    ).all()
    rows = [d for d in rows if d.id not in on_plan]
    return sorted(
        rows, key=lambda d: (_RANK.get(d.severity, 9), d.created_at or datetime.min)
    )


def _equipment(defect):
    if defect.equipment_direct is not None:
        return defect.equipment_direct
    return defect.inspection.equipment if defect.inspection else None


def _new_job(defect, equipment, day):
    from app.services.work_plan_generator_service import _normalize_berth

    return WorkPlanJob(
        work_plan_day_id=day.id,
        job_type="defect",
        berth=_normalize_berth(equipment.berth),
        equipment_id=equipment.id,
        defect_id=defect.id,
        description=defect.description or "",
        estimated_hours=HOURS,
        priority="urgent" if defect.severity == "critical" else "high",
        work_center="ELEC"
        if (defect.category or "").lower() == "electrical"
        else "MECH",
        position=len(day.jobs) + 1,
    )


def _tell_crew(job):
    from app.services.notification_service import NotificationService

    day = job.day.date.strftime("%Y-%m-%d")
    machine = job.equipment.name if job.equipment else ""
    told = 0
    for row in WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id).all():
        try:
            NotificationService.create_notification(
                user_id=row.user_id,
                type="work_plan",
                related_type="work_plan",
                related_id=job.day.work_plan_id,
                title="New urgent repair in your plan",
                message=f"An inspection defect on {machine} was added to {day}. Open your plan.",
                title_ar="إصلاح عاجل جديد في خطتك",
                message_ar=f"أُضيف عطل من الفحص على {machine} إلى {day}. افتح خطتك.",
            )
            told += 1
        except Exception:
            logger.warning(
                "plan agent defects: notice to user %s failed",
                row.user_id,
                exc_info=True,
            )
    return told


def place_new_defects(run, plan, today):
    """Place this morning's new critical / high defects. Returns the facts for
    the report; never raises."""
    from app.services.equipment_blackout import blocked_days
    from app.services.place_one import staff_one_job
    from app.services.plan_agent.head_daily import _fits

    facts = {"placed": [], "no_room": [], "no_machine": [], "waiting": 0, "told": 0}
    try:
        found = new_defects(plan)
        days = sorted((d for d in plan.days if d.date >= today), key=lambda d: d.date)
        for defect in found:
            if len(facts["placed"]) >= MAX_A_MORNING:
                facts["waiting"] += 1
                continue
            equipment = _equipment(defect)
            if equipment is None:
                facts["no_machine"].append(defect.id)
                continue
            blocked = blocked_days({equipment.id}, {d.date for d in days})
            target = None
            for day in days:
                if (equipment.id, day.date) in blocked:
                    continue
                probe = _new_job(defect, equipment, day)
                if _fits(
                    plan, probe, day, HOURS * 2
                ):  # 2 men: the budget's own minimum crew
                    target = day
                    break
            if target is None:
                facts["no_room"].append(defect.id)
                continue
            job = _new_job(defect, equipment, target)
            db.session.add(job)
            db.session.flush()
            staff_one_job(job, target)
            db.session.flush()
            ledger.record(
                run,
                "place",
                job_id=job.id,
                reason=f"new {defect.severity} inspection defect",
                after={"job_ids": [job.id], "defect_id": defect.id},
            )
            db.session.commit()
            facts["placed"].append(
                {
                    "defect_id": defect.id,
                    "job_id": job.id,
                    "severity": defect.severity,
                    "machine": equipment.name,
                    "date": target.date.isoformat(),
                    "crew": len(job.assignments or []),
                }
            )
            facts["told"] += _tell_crew(job)
    except Exception as error:
        logger.warning(
            "plan agent defects failed (%s)", type(error).__name__, exc_info=True
        )
        db.session.rollback()
        facts["error"] = type(error).__name__
    return facts


def report_lines(facts):
    """(english lines, arabic lines) for the morning report. Facts only."""
    en, ar = [], []
    for item in facts.get("placed") or []:
        crew_en = (
            f"{item['crew']} men" if item["crew"] else "NO CREW could be found, add men"
        )
        crew_ar = f"{item['crew']} أشخاص" if item["crew"] else "لم يوجد فريق، أضف رجالاً"
        en.append(
            f"New {item['severity']} inspection defect on {item['machine']} put on "
            f"{item['date']} ({crew_en})."
        )
        ar.append(
            f"عطل فحص جديد ({'حرج' if item['severity'] == 'critical' else 'عالٍ'}) على "
            f"{item['machine']} وُضع في {item['date']} ({crew_ar})."
        )
    if facts.get("no_room"):
        n = len(facts["no_room"])
        en.append(
            f"{n} new urgent inspection defects found no room this week — place them by hand."
        )
        ar.append(f"{n} أعطال فحص عاجلة جديدة لم تجد متسعاً هذا الأسبوع — ضعها يدوياً.")
    if facts.get("no_machine"):
        n = len(facts["no_machine"])
        en.append(
            f"{n} new urgent inspection defects have no machine linked — check them."
        )
        ar.append(f"{n} أعطال فحص عاجلة جديدة غير مرتبطة بمعدة — افحصها.")
    if facts.get("waiting"):
        en.append(
            f"{facts['waiting']} more wait for tomorrow (at most {MAX_A_MORNING} a morning)."
        )
        ar.append(
            f"{facts['waiting']} أخرى تنتظر الغد (بحد أقصى {MAX_A_MORNING} كل صباح)."
        )
    return en, ar
