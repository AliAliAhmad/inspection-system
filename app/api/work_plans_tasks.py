"""
Work plan tasks: sub-tasks, notes, photo / voice, the timer, and naming a man on
an operation line.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
Shared helpers (_task_payload, operations_progress, _may_tick, ...) stay in
work_plans.py: my-plan and job details use them too.
"""

from datetime import datetime
from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import User, WorkPlan, WorkPlanAssignment, WorkPlanDay, WorkPlanJob, WorkPlanJobTask
from app.models.work_plan_job_task import (anchor_for as anchor_for_job,
                                           normalise_text as normalise_task_text)
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.utils.decorators import get_current_user, get_language
from app.utils.roles import PLANNING_ROLES
from app.api.work_plans import (bp, logger, engineer_or_admin_required, _attachment_matches_kind,
                                _job_for_tasks, _may_attach, _may_tick, _task_payload,
                                _tasks_for_job, operations_progress)


@bp.route('/<int:plan_id>/job-tasks', methods=['GET'])
@jwt_required()
def get_plan_job_tasks(plan_id):
    """Every job's task list for one plan, in ONE query, keyed by job id.

    The board draws ~100 jobs. Asking per job is the N+1 that used to make the
    pool spend 30 queries on one screen.
    """
    get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    jobs = (WorkPlanJob.query
            .join(WorkPlanDay, WorkPlanJob.work_plan_day_id == WorkPlanDay.id)
            .filter(WorkPlanDay.work_plan_id == plan_id)
            .all())

    by_job = WorkPlanJobTask.for_jobs(jobs)

    # The board's "+" badge counts WRITTEN NOTES, not operations.
    #
    # Operations arrive in this same list — 1,560 of them after the first real
    # IW49 import — and counting them turned a job card's quiet '+' into
    # '0/10' overnight, for lines the popover does not even draw. Operations get
    # their own card and their own progress bar in the job details window.
    def notes_only(tasks):
        return [t for t in tasks if not t.operation_number and not t.parent_task_id]

    counted = {job_id: notes_only(tasks) for job_id, tasks in by_job.items()}

    # ...and the operations go in their OWN key, so the board can draw them
    # indented under each job without touching the badge counts above.
    #
    # Ali, 2026-09-15: "is thier a way to be shown also when under the job father
    # with an indent, so i can easly assign people". Until now they were only
    # inside Job Details, so knowing an order needed a mechanic AND an
    # electrician meant opening it first.
    #
    # A sub-operation (parent_task_id set) is a photo or a voice note hung on one
    # line — media, not a line of its own. Excluded here; the details window
    # still draws it under its operation.
    language = get_language(get_current_user())

    def operations_only(tasks):
        return [t for t in tasks
                if t.operation_number and not t.parent_task_id]

    ops_by_job = {job_id: operations_only(tasks)
                  for job_id, tasks in by_job.items()}

    return jsonify({
        'status': 'success',
        'plan_id': plan_id,
        'jobs': {
            str(job_id): {
                'tasks': [t.to_dict() for t in tasks],
                'total': len(tasks),
                'done': len([t for t in tasks if t.is_done]),
            }
            for job_id, tasks in counted.items() if tasks
        },
        'operations': {
            str(job_id): [t.to_dict(language) for t in ops]
            for job_id, ops in ops_by_job.items() if ops
        },
    }), 200


@bp.route('/jobs/<int:job_id>/tasks', methods=['GET'])
@jwt_required()
def get_job_tasks(job_id):
    """One job's sub-task list. Used by the phone and by the task popover.

    This is what the WORKER reads before he walks to the machine — it carries
    the planner's photos and voice notes (attachment_url / attachment_kind).
    """
    user = get_current_user()
    job = _job_for_tasks(job_id)
    return jsonify({'status': 'success',
                    **_task_payload(job, _tasks_for_job(job),
                                    get_language(user))}), 200


