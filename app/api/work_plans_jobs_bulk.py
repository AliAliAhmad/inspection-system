"""
Work plan bulk actions: move, delete, priority and assign for many jobs at once.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
`_assign_user_to_job` stays in work_plans.py (crew_change.py imports it there).
"""

from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import User, WorkPlan, WorkPlanDay, WorkPlanJob
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.api.work_plans import (bp, engineer_or_admin_required, _assign_user_to_job,
                                _delete_job_record, assert_removable_from_published)


# ==================== BULK JOB OPERATIONS ====================
# Must mirror work_plan_jobs' check_job_priority CHECK constraint
# (app/models/work_plan_job.py). Kept here so an invalid value is rejected as a
# 400 before it reaches the database and surfaces as a 500.
VALID_JOB_PRIORITIES = {'low', 'normal', 'high', 'urgent'}

# Dragging a bundle (several jobs on the same equipment) used to fire one
# request per job from the web planner, so a 5-job bundle cost 5 round-trips,
# 5 commits and 5 full-plan refetches. These endpoints do the whole batch in
# one transaction so the planner stays responsive.

@bp.route('/<int:plan_id>/jobs/bulk-move', methods=['POST'])
@jwt_required()
def bulk_move_jobs(plan_id):
    """Move several jobs to the same target day in one transaction.

    Request body:
        {"job_ids": [1, 2, 3], "target_day_id": 42}
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot move jobs in a published work plan")

    data = request.get_json() or {}
    job_ids = data.get('job_ids')
    target_day_id = data.get('target_day_id')

    if not job_ids or not isinstance(job_ids, list):
        raise ValidationError("job_ids (non-empty list) is required")
    if not target_day_id:
        raise ValidationError("target_day_id is required")

    target_day = db.session.get(WorkPlanDay, target_day_id)
    if not target_day or target_day.work_plan_id != plan_id:
        raise NotFoundError("Target day not found in this plan")

    jobs = WorkPlanJob.query.filter(WorkPlanJob.id.in_(job_ids)).all()
    found_ids = {j.id for j in jobs}
    missing = [jid for jid in job_ids if jid not in found_ids]
    if missing:
        raise NotFoundError(f"Job(s) not found: {missing}")

    # Every job must already belong to this plan — never move another plan's jobs
    for job in jobs:
        if job.day.work_plan_id != plan_id:
            raise NotFoundError(f"Job {job.id} not found in this plan")

    # One MAX() query for the whole batch instead of one per job
    max_position = db.session.query(db.func.max(WorkPlanJob.position)).filter(
        WorkPlanJob.work_plan_day_id == target_day.id,
        ~WorkPlanJob.id.in_(job_ids)
    ).scalar() or 0

    moved = 0
    for job in jobs:
        if job.work_plan_day_id == target_day.id:
            continue  # already there — nothing to do
        job.work_plan_day_id = target_day.id
        max_position += 1
        job.position = max_position
        moved += 1

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Moved {moved} job(s) to {target_day.date.strftime("%A, %B %d")}',
        'moved': moved,
        'target_day_id': target_day.id
    }), 200


@bp.route('/<int:plan_id>/jobs/bulk-delete', methods=['POST'])
@jwt_required()
def bulk_delete_jobs(plan_id):
    """Remove several jobs from a plan in one transaction.

    Uses the same per-job semantics as remove_job (SAP orders return to
    'pending', manual PM/corrective jobs are preserved back into the pool).

    Request body:
        {"job_ids": [1, 2, 3]}
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    # The published check is per-job, further down: a manually added job the
    # planner typed by mistake may go, everything else may not.

    data = request.get_json() or {}
    job_ids = data.get('job_ids')

    if not job_ids or not isinstance(job_ids, list):
        raise ValidationError("job_ids (non-empty list) is required")

    jobs = WorkPlanJob.query.filter(WorkPlanJob.id.in_(job_ids)).all()
    found_ids = {j.id for j in jobs}
    missing = [jid for jid in job_ids if jid not in found_ids]
    if missing:
        raise NotFoundError(f"Job(s) not found: {missing}")

    for job in jobs:
        if job.day.work_plan_id != plan_id:
            raise NotFoundError(f"Job {job.id} not found in this plan")
        if plan.status == 'published':
            # Same single exception as remove_job, checked for EVERY job before
            # any is deleted, so a mixed selection removes nothing rather than
            # half of it.
            assert_removable_from_published(job)

    # Resolve every job's pool side-effects before any expunge/raw delete runs
    for job in jobs:
        _delete_job_record(plan_id, job)

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Removed {len(jobs)} job(s) from plan',
        'deleted': len(jobs)
    }), 200


