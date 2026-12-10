"""
Work plan jobs on a day: add, schedule a SAP order, update, link an order,
remove, details, materials, move, dependencies, split, classify.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names:
these routes are registered on `work_plans.bp`, so `url_for('work_plans.X')`
and every address the web and phone call stay exactly as they were. Shared
helpers (purge_job_rows, pool_orders_query, _delete_job_record, ...) stay in
work_plans.py because other topics and services use them too.
"""

import logging
from datetime import datetime, date
from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.services.plan_agent.mode import note_hand_edit
from app.models import (Defect, Equipment, InspectionAssignment, JobDependency, Material,
                        MaterialKit, PMTemplate, SAPWorkOrder, WorkPlan, WorkPlanAssignment,
                        WorkPlanDay, WorkPlanJob, WorkPlanMaterial)
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.utils.decorators import get_current_user, get_language
from app.utils.manual_jobs import is_manual_order_number
from app.utils.roles import PLANNING_ROLES
from app.api.work_plans import (
    bp, logger, engineer_or_admin_required, MAJOR_KEYWORDS, MINOR_KEYWORDS,
    _arabic_or_original, _auto_group_equipment_jobs, _candidates_payload,
    _classify_with_gemini, _defect_ids_with_active_specialist_job, _defect_media,
    _delete_job_record, _difficulty_from_severity, _may_attach, _may_tick,
    _related_equipment_work, _validate_supervisor, assert_removable_from_published,
    create_plan_version, pool_orders_query, reanchor_job_tasks,
)


# ==================== JOBS ====================

