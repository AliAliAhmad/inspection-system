"""
The worker's phone view: GET /my-plan (his week, and the jobs he supervises).

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URL, same function name.
`get_planning_today` is imported HERE by name, so a test that freezes the yard
date must patch `app.api.work_plans_my_plan.get_planning_today`.
"""

from datetime import datetime
from flask import request, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy.orm import joinedload
from app.models import WorkPlan, WorkPlanAssignment, WorkPlanDay, WorkPlanJob, WorkPlanJobTask
from app.exceptions.api_exceptions import ValidationError
from app.utils.decorators import (get_current_user, get_language,
                                  planning_today as get_planning_today)
from app.api.work_plans import bp, _note_for_reader


# ==================== MY PLAN ====================

@bp.route('/my-plan', methods=['GET'])
@jwt_required()
def get_my_plan():
    """
    Get the current user's assigned jobs for a week.
    Optimized to include tracking data and use eager loading.

    Query params:
        - week_start: Week to get (YYYY-MM-DD), defaults to current week
    """
    from sqlalchemy.orm import joinedload

    user = get_current_user()
    # Must be get_language(), not user.language: `users.language` defaults to 'en'
    # and is only ever set by an admin editing the user, so a worker who switched
    # the app to Arabic still had 'en' stored and this whole screen came back in
    # English. Same reasoning as get_job_details().
    language = get_language(user)
    want_ar = language == 'ar'

    week_start = request.args.get('week_start')
    if week_start:
        try:
            week_date = datetime.strptime(week_start, '%Y-%m-%d').date()
        except ValueError:
            raise ValidationError("Invalid date format. Use YYYY-MM-DD")
    else:
        # planning_today(), not utcnow().date(). The yard is Baghdad (UTC+3) and
        # the server runs UTC, so between 00:00 and 03:00 local the server still
        # believes it is YESTERDAY — and the plan containing today then fails the
        # `week_start <= date <= week_end` match entirely. A worker opening the
        # app at 1am saw an empty week. The rest of the planner already moved to
        # planning_today() for exactly this; /my-plan was missed.
        week_date = get_planning_today()

    # Plans can start on any day of the week (e.g., Sunday from the web
    # planner), so match the published plan whose date range contains the
    # requested date instead of requiring an exact Monday week_start.
    # Optimized query with eager loading to prevent N+1 issues
    plan = WorkPlan.query.options(
        joinedload(WorkPlan.days)
        .joinedload(WorkPlanDay.jobs)
        .joinedload(WorkPlanJob.assignments)
        # ...and the user on each one. This block already served
        # a.user.full_name, so without this it was a query per assignment on
        # every worker's week — invisible until someone counted.
        .joinedload(WorkPlanAssignment.user),
        joinedload(WorkPlan.days)
        .joinedload(WorkPlanDay.jobs)
        .joinedload(WorkPlanJob.equipment),
        joinedload(WorkPlan.days)
        .joinedload(WorkPlanDay.jobs)
        .joinedload(WorkPlanJob.defect),
        joinedload(WorkPlan.days)
        .joinedload(WorkPlanDay.jobs)
        .joinedload(WorkPlanJob.tracking),
        joinedload(WorkPlan.pdf_file),
    ).filter(
        WorkPlan.week_start <= week_date,
        WorkPlan.week_end >= week_date,
        WorkPlan.status == 'published',
    ).order_by(WorkPlan.week_start.desc()).first()

    if not plan:
        return jsonify({
            'status': 'success',
            'message': 'No published plan for this week',
            'work_plan': None,
            'my_jobs': [],
            'total_jobs': 0
        }), 200

    # Get user's assigned jobs with minimal data + tracking
    my_jobs = []
    my_job_objs = []
    dicts_by_job_id = {}
    supervised_jobs = []
    for day in plan.days:
        day_jobs = []
        for job in day.jobs:
            for assignment in job.assignments:
                if assignment.user_id == user.id:
                    # Build compact job dict with only essential data
                    job_dict = {
                        'id': job.id,
                        'job_type': job.job_type,
                        'berth': job.berth,
                        'equipment_id': job.equipment_id,
                        'equipment': {
                            'id': job.equipment.id,
                            # Swapped in place so the job card needs no client
                            # change. Only the CACHED translation is served here:
                            # this endpoint renders a whole week of jobs, and
                            # translating each one would put the entire screen
                            # behind a flaky external API. get_job_details() is
                            # what fills description_ar, one job at a time.
                            'name': (job.equipment.name_ar
                                     if want_ar and job.equipment.name_ar
                                     else job.equipment.name),
                            'serial_number': job.equipment.serial_number
                        } if job.equipment else None,
                        'defect_id': job.defect_id,
                        'defect': {
                            'id': job.defect.id,
                            'description': (job.defect.description_ar
                                            if want_ar and job.defect.description_ar
                                            else job.defect.description),
                            'status': job.defect.status
                        } if job.defect else None,
                        'sap_order_number': job.sap_order_number,
                        # The card shows this now, not just the details screen —
                        # a worker was seeing a machine name and no hint of what
                        # the job actually was. Arabic comes from the phrase
                        # store, filled in one query below.
                        'description': job.description,
                        'estimated_hours': job.estimated_hours,
                        'planned_time_hours': float(job.planned_time_hours) if job.planned_time_hours is not None else None,
                        'has_planned_time': job.has_planned_time(),
                        'priority': job.priority,
                        'notes': _note_for_reader(job.notes, want_ar),
                        'checklist_required': job.checklist_required,
                        'checklist_completed': job.checklist_completed,
                        'completion_photo_required': job.completion_photo_required,
                        'is_lead': assignment.is_lead,
                        'day_date': day.date.isoformat(),
                        'day_name': day.date.strftime('%A'),
                        'assignments': [
                            {
                                'id': a.id,
                                'user_id': a.user_id,
                                'user_name': a.user.display_name(language) if a.user else None,
                                'is_lead': a.is_lead
                            } for a in job.assignments
                        ],
                    }

                    # Add tracking info if exists
                    if job.tracking:
                        t = job.tracking
                        job_dict['tracking'] = {
                            'id': t.id,
                            'status': t.status,
                            'started_at': (t.started_at.isoformat() + 'Z') if t.started_at else None,
                            'paused_at': (t.paused_at.isoformat() + 'Z') if t.paused_at else None,
                            'completed_at': (t.completed_at.isoformat() + 'Z') if t.completed_at else None,
                            'total_paused_minutes': t.total_paused_minutes or 0,
                            'actual_hours': float(t.actual_hours) if t.actual_hours else None,
                            'is_running': t.is_running(),
                            'is_paused': t.is_paused(),
                            'work_notes': t.work_notes,
                        }
                    else:
                        job_dict['tracking'] = None

                    day_jobs.append(job_dict)
                    my_job_objs.append(job)
                    dicts_by_job_id[job.id] = job_dict
                    break

        if day_jobs:
            my_jobs.append({
                'date': day.date.isoformat(),
                'day_name': day.date.strftime('%A'),
                'jobs': day_jobs
            })

        # JOBS HE WATCHES, kept apart from jobs he DOES.
        #
        # Ali, 2026-09-23: a supervisor "watches over it — not one of the
        # workers". So this is a SECOND list, never merged into my_jobs, and he
        # is deliberately given no WorkPlanAssignment row — that would count him
        # in bundle_man_hours, the day budget, _step_assign, the board's avatars
        # and every "unassigned" number in the app.
        #
        # Built here rather than in its own endpoint because `plan.days` is
        # already eager-loaded above: a second endpoint would repeat the week
        # resolution, the joins and the publish check for no gain.
        #
        # Deliberately SMALLER than a worker's dict. He needs to know what is
        # happening on his machines, not to do the work: what job, which
        # machine, which day, who is on it, and how it is going.
        watched = []
        for job in day.jobs:
            if job.engineer_id != user.id:
                continue
            equipment_name = None
            if job.equipment:
                equipment_name = ((job.equipment.name_ar or job.equipment.name)
                                  if want_ar else job.equipment.name)
            watched.append({
                'id': job.id,
                'job_type': job.job_type,
                'berth': job.berth,
                'description': job.description,
                'equipment_name': equipment_name,
                'estimated_hours': (float(job.estimated_hours)
                                    if job.estimated_hours is not None else None),
                # A job has no status column of its own — how it is going lives
                # on its tracking row, which is also where the worker's screen
                # reads it. None means nobody has started.
                'status': job.tracking.status if job.tracking else None,
                'started_at': ((job.tracking.started_at.isoformat() + 'Z')
                               if job.tracking and job.tracking.started_at else None),
                'is_running': job.tracking.is_running() if job.tracking else False,
                # Who is actually doing it — the thing a watcher most wants.
                'workers': [
                    a.user.display_name(language)
                    for a in job.assignments if a.user
                ],
            })

        if watched:
            supervised_jobs.append({
                'date': day.date.isoformat(),
                'day_name': day.date.strftime('%A'),
                'jobs': watched,
            })

    # Arabic for every job description on the screen, in ONE query. Read-only:
    # a week of jobs must never wait on a translation provider.
    if want_ar and dicts_by_job_id:
        from app.services.phrase_translation import to_arabic_many
        arabic = to_arabic_many([d.get('description') for d in dicts_by_job_id.values()])
        if arabic:
            for target in dicts_by_job_id.values():
                swapped = arabic.get(target.get('description'))
                if swapped:
                    target['description'] = swapped

    # Sub-task lists for the whole week in ONE query, not one per job. The
    # worker may tick these; he may not add or edit them (see the endpoints).
    for job_id, tasks in WorkPlanJobTask.for_jobs(my_job_objs).items():
        target = dicts_by_job_id.get(job_id)
        if target is not None:
            target['sub_tasks'] = [t.to_dict(language) for t in tasks]
            target['sub_tasks_done'] = len([t for t in tasks if t.is_done])

    return jsonify({
        'status': 'success',
        'work_plan': {
            'id': plan.id,
            'week_start': plan.week_start.isoformat(),
            'week_end': plan.week_end.isoformat(),
            'status': plan.status,
            'pdf_url': plan.pdf_file.get_url() if plan.pdf_file else None
        },
        'my_jobs': my_jobs,
        'total_jobs': sum(len(d['jobs']) for d in my_jobs),
        # Separate from my_jobs on purpose — see the loop above.
        'supervised_jobs': supervised_jobs,
        'total_supervised': sum(len(d['jobs']) for d in supervised_jobs),
    }), 200