@bp.route('/jobs/<int:job_id>/tasks', methods=['POST'])
@jwt_required()
def add_job_task(job_id):
    """Add one line to a job's list.

    Request body: {"content": "Grease the boom pins"}
    """
    user = get_current_user()
    job = _job_for_tasks(job_id)

    data = request.get_json() or {}
    content = normalise_task_text(data.get('content'))
    attachment_file_id = data.get('attachment_file_id')
    attachment_kind = (data.get('attachment_kind') or '').lower() or None

    # An operation Ali adds himself, alongside the ones SAP sends.
    #
    # Ali, 2026-09-10: "what will happen with the operation added manually". The
    # answer is: nothing different. Give a line an operation number and it joins
    # the operations list, gets its own start/pause/finish, and counts towards
    # the order's progress exactly like a SAP one. `source` stays 'manual', so a
    # re-sync never touches it — SAP does not know it exists and must not.
    operation_number = (str(data.get('operation_number') or '').strip() or None)
    planned_hours = data.get('planned_hours')
    work_center = (str(data.get('work_center') or '').strip().upper() or None)

    # Media hung on ONE operation rather than on the whole job.
    parent_task_id = data.get('parent_task_id')

    # A worker may add a PHOTO or a VOICE NOTE, and nothing else.
    #
    # Ali, 2026-09-09: "in the work details i need to be able to add photo and
    # voice". The man standing at the machine is the one who can see it. He
    # still may not write or reword the planner's own sub-tasks — that split is
    # unchanged; only evidence is his to add.
    # _may_attach, not _may_tick: the job's SUPERVISOR is here too. The next
    # check is what keeps him to evidence only — he is not a planner, so without
    # an attachment_file_id he is refused exactly like a worker.
    if not _may_attach(user, job):
        raise ForbiddenError("Only the assigned team, the supervisor, engineers "
                             "and admins can add to a job")
    if user.role not in PLANNING_ROLES and not attachment_file_id:
        raise ForbiddenError("Workers may attach a photo or a voice note; "
                             "written sub-tasks are set by the planner")

    if attachment_kind and attachment_kind not in ('photo', 'voice'):
        raise ValidationError("attachment_kind must be 'photo' or 'voice'")

    if operation_number is not None:
        if user.role not in PLANNING_ROLES:
            raise ForbiddenError("Only engineers and admins can add an operation")
        if len(operation_number) > 10:
            raise ValidationError("operation_number must be 10 characters or fewer")
        if work_center and work_center not in ('ELEC', 'MECH', 'ELME'):
            raise ValidationError("work_center must be ELEC, MECH, or ELME")
        if planned_hours is not None:
            try:
                planned_hours = float(planned_hours)
            except (TypeError, ValueError):
                raise ValidationError("planned_hours must be a number")
            if planned_hours < 0 or planned_hours > 999:
                raise ValidationError("planned_hours must be between 0 and 999")
        # SAP owns its own numbering. Re-using one would make a re-sync
        # overwrite Ali's line, or his line shadow SAP's.
        kind_, key_ = anchor_for_job(job)
        clash = WorkPlanJobTask.query.filter_by(
            anchor_kind=kind_, anchor_key=key_,
            operation_number=operation_number).first()
        if clash:
            raise ValidationError(
                f"Operation {operation_number} already exists on this order")
    else:
        planned_hours = None
        work_center = None

    parent = None
    if parent_task_id:
        parent = db.session.get(WorkPlanJobTask, parent_task_id)
        kind_, key_ = anchor_for_job(job)
        if (not parent or parent.anchor_kind != kind_
                or parent.anchor_key != key_):
            raise NotFoundError("Operation not found on this job")
        if not parent.operation_number:
            raise ValidationError("Only an operation can hold its own media")
        if not attachment_file_id:
            raise ValidationError("parent_task_id is only for a photo or voice note")
    if attachment_file_id and not attachment_kind:
        raise ValidationError("attachment_kind is required with a file")

    if attachment_file_id:
        # The file must EXIST and must be HIS.
        #
        # This id arrives from the browser, and the first version of this
        # endpoint stored it without looking at it. That let any logged-in user,
        # on a job he was legitimately on, post attachment_file_id: 1 and have
        # the task list hand back that file's URL — somebody else's inspection
        # photo, a document, anything ever uploaded. An authenticated read of
        # arbitrary files, dressed up as attaching a photo.
        #
        # The rule is the one the flow already implies: you attach a file you
        # just uploaded. Anything else is not yours to publish onto a job that
        # a whole crew can read.
        from app.models import File as FileModel
        attachment = db.session.get(FileModel, attachment_file_id)
        if attachment is None:
            raise NotFoundError("Attachment not found")
        if attachment.uploaded_by != user.id:
            raise ForbiddenError("You can only attach a file you uploaded yourself")
        # And it has to BE what it says it is, so a PDF cannot arrive labelled
        # as a photo and be rendered as one.
        if not _attachment_matches_kind(attachment, attachment_kind):
            raise ValidationError("That file is not an image"
                                  if attachment_kind == 'photo'
                                  else "That file is not a recording")

    # An attachment IS the content, so a caption is optional beside one.
    if not content and operation_number:
        content = f'Operation {operation_number}'
    if not content and attachment_file_id:
        content = ('صورة' if get_language(user) == 'ar' else 'Photo') \
            if attachment_kind == 'photo' \
            else ('ملاحظة صوتية' if get_language(user) == 'ar' else 'Voice note')
    if not content:
        raise ValidationError("content is required")
    if len(content) > 500:
        raise ValidationError("content must be 500 characters or fewer")

    kind, key = anchor_for_job(job)

    existing = _tasks_for_job(job)
    # Same text twice on the same job is a double-tap, not a second job step.
    # An attachment is never a duplicate — two photos of the same crack are two
    # photos.
    for task in existing if not attachment_file_id else []:
        if task.content == content:
            return jsonify({'status': 'success',
                            'message': 'That line is already on this job',
                            'task': task.to_dict(get_language(user)),
                            **_task_payload(job, existing, get_language(user))}), 200

    task = WorkPlanJobTask(
        anchor_kind=kind,
        anchor_key=key,
        # NULL unless the job has no durable identity of its own — this is what
        # keeps anchored lists alive through purge_job_rows(). See the model.
        work_plan_job_id=job.id if kind == 'job' else None,
        content=content,
        attachment_file_id=attachment_file_id,
        attachment_kind=attachment_kind,
        # 'manual' either way: SAP's own rows are written by the sync, never here.
        source='manual',
        operation_number=operation_number,
        work_center=work_center,
        planned_hours=planned_hours,
        status='pending' if operation_number else None,
        parent_task_id=parent.id if parent else None,
        created_by_id=user.id,
        position=(max([t.position for t in existing]) + 1) if existing else 0,
    )
    db.session.add(task)

    # Adding an ELEC operation to an order the board calls MECH must make that
    # order reach the electrical team too — otherwise the man who has to do the
    # line Ali just wrote never sees the job. Only ever widens to ELME; see
    # widen_order_trade_to_both().
    if operation_number and work_center:
        db.session.flush()
        try:
            from app.services.sap_pool_sync import apply_order_trade
            if kind == 'sap':
                apply_order_trade(key)
        except Exception:
            logger.warning('trade widening failed for job %s', job.id, exc_info=True)
    db.session.commit()

    return jsonify({'status': 'success',
                    'message': 'Sub-task added',
                    'task': task.to_dict(get_language(user)),
                    **_task_payload(job, _tasks_for_job(job), get_language(user))}), 201


