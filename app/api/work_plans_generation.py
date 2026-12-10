"""
Work plan generation: Generate, reject, score, preview, auto-schedule,
conflicts and validate.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names:
these routes are registered on `work_plans.bp`, so `url_for('work_plans.X')`
and every address the web and phone call stay exactly as they were.
"""

from datetime import datetime
from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.services.plan_agent.mode import refuse_if_ai_planning
from app.models import (WorkPlan, WorkPlanDay, WorkPlanJob, WorkPlanMaterial, SAPWorkOrder,
                        PMTemplate, SchedulingConflict, Equipment)
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.utils.decorators import get_current_user, planning_today as get_planning_today
from app.api.work_plans import (bp, detect_conflicts_for_plan, engineer_or_admin_required,
                                logger, pool_orders_query)


# ==================== SMART PLAN GENERATOR ====================

@bp.route('/<int:plan_id>/generate', methods=['POST'])
@jwt_required()
def generate_plan(plan_id):
    """Auto-generate a weekly work plan using the 5-step pipeline.

    Request body:
        recipe (str, optional): One of 'priority_first', 'travel_optimized',
            'team_balanced', 'pm_compliance', 'copy_last_week', 'combined'.
            Default: 'priority_first'.
        clear_existing (bool, optional): If True, wipe ALL existing jobs first.
            Default: False (only AI-generated jobs are wiped).
        step (int, optional): 1, 2, or 3 — REQUIRED when recipe='combined'.
            Step 1 = PMs + their defects. Step 2 = critical/high defects on
            equipment without PM. Step 3 = medium/low defects on equipment
            without PM.
        additive (bool, optional): If True, do NOT clear previous AI jobs at
            the start. Used for combined steps 2 and 3 to add to existing plan.
            Default: False.
    """
    # Planning-only. Placed before the try block on purpose: these handlers
    # catch bare Exception, which would turn a 403 into a 500.
    engineer_or_admin_required()
    refuse_if_ai_planning()

    data = request.get_json(silent=True) or {}
    recipe = data.get('recipe', 'priority_first')
    clear_existing = data.get('clear_existing', False)
    step = data.get('step')
    additive = data.get('additive', False)

    try:
        from app.services.work_plan_generator_service import WorkPlanGeneratorService
        result = WorkPlanGeneratorService.generate_plan(
            plan_id=plan_id,
            recipe=recipe,
            clear_existing=clear_existing,
            step=step,
            additive=additive,
        )
        return jsonify(result), 200
    except Exception as e:
        # Log the traceback, never return it — it leaks file paths and internals.
        logger.exception("Plan generation failed for plan_id=%s", plan_id)
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/<int:plan_id>/generate/reject', methods=['POST'])
@jwt_required()
def reject_generation(plan_id):
    """Remove all AI-generated jobs and reset SAP orders to pending."""
    # Planning-only. Placed before the try block on purpose: these handlers
    # catch bare Exception, which would turn a 403 into a 500.
    engineer_or_admin_required()
    refuse_if_ai_planning()

    try:
        from app.services.work_plan_generator_service import WorkPlanGeneratorService
        result = WorkPlanGeneratorService.reject_generation(plan_id)
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"Reject generation failed: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/<int:plan_id>/score', methods=['GET'])
@jwt_required()
def get_plan_score(plan_id):
    """Score an existing plan on 5 dimensions."""
    # Planning-only. Placed before the try block on purpose: these handlers
    # catch bare Exception, which would turn a 403 into a 500.
    engineer_or_admin_required()

    try:
        from app.services.work_plan_generator_service import WorkPlanGeneratorService
        result = WorkPlanGeneratorService.score_plan(plan_id)
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"Plan scoring failed: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/<int:plan_id>/generate/preview', methods=['GET'])
@jwt_required()
def preview_candidates(plan_id):
    """Preview what would be scheduled without creating jobs."""
    # Planning-only. Placed before the try block on purpose: these handlers
    # catch bare Exception, which would turn a 403 into a 500.
    engineer_or_admin_required()

    try:
        from app.services.work_plan_generator_service import WorkPlanGeneratorService
        result = WorkPlanGeneratorService.get_candidates(plan_id)
        return jsonify(result), 200
    except Exception as e:
        logger.error(f"Candidate preview failed: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/<int:plan_id>/auto-schedule', methods=['POST'])
@jwt_required()
def auto_schedule(plan_id):
    """
    Auto-schedule jobs from the pool to the calendar.

    Algorithm:
    1. Get all pending SAP orders from pool
    2. Sort by: critical first, then overdue, then priority (urgent > high > normal > low)
    3. Distribute across days, balancing hours (target max 8h/day per berth)
    4. Skip weekends unless forced

    Request body (optional):
        {
            "include_weekends": false,
            "max_hours_per_day": 8,
            "berth": "east" | "west" | "both"  // optional filter
        }
    """
    user = engineer_or_admin_required()
    refuse_if_ai_planning()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot auto-schedule on a published work plan")

    data = request.get_json() or {}
    include_weekends = data.get('include_weekends', False)
    max_hours_per_day = data.get('max_hours_per_day', 8)
    berth_filter = data.get('berth')

    # Get pending SAP orders — from the shared box as well as this week's own,
    # otherwise auto-schedule sees an empty pool and reports nothing to do.
    sap_query = pool_orders_query(plan.id)
    if berth_filter and berth_filter != 'both':
        sap_query = sap_query.filter(
            db.or_(SAPWorkOrder.berth == berth_filter, SAPWorkOrder.berth == 'both', SAPWorkOrder.berth == None)
        )

    pending_orders = sap_query.all()

    if not pending_orders:
        return jsonify({
            'status': 'success',
            'message': 'No jobs to schedule',
            'scheduled': 0
        }), 200

    # Define priority scoring
    def get_priority_score(order):
        score = 0
        # Critical overdue gets highest priority
        if order.overdue_value and order.overdue_value > 0:
            if order.overdue_unit == 'hours' and order.overdue_value > 100:
                score += 1000  # Critical
            elif order.overdue_unit == 'days' and order.overdue_value > 7:
                score += 1000  # Critical
            else:
                score += 500  # Overdue but not critical

        # Priority levels
        priority_scores = {'urgent': 400, 'high': 300, 'normal': 200, 'low': 100}
        score += priority_scores.get(order.priority, 200)

        # Earlier required date = higher priority
        if order.required_date:
            days_until = (order.required_date - get_planning_today()).days
            if days_until < 0:
                score += 200  # Past due
            elif days_until < 3:
                score += 100  # Due soon

        return score

    # Sort orders by priority (highest first)
    pending_orders.sort(key=get_priority_score, reverse=True)

    # Get available days (sorted by date)
    available_days = []
    for day in sorted(plan.days, key=lambda d: d.date):
        # Skip weekends unless included
        if not include_weekends and day.date.weekday() >= 5:
            continue
        available_days.append(day)

    if not available_days:
        raise ValidationError("No available days for scheduling (weekends excluded)")

    # Track hours per day per berth
    hours_per_day = {day.id: {'east': 0, 'west': 0, 'both': 0} for day in available_days}

    # Calculate existing hours
    for day in available_days:
        for job in day.jobs:
            job_berth = job.berth or 'both'
            hours_per_day[day.id][job_berth] += job.estimated_hours

    scheduled_count = 0
    skipped_count = 0

    # Schedule each order
    for order in pending_orders:
        order_berth = order.berth or 'both'
        order_hours = order.estimated_hours or 4

        # Find best day (least loaded that can fit this job)
        best_day = None
        best_day_hours = float('inf')

        for day in available_days:
            # Calculate total hours for the relevant berth(s)
            if order_berth == 'both':
                current_hours = max(hours_per_day[day.id]['east'], hours_per_day[day.id]['west'], hours_per_day[day.id]['both'])
            else:
                current_hours = hours_per_day[day.id][order_berth] + hours_per_day[day.id]['both']

            # Check if we can fit this job
            if current_hours + order_hours <= max_hours_per_day:
                if current_hours < best_day_hours:
                    best_day = day
                    best_day_hours = current_hours

        # If no day fits within max hours, find the least loaded day anyway
        if not best_day:
            for day in available_days:
                if order_berth == 'both':
                    current_hours = max(hours_per_day[day.id]['east'], hours_per_day[day.id]['west'], hours_per_day[day.id]['both'])
                else:
                    current_hours = hours_per_day[day.id][order_berth] + hours_per_day[day.id]['both']

                if current_hours < best_day_hours:
                    best_day = day
                    best_day_hours = current_hours

        if not best_day:
            skipped_count += 1
            continue

        # Find PM template if applicable
        pm_template_id = None
        if order.job_type == 'pm' and order.cycle_id:
            equipment = db.session.get(Equipment, order.equipment_id)
            if equipment:
                pm_template = PMTemplate.find_for_job(equipment.equipment_type, order.cycle_id)
                if pm_template:
                    pm_template_id = pm_template.id

        # Get next position
        max_position = db.session.query(db.func.max(WorkPlanJob.position)).filter_by(
            work_plan_day_id=best_day.id
        ).scalar() or 0

        # Create the job
        job = WorkPlanJob(
            work_plan_day_id=best_day.id,
            job_type=order.job_type,
            berth=order.berth,
            work_center=order.work_center,
            equipment_id=order.equipment_id,
            sap_order_number=order.order_number,
            sap_order_type=order.order_type,
            description=order.description,
            cycle_id=order.cycle_id,
            pm_template_id=pm_template_id,
            overdue_value=order.overdue_value,
            overdue_unit=order.overdue_unit,
            maintenance_base=order.maintenance_base,
            planned_date=order.planned_date or order.required_date,
            estimated_hours=order_hours,
            position=max_position + 1,
            priority=order.priority,
            notes=order.notes
        )

        db.session.add(job)
        db.session.flush()

        # Auto-add materials from PM template
        if pm_template_id:
            pm_template = db.session.get(PMTemplate, pm_template_id)
            if pm_template:
                for tm in pm_template.materials:
                    wpm = WorkPlanMaterial(
                        work_plan_job_id=job.id,
                        material_id=tm.material_id,
                        quantity=tm.quantity
                    )
                    db.session.add(wpm)

        # Mark SAP order as scheduled
        order.status = 'scheduled'
        order.work_plan_id = plan.id  # leaves the box, into this week

        # Update hours tracking
        hours_per_day[best_day.id][order_berth] += order_hours

        scheduled_count += 1

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Auto-scheduled {scheduled_count} jobs',
        'scheduled': scheduled_count,
        'skipped': skipped_count,
        'total_in_pool': len(pending_orders)
    }), 200


