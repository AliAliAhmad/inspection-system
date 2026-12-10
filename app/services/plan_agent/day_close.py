"""Close the day, and the one truth about each job (AI planner step 3, 2026-12-11).

Production on 2026-12-10: 561 of 566 tracked jobs were `not_started` — the crews
do not press Start / Finish. So the app never learns what was done. Ali's answer:
the truth comes from THREE places, in this order, and is never assumed:

  1. SAP closed the order (CNF / TECO / CLSD) — read from the reconciliation
     events the nightly sync already writes;
  2. the supervisor closed the day: Done, or Not done + reason + hours left;
  3. the worker's own Start / Finish.

Anything else is `no_report`. The 19:00 auto-flag writes `incomplete /
time_ran_out` and `not_started` BY ITSELF — that is the machine guessing, so a
row it wrote still counts as `no_report` until a person answers.

A supervisor's answer is written through the SAME tracking row the worker's
buttons use, so every screen that already reads tracking sees it. Its log
entry carries `closed_by: "day_close"` so it can always be told apart.

Who may close a job: a planner (engineer / admin), the job's own supervisor,
or one of the week's supervisors (East / West / Night).
"""

from datetime import datetime

from app.extensions import db
from app.models import WorkPlanJob, WorkPlanJobTracking
from app.utils.roles import PLANNING_ROLES

REASONS = (
    "missing_parts",
    "equipment_not_accessible",
    "time_ran_out",
    "safety_concern",
    "other",
)
OUTCOMES = ("done", "not_done")

# Truth values
DONE, PARTLY, NOT_DONE, NO_REPORT = "done", "partly", "not_done", "no_report"

# SAP events that mean "SAP has closed this order" (sap_removal_rules._handle_closed).
SAP_CLOSED_EVENTS = (
    "job_completion_confirmed",
    "job_in_progress_conflict",
    "job_removed",
)


def sap_closed_orders(order_numbers):
    """The subset of these order numbers that SAP has closed."""
    from app.models.sap_reconciliation_event import SapReconciliationEvent

    numbers = {str(n) for n in order_numbers if n}
    if not numbers:
        return set()
    rows = (
        SapReconciliationEvent.query.with_entities(SapReconciliationEvent.order_number)
        .filter(
            SapReconciliationEvent.order_number.in_(numbers),
            SapReconciliationEvent.event_type.in_(SAP_CLOSED_EVENTS),
        )
        .all()
    )
    return {row[0] for row in rows}


def lines_touched(job):
    """True when a worker ran or ticked one of this job's OPERATION lines on or
    after the job's day. A line's timer never touches the job's own tracking
    row (see job_task_timer), so the tracking alone cannot say a man worked."""
    from datetime import datetime as _dt, time as _time

    from app.models import WorkPlanDay
    from app.models.work_plan_job_task import WorkPlanJobTask, anchor_for

    kind, key = anchor_for(job)
    day = db.session.get(WorkPlanDay, job.work_plan_day_id)
    since = _dt.combine(day.date, _time.min) if day and day.date else None
    for op in WorkPlanJobTask.query.filter_by(anchor_kind=kind, anchor_key=key).all():
        if not ((op.source or "manual") == "sap" or op.operation_number):
            continue
        if (op.status or "") in ("in_progress", "paused"):
            return True
        if since is not None and ((op.started_at and op.started_at >= since)
                                  or (op.is_done and op.done_at and op.done_at >= since)):
            return True
    return False


def day_truth(job, sap_closed=frozenset()):
    """{'truth', 'source', 'reason', 'remaining_hours'} for one job.

    The 19:00 auto-flag turns EVERY unfinished job into `incomplete` /
    `not_started` by itself — a running timer included. So a machine-written
    row is read by what really happened: a worker who pressed Start (or worked
    a line) means PARTLY done; nobody touching it means NO REPORT.
    """
    tracking = getattr(job, "tracking", None)
    status = tracking.status if tracking else None
    machine_guess = bool(tracking and tracking.auto_flagged)
    started = bool(tracking and tracking.started_at)

    if job.sap_order_number and str(job.sap_order_number) in sap_closed:
        return {"truth": DONE, "source": "sap", "reason": None, "remaining_hours": None}
    if status == "completed":
        return {"truth": DONE, "source": "person", "reason": None, "remaining_hours": None}
    if status in ("in_progress", "paused"):
        return {"truth": PARTLY, "source": "worker", "reason": "still_running",
                "remaining_hours": None}
    if status == "incomplete" and not machine_guess:
        remaining = float(tracking.remaining_hours) if tracking.remaining_hours is not None else None
        worked = started and (remaining is None or remaining > 0)
        return {"truth": PARTLY if worked and tracking.actual_hours else NOT_DONE,
                "source": "person", "reason": tracking.incomplete_reason_category,
                "remaining_hours": remaining}
    if started or lines_touched(job):
        # Worked on, then the day ended (the machine flagged it): partly done.
        return {"truth": PARTLY, "source": "worker", "reason": "time_ran_out",
                "remaining_hours": None}
    return {"truth": NO_REPORT, "source": None, "reason": None, "remaining_hours": None}