@bp.route('/jobs/<int:job_id>/tasks/<int:task_id>', methods=['PATCH'])
@jwt_required()
def update_job_task(job_id, task_id):
    """Tick/untick a line, or edit its text.

    Request body: {"is_done": true} and/or {"content": "..."}

    Ticking is open to the assigned worker; editing the text is not.
    """
    user = get_current_user()
    job = _job_for_tasks(job_id)

    task = db.session.get(WorkPlanJobTask, task_id)
    kind, key = anchor_for_job(job)
    if not task or task.anchor_kind != kind or task.anchor_key != key:
        raise NotFoundError("Sub-task not found on this job")

    data = request.get_json() or {}
    if 'is_done' not in data and 'content' not in data:
        raise ValidationError("is_done or content is required")

    if 'is_done' in data:
        if not _may_tick(user, job):
            raise ForbiddenError("Only the assigned team, engineers and admins can tick sub-tasks")
        done = bool(data['is_done'])
        if done != bool(task.is_done):
            task.is_done = done
            # Who ticked it is the useful half — cleared on un-tick so a stale
            # name never sits next to an open line.
            task.done_by_id = user.id if done else None
            task.done_at = datetime.utcnow() if done else None

    if 'content' in data:
        if user.role not in PLANNING_ROLES:
            raise ForbiddenError("Only engineers and admins can edit sub-task text")
        content = normalise_task_text(data.get('content'))
        if not content:
            raise ValidationError("content cannot be empty")
        if len(content) > 500:
            raise ValidationError("content must be 500 characters or fewer")
        task.content = content

    db.session.commit()

    return jsonify({'status': 'success',
                    'task': task.to_dict(get_language(user)),
                    **_task_payload(job, _tasks_for_job(job), get_language(user))}), 200


