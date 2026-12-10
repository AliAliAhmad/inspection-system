"""
Work plan crew: add / remove a person on a job, and crew-change requests.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names:
these routes are registered on `work_plans.bp`, so `url_for('work_plans.X')`
and every address the web and phone call stay exactly as they were.
`_assign_user_to_job` and `_clear_operation_assignments` stay in work_plans.py:
app/services/crew_change.py imports them from there.
"""

from flask import request, jsonify
from app.services.plan_agent.mode import note_hand_edit
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import User, WorkPlan, WorkPlanAssignment, WorkPlanDay, WorkPlanJob
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.utils.decorators import get_current_user, get_language
from app.utils.roles import PLANNING_ROLES
from app.api.work_plans import (bp, _assign_user_to_job, _clear_operation_assignments,
                                engineer_or_admin_required)


@bp.route('/<int:plan_id>/jobs/<int:job_id>/assignments', methods=['POST'])
@jwt_required()
def assign_user(plan_id, job_id):
    """
    Assign a user to a job.

    Request body:
        {
            "user_id": 5,
            "is_lead": false
        }
    """
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    # A published week is open for an UNTOUCHED job (Ali, 2026-09-23). Revise
    # would blank the whole week on every phone to change one name.
    from app.services.crew_change import (assert_crew_editable,
                                          validate_new_member,
                                          notify_crew_moved)
    assert_crew_editable(plan, job)

    data = request.get_json()
    if not data or not data.get('user_id'):
        raise ValidationError("user_id is required")

    assigned_user = db.session.get(User, data['user_id'])
    if not assigned_user:
        raise NotFoundError("User not found")
    if plan.status == 'published':
        # The board's leave check is client-side only. On a live week the man
        # is told at once, so the server must refuse a man on leave itself.
        validate_new_member(assigned_user.id, job)

    # is_lead absent → leave an existing assignment's role untouched
    was_new = WorkPlanAssignment.query.filter_by(
        work_plan_job_id=job_id,
        user_id=data['user_id']
    ).first() is None

    assignment = _assign_user_to_job(job_id, data['user_id'], data.get('is_lead'))
    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()
    if was_new and plan.status == 'published':
        notify_crew_moved(job, added_id=assigned_user.id)

    if was_new:
        return jsonify({
            'status': 'success',
            'message': 'User assigned to job',
            'assignment': assignment.to_dict()
        }), 201

    return jsonify({
        'status': 'success',
        'message': 'Assignment updated',
        'assignment': assignment.to_dict()
    }), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/assignments/<int:assignment_id>', methods=['DELETE'])
@jwt_required()
def unassign_user(plan_id, job_id, assignment_id):
    """Remove a user assignment from a job."""
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    assignment = db.session.get(WorkPlanAssignment, assignment_id)
    if not assignment or assignment.work_plan_job_id != job_id:
        raise NotFoundError("Assignment not found")

    from app.services.crew_change import assert_crew_editable, notify_crew_moved
    job = db.session.get(WorkPlanJob, job_id)
    assert_crew_editable(plan, job)
    removed_user_id = assignment.user_id

    # Off the job means off its lines. Without this his face would sit on an
    # operation of a job he is no longer on, and the board would be lying in the
    # one place a planner looks to decide who is free.
    #
    # The reverse is deliberately NOT symmetric: taking a man off his last
    # operation leaves him on the job. He may have been put there before the
    # operations arrived, or put there on purpose to help.
    removed_operations = _clear_operation_assignments(job_id, assignment.user_id)

    db.session.delete(assignment)
    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()
    if plan.status == 'published':
        notify_crew_moved(job, removed_id=removed_user_id)

    return jsonify({
        'status': 'success',
        'message': 'User unassigned from job',
        'operations_cleared': removed_operations,
    }), 200


# ==================== CREW CHANGE REQUESTS ====================
#
# A job's supervisor who is not a planner ASKS; any engineer or admin approves
# on the Approvals page. The rules live in app/services/crew_change.py.