def may_close(user, job):
    """Planners, the job's own supervisor, or one of its week's supervisors."""
    if user is None:
        return False
    if user.role in PLANNING_ROLES:
        return True
    if job.engineer_id and job.engineer_id == user.id:
        return True
    plan = job.day.work_plan if job.day else None
    if plan is None:
        return False
    return user.id in {
        plan.supervisor_east_id,
        plan.supervisor_west_id,
        plan.supervisor_night_id,
    }


def _tracking(job):
    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).first()
    if tracking is None:
        tracking = WorkPlanJobTracking(work_plan_job_id=job.id, status="pending")
        db.session.add(tracking)
        db.session.flush()
    return tracking


def close_job(
    job, user, outcome, reason=None, remaining_hours=None, notes=None, now=None
):
    """Record a supervisor's answer for one job. Does not commit. Raises ValueError
    with a plain-words message when the answer cannot be taken."""
    from app.api.work_plan_tracking import create_log_entry

    if outcome not in OUTCOMES:
        raise ValueError("outcome must be 'done' or 'not_done'")
    now = now or datetime.utcnow()
    tracking = _tracking(job)
    if tracking.status == "completed":
        raise ValueError("This job is already finished.")
    if tracking.status in ("in_progress", "paused"):
        raise ValueError(
            "A worker's timer is still running on this job. "
            "He finishes it, or a planner corrects it, first."
        )

    notes = (notes or "").strip()[:2000] or None
    if outcome == "done":
        if not tracking.started_at:
            tracking.started_at = now
        tracking.status = "completed"
        tracking.completed_at = now
        tracking.work_notes = notes or tracking.work_notes
        tracking.actual_hours = tracking.calculate_actual_hours() or job.estimated_hours
        tracking.remaining_hours = None
        event, data = "completed", {}
        if (
            job.defect_id
            and job.defect
            and job.defect.status not in ("resolved", "closed")
        ):
            job.defect.status = "resolved"
            job.defect.resolved_at = now
            job.defect.resolution_notes = (
                notes or f"Closed with the day (work plan job {job.id})"
            )
    else:
        if reason not in REASONS:
            raise ValueError(f"reason must be one of: {', '.join(REASONS)}")
        if remaining_hours is not None:
            try:
                remaining_hours = float(remaining_hours)
            except (TypeError, ValueError):
                raise ValueError("hours left must be a number")
            if not 0 <= remaining_hours <= 99:
                raise ValueError("hours left must be between 0 and 99")
        tracking.status = "incomplete"
        tracking.completed_at = now
        tracking.incomplete_reason_category = reason
        tracking.incomplete_reason_details = notes
        tracking.remaining_hours = remaining_hours
        if tracking.started_at and not tracking.actual_hours:
            tracking.actual_hours = tracking.calculate_actual_hours()
        event, data = (
            "marked_incomplete",
            {"reason_category": reason, "remaining_hours": remaining_hours},
        )

    # A person has now answered: the 19:00 machine guess no longer stands.
    tracking.auto_flagged = False
    create_log_entry(
        job.id,
        user.id,
        event,
        {**data, "closed_by": "day_close", "outcome": outcome},
        notes=notes,
    )
    return tracking


def day_board(day, user, berth=None):
    """The jobs of one day this user may close, each with its truth. Read-only."""
    jobs = [j for j in day.jobs if j.job_type != "inspection"]
    if berth in ("east", "west"):
        jobs = [j for j in jobs if (j.berth or "both") in (berth, "both")]
    if user.role not in PLANNING_ROLES:
        jobs = [j for j in jobs if may_close(user, j)]
    closed = sap_closed_orders(j.sap_order_number for j in jobs)
    rows = []
    for job in sorted(
        jobs, key=lambda j: ((j.equipment.name if j.equipment else "") or "", j.id)
    ):
        truth = day_truth(job, closed)
        rows.append(
            {
                "job_id": job.id,
                "sap_order_number": job.sap_order_number,
                "machine": job.equipment.name if job.equipment else None,
                "description": (job.description or "")[:160],
                "berth": job.berth,
                "estimated_hours": float(job.estimated_hours)
                if job.estimated_hours is not None
                else None,
                "crew": [
                    a.user.full_name
                    for a in job.assignments
                    if getattr(a, "user", None)
                ],
                "truth": truth["truth"],
                "source": truth["source"],
                "reason": truth["reason"],
                "remaining_hours": truth["remaining_hours"],
                "can_close": truth["source"] != "sap"
                and truth["reason"] != "still_running"
                and truth["truth"] != DONE,
            }
        )
    counts = {}
    for row in rows:
        counts[row["truth"]] = counts.get(row["truth"], 0) + 1
    return {"date": day.date.isoformat(), "jobs": rows, "counts": counts}


def jobs_by_id(ids):
    return {j.id: j for j in WorkPlanJob.query.filter(WorkPlanJob.id.in_(ids)).all()}