# ==================== CONFLICTS ====================

@bp.route('/<int:plan_id>/conflicts', methods=['GET'])
@jwt_required()
def get_plan_conflicts(plan_id):
    """Get scheduling conflicts for a plan."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    conflicts = SchedulingConflict.query.filter_by(work_plan_id=plan_id).order_by(
        SchedulingConflict.severity.desc(),
        SchedulingConflict.created_at.desc()
    ).all()

    # Categorize
    blocking = [c for c in conflicts if c.is_blocking]
    warnings = [c for c in conflicts if not c.is_resolved and not c.is_ignored and c.severity == 'warning']
    resolved = [c for c in conflicts if c.is_resolved or c.is_ignored]

    return jsonify({
        'status': 'success',
        'plan_id': plan_id,
        'conflicts': [c.to_dict() for c in conflicts],
        'summary': {
            'total': len(conflicts),
            'blocking': len(blocking),
            'warnings': len(warnings),
            'resolved': len(resolved)
        }
    }), 200


@bp.route('/<int:plan_id>/conflicts/<int:conflict_id>/resolve', methods=['POST'])
@jwt_required()
def resolve_conflict(plan_id, conflict_id):
    """
    Mark a conflict as resolved.

    Request body:
        {
            "resolution": "Reassigned worker to different day"
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    conflict = db.session.get(SchedulingConflict, conflict_id)
    if not conflict or conflict.work_plan_id != plan_id:
        raise NotFoundError("Conflict not found in this plan")

    data = request.get_json() or {}

    conflict.resolution = data.get('resolution', 'Resolved manually')
    conflict.resolved_at = datetime.utcnow()
    conflict.resolved_by_id = user.id

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Conflict resolved',
        'conflict': conflict.to_dict()
    }), 200