@bp.route('/jobs/<int:job_id>/tasks/<int:task_id>/timer', methods=['POST'])
@jwt_required()
def job_task_timer(job_id, task_id):
    """Start, pause, resume or finish ONE operation inside an order.

    Ali, 2026-09-11, choosing this over a simple tick: "an order with many
    operations he should do 1 by 1", each with its own start/stop and real hours.

    Body: {"action": "start" | "pause" | "resume" | "finish",
           "actual_hours": 3.5}     # optional, only meaningful on finish

    EITHER OF THEM CAN TICK IT, AND THE NAME SAYS WHICH. Ali, 2026-09-15 —
    `_may_tick` has always allowed the assigned team, engineers and admins, so a
    planner could already finish a line; what was missing was the button on a
    line nobody had started. `done_by_id` records who said so, which is the whole
    audit trail this needs: "done by Hassan" and "marked by Ali" are different
    facts and the screen shows them differently.

    WHY THE ORDER'S OWN TIMER IS NOT TOUCHED HERE
    =============================================

    `work_plan_job_trackings.work_plan_job_id` is UNIQUE — one timer per job, by
    constraint — and everything downstream (carry-over, the day ripple, the
    Telegram finish, /my-plan) reads it. Rather than fork that into two competing
    truths, the ORDER's state is DERIVED from its operations: see
    operations_progress(). The first operation to start marks the order started;
    the order is finishable when none are left.
    """
    user = get_current_user()
    job = _job_for_tasks(job_id)

    task = db.session.get(WorkPlanJobTask, task_id)
    kind, key = anchor_for_job(job)
    if not task or task.anchor_kind != kind or task.anchor_key != key:
        raise NotFoundError("Operation not found on this job")

    if not _may_tick(user, job):
        raise ForbiddenError("Only the assigned team, engineers and admins can do this")

    body = request.get_json() or {}
    action = body.get('action')
    if action not in ('start', 'pause', 'resume', 'finish'):
        raise ValidationError("action must be start, pause, resume or finish")

    # HOW LONG IT REALLY TOOK, when no timer measured it.
    #
    # Ali, 2026-09-15: "i need a way to mention that the operation is finish i
    # know that the user say this also i need me to say this." A planner marking
    # a line the crew did yesterday has no timer behind it, and the elapsed sum
    # below would compute ~0 and record that the work took no time. This app is
    # built on honest durations; a confident zero is worse than an empty field.
    #
    # Given, it wins. Absent on a timed operation, the timer still decides.
    hours_override = body.get('actual_hours')
    if hours_override is not None:
        try:
            hours_override = float(hours_override)
        except (TypeError, ValueError):
            raise ValidationError("actual_hours must be a number")
        if hours_override < 0 or hours_override > 999:
            raise ValidationError("actual_hours must be between 0 and 999")

    now = datetime.utcnow()
    status = task.status or ('completed' if task.is_done else 'pending')

    if action == 'start':
        if status in ('in_progress', 'paused'):
            raise ValidationError("That operation is already started")
        task.started_at = now
        task.paused_at = None
        task.total_paused_minutes = 0
        task.status = 'in_progress'

    elif action == 'pause':
        if status != 'in_progress':
            raise ValidationError("That operation is not running")
        task.paused_at = now
        task.status = 'paused'

    elif action == 'resume':
        if status != 'paused':
            raise ValidationError("That operation is not paused")
        if task.paused_at:
            task.total_paused_minutes = (task.total_paused_minutes or 0) + int(
                (now - task.paused_at).total_seconds() // 60)
        task.paused_at = None
        task.status = 'in_progress'

    else:  # finish
        if status == 'completed':
            raise ValidationError("That operation is already finished")
        if not task.started_at:
            # Finishing something never started is legitimate — a man does the
            # work and remembers the app afterwards. Record it as zero elapsed
            # rather than refusing and losing the fact that it is done.
            task.started_at = now
        if status == 'paused' and task.paused_at:
            task.total_paused_minutes = (task.total_paused_minutes or 0) + int(
                (now - task.paused_at).total_seconds() // 60)
        task.paused_at = None
        if hours_override is not None:
            task.actual_hours = round(hours_override, 2)
        else:
            elapsed = (now - task.started_at).total_seconds() / 3600.0
            worked = max(elapsed - (task.total_paused_minutes or 0) / 60.0, 0.0)
            task.actual_hours = round(worked, 2)
        task.status = 'completed'
        task.is_done = True
        task.done_by_id = user.id
        task.done_at = now

    db.session.commit()

    # A line under way means the job is under way, even though the job's own
    # tracking row is untouched. Any waiting crew-change request stops here.
    # (A plain tick elsewhere is caught when a planner presses Approve — the
    # approval re-checks and cancels then.)
    if action in ('start', 'finish'):
        from app.services.crew_change import cancel_pending_for_started_job
        cancel_pending_for_started_job(job)

    tasks = _tasks_for_job(job)
    return jsonify({'status': 'success',
                    'task': task.to_dict(get_language(user)),
                    'progress': operations_progress(tasks),
                    **_task_payload(job, tasks, get_language(user))}), 200


@bp.route('/jobs/<int:job_id>/tasks/<int:task_id>/assignees', methods=['POST'])
@jwt_required()
def assign_to_operation(job_id, task_id):
    """Put one person on ONE operation of an order.

    Ali, 2026-09-15, asking for the operations under the job on the board "so i
    can easly assign people".

    TWO THINGS HAPPEN, AND THE SECOND IS NOT OPTIONAL
    =================================================

    The operation assignment is created, AND the person is assigned to the JOB if
    he is not already. `/my-plan` selects a worker's week through
    `WorkPlanJob.assignments`, so a man placed only on a line would open his
    phone and see nothing at all — assigned, and unaware of it. That is worse
    than not being assigned.

    The row carries `work_plan_job_id`, so it dies with the week exactly as a job
    assignment already does. The operation and its timer survive a trip through
    the pool; the name does not.
    """
    from app.models import WorkPlanOperationAssignment
    user = engineer_or_admin_required()

    job = db.session.get(WorkPlanJob, job_id)
    if not job:
        raise NotFoundError("Job not found")

    day = db.session.get(WorkPlanDay, job.work_plan_day_id)
    plan = db.session.get(WorkPlan, day.work_plan_id) if day else None
    if plan:
        from app.services.crew_change import assert_crew_editable
        assert_crew_editable(plan, job)

    task = db.session.get(WorkPlanJobTask, task_id)
    kind, key = anchor_for_job(job)
    if not task or task.anchor_kind != kind or task.anchor_key != key:
        raise NotFoundError("Operation not found on this job")
    if not task.operation_number:
        raise ValidationError("Only an operation can be assigned, not a note")

    data = request.get_json() or {}
    user_id = data.get('user_id')
    if not user_id:
        raise ValidationError("user_id is required")

    worker = db.session.get(User, user_id)
    if not worker:
        raise NotFoundError("User not found")
    published = bool(plan and plan.status == 'published')
    if published:
        from app.services.crew_change import validate_new_member
        validate_new_member(worker.id, job)

    # unique(task_id, user_id) is a database constraint, and a second tap on the
    # same man must not become a 500. Checked, not caught.
    existing = WorkPlanOperationAssignment.query.filter_by(
        task_id=task_id, user_id=user_id).first()
    if existing:
        return jsonify({'status': 'success',
                        'message': 'Already on this operation',
                        'assignment': existing.to_dict(get_language(user))}), 200

    row = WorkPlanOperationAssignment(
        task_id=task_id, work_plan_job_id=job_id, user_id=user_id)
    db.session.add(row)

    # See the docstring: without this he cannot see the job at all.
    job_assignment = WorkPlanAssignment.query.filter_by(
        work_plan_job_id=job_id, user_id=user_id).first()
    added_to_job = False
    if not job_assignment:
        db.session.add(WorkPlanAssignment(
            work_plan_job_id=job_id, user_id=user_id, is_lead=False))
        added_to_job = True

    db.session.commit()
    if added_to_job and published:
        from app.services.crew_change import notify_crew_moved
        notify_crew_moved(job, added_id=worker.id)
    return jsonify({'status': 'success',
                    'message': 'Assigned to the operation',
                    'added_to_job': added_to_job,
                    'assignment': row.to_dict(get_language(user))}), 201


@bp.route('/jobs/<int:job_id>/tasks/<int:task_id>/assignees/<int:user_id>',
          methods=['DELETE'])
@jwt_required()
def unassign_from_operation(job_id, task_id, user_id):
    """Take one person off ONE operation.

    He STAYS on the job. He may have been put there before the operations
    arrived, or put there deliberately to help — and a planner who wants him off
    the order entirely already has the gesture for that, which also clears his
    lines.
    """
    from app.models import WorkPlanOperationAssignment
    engineer_or_admin_required()

    job = db.session.get(WorkPlanJob, job_id)
    if not job:
        raise NotFoundError("Job not found")

    day = db.session.get(WorkPlanDay, job.work_plan_day_id)
    plan = db.session.get(WorkPlan, day.work_plan_id) if day else None
    if plan:
        from app.services.crew_change import assert_crew_editable
        assert_crew_editable(plan, job)

    row = WorkPlanOperationAssignment.query.filter_by(
        task_id=task_id, user_id=user_id, work_plan_job_id=job_id).first()
    if not row:
        raise NotFoundError("That person is not on this operation")

    db.session.delete(row)
    db.session.commit()
    return jsonify({'status': 'success',
                    'message': 'Removed from the operation'}), 200


@bp.route('/jobs/<int:job_id>/tasks/<int:task_id>', methods=['DELETE'])
@jwt_required()
def delete_job_task(job_id, task_id):
    """Remove one line from a job's list.

    A worker may remove an attachment HE added — a blurred photo, a voice note
    recorded by mistake. He may not remove anything else, and cannot touch a
    line the planner wrote.
    """
    user = get_current_user()
    job = _job_for_tasks(job_id)

    task = db.session.get(WorkPlanJobTask, task_id)
    kind, key = anchor_for_job(job)
    if not task or task.anchor_kind != kind or task.anchor_key != key:
        raise NotFoundError("Sub-task not found on this job")

    if user.role not in PLANNING_ROLES:
        if not (task.attachment_file_id and task.created_by_id == user.id):
            raise ForbiddenError("You can only remove a photo or voice note you added")

    # An operation's photos and voice notes go with it. They were attached TO
    # that line; leaving them behind would strand media nothing can display.
    for child in list(task.children or []):
        db.session.delete(child)
    db.session.delete(task)
    db.session.commit()

    return jsonify({'status': 'success',
                    'message': 'Sub-task removed',
                    **_task_payload(job, _tasks_for_job(job), get_language(user))}), 200
