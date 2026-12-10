"""
Close the day — a supervisor answers for each job (AI planner step 3, 2026-12-11).

Own file (knot 4, option C). Same blueprint, URLs under /api/work-plans.

  GET  /day-close?date=YYYY-MM-DD&berth=east|west   the day's jobs he may close
  POST /day-close/jobs/<job_id>                     {outcome, reason, remaining_hours, notes}

Open to any signed-in user, but each sees and closes ONLY what
`day_close.may_close` allows: a planner everything, a supervisor his own jobs
and his week's. A worker who supervises nothing gets an empty list, not an
error — the screen then says there is nothing for him to close.

Only a PUBLISHED week can be closed (a draft is not the crews' plan), and only
a day that has come: nobody can report on tomorrow.
"""

from datetime import datetime

from flask import jsonify, request
from flask_jwt_extended import jwt_required

from app.api.work_plans import bp
from app.exceptions.api_exceptions import ForbiddenError, NotFoundError, ValidationError
from app.extensions import db
from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
from app.services.plan_agent import day_close
from app.utils.decorators import get_current_user, planning_today

SUNDAY = 6


def _day_for(date):
    """The published planning week's day — never a background Monday plan."""
    days = (
        WorkPlanDay.query.join(WorkPlan, WorkPlan.id == WorkPlanDay.work_plan_id)
        .filter(WorkPlanDay.date == date, WorkPlan.status == "published")
        .all()
    )
    for day in days:
        if day.work_plan.week_start.weekday() == SUNDAY:
            return day
    return None


@bp.route("/day-close", methods=["GET"])
@jwt_required()
def day_close_board():
    user = get_current_user()
    raw = request.args.get("date")
    try:
        date = datetime.strptime(raw, "%Y-%m-%d").date() if raw else planning_today()
    except ValueError:
        raise ValidationError("date must be YYYY-MM-DD")
    berth = request.args.get("berth")
    if berth not in (None, "", "east", "west"):
        raise ValidationError("berth must be east or west")

    day = _day_for(date)
    if day is None:
        return jsonify(
            {
                "status": "success",
                "data": {
                    "available": False,
                    "date": date.isoformat(),
                    "jobs": [],
                    "counts": {},
                },
            }
        ), 200
    board = day_close.day_board(day, user, berth or None)
    board.update(
        available=True,
        reasons=list(day_close.REASONS),
        is_future=date > planning_today(),
    )
    return jsonify({"status": "success", "data": board}), 200


@bp.route("/day-close/jobs/<int:job_id>", methods=["POST"])
@jwt_required()
def day_close_job(job_id):
    user = get_current_user()
    job = db.session.get(WorkPlanJob, job_id)
    if job is None or job.day is None:
        raise NotFoundError("Job not found")
    if not day_close.may_close(user, job):
        raise ForbiddenError("Only a planner or this job's supervisor can close it.")
    if job.day.work_plan.status != "published":
        raise ValidationError(
            "This week is not published yet, so there is no day to close."
        )
    if job.day.date > planning_today():
        raise ValidationError("This day has not come yet.")

    data = request.get_json(silent=True) or {}
    try:
        tracking = day_close.close_job(
            job,
            user,
            data.get("outcome"),
            reason=data.get("reason"),
            remaining_hours=data.get("remaining_hours"),
            notes=data.get("notes"),
        )
    except ValueError as error:
        db.session.rollback()
        raise ValidationError(str(error))
    db.session.commit()

    truth = day_close.day_truth(
        job, day_close.sap_closed_orders([job.sap_order_number])
    )
    return jsonify(
        {
            "status": "success",
            "data": {"job_id": job.id, "status": tracking.status, **truth},
        }
    ), 200
