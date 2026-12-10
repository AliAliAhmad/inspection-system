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


_UNDO = {"publish": _undo_publish, "generate": _undo_generate, "star": _undo_star}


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
