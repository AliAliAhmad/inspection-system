"""
Work plan bulk actions: move, delete, priority and assign for many jobs at once.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
`_assign_user_to_job` stays in work_plans.py (crew_change.py imports it there).
"""

from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.services.plan_agent.mode import note_hand_edit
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
        note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)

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

    note_hand_edit(*jobs)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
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

    note_hand_edit(*jobs)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': f'Assigned {len(users)} user(s) to {len(jobs)} job(s)',
        'assigned': assigned
    }), 200


# ==================== SPREAD FROM A DAY (Ali, 2026-12-04 — Bulk A) ====================

def spread_jobs(plan, jobs, start_day):
    """Place `jobs` from `start_day` onwards, each on the first day whose real
    budget still has room: the same 6-hours-a-man ceiling ordinary placement
    uses (Wallet.hours_plannable), counted per (berth, team) exactly as the day
    budget and the generator count it. Never overfills a day. A job that fits
    on no day is NOT moved and is named with its reason.

    Returns (placed [(job, day)], unplaced [(job, reason)]). Does not commit.
    Raises ValidationError when no team rules exist — there is no honest
    budget to spread against, and silently piling everything on one day would
    be the opposite of what was asked.
    """
    from app.services.day_budget import build_week_wallets
    from app.services.day_ripple import _berth_key, _job_wallet_key, job_cost_man_hours

    days = sorted((d for d in plan.days if d.date >= start_day.date), key=lambda d: d.date)
    wallets = build_week_wallets(plan, list(plan.days))
    if not wallets:
        raise ValidationError("No team rules exist, so a day's budget cannot be measured "
                              "— use Move to day instead.")
    moving = {j.id for j in jobs}

    def pots_for(day, berth):
        return wallets.get(day.id, {}).get(_berth_key(berth))

    # Hours already on each (day, berth, key) from jobs that are NOT moving.
    spent = {}
    for day in days:
        for job in day.jobs:
            if job.id in moving:
                continue
            key = _job_wallet_key(job)
            if key is None:
                continue
            spent[(day.id, _berth_key(job.berth or 'both'), key)] = (
                spent.get((day.id, _berth_key(job.berth or 'both'), key), 0.0)
                + job_cost_man_hours(job))

    def room(day, berth, key):
        pots = pots_for(day, berth)
        if not pots or key not in pots:
            return None
        b = _berth_key(berth)
        used = spent.get((day.id, b, key), 0.0)
        if pots['pm'] is pots['spec']:      # one-team berth: one shared wallet
            other = 'spec' if key == 'pm' else 'pm'
            used += spent.get((day.id, b, other), 0.0)
        return pots[key].hours_plannable - used

    placed, unplaced = [], []
    for job in sorted(jobs, key=lambda j: (j.day.date, j.position or 0, j.id)):
        key = _job_wallet_key(job)
        if key is None:                      # AC service / inspection: no wallet
            placed.append((job, days[0]))
            continue
        cost = job_cost_man_hours(job)
        target = next((d for d in days
                       if (r := room(d, job.berth, key)) is not None and cost <= r), None)
        if target is None:
            unplaced.append((job, 'no_day_with_room'))
            continue
        b = _berth_key(job.berth or 'both')
        spent[(target.id, b, key)] = spent.get((target.id, b, key), 0.0) + cost
        placed.append((job, target))
    return placed, unplaced


@bp.route('/<int:plan_id>/jobs/bulk-spread', methods=['POST'])
@jwt_required()
def bulk_spread_jobs(plan_id):
    """Spread the chosen jobs from one day onwards, never past a day's real budget.

    Request body: {"job_ids": [1, 2, 3], "from_day_id": 42}
    """
    engineer_or_admin_required()
    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")
    if plan.status == 'published':
        raise ForbiddenError("Cannot move jobs in a published work plan")
    data = request.get_json() or {}
    job_ids = data.get('job_ids')
    if not job_ids or not isinstance(job_ids, list):
        raise ValidationError("job_ids (non-empty list) is required")
    start = db.session.get(WorkPlanDay, data.get('from_day_id'))
    if not start or start.work_plan_id != plan_id:
        raise NotFoundError("Start day not found in this plan")
    jobs = WorkPlanJob.query.filter(WorkPlanJob.id.in_(job_ids)).all()
    if len(jobs) != len(set(job_ids)) or any(j.day.work_plan_id != plan_id for j in jobs):
        raise NotFoundError("Some jobs are not in this plan")

    placed, unplaced = spread_jobs(plan, jobs, start)
    for job, day in placed:
        job.work_plan_day_id = day.id
    note_hand_edit(*[job for job, _ in placed])  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()
    return jsonify({
        'status': 'success',
        'placed': [{'job_id': j.id, 'day_id': d.id, 'date': d.date.isoformat()} for j, d in placed],
        'unplaced': [{'job_id': j.id, 'reason': r,
                      'equipment_name': j.equipment.name if j.equipment else None,
                      'description': (j.description or '')[:120]} for j, r in unplaced],
    }), 200
