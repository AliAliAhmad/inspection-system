"""The agent's ledger: every change, before and after, so a run can be undone.

Why not the app's own "restore version": it refuses a published week and its
snapshot keeps only job, day and crew. The agent publishes, so it keeps its own
record instead — one `PlanAgentAction` per change, replayed BACKWARDS by Undo.

What Undo cannot do, and says so instead of pretending:
  * a job someone has STARTED since is left where it is and named;
  * a notice already sent cannot be unsent — a "plan withdrawn" notice follows.
"""

import json
import logging
from datetime import datetime

from app.extensions import db
from app.models.plan_agent import PlanAgentAction, PlanAgentRun

logger = logging.getLogger(__name__)


def start_run(kind, plan_id=None, triggered_by_id=None):
    run = PlanAgentRun(
        kind=kind,
        work_plan_id=plan_id,
        status="running",
        triggered_by_id=triggered_by_id,
        started_at=datetime.utcnow(),
    )
    db.session.add(run)
    db.session.commit()
    return run


def record(run, tool, reason=None, job_id=None, order=None, before=None, after=None):
    """One change the run made. Flushes; the run's own commit saves it."""
    seq = (
        db.session.query(db.func.max(PlanAgentAction.seq))
        .filter(PlanAgentAction.run_id == run.id)
        .scalar()
        or 0
    ) + 1
    action = PlanAgentAction(
        run_id=run.id,
        seq=seq,
        tool=tool,
        reason=reason,
        job_id=job_id,
        sap_order_number=order,
        before=json.dumps(before) if before is not None else None,
        after=json.dumps(after) if after is not None else None,
    )
    db.session.add(action)
    db.session.flush()
    return action


def finish(run, status, report_en=None, report_ar=None, summary=None):
    run.status = status
    run.ended_at = datetime.utcnow()
    run.report_en = report_en
    run.report_ar = report_ar
    if summary is not None:
        run.summary = json.dumps(summary)
    db.session.commit()
    return run


def is_latest_live_run(run):
    """Only the newest run still standing on a week may be undone: undoing an
    older one underneath a newer one would pull the floor out from under it."""
    newer = PlanAgentRun.query.filter(
        PlanAgentRun.work_plan_id == run.work_plan_id,
        PlanAgentRun.status == "done",
        PlanAgentRun.id > run.id,
    ).first()
    return newer is None


# ── Undo, one tool at a time ────────────────────────────────────────────────


def _undo_publish(action, plan, result):
    if plan is None or plan.status != "published":
        return
    from app.services.notification_service import NotificationService

    plan.status = "draft"
    week = plan.week_start.strftime("%Y-%m-%d")
    people = {
        a.user_id for day in plan.days for job in day.jobs for a in job.assignments
    }
    for uid in people:
        NotificationService.create_notification(
            user_id=uid,
            type="work_plan",
            related_type="work_plan",
            related_id=plan.id,
            title="Work Plan Withdrawn",
            message=f"The work plan for week {week} was withdrawn and is being planned again.",
            title_ar="تم سحب خطة العمل",
            message_ar=f"تم سحب خطة العمل لأسبوع {week} ويُعاد تخطيطها الآن.",
        )
    result["unpublished"] = True


def _undo_generate(action, plan, result):
    from app.api.work_plans import purge_job_rows
    from app.models import SAPWorkOrder, WorkPlanJob
    from app.services.crew_change import job_has_started

    after = json.loads(action.after) if action.after else {}
    for job_id in after.get("job_ids", []):
        job = db.session.get(WorkPlanJob, job_id)
        if job is None:
            continue  # SAP closed it, or a person removed it
        if job_has_started(job):
            result["kept_started"].append(
                {
                    "job_id": job.id,
                    "sap_order_number": job.sap_order_number,
                    "description": (job.description or "")[:80],
                }
            )
            continue
        order = job.sap_order_number
        purge_job_rows(job)
        if order:
            SAPWorkOrder.query.filter(SAPWorkOrder.order_number == order).update(
                {"status": "pending", "work_plan_id": None}, synchronize_session=False
            )
        result["removed"] += 1


def _undo_star(action, plan, result):
    """A star the AI head set: take it off again. A person's stars are never
    in the ledger, so they are never touched."""
    from app.models import WorkPlanMustDo

    after = json.loads(action.after) if action.after else {}
    mark = db.session.get(WorkPlanMustDo, after.get("must_do_id")) if after.get("must_do_id") else None
    if mark is not None:
        db.session.delete(mark)
        result["stars_removed"] = result.get("stars_removed", 0) + 1


def _undo_ripple(chain, plan, result):
    """Jobs `make_room` slid to a later day go back to the day they came from.
    One that went back to the pool ("box") is not re-planned: it is counted."""
    from datetime import date as date_type

    from app.models import WorkPlanJob
    from app.services.crew_change import job_has_started

    days = {d.date.isoformat(): d for d in (plan.days if plan else [])}
    for step in chain or []:
        if step.get("to") == "box":
            result["back_in_pool"] = result.get("back_in_pool", 0) + 1
            continue
        origin = step.get("from")
        origin = origin.isoformat() if isinstance(origin, date_type) else str(origin or "")
        job = db.session.get(WorkPlanJob, step.get("job_id"))
        if job is None or origin not in days or job_has_started(job):
            continue
        job.work_plan_day_id = days[origin].id