def _crew_job_for(user, job_id):
    """The job, if this user may look at its crew requests: a planner, or the
    job's own supervisor. Nobody else — a worker has no business with them."""
    job = db.session.get(WorkPlanJob, job_id)
    if not job:
        raise NotFoundError("Job not found")
    if user.role not in PLANNING_ROLES and job.engineer_id != user.id:
        raise ForbiddenError("Only planners and this job's supervisor can see this")
    return job


@bp.route('/jobs/<int:job_id>/crew-change-options', methods=['GET'])
@jwt_required()
def crew_change_options(job_id):
    """Who is on the job, and who could be put on it — each marked if he is on
    leave on the JOB's day. The supervisor cannot read /users/for-assignment
    (planners only), so this is his list."""
    from app.models import Leave
    from app.services.crew_change import job_has_started
    from app.utils.roles import CREW_ROLES
    user = get_current_user()
    language = get_language(user)
    job = _crew_job_for(user, job_id)
    day = db.session.get(WorkPlanDay, job.work_plan_day_id)

    team_ids = {a.user_id for a in job.assignments}
    team = [{'user_id': a.user_id,
             'name': a.user.display_name(language) if a.user else None,
             'role': a.user.role if a.user else None,
             'is_lead': bool(a.is_lead)} for a in job.assignments]

    on_leave = set()
    if day and day.date:
        on_leave = {l.user_id for l in Leave.query.filter(
            Leave.status == 'approved',
            Leave.date_from <= day.date,
            Leave.date_to >= day.date).all()}

    candidates = [{'id': u.id,
                   'name': u.display_name(language),
                   'role': u.role,
                   'specialization': getattr(u, 'specialization', None),
                   'on_leave': u.id in on_leave}
                  for u in User.query.filter(
                      User.is_active == True,  # noqa: E712
                      User.role.in_(CREW_ROLES)).order_by(User.full_name).all()
                  if u.id not in team_ids]

    return jsonify({'status': 'success', 'data': {
        'team': team,
        'candidates': candidates,
        'started': job_has_started(job),
        'day_date': day.date.isoformat() if day and day.date else None,
    }}), 200


@bp.route('/jobs/<int:job_id>/crew-change-requests', methods=['GET'])
@jwt_required()
def list_crew_change_requests(job_id):
    from app.models import WorkPlanCrewChangeRequest
    user = get_current_user()
    job = _crew_job_for(user, job_id)
    rows = (WorkPlanCrewChangeRequest.query
            .filter_by(work_plan_job_id=job.id)
            .order_by(WorkPlanCrewChangeRequest.created_at.desc())
            .limit(20).all())
    language = get_language(user)
    return jsonify({'status': 'success',
                    'data': [r.to_dict(language) for r in rows]}), 200


@bp.route('/jobs/<int:job_id>/crew-change-requests', methods=['POST'])
@jwt_required()
def create_crew_change_request(job_id):
    """Body: {remove_user_id?, add_user_id?, reason?} — at least one id."""
    from app.services.crew_change import create_request
    user = get_current_user()
    job = db.session.get(WorkPlanJob, job_id)
    if not job:
        raise NotFoundError("Job not found")
    data = request.get_json() or {}

    def as_id(value):
        if value in (None, ''):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ValidationError("A person must be given by id")

    reason = data.get('reason')
    if reason is not None:
        import unicodedata
        reason = unicodedata.normalize('NFC', str(reason))[:500]

    req = create_request(user, job,
                         remove_user_id=as_id(data.get('remove_user_id')),
                         add_user_id=as_id(data.get('add_user_id')),
                         reason=reason)
    return jsonify({'status': 'success',
                    'message': 'Request sent to the planners',
                    'data': req.to_dict(get_language(user))}), 201