@bp.route('/<int:plan_id>/jobs', methods=['POST'])
@jwt_required()
def add_job(plan_id):
    """
    Add a job to a work plan day. Engineers and admins only.

    Request body:
        {
            "day_id": 123,  // or "date": "2026-02-09"
            "job_type": "pm",  // pm, defect, inspection
            "berth": "east",  // east, west, both
            "equipment_id": 1,  // for pm/defect
            "defect_id": 5,  // for defect jobs
            "inspection_assignment_id": 10,  // for inspection jobs
            "sap_order_number": "1234567",
            "estimated_hours": 4.0,  // required
            "priority": "normal",
            "notes": "Optional notes"
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot add jobs to a published work plan")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    # Get the day
    day = None
    if data.get('day_id'):
        day = db.session.get(WorkPlanDay, data['day_id'])
        if not day or day.work_plan_id != plan_id:
            raise NotFoundError("Day not found in this plan")
    elif data.get('date'):
        try:
            date = datetime.strptime(data['date'], '%Y-%m-%d').date()
        except ValueError:
            raise ValidationError("Invalid date format. Use YYYY-MM-DD")
        day = WorkPlanDay.query.filter_by(work_plan_id=plan_id, date=date).first()
        if not day:
            raise NotFoundError("Day not found in this plan")
    else:
        raise ValidationError("day_id or date is required")

    # Validate required fields
    if not data.get('job_type'):
        raise ValidationError("job_type is required")
    if data.get('estimated_hours') is None:
        raise ValidationError("estimated_hours is required")

    job_type = data['job_type']
    if job_type not in ['pm', 'defect', 'inspection', 'corrective']:
        raise ValidationError("job_type must be pm, defect, inspection, or corrective")

    # Validate references based on job type
    equipment_id = data.get('equipment_id')
    defect_id = data.get('defect_id')
    inspection_assignment_id = data.get('inspection_assignment_id')

    # Corrective = a field-found fix on a piece of equipment that is NOT tied to an
    # existing defect record. It needs equipment + a description, but no defect_id.
    if job_type in ['pm', 'defect', 'corrective'] and not equipment_id:
        raise ValidationError("equipment_id is required for PM, defect, and corrective jobs")

    if job_type == 'defect' and not defect_id:
        raise ValidationError("defect_id is required for defect jobs")

    if job_type == 'corrective' and not (data.get('description') or '').strip():
        raise ValidationError("description is required for corrective jobs")

    if job_type == 'inspection' and not inspection_assignment_id:
        raise ValidationError("inspection_assignment_id is required for inspection jobs")

    # Validate references exist
    if equipment_id:
        equipment = db.session.get(Equipment, equipment_id)
        if not equipment:
            raise NotFoundError("Equipment not found")

    if defect_id:
        defect = db.session.get(Defect, defect_id)
        if not defect:
            raise NotFoundError("Defect not found")
        # Guard: a defect already assigned directly to a specialist must not
        # also be scheduled in a work plan (single home per defect).
        if _defect_ids_with_active_specialist_job([defect_id]):
            raise ValidationError(
                "This defect is already assigned to a specialist. "
                "Cancel that assignment first, or schedule a different defect."
            )

    if inspection_assignment_id:
        assignment = db.session.get(InspectionAssignment, inspection_assignment_id)
        if not assignment:
            raise NotFoundError("Inspection assignment not found")

    # For inspection jobs, always use the assignment's berth (east/west)
    # so the job lands in the correct column regardless of where the user dropped it
    effective_berth = data.get('berth')
    if inspection_assignment_id and assignment and assignment.berth:
        effective_berth = assignment.berth

    # Get next position
    max_position = db.session.query(db.func.max(WorkPlanJob.position)).filter_by(
        work_plan_day_id=day.id
    ).scalar() or 0

    # Validate difficulty if provided
    difficulty = data.get('difficulty')
    if difficulty and difficulty not in ('minor', 'major'):
        raise ValidationError("difficulty must be 'minor' or 'major'")
    # Default defect difficulty from severity so engineer-review points are accurate
    if not difficulty and job_type == 'defect' and defect is not None:
        difficulty = _difficulty_from_severity(defect.severity)

    # The job's SUPERVISOR — see SUPERVISOR_ROLES for why it is still called this.
    engineer_id = data.get('engineer_id')
    _validate_supervisor(engineer_id)

    # Auto-populate description from defect if not provided
    description = data.get('description')
    if not description and defect_id:
        defect_obj = db.session.get(Defect, defect_id)
        if defect_obj:
            description = defect_obj.description

    # Validate work_center if provided
    work_center = data.get('work_center')
    if work_center and work_center not in ('ELEC', 'MECH', 'ELME'):
        raise ValidationError("work_center must be ELEC, MECH, or ELME")

    job = WorkPlanJob(
        work_plan_day_id=day.id,
        job_type=job_type,
        berth=effective_berth,
        equipment_id=equipment_id,
        defect_id=defect_id,
        inspection_assignment_id=inspection_assignment_id,
        sap_order_number=data.get('sap_order_number'),
        description=description,
        estimated_hours=float(data['estimated_hours']),
        position=max_position + 1,
        priority=data.get('priority', 'normal'),
        notes=data.get('notes'),
        difficulty=difficulty,
        engineer_id=engineer_id,
        work_center=work_center,
    )

    db.session.add(job)
    db.session.flush()

    # Auto-attach material kit for PM jobs
    if job_type == 'pm' and equipment_id:
        try:
            from app.api.materials import find_matching_kit
            kit = find_matching_kit(equipment_id, data.get('cycle_id'))
            if kit and kit.items:
                for item in kit.items:
                    wpm = WorkPlanMaterial(
                        work_plan_job_id=job.id,
                        material_id=item.material_id,
                        quantity=item.quantity,
                        from_kit_id=kit.id
                    )
                    db.session.add(wpm)
        except Exception as e:
            import logging
            logging.getLogger('app').warning(f'Auto-kit attach failed: {e}')

    # Auto-add open defects for the same equipment (any job type triggers grouping)
    #
    # DEFAULT TRUE ON PURPOSE. Ali wants to be ASKED on the board, but this
    # endpoint has other callers and a long history of expecting the sweep. The
    # web board opts out explicitly with auto_group: false and shows him the
    # list instead; nothing that does not pass the flag changes behaviour.
    auto_group = data.get('auto_group', True) is not False
    auto_defect_count = 0
    related = []
    try:
        if auto_group:
            auto_defect_count = _auto_group_equipment_jobs(
                plan_id, day.id, equipment_id, berth=effective_berth)
        else:
            # Flush first: the job just added must be visible to the
            # already-scheduled subquery, or a dropped defect offers itself.
            db.session.flush()
            related = _candidates_payload(
                *_related_equipment_work(plan_id, equipment_id),
                language=(user.language or 'en'),
                equipment_id=equipment_id)
    except Exception as e:
        logger.warning(f'Auto-group defects failed: {e}')

    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()

    msg = 'Job added to plan'
    if auto_defect_count:
        msg += f'. {auto_defect_count} related defect(s) auto-added to the same day.'

    return jsonify({
        'status': 'success',
        'message': msg,
        'job': job.to_dict(user.language or 'en'),
        'auto_added_defects': auto_defect_count,
        'related_candidates': related,
    }), 201


@bp.route('/<int:plan_id>/schedule-sap-order', methods=['POST'])
@jwt_required()
def schedule_sap_order(plan_id):
    """
    Schedule a SAP order from the pool to a specific day.
    Creates a WorkPlanJob and marks the SAP order as scheduled.

    Request body:
        {
            "sap_order_id": 123,
            "day_id": 456,
            "position": 0  // optional
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot add jobs to a published work plan")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    sap_order_id = data.get('sap_order_id')
    day_id = data.get('day_id')

    if not sap_order_id:
        raise ValidationError("sap_order_id is required")
    if not day_id:
        raise ValidationError("day_id is required")

    # Get the SAP order
    sap_order = db.session.get(SAPWorkOrder, sap_order_id)
    # An order is schedulable if it is waiting in the shared box (work_plan_id
    # NULL) or was imported into THIS week the old way. Requiring an exact plan
    # match would make every order in the global pool unschedulable — the pool
    # would list jobs the planner then could not place.
    if not sap_order or (sap_order.work_plan_id is not None
                         and sap_order.work_plan_id != plan_id):
        raise NotFoundError("SAP order not found in the pool")

    if sap_order.status != 'pending':
        raise ValidationError("SAP order has already been scheduled")

    # A JOB LANDS IN THE COLUMN THE PLANNER DROPPED IT ON.
    #
    # This used to store `sap_order.berth` — the MACHINE's berth — and ignore the
    # column entirely. Ali, 2026-09-13: "i choose drag all related job with, but
    # not all comming or displaying in the day". They were in the day; they were
    # in the other berth's column, because WorkPlanDay.to_dict splits the payload
    # into jobs_east / jobs_west / jobs_both and the board draws each separately.
    #
    # It hit the DRAGGED job too: the optimistic card appeared in the column he
    # dropped on, then the refetch moved it to the machine's column in front of
    # him. `add_job` has always honoured the client's berth; this endpoint was the
    # odd one out.
    #
    # Optional, with the old value as the fallback, so any caller that does not
    # send a berth behaves exactly as before.
    from app.services.work_plan_generator_service import _normalize_berth
    effective_berth = _normalize_berth(data.get('berth')) or sap_order.berth

    # Get the day
    day = db.session.get(WorkPlanDay, day_id)
    if not day or day.work_plan_id != plan_id:
        raise NotFoundError("Day not found in this plan")

    # Get next position
    max_position = db.session.query(db.func.max(WorkPlanJob.position)).filter_by(
        work_plan_day_id=day.id
    ).scalar() or 0
    position = data.get('position', max_position + 1)

    # Find PM template if applicable
    pm_template = None
    pm_template_id = None
    if sap_order.job_type == 'pm' and sap_order.cycle_id:
        equipment = db.session.get(Equipment, sap_order.equipment_id)
        if equipment:
            pm_template = PMTemplate.find_for_job(equipment.equipment_type, sap_order.cycle_id)
            if pm_template:
                pm_template_id = pm_template.id

    # Create job from SAP order
    job = WorkPlanJob(
        work_plan_day_id=day.id,
        job_type=sap_order.job_type,
        berth=effective_berth,
        work_center=sap_order.work_center,
        equipment_id=sap_order.equipment_id,
        sap_order_number=sap_order.order_number,
        sap_order_type=sap_order.order_type,
        description=sap_order.description,
        cycle_id=sap_order.cycle_id,
        pm_template_id=pm_template_id,
        overdue_value=sap_order.overdue_value,
        overdue_unit=sap_order.overdue_unit,
        maintenance_base=sap_order.maintenance_base,
        planned_date=sap_order.planned_date or sap_order.required_date,
        estimated_hours=sap_order.estimated_hours,
        position=position,
        priority=sap_order.priority,
        notes=sap_order.notes
    )

    db.session.add(job)
    db.session.flush()

    # Auto-add materials from PM template
    kit_attached = None
    if pm_template:
        for tm in pm_template.materials:
            wpm = WorkPlanMaterial(
                work_plan_job_id=job.id,
                material_id=tm.material_id,
                quantity=tm.quantity
            )
            db.session.add(wpm)

    # Auto-attach material kit (if no PM template materials, or as additional kit materials)
    if job.job_type == 'pm' and job.equipment_id:
        try:
            from app.api.materials import find_matching_kit
            kit = find_matching_kit(job.equipment_id, job.cycle_id)
            if kit and kit.items:
                # Get already-added material IDs to avoid duplicates
                existing_material_ids = {tm.material_id for tm in (pm_template.materials if pm_template else [])}
                for item in kit.items:
                    if item.material_id not in existing_material_ids:
                        wpm = WorkPlanMaterial(
                            work_plan_job_id=job.id,
                            material_id=item.material_id,
                            quantity=item.quantity,
                            from_kit_id=kit.id
                        )
                        db.session.add(wpm)
                kit_attached = kit
        except Exception as e:
            import logging
            logging.getLogger('app').warning(f'Auto-kit attach failed: {e}')

    # Mark SAP order as scheduled
    sap_order.status = 'scheduled'
    sap_order.work_plan_id = plan_id  # leaves the box, into this week

    # Auto-add open defects for same equipment. Default true — see add_job.
    auto_group = data.get('auto_group', True) is not False
    auto_defect_count = 0
    related = []
    try:
        if auto_group:
            auto_defect_count = _auto_group_equipment_jobs(
                plan_id, day.id, sap_order.equipment_id,
                exclude_sap_order_id=sap_order.id, berth=effective_berth)
        else:
            db.session.flush()
            related = _candidates_payload(
                *_related_equipment_work(plan_id, sap_order.equipment_id,
                                         exclude_sap_order_id=sap_order.id),
                language=(user.language or 'en'),
                equipment_id=sap_order.equipment_id)
    except Exception as e:
        logger.warning(f'Auto-group jobs failed: {e}')

    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()

    msg = 'SAP order scheduled'
    if auto_defect_count:
        msg += f'. {auto_defect_count} related defect(s) auto-added to the same day.'

    return jsonify({
        'status': 'success',
        'message': msg,
        'job': job.to_dict(user.language or 'en'),
        'auto_added_defects': auto_defect_count,
        'related_candidates': related,
    }), 201


@bp.route('/<int:plan_id>/jobs/<int:job_id>', methods=['PUT'])
@jwt_required()
def update_job(plan_id, job_id):
    """Update a job in a work plan."""
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    # A published week is frozen — with ONE exception, Ali's, 2026-09-24: the
    # SUPERVISOR may change until the job starts, like the crew. Revise would
    # hide the whole week from every phone to change one watcher's name. The
    # exception is the field alone: sent with anything else, the old refusal.
    old_supervisor_id = job.engineer_id
    supervisor_only = set(data) == {'engineer_id'}
    if plan.status == 'published':
        if not supervisor_only:
            raise ForbiddenError("Cannot edit jobs in a published work plan")
        from app.services.crew_change import job_has_started
        if job_has_started(job):
            raise ForbiddenError(
                f"Job #{job.id} has already started — its supervisor cannot change now.")

    # Update fields
    if 'berth' in data:
        job.berth = data['berth']
    if 'estimated_hours' in data:
        job.estimated_hours = float(data['estimated_hours'])
    if 'priority' in data:
        job.priority = data['priority']
    if 'notes' in data:
        job.notes = data['notes']
    if 'position' in data:
        job.position = data['position']
    if 'sap_order_number' in data:
        # Move what is attached BEFORE the number changes, or it is orphaned.
        # See reanchor_job_tasks() for the proof; this is a live data-loss bug.
        reanchor_job_tasks(job, data['sap_order_number'])
        job.sap_order_number = data['sap_order_number']
    if 'work_center' in data:
        # Was missing entirely, so picking a Trade on an EXISTING job did
        # nothing at all and it stayed drawn under both teams.
        work_center = data['work_center']
        if work_center and work_center not in ('ELEC', 'MECH', 'ELME'):
            raise ValidationError("work_center must be ELEC, MECH, or ELME")
        job.work_center = work_center or None
    if 'difficulty' in data:
        if data['difficulty'] and data['difficulty'] not in ('minor', 'major'):
            raise ValidationError("difficulty must be 'minor' or 'major'")
        job.difficulty = data['difficulty']
    if 'engineer_id' in data:
        engineer_id = data['engineer_id']
        _validate_supervisor(engineer_id)
        job.engineer_id = engineer_id

    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()

    # On a live week the change is news to both men; in a draft nobody has
    # seen it yet. After the commit — a notification must never roll it back.
    if plan.status == 'published' and job.engineer_id != old_supervisor_id:
        from app.services.crew_change import notify_supervisor_moved
        notify_supervisor_moved(job, job.engineer_id, old_supervisor_id)

    return jsonify({
        'status': 'success',
        'message': 'Job updated',
        'job': job.to_dict(user.language or 'en')
    }), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/link-sap-order', methods=['POST'])
@jwt_required()
def link_sap_order(plan_id, job_id):
    """Attach a real SAP order number to a job that was typed by hand.

    Ali, 2026-09-10: "sometimes i make a manual job before i open the order in
    SAP then when i opened in sap i need a connection between them and the order
    number i think is the best one".

    WHY THIS IS NOT `PUT /jobs/<id>` WITH A NEW NUMBER
    =================================================

    Four things have to happen together, and the plain update does none of them:

      1. the order must actually EXIST — a typo becomes a job pinned to an order
         number nobody will ever close
      2. the notes and photos must MOVE to the new anchor (reanchor_job_tasks;
         this was live data loss)
      3. the SAP order must leave the pool, or the same work sits in the box
         twice and the related-jobs chooser offers this job to itself
      4. the day must be re-priced

    On (4), Ali's answer 2026-09-11 was "show both, sap hours win": the response
    carries his estimate AND the order's hours, and the day takes the order's —
    once SAP has the order, SAP has the number.
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    data = request.get_json() or {}
    order_number = str(data.get('order_number') or '').strip()
    if not order_number:
        raise ValidationError("order_number is required")

    if job.sap_order_number and not is_manual_order_number(job.sap_order_number):
        raise ValidationError(
            f"This job is already SAP order {job.sap_order_number}")

    order = (SAPWorkOrder.query
             .filter(SAPWorkOrder.order_number == order_number)
             .order_by(SAPWorkOrder.id.desc())
             .first())
    if order is None:
        # Deliberately not "create it anyway". The app cannot open an order in
        # SAP, so a number SAP has never heard of is a typo, and a job pinned to
        # a typo is a job nobody will ever close.
        raise NotFoundError(
            f"SAP order {order_number} is not in the system. Import it first.")

    # Already on this week's board? Then this is a duplicate of work already
    # planned, and linking would leave two rows for one order.
    clash = (WorkPlanJob.query.join(WorkPlanDay)
             .filter(WorkPlanDay.work_plan_id == plan_id,
                     WorkPlanJob.sap_order_number == order_number,
                     WorkPlanJob.id != job.id)
             .first())
    if clash:
        raise ValidationError(
            f"Order {order_number} is already on this plan. Move or delete that one first.")

    manual_hours = float(job.estimated_hours or 0)
    sap_hours = float(order.estimated_hours or 0)

    moved = reanchor_job_tasks(job, order_number)

    job.sap_order_number = order_number
    job.sap_order_type = order.order_type
    job.job_type = order.job_type or job.job_type
    if order.work_center:
        job.work_center = order.work_center
    if order.cycle_id:
        job.cycle_id = order.cycle_id
    if order.overdue_value is not None:
        job.overdue_value = order.overdue_value
        job.overdue_unit = order.overdue_unit
    if sap_hours > 0:
        job.estimated_hours = sap_hours

    # Out of the box: it is planned now, in this week.
    order.status = 'scheduled'
    order.work_plan_id = plan_id

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Linked to SAP order {order_number}',
        'job': job.to_dict(get_language(user)),
        'moved_attachments': moved,
        'hours': {
            'manual_estimate': manual_hours,
            'sap': sap_hours,
            # Which one the day is now charged. SAP wins when it has a number.
            'applied': float(job.estimated_hours or 0),
        },
    }), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/link-candidates', methods=['GET'])
@jwt_required()
def link_candidates(plan_id, job_id):
    """Orders in the pool that could be the one this hand-typed job is waiting for.

    Same machine, still in the box. Deliberately NOT matched on description:
    the yard writes in Arabic and English, and a wrong link silently fuses two
    different pieces of work. The machine narrows it; a person confirms it.
    """
    engineer_or_admin_required()

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    orders = []
    if job.equipment_id:
        orders = (pool_orders_query(plan_id)
                  .filter(SAPWorkOrder.equipment_id == job.equipment_id)
                  .order_by(SAPWorkOrder.order_number)
                  .all())

    return jsonify({
        'status': 'success',
        'already_linked': bool(job.sap_order_number
                               and not is_manual_order_number(job.sap_order_number)),
        'candidates': [{
            'order_number': o.order_number,
            'order_type': o.order_type,
            'job_type': o.job_type,
            'description': o.description or '',
            'estimated_hours': o.estimated_hours,
            'work_center': o.work_center,
        } for o in orders],
    }), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>', methods=['DELETE'])
@jwt_required()
def remove_job(plan_id, job_id):
    """Remove a job from a work plan."""
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    if plan.status == 'published':
        # The single exception — a job the planner typed in by mistake, that
        # nobody has started. See assert_removable_from_published().
        assert_removable_from_published(job)

    # ?discard=true means "I typed this wrongly", not "do it another week".
    # Default false, so dragging a job onto the pool still parks it exactly as
    # it always has.
    discard = request.args.get('discard', '').lower() in ('1', 'true', 'yes')

    _delete_job_record(plan_id, job, discard=discard)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Job deleted' if discard else 'Job removed from plan',
        'discarded': discard,
    }), 200


@bp.route('/jobs/<int:job_id>/details', methods=['GET'])
@jwt_required()
def get_job_details(job_id):
    """Everything a worker needs to understand ONE job.

    Deliberately a separate endpoint rather than more fields on /my-plan: details
    are needed for one job at a time, and putting photos, voice URLs and
    translated text on every job in the week would undo the payload trimming done
    on 2026-08-08.

    `sap` and `defect` are null when not applicable — clients branch on presence,
    not on job_type strings.
    """
    user = get_current_user()
    # Must be get_language(), not user.language: `users.language` defaults to 'en'
    # and is only ever set by an admin editing the user, so a worker who switches
    # the app to Arabic still has 'en' stored. get_language() checks ?lang= and the
    # Accept-Language header the client actually sends, then falls back to the
    # stored preference.
    language = get_language(user)

    job = db.session.get(WorkPlanJob, job_id)
    if not job:
        raise NotFoundError("Job not found")

    # A worker may only open jobs they are assigned to; admins/engineers may open
    # any. Without this, job ids could be enumerated.
    #
    # ...AND THE JOB'S SUPERVISOR, who is neither. Ali, 2026-09-23: "he should be
    # able to tap the job to see details". A supervisor may be a specialist or a
    # maintenance man (SUPERVISOR_ROLES is wider than PLANNING_ROLES), and he is
    # deliberately given no assignment row — so without this line he would tap a
    # job he is responsible for and be told "You are not assigned to this job".
    #
    # This is not a widening of powers. It lets him READ the one job he was
    # named on; enumeration is still impossible, because `engineer_id` is set by
    # a planner and cannot be guessed into.
    if user.role not in ('admin', 'engineer'):
        assigned = any(a.user_id == user.id for a in job.assignments)
        supervises = job.engineer_id == user.id
        if not assigned and not supervises:
            raise ForbiddenError("You are not assigned to this job")

    want_ar = language == 'ar'

    # The server decides whether the phone offers "Ask to change crew". One
    # rule in one place: the job's supervisor, not a planner (a planner changes
    # the crew directly on the board).
    can_request_crew_change = (user.role not in PLANNING_ROLES
                               and job.engineer_id == user.id)

    def job_desc():
        # Read from the phrase store; never call a provider here.
        #
        # This used to translate on EVERY request, uncached, through a chain of
        # AI providers that is mostly down. The same job opened twice gave
        # English once and Arabic the next time, and the Arabic itself varied.
        # That is what Ali meant by "not reliable" — not wrong, INCONSISTENT.
        #
        # A phrase is now translated once by `flask translate-phrases` and
        # remembered, so the same words always read the same way. A phrase not
        # yet in the store falls back to English, which is exactly what a dead
        # provider produced anyway.
        if not want_ar:
            return job.description
        from app.services.phrase_translation import to_arabic
        return to_arabic(job.description)

    eq = job.equipment
    equipment = None
    if eq:
        equipment = {
            'id': eq.id,
            'name': eq.name,
            'name_ar': getattr(eq, 'name_ar', None),
            'serial_number': eq.serial_number,
            'equipment_type': getattr(eq, 'equipment_type', None),
            'equipment_type_ar': getattr(eq, 'equipment_type_ar', None),
            'location': getattr(eq, 'location', None),
            'location_ar': getattr(eq, 'location_ar', None),
        }

    sap = None
    if job.sap_order_number:
        sap = {
            'order_number': job.sap_order_number,
            'order_type': job.sap_order_type,
            'work_center': getattr(job, 'work_center', None),
            'maintenance_base': job.maintenance_base,
            'cycle': job.cycle.name if job.cycle else None,
        }

    defect = None
    if job.defect:
        d = job.defect

        def _cache_ar(translated):
            d.description_ar = translated
            db.session.commit()

        defect_desc = (
            _arabic_or_original(d.description, d.description_ar, _cache_ar)
            if want_ar else d.description
        )

        inspection = None
        if getattr(d, 'inspection', None):
            insp = d.inspection
            inspection = {
                'id': insp.id,
                'date': insp.created_at.date().isoformat() if insp.created_at else None,
                'inspector': (insp.technician.display_name(language)
                              if getattr(insp, 'technician', None) else None),
            }

        media = _defect_media(d)

        # voice_transcription is stored bilingual; hand the worker their language
        # and fall back to whatever exists rather than showing nothing.
        transcription = None
        if isinstance(media['voice_transcription'], dict):
            transcription = (
                media['voice_transcription'].get(language)
                or media['voice_transcription'].get('en')
                or media['voice_transcription'].get('ar')
            )
        elif media['voice_transcription']:
            transcription = str(media['voice_transcription'])

        defect = {
            'id': d.id,
            'description': defect_desc,
            'description_en': d.description,
            'severity': d.severity,
            'category': d.category,
            'hazard_type': getattr(d, 'hazard_type', None),
            'report_source': getattr(d, 'report_source', None),
            'status': d.status,
            'due_date': d.due_date.isoformat() if d.due_date else None,
            'photo_url': media['photo_url'],
            'video_url': media['video_url'],
            'voice_note_url': media['voice_note_url'],
            'voice_transcription': transcription,
            'reported_by': (d.reported_by.display_name(language)
                            if getattr(d, 'reported_by', None) else None),
            'inspection': inspection,
        }

    return jsonify({
        'status': 'success',
        'data': {
            'id': job.id,
            'job_type': job.job_type,
            'description': job_desc(),
            'description_en': job.description,
            'estimated_hours': job.estimated_hours,
            'planned_time_hours': float(job.planned_time_hours) if job.planned_time_hours is not None else None,
            'priority': job.priority,
            'berth': job.berth,
            'day_date': job.day.date.isoformat() if job.day and job.day.date else None,
            'notes': job.notes,
            'equipment': equipment,
            'sap': sap,
            'defect': defect,
            'assignments': [
                {
                    'user_id': a.user_id,
                    'full_name': a.user.display_name(language) if a.user else None,
                    'is_lead': a.is_lead,
                }
                for a in job.assignments
            ],
            'can_request_crew_change': can_request_crew_change,
            # What this reader may DO here, so the phone offers only that.
            # Ali, 2026-09-24: a supervisor was shown Start and tick buttons
            # the server then refused. Same functions the endpoints use.
            'can_tick': _may_tick(user, job),
            'can_attach': _may_attach(user, job),
        }
    }), 200


# ==================== MATERIALS ====================

@bp.route('/<int:plan_id>/jobs/<int:job_id>/materials', methods=['POST'])
@jwt_required()
def add_material(plan_id, job_id):
    """
    Add a material to a job.

    Request body:
        {
            "material_id": 1,
            "quantity": 2.0,
            "from_kit_id": null  // Optional
        }

    OR add from kit:
        {
            "kit_id": 5
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot modify a published work plan")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    materials_added = []

    # Add from kit
    if data.get('kit_id'):
        kit = db.session.get(MaterialKit, data['kit_id'])
        if not kit:
            raise NotFoundError("Material kit not found")

        for item in kit.items:
            wpm = WorkPlanMaterial(
                work_plan_job_id=job_id,
                material_id=item.material_id,
                quantity=item.quantity,
                from_kit_id=kit.id
            )
            db.session.add(wpm)
            materials_added.append(wpm)

    # Add individual material
    elif data.get('material_id'):
        material = db.session.get(Material, data['material_id'])
        if not material:
            raise NotFoundError("Material not found")

        wpm = WorkPlanMaterial(
            work_plan_job_id=job_id,
            material_id=data['material_id'],
            quantity=data.get('quantity', 1),
            from_kit_id=data.get('from_kit_id')
        )
        db.session.add(wpm)
        materials_added.append(wpm)
    else:
        raise ValidationError("material_id or kit_id is required")

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Added {len(materials_added)} material(s) to job',
        'materials': [m.to_dict(user.language or 'en') for m in materials_added]
    }), 201


