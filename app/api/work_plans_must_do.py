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
from app.services.plan_agent.mode import note_hand_edit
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
    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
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



# ==================== PICK BY MACHINE ====================
# Ali, 2026-12-04: a button on the board opens machine types -> machine cards ->
# that machine's open orders; he ticks orders and presses Apply, and they become
# ⭐ must-do. Plan: tasks/pick-by-machine.md. The orders themselves come from the
# SAME pool endpoint the board uses (/available-jobs), so the picker can never
# offer something the pool would not.

MAX_BULK = 500
MANUAL_JOB_TYPES = ('pm', 'corrective')   # the two a parked hand job keeps
TRADES = ('MECH', 'ELEC', 'ELME')


@bp.route('/<int:plan_id>/machine-picker', methods=['GET'])
@jwt_required()
def machine_picker_machines(plan_id):
    """Every machine (not scrapped) with its type, berth and 30-day breakdowns —
    including machines with NO open order, so a job can be added by hand."""
    from app.models import Equipment
    from app.services import breakdown_counts
    from app.services.last_pm import machine_code

    engineer_or_admin_required()
    _plan_or_404(plan_id)
    counts = breakdown_counts.load()
    machines = []
    for eq in (Equipment.query.filter(Equipment.is_scrapped.is_(False))
               .order_by(Equipment.name).all()):
        code = machine_code(eq.name) or machine_code(eq.serial_number)
        machines.append({
            'id': eq.id,
            'name': eq.name,
            'code': code,
            'type': eq.equipment_type,
            'type_label': eq.equipment_type_2 or eq.equipment_type,
            'type_label_ar': eq.equipment_type_ar,
            'berth': eq.berth,
            'status': eq.status,
            # None = not known yet (board shows "–"), never a made-up 0.
            'breakdowns': (counts['by_machine'].get(code, 0)
                           if counts['available'] and code else None),
        })
    return jsonify({'status': 'success', 'machines': machines,
                    'breakdowns': {'available': counts['available'],
                                   'written_at': counts['written_at'],
                                   'window_days': counts['window_days']}}), 200


def _targets(items, field):
    if items is None:
        return []
    if not isinstance(items, list):
        raise ValidationError(f'{field} must be a list')
    if len(items) > MAX_BULK:
        raise ValidationError(f'At most {MAX_BULK} items in {field}')
    out = []
    for item in items:
        if not isinstance(item, dict):
            raise ValidationError(f'Each item in {field} must be an object')
        out.append(_target(item))
    return out


@bp.route('/<int:plan_id>/must-do/bulk', methods=['POST'])
@jwt_required()
def bulk_must_do(plan_id):
    """Apply from the picker: {add: [...], remove: [...]}, each item
    {sap_order_number} or {defect_id}. Only what the planner CHANGED is sent, so
    a star the picker never showed (a job already on a day) is never touched.
    All or nothing: one commit."""
    user = engineer_or_admin_required()
    _plan_or_404(plan_id)
    data = request.get_json(silent=True) or {}
    add = _targets(data.get('add'), 'add')
    remove = _targets(data.get('remove'), 'remove')
    if set(add) & set(remove):
        raise ValidationError('The same job cannot be added and removed at once')

    for order, defect_id in remove:
        WorkPlanMustDo.query.filter_by(
            work_plan_id=plan_id, sap_order_number=order, defect_id=defect_id
        ).delete()
    for order, defect_id in dict.fromkeys(add):
        exists = WorkPlanMustDo.query.filter_by(
            work_plan_id=plan_id, sap_order_number=order, defect_id=defect_id
        ).first()
        if not exists:
            db.session.add(WorkPlanMustDo(work_plan_id=plan_id, sap_order_number=order,
                                          defect_id=defect_id, created_by_id=user.id))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValidationError('Another planner changed these stars at the same moment. Try again.')
    return jsonify({'status': 'success', **_payload(plan_id)}), 200


@bp.route('/<int:plan_id>/must-do/manual', methods=['POST'])
@jwt_required()
def add_manual_must_do(plan_id):
    """"+ Add a job by hand" on a machine: a pool job with no SAP order yet,
    starred ⭐ at once. Kept until done (the sync never deletes a MAN- order);
    a real SAP order can be linked to it later (link-sap-order)."""
    import unicodedata
    from uuid import uuid4

    from app.models import Equipment, SAPWorkOrder
    from app.utils.manual_jobs import MANUAL_ORDER_PREFIX

    user = engineer_or_admin_required()
    plan = _plan_or_404(plan_id)
    data = request.get_json(silent=True) or {}

    description = unicodedata.normalize('NFC', str(data.get('description') or '')).strip()
    if not description:
        raise ValidationError('Write what the job is')
    if len(description) > 500:
        raise ValidationError('The job text is too long (500 characters at most)')
    job_type = data.get('job_type')
    if job_type not in MANUAL_JOB_TYPES:
        raise ValidationError('job_type must be pm or corrective')
    try:
        hours = float(data.get('estimated_hours'))
    except (TypeError, ValueError):
        raise ValidationError('Hours must be a number')
    if not 0.25 <= hours <= 24:
        raise ValidationError('Hours must be between 0.25 and 24')
    trade = data.get('work_center') or 'ELME'
    if trade not in TRADES:
        raise ValidationError('work_center must be MECH, ELEC or ELME')
    try:
        equipment = db.session.get(Equipment, int(data.get('equipment_id')))
    except (TypeError, ValueError):
        equipment = None
    if not equipment or equipment.is_scrapped:
        raise NotFoundError('Machine not found')

    order_number = f'{MANUAL_ORDER_PREFIX}{plan.id}-H{uuid4().hex[:8]}'
    db.session.add(SAPWorkOrder(
        work_plan_id=plan.id,          # tied to the week: the nightly sync only
        order_number=order_number,     # sweeps box rows, and never MAN- ones
        order_type='MANUAL',
        job_type=job_type,
        equipment_id=equipment.id,
        description=description,
        estimated_hours=round(hours, 2),
        priority='normal',
        berth=equipment.berth,
        work_center=trade,
        status='pending',
    ))
    db.session.add(WorkPlanMustDo(work_plan_id=plan.id, sap_order_number=order_number,
                                  created_by_id=user.id))
    db.session.commit()
    return jsonify({'status': 'success', 'order_number': order_number,
                    **_payload(plan.id)}), 201