@bp.route('/crew-change-requests/<int:request_id>', methods=['DELETE'])
@jwt_required()
def withdraw_crew_change_request(request_id):
    from app.models import WorkPlanCrewChangeRequest
    from app.services.crew_change import withdraw_request
    user = get_current_user()
    req = db.session.get(WorkPlanCrewChangeRequest, request_id)
    if not req:
        raise NotFoundError("Request not found")
    withdraw_request(req, user)
    db.session.commit()
    return jsonify({'status': 'success', 'message': 'Request withdrawn'}), 200


# ==================== CREW A/B/C (Ali, 2026-12-04) ====================

def _crew_job(plan_id, job_id):
    """Planner + the job in this plan + the same published-week rule as assign."""
    engineer_or_admin_required()
    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")
    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")
    from app.services.crew_change import assert_crew_editable
    assert_crew_editable(plan, job)
    return plan, job


@bp.route('/<int:plan_id>/jobs/<int:job_id>/lead', methods=['POST'])
@jwt_required()
def make_lead(plan_id, job_id):
    """★ Make this man the job's ONE lead; everyone else on it becomes a member.

    Before, the only way was to remove him and add him again as Lead — and
    setting is_lead on one man never took it off the old lead, so a job could
    end up with two.
    """
    plan, job = _crew_job(plan_id, job_id)
    data = request.get_json(silent=True) or {}
    rows = WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id).all()
    if not any(r.user_id == data.get('user_id') for r in rows):
        raise ValidationError("That person is not on this job")
    for r in rows:
        r.is_lead = r.user_id == data['user_id']
    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()
    return jsonify({'status': 'success',
                    'assignments': [r.to_dict() for r in rows]}), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/replace', methods=['POST'])
@jwt_required()
def replace_member(plan_id, job_id):
    """⇄ Take one man off and put another on in one step. The new man keeps the
    old man's role (lead stays lead) — the same rule the approved published-week
    swap uses (`crew_change.apply_change`). On a published week both are told.
    """
    plan, job = _crew_job(plan_id, job_id)
    data = request.get_json(silent=True) or {}
    remove_id, add_id = data.get('remove_user_id'), data.get('add_user_id')
    if not remove_id or not add_id:
        raise ValidationError("remove_user_id and add_user_id are required")
    if remove_id == add_id:
        raise ValidationError("That is the same person")
    if not WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id, user_id=remove_id).first():
        raise ValidationError("The person to replace is not on this job")
    if WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id, user_id=add_id).first():
        raise ValidationError("The new person is already on this job")
    if not db.session.get(User, add_id):
        raise NotFoundError("User not found")
    from app.services.crew_change import apply_change, validate_new_member, notify_crew_moved
    if plan.status == 'published':
        validate_new_member(add_id, job)
    apply_change(job, remove_user_id=remove_id, add_user_id=add_id)
    note_hand_edit(job)  # AI mode: a hand edit locks the job (plan_agent/mode.py)
    db.session.commit()
    if plan.status == 'published':
        notify_crew_moved(job, added_id=add_id, removed_id=remove_id)
    rows = WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id).all()
    return jsonify({'status': 'success',
                    'assignments': [r.to_dict() for r in rows]}), 200


@bp.route('/<int:plan_id>/crew-change-requests/pending', methods=['GET'])
@jwt_required()
def pending_crew_requests_for_plan(plan_id):
    """Every waiting crew-change request in one week — the board marks those jobs
    and Job Details lets a planner approve or refuse there (Crew C)."""
    engineer_or_admin_required()
    from app.models import WorkPlanCrewChangeRequest
    rows = (WorkPlanCrewChangeRequest.query
            .join(WorkPlanJob, WorkPlanJob.id == WorkPlanCrewChangeRequest.work_plan_job_id)
            .join(WorkPlanDay, WorkPlanDay.id == WorkPlanJob.work_plan_day_id)
            .filter(WorkPlanDay.work_plan_id == plan_id,
                    WorkPlanCrewChangeRequest.status == 'pending')
            .order_by(WorkPlanCrewChangeRequest.created_at).all())
    lang = get_language()
    return jsonify({'status': 'success', 'data': [r.to_dict(lang) for r in rows]}), 200