def _undo_move(action, plan, result):
    """The daily run moved an unreported job to today: put it back on its day."""
    from app.models import WorkPlanDay, WorkPlanJob
    from app.services.crew_change import job_has_started

    before = json.loads(action.before) if action.before else {}
    after = json.loads(action.after) if action.after else {}
    job = db.session.get(WorkPlanJob, action.job_id) if action.job_id else None
    if job is not None:
        if job_has_started(job):
            result["kept_started"].append(
                {"job_id": job.id, "sap_order_number": job.sap_order_number,
                 "description": (job.description or "")[:80]})
        elif before.get("day_id") and db.session.get(WorkPlanDay, before["day_id"]):
            job.work_plan_day_id = before["day_id"]
            result["moved_back"] = result.get("moved_back", 0) + 1
    _undo_ripple(after.get("ripple"), plan, result)


def _undo_carry(action, plan, result):
    """The daily run carried an unfinished job: take the carried part away again.
    The person's own answer on the original day was never changed."""
    from app.api.work_plans import purge_job_rows
    from app.models import WorkPlanCarryOver, WorkPlanJob, WorkPlanJobTracking
    from app.services.crew_change import job_has_started

    after = json.loads(action.after) if action.after else {}
    new_job = db.session.get(WorkPlanJob, after.get("new_job_id")) if after.get("new_job_id") else None
    if new_job is not None and job_has_started(new_job):
        result["kept_started"].append(
            {"job_id": new_job.id, "sap_order_number": new_job.sap_order_number,
             "description": (new_job.description or "")[:80]})
        return
    record = (db.session.get(WorkPlanCarryOver, after["carry_over_id"])
              if after.get("carry_over_id") else None)
    if record is not None:
        db.session.delete(record)
        db.session.flush()
    if new_job is not None:
        if after.get("merged"):
            new_job.estimated_hours = after.get("old_hours")
            tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=new_job.id).first()
            if tracking is not None:
                tracking.is_carry_over = False
                tracking.original_job_id = None
        else:
            purge_job_rows(new_job)
        result["removed"] += 1
    _undo_ripple(after.get("ripple"), plan, result)


def _undo_fleet_rule(action, plan, result):
    """Put a fleet rule back as it was before the AI set it — unless a person has
    since set it, which always wins."""
    from app.models.plan_agent_fleet import PlanAgentFleetRule

    after = json.loads(action.after) if action.after else {}
    before = json.loads(action.before) if action.before else None
    row = PlanAgentFleetRule.query.filter_by(equipment_type=after.get("equipment_type")).first()
    if row is None or row.source == "human":
        return
    if before is None:
        db.session.delete(row)
    else:
        row.min_available = before.get("min_available")
        row.importance_rank = before.get("importance_rank")
        row.source = before.get("source") or "ai"
        row.note = before.get("note")
    result["fleet_rules_restored"] = result.get("fleet_rules_restored", 0) + 1


def _undo_swap(action, plan, result):
    """Put the away man back and take his replacement off — unless the job has
    started since, which keeps whoever did the work."""
    from app.models import WorkPlanJob
    from app.services.crew_change import apply_change, job_has_started

    job = db.session.get(WorkPlanJob, action.job_id) if action.job_id else None
    if job is None or job_has_started(job):
        return
    before = json.loads(action.before) if action.before else {}
    after = json.loads(action.after) if action.after else {}
    if after.get("user_id"):
        apply_change(job, remove_user_id=after["user_id"])
        db.session.flush()
    from app.api.work_plans import _assign_user_to_job
    _assign_user_to_job(job.id, before.get("user_id"), True if before.get("is_lead") else None)
    result["swaps_undone"] = result.get("swaps_undone", 0) + 1


def _undo_inspect_assign(action, plan, result):
    """Inspectors the afternoon run named (step 5b): put the rows back."""
    from app.services.plan_agent.inspectors import undo_assign

    undo_assign(action, plan, result)


_UNDO = {"inspect_assign": _undo_inspect_assign, "place": _undo_generate, "swap": _undo_swap, "fleet_rule": _undo_fleet_rule, "publish": _undo_publish, "generate": _undo_generate, "star": _undo_star,
         "move": _undo_move, "carry": _undo_carry}


def undo_run(run):
    """Reverse a finished run. Returns what was undone and what could not be."""
    from app.models import WorkPlan

    result = {"removed": 0, "unpublished": False, "kept_started": []}
    plan = db.session.get(WorkPlan, run.work_plan_id) if run.work_plan_id else None
    actions = (
        PlanAgentAction.query.filter_by(run_id=run.id)
        .order_by(PlanAgentAction.seq.desc())
        .all()
    )
    for action in actions:
        if action.undone_at is not None:
            continue
        handler = _UNDO.get(action.tool)
        if handler is not None:
            handler(action, plan, result)
        action.undone_at = datetime.utcnow()
    run.status = "undone"
    db.session.commit()
    logger.info("plan agent run %s undone: %s", run.id, result)
    return result