@bp.route('/<int:plan_id>/jobs/<int:job_id>/materials/<int:material_id>', methods=['DELETE'])
@jwt_required()
def remove_material(plan_id, job_id, material_id):
    """Remove a material from a job."""
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot modify a published work plan")

    wpm = db.session.get(WorkPlanMaterial, material_id)
    if not wpm or wpm.work_plan_job_id != job_id:
        raise NotFoundError("Material not found in this job")

    db.session.delete(wpm)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Material removed from job'
    }), 200


# ==================== MOVE JOB (Drag & Drop) ====================

@bp.route('/<int:plan_id>/jobs/<int:job_id>/move', methods=['POST'])
@jwt_required()
def move_job(plan_id, job_id):
    """
    Move a job to a different day (for drag & drop rescheduling).

    Request body:
        {
            "target_day_id": 123,
            "position": 0,  // Optional, for ordering within the day
            "start_time": "08:00"  // Optional, for timeline positioning
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot move jobs in a published work plan")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    data = request.get_json()
    if not data or not data.get('target_day_id'):
        raise ValidationError("target_day_id is required")

    target_day = db.session.get(WorkPlanDay, data['target_day_id'])
    if not target_day or target_day.work_plan_id != plan_id:
        raise NotFoundError("Target day not found in this plan")

    # Move to new day
    old_day_id = job.work_plan_day_id
    job.work_plan_day_id = target_day.id

    # Update position if provided
    if 'position' in data:
        job.position = data['position']
    else:
        # Get next position on target day
        max_position = db.session.query(db.func.max(WorkPlanJob.position)).filter(
            WorkPlanJob.work_plan_day_id == target_day.id,
            WorkPlanJob.id != job_id
        ).scalar() or 0
        job.position = max_position + 1

    # Update start_time if provided (for timeline view)
    if 'start_time' in data and data['start_time']:
        try:
            job.start_time = datetime.strptime(data['start_time'], '%H:%M').time()
            # Calculate end_time based on estimated_hours
            start_minutes = job.start_time.hour * 60 + job.start_time.minute
            end_minutes = start_minutes + int(job.estimated_hours * 60)
            end_hour = min(end_minutes // 60, 23)
            end_minute = end_minutes % 60
            job.end_time = datetime.strptime(f'{end_hour:02d}:{end_minute:02d}', '%H:%M').time()
        except ValueError:
            pass  # Ignore invalid time format

    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Job moved to {target_day.date.strftime("%A, %B %d")}',
        'job': job.to_dict(user.language or 'en'),
        'old_day_id': old_day_id,
        'new_day_id': target_day.id
    }), 200


# ==================== JOB DEPENDENCIES ====================

@bp.route('/<int:plan_id>/jobs/<int:job_id>/dependencies', methods=['GET'])
@jwt_required()
def get_job_dependencies(plan_id, job_id):
    """Get dependencies for a job."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    # Get jobs this job depends on
    dependencies = JobDependency.query.filter_by(job_id=job_id).all()

    # Get jobs that depend on this job
    dependents = JobDependency.query.filter_by(depends_on_job_id=job_id).all()

    return jsonify({
        'status': 'success',
        'job_id': job_id,
        'depends_on': [d.to_dict() for d in dependencies],
        'required_by': [d.to_dict() for d in dependents]
    }), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/dependencies', methods=['POST'])
