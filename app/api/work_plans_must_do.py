"""
⭐ Must-do marks on a week's pool + this week's supervisors (Ali, 2026-12-04).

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


# ==================== THIS WEEK'S SUPERVISORS ====================
# Ali: one per berth for day work, one for both at night, engineers, changeable.
# Rules in app/services/week_supervisors.py.

def _supervisors_payload(plan):
    from app.models import User

    def person(user_id):
        user = db.session.get(User, user_id) if user_id else None
        return {'id': user.id, 'name': user.full_name} if user else None

    return {'east': person(plan.supervisor_east_id),
            'west': person(plan.supervisor_west_id),
            'night': person(plan.supervisor_night_id)}


@bp.route('/<int:plan_id>/supervisors', methods=['GET'])
@jwt_required()
def get_week_supervisors(plan_id):
    """The week's three; a week with none yet starts with last week's."""
    from app.services.week_supervisors import ensure_week_supervisors
    engineer_or_admin_required()
    plan = _plan_or_404(plan_id)
    if ensure_week_supervisors(plan):
        db.session.commit()
    return jsonify({'status': 'success', 'supervisors': _supervisors_payload(plan)}), 200


@bp.route('/<int:plan_id>/supervisors', methods=['PUT'])
@jwt_required()
def set_week_supervisors(plan_id):
    """Change any of {east, west, night}; null clears one. Engineers/admins only."""
    from app.services.week_supervisors import validate_supervisor_ids
    engineer_or_admin_required()
    plan = _plan_or_404(plan_id)
    try:
        changes = validate_supervisor_ids(request.get_json(silent=True) or {})
    except ValueError as e:
        raise ValidationError(str(e))
    for slot, user_id in changes.items():
        setattr(plan, slot, user_id)
    db.session.commit()
    return jsonify({'status': 'success', 'supervisors': _supervisors_payload(plan)}), 200


# ==================== AUTO CREW ON DROP ====================
# Ali, 2026-12-04: after a drop (pool -> day, day -> day) the board asks
# [Auto crew] [Leave empty]; a moved crew with men off that day gets
# [Keep crew] [Pick new crew]. Same rule as Generate (staff_one_job), so the
# button can never pick someone Generate would refuse (home berth, off, leave,
# nights).

def _job_in_plan(plan, job_id):
    from app.models import WorkPlanDay, WorkPlanJob
    job = db.session.get(WorkPlanJob, job_id)
    day = db.session.get(WorkPlanDay, job.work_plan_day_id) if job else None
    if not job or not day or day.work_plan_id != plan.id:
        raise NotFoundError('Job not found in this plan')
    return job, day


def _crew_payload(job):
    return [{'id': a.user_id, 'name': a.user.full_name if a.user else None, 'is_lead': bool(a.is_lead)}
            for a in job.assignments]


@bp.route('/<int:plan_id>/jobs/<int:job_id>/auto-crew', methods=['POST'])
@jwt_required()
def auto_crew(plan_id, job_id):
    """Fill the job's crew + lead by the Worker Assignment Rules, and its
    supervisor by berth if it has none. `replace: true` takes the current crew
    off first (their operation-line names go too, as with any removal)."""
    from app.api.work_plans import _clear_operation_assignments
    from app.services.crew_change import assert_crew_editable
    from app.services.place_one import staff_one_job
    from app.services.week_supervisors import ensure_week_supervisors, fill_missing_supervisors

    engineer_or_admin_required()
    plan = _plan_or_404(plan_id)
    job, day = _job_in_plan(plan, job_id)
    assert_crew_editable(plan, job)
    replace = bool((request.get_json(silent=True) or {}).get('replace'))

    if job.assignments and not replace:
        raise ValidationError('This job already has a crew')
    if replace:
        for a in list(job.assignments):
            _clear_operation_assignments(job.id, a.user_id)
            db.session.delete(a)
        db.session.flush()
        db.session.refresh(job)

    picked = staff_one_job(job, day)
    ensure_week_supervisors(plan)
    fill_missing_supervisors(plan, [job])
    db.session.commit()
    db.session.refresh(job)
    return jsonify({'status': 'success', 'picked': len(picked), 'crew': _crew_payload(job),
                    'supervisor_id': job.engineer_id}), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/crew-check', methods=['GET'])
@jwt_required()
def crew_check(plan_id, job_id):
    """Who of the job's current crew is off, on leave or on nights on its day."""
    from app.services.day_budget import unavailable_by_date

    engineer_or_admin_required()
    plan = _plan_or_404(plan_id)
    job, day = _job_in_plan(plan, job_id)
    away = set(unavailable_by_date(plan.week_start, plan.week_end).get(day.date, set()))
    crew = _crew_payload(job)
    off = [c for c in crew if c['id'] in away]
    return jsonify({'status': 'success', 'day': day.date.isoformat(), 'crew': crew,
                    'off': off}), 200

