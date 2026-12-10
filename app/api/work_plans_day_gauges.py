"""
Crew fuel gauge for the planning board (Ali, 2026-12-10).

Its own file (knot 4, option C: new work-plan features never go into
app/api/work_plans.py). Same blueprint. Read-only, planners only.
"""

from flask import jsonify
from flask_jwt_extended import jwt_required

from app.api.work_plans import bp, engineer_or_admin_required
from app.exceptions.api_exceptions import NotFoundError
from app.extensions import db
from app.models import WorkPlan


@bp.route("/<int:plan_id>/day-gauges", methods=["GET"])
@jwt_required()
def day_gauges(plan_id):
    """How full each crew is on each day: used vs men x 6 h (and men x 8 h)."""
    engineer_or_admin_required()
    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    from app.services.day_gauges import week_gauges

    gauges = week_gauges(plan)
    return jsonify(
        {
            "status": "success",
            "data": {
                "available": gauges is not None,
                "days": {str(day_id): rows for day_id, rows in (gauges or {}).items()},
            },
        }
    ), 200