@jwt_required()
def add_job_dependency(plan_id, job_id):
    """
    Add a dependency to a job.

    Request body:
        {
            "depends_on_job_id": 123,
            "dependency_type": "finish_to_start",
            "lag_minutes": 30
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    data = request.get_json()
    if not data or not data.get('depends_on_job_id'):
        raise ValidationError("depends_on_job_id is required")

    depends_on_job = db.session.get(WorkPlanJob, data['depends_on_job_id'])
    if not depends_on_job or depends_on_job.day.work_plan_id != plan_id:
        raise NotFoundError("Dependency job not found in this plan")

    if job_id == data['depends_on_job_id']:
        raise ValidationError("A job cannot depend on itself")

    # Check for circular dependency
    existing_reverse = JobDependency.query.filter_by(
        job_id=data['depends_on_job_id'],
        depends_on_job_id=job_id
    ).first()
    if existing_reverse:
        raise ValidationError("Circular dependency detected")

    # Check if already exists
    existing = JobDependency.query.filter_by(
        job_id=job_id,
        depends_on_job_id=data['depends_on_job_id']
    ).first()
    if existing:
        raise ValidationError("Dependency already exists")

    dependency = JobDependency(
        job_id=job_id,
        depends_on_job_id=data['depends_on_job_id'],
        dependency_type=data.get('dependency_type', 'finish_to_start'),
        lag_minutes=data.get('lag_minutes', 0)
    )

    db.session.add(dependency)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Dependency added',
        'dependency': dependency.to_dict()
    }), 201


@bp.route('/<int:plan_id>/jobs/<int:job_id>/dependencies/<int:dep_id>', methods=['DELETE'])
@jwt_required()
def remove_job_dependency(plan_id, job_id, dep_id):
    """Remove a dependency from a job."""
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    dependency = db.session.get(JobDependency, dep_id)
    if not dependency or dependency.job_id != job_id:
        raise NotFoundError("Dependency not found")

    db.session.delete(dependency)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Dependency removed'
    }), 200


# ==================== JOB SPLITTING ====================

@bp.route('/<int:plan_id>/jobs/<int:job_id>/split', methods=['POST'])
@jwt_required()
def split_job(plan_id, job_id):
    """
    Split a job across multiple days.

    Request body:
        {
            "parts": [
                {"day_id": 1, "hours": 4},
                {"day_id": 2, "hours": 4}
            ]
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot split jobs in a published work plan")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    data = request.get_json()
    if not data or not data.get('parts'):
        raise ValidationError("parts array is required")

    parts = data['parts']
    if len(parts) < 2:
        raise ValidationError("At least 2 parts required for splitting")

    # Validate total hours
    total_hours = sum(p.get('hours', 0) for p in parts)

    # Create new jobs for parts (keep original for first part)
    new_jobs = []
    for i, part in enumerate(parts):
        day = db.session.get(WorkPlanDay, part['day_id'])
        if not day or day.work_plan_id != plan_id:
            raise NotFoundError(f"Day {part['day_id']} not found in this plan")

        if i == 0:
            # Update original job
            job.work_plan_day_id = day.id
            job.estimated_hours = part['hours']
            job.notes = f"Part 1 of {len(parts)} - {job.notes or ''}"
            new_jobs.append(job)
        else:
            # Create new job for this part
            max_position = db.session.query(db.func.max(WorkPlanJob.position)).filter_by(
                work_plan_day_id=day.id
            ).scalar() or 0

            new_job = WorkPlanJob(
                work_plan_day_id=day.id,
                job_type=job.job_type,
                berth=job.berth,
                work_center=job.work_center,
                equipment_id=job.equipment_id,
                sap_order_number=f"{job.sap_order_number}-P{i+1}" if job.sap_order_number else None,
                sap_order_type=job.sap_order_type,
                description=job.description,
                cycle_id=job.cycle_id,
                pm_template_id=job.pm_template_id,
                estimated_hours=part['hours'],
                position=max_position + 1,
                priority=job.priority,
                notes=f"Part {i+1} of {len(parts)} - Split from job {job_id}"
            )
            db.session.add(new_job)
            db.session.flush()

            # Copy assignments
            for assignment in job.assignments:
                new_assignment = WorkPlanAssignment(
                    work_plan_job_id=new_job.id,
                    user_id=assignment.user_id,
                    is_lead=assignment.is_lead
                )
                db.session.add(new_assignment)

            new_jobs.append(new_job)

    # Create version
    create_plan_version(plan, 'updated', f'Split job {job_id} into {len(parts)} parts', user.id)

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Job split into {len(parts)} parts',
        'jobs': [j.to_dict(user.language or 'en') for j in new_jobs]
    }), 200