@bp.route('/<int:plan_id>/conflicts/<int:conflict_id>/ignore', methods=['POST'])
@jwt_required()
def ignore_conflict(plan_id, conflict_id):
    """Ignore a conflict (acknowledge but not fix)."""
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    conflict = db.session.get(SchedulingConflict, conflict_id)
    if not conflict or conflict.work_plan_id != plan_id:
        raise NotFoundError("Conflict not found in this plan")

    conflict.is_ignored = True

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Conflict ignored',
        'conflict': conflict.to_dict()
    }), 200


@bp.route('/<int:plan_id>/validate', methods=['POST'])
@jwt_required()
def validate_plan(plan_id):
    """Validate plan (detect all conflicts)."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    # Detect conflicts
    detected = detect_conflicts_for_plan(plan)

    # Clear old unresolved conflicts and add new ones
    SchedulingConflict.query.filter_by(
        work_plan_id=plan_id
    ).filter(
        SchedulingConflict.resolved_at == None,
        SchedulingConflict.is_ignored == False
    ).delete()

    warnings = []
    errors = []

    for conflict_data in detected:
        conflict = SchedulingConflict(
            work_plan_id=plan_id,
            conflict_type=conflict_data['type'],
            severity=conflict_data['severity'],
            description=conflict_data['description'],
            affected_job_ids=conflict_data.get('affected_job_ids'),
            affected_user_ids=conflict_data.get('affected_user_ids')
        )
        db.session.add(conflict)

        if conflict_data['severity'] == 'error':
            errors.append(conflict_data)
        else:
            warnings.append(conflict_data)

    db.session.commit()

    valid = len(errors) == 0

    return jsonify({
        'status': 'success',
        'valid': valid,
        'conflicts': errors,
        'warnings': warnings,
        'summary': {
            'errors': len(errors),
            'warnings': len(warnings)
        }
    }), 200


# ==================== 🔒 LOCK (Ali, 2026-12-04 — Generation C) ====================
# A locked job is never moved, re-crewed or removed by Generate, Re-generate or
# Reject (`_clear_generated_jobs` skips it). Hand edits stay free: the lock only
# fences off the automatic plan.

def _set_locked(jobs, locked):
    for job in jobs:
        job.locked = locked
        job.lock_source = 'human' if locked else None
    db.session.commit()
    return len(jobs)


@bp.route('/<int:plan_id>/jobs/<int:job_id>/lock', methods=['POST'])
@jwt_required()
def lock_job(plan_id, job_id):
    engineer_or_admin_required()
    data = request.get_json(silent=True) or {}
    if not isinstance(data.get('locked'), bool):
        raise ValidationError("locked must be true or false")
    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")
    _set_locked([job], data['locked'])
    return jsonify({'status': 'success', 'job_id': job.id, 'locked': job.locked}), 200


@bp.route('/<int:plan_id>/days/<int:day_id>/lock', methods=['POST'])
@jwt_required()
def lock_day(plan_id, day_id):
    engineer_or_admin_required()
    data = request.get_json(silent=True) or {}
    if not isinstance(data.get('locked'), bool):
        raise ValidationError("locked must be true or false")
    day = db.session.get(WorkPlanDay, day_id)
    if not day or day.work_plan_id != plan_id:
        raise NotFoundError("Day not found in this plan")
    count = _set_locked(list(day.jobs), data['locked'])
    return jsonify({'status': 'success', 'day_id': day.id, 'locked': data['locked'],
                    'jobs': count}), 200
