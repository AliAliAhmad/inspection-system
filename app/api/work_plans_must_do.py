"""
⭐ Must-do marks on a week's pool (Ali, 2026-12-04).

"I choose what I will do this week so you add." A planner stars pool jobs; Generate
places every ⭐ job first (up to the full 8 h shift), locks it, then fills the rest
of the week from the pool as before.

A mark only says "this one, this week" — it moves nothing by itself, so it is
allowed on a draft AND a published week (a planner may star next week's jobs
while this week is already out).

Own file from the start (knot 4, option C: new work-plan features never go into
app/api/work_plans.py). Same blueprint, URLs under /api/work-plans.
"""

from flask import jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy.exc import IntegrityError

from app.api.work_plans import bp, engineer_or_admin_required
from app.exceptions.api_exceptions import NotFoundError, ValidationError
from app.extensions import db
from app.models import Defect, WorkPlan, WorkPlanMustDo


def _plan_or_404(plan_id):
    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")
    return plan


def _target(data):
    """(sap_order_number, defect_id) from the body — exactly one of them."""
    order = str(data.get("sap_order_number") or "").strip() or None
    defect_id = data.get("defect_id")
    if defect_id is not None:
        try:
            defect_id = int(defect_id)
        except (TypeError, ValueError):
            raise ValidationError("defect_id must be a number")
    if bool(order) == bool(defect_id):
        raise ValidationError("Send exactly one of sap_order_number or defect_id")
    if order and len(order) > 50:
        raise ValidationError("sap_order_number is too long")
    if defect_id and not db.session.get(Defect, defect_id):
        raise NotFoundError("Defect not found")
    return order, defect_id


def _payload(plan_id):
    marks = (
        WorkPlanMustDo.query.filter_by(work_plan_id=plan_id)
        .order_by(WorkPlanMustDo.created_at)
        .all()
    )
    return {
        "must_do": [m.to_dict() for m in marks],
        "order_numbers": [m.sap_order_number for m in marks if m.sap_order_number],
        "defect_ids": [m.defect_id for m in marks if m.defect_id],
    }


@bp.route("/<int:plan_id>/must-do", methods=["GET"])
@jwt_required()
def list_must_do(plan_id):
    """The week's ⭐ marks. Planners only."""
    engineer_or_admin_required()
    _plan_or_404(plan_id)
    return jsonify({"status": "success", **_payload(plan_id)}), 200


@bp.route("/<int:plan_id>/must-do", methods=["POST"])
@jwt_required()
def add_must_do(plan_id):
    """Star one pool item for this week. Starring it twice is not an error."""
    user = engineer_or_admin_required()
    _plan_or_404(plan_id)
    order, defect_id = _target(request.get_json(silent=True) or {})

    existing = WorkPlanMustDo.query.filter_by(
        work_plan_id=plan_id, sap_order_number=order, defect_id=defect_id
    ).first()
    if not existing:
        db.session.add(
            WorkPlanMustDo(
                work_plan_id=plan_id,
                sap_order_number=order,
                defect_id=defect_id,
                created_by_id=user.id,
            )
        )
        try:
            db.session.commit()
        except IntegrityError:
            # Two planners starred it at the same moment: the other press won.
            db.session.rollback()
    return jsonify({"status": "success", **_payload(plan_id)}), 200


@bp.route("/<int:plan_id>/must-do", methods=["DELETE"])
@jwt_required()
def remove_must_do(plan_id):
    """Un-star one pool item (body or query: sap_order_number OR defect_id)."""
    engineer_or_admin_required()
    _plan_or_404(plan_id)
    data = request.get_json(silent=True) or dict(request.args)
    order, defect_id = _target(data)
    WorkPlanMustDo.query.filter_by(
        work_plan_id=plan_id, sap_order_number=order, defect_id=defect_id
    ).delete()
    db.session.commit()
    return jsonify({"status": "success", **_payload(plan_id)}), 200