@bp.route('/classify-job', methods=['POST'])
@jwt_required()
def classify_job():
    """Classify a job description as minor or major."""
    user = engineer_or_admin_required()

    data = request.get_json() or {}
    description = (data.get('description') or '').strip()
    if not description:
        raise ValidationError("description is required")

    desc_lower = description.lower()
    major_hits = sum(1 for kw in MAJOR_KEYWORDS if kw in desc_lower)
    minor_hits = sum(1 for kw in MINOR_KEYWORDS if kw in desc_lower)

    # Clear keyword winner (2+ margin)
    if major_hits >= minor_hits + 2:
        return jsonify({'data': {'difficulty': 'major', 'confidence': min(0.95, 0.6 + major_hits * 0.1), 'reason': f'Matched {major_hits} major keywords vs {minor_hits} minor'}})
    if minor_hits >= major_hits + 2:
        return jsonify({'data': {'difficulty': 'minor', 'confidence': min(0.95, 0.6 + minor_hits * 0.1), 'reason': f'Matched {minor_hits} minor keywords vs {major_hits} major'}})

    # Ambiguous — try AI
    ai_result = _classify_with_gemini(description)
    if ai_result and ai_result.get('difficulty') in ('minor', 'major'):
        ai_result['source'] = 'ai'
        return jsonify({'data': ai_result})

    # Fallback: if any major hits, lean major; else default minor
    if major_hits > minor_hits:
        return jsonify({'data': {'difficulty': 'major', 'confidence': 0.4, 'reason': f'Slight major lean ({major_hits} vs {minor_hits}), AI unavailable'}})

    return jsonify({'data': {'difficulty': 'minor', 'confidence': 0.3, 'reason': 'No clear signal, defaulting to minor'}})