@bp.route('/<int:plan_id>/jobs/bulk-priority', methods=['POST'])
@jwt_required()
def bulk_update_priority(plan_id):
    """Set the same priority on several jobs in one transaction.

    Request body:
        {"job_ids": [1, 2, 3], "priority": "urgent"}
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot modify a published work plan")

    data = request.get_json() or {}
    job_ids = data.get('job_ids')
    priority = data.get('priority')

    if not job_ids or not isinstance(job_ids, list):
        raise ValidationError("job_ids (non-empty list) is required")
    if not priority:
        raise ValidationError("priority is required")

    # work_plan_jobs has CHECK check_job_priority — validate here so a bad value
    # is a clean 400 instead of an IntegrityError surfacing as a 500.
    if priority not in VALID_JOB_PRIORITIES:
        raise ValidationError(
            f"Invalid priority '{priority}'. Must be one of: {', '.join(sorted(VALID_JOB_PRIORITIES))}"
        )

    jobs = WorkPlanJob.query.filter(WorkPlanJob.id.in_(job_ids)).all()
    found_ids = {j.id for j in jobs}
    missing = [jid for jid in job_ids if jid not in found_ids]
    if missing:
        raise NotFoundError(f"Job(s) not found: {missing}")

    # Every job must already belong to this plan
    for job in jobs:
        if job.day.work_plan_id != plan_id:
            raise NotFoundError(f"Job {job.id} not found in this plan")

    for job in jobs:
        job.priority = priority

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Set priority "{priority}" on {len(jobs)} job(s)',
        'updated': len(jobs)
    }), 200


@bp.route('/<int:plan_id>/jobs/bulk-assign', methods=['POST'])
@jwt_required()
def bulk_assign_users(plan_id):
    """Assign user(s) to several jobs in one transaction.

    Used when a worker is dropped onto a whole bundle card in the web planner.
    Additive — never removes an existing assignment. No server-side leave
    check, matching single assign; the client warns instead.

    Request body:
        {"job_ids": [1, 2, 3], "user_ids": [7], "is_lead": true}
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot modify a published work plan")

    data = request.get_json() or {}
    job_ids = data.get('job_ids')
    user_ids = data.get('user_ids')
    is_lead = bool(data.get('is_lead', False))

    if not job_ids or not isinstance(job_ids, list):
        raise ValidationError("job_ids (non-empty list) is required")
    if not user_ids or not isinstance(user_ids, list):
        raise ValidationError("user_ids (non-empty list) is required")

    jobs = WorkPlanJob.query.filter(WorkPlanJob.id.in_(job_ids)).all()
    found_job_ids = {j.id for j in jobs}
    missing_jobs = [jid for jid in job_ids if jid not in found_job_ids]
    if missing_jobs:
        raise NotFoundError(f"Job(s) not found: {missing_jobs}")

    # Every job must already belong to this plan
    for job in jobs:
        if job.day.work_plan_id != plan_id:
            raise NotFoundError(f"Job {job.id} not found in this plan")

    users = User.query.filter(User.id.in_(user_ids)).all()
    found_user_ids = {u.id for u in users}
    missing_users = [uid for uid in user_ids if uid not in found_user_ids]
    if missing_users:
        raise NotFoundError(f"User(s) not found: {missing_users}")

    assigned = 0
    for job in jobs:
        for assigned_user in users:
            _assign_user_to_job(job.id, assigned_user.id, is_lead)
            assigned += 1

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Assigned {len(users)} user(s) to {len(jobs)} job(s)',
        'assigned': assigned
    }), 200
