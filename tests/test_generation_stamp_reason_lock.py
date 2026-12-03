"""Generate's stamp, its reason, and the lock (Ali, 2026-12-04).

Before: the generator recognised its own jobs by `ai_confidence`, a column that
was never created, so Reject removed NOTHING (while saying it had) and every
Re-generate piled new jobs on top of the old ones.
"""
import json

from app.extensions import db
from app.models import WorkPlanJob
from app.services.work_plan_generator_service import WorkPlanGeneratorService
from tests.conftest import get_auth_header
from tests.test_generator_assignment import _all_jobs, _machine, _order, _plan, _rule, _user


def _week(db_session, admin_user, n=2):
    _rule(db_session, 'west', 'regular_pm', [_user(db_session, 'Ali'), _user(db_session, 'Zaid')])
    plan = _plan(db_session, admin_user)
    for i in range(n):
        _order(db_session, _machine(db_session, f'TT1{i}', 'truck'), f'70000000300{i}')
    return plan


def test_generate_stamps_its_jobs_and_reject_really_removes_them(db_session, admin_user):
    plan = _week(db_session, admin_user)
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    jobs = _all_jobs(plan)
    assert jobs and all(j.ai_confidence is not None for j in jobs)

    removed = WorkPlanGeneratorService.reject_generation(plan.id)['removed']

    assert removed == len(jobs)
    assert _all_jobs(plan) == []


def test_reject_keeps_a_locked_job_and_a_hand_placed_one(db_session, admin_user):
    plan = _week(db_session, admin_user)
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    first, second = _all_jobs(plan)
    first.locked = True
    hand = WorkPlanJob(work_plan_day_id=second.work_plan_day_id, job_type='pm',
                       description='typed by hand', estimated_hours=2)
    db.session.add(hand)
    db.session.commit()

    WorkPlanGeneratorService.reject_generation(plan.id)

    left = {j.id for j in _all_jobs(plan)}
    assert left == {first.id, hand.id}


def test_regenerate_replaces_its_own_jobs_instead_of_piling_up(db_session, admin_user):
    plan = _week(db_session, admin_user)
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    before = len(_all_jobs(plan))
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    assert len(_all_jobs(plan)) == before


def test_each_generated_job_says_why_it_is_there(db_session, admin_user):
    plan = _week(db_session, admin_user, n=1)
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    [job] = _all_jobs(plan)
    reason = json.loads(job.plan_reason)
    assert reason['priority'] and 'score' in reason
    assert reason['crew']['how'] == 'rule'
    assert reason['crew']['berth'] == 'west' and reason['crew']['team_type'] == 'regular_pm'
    assert sorted(reason['crew']['men']) == ['Ali', 'Zaid']
    assert job.to_dict()['is_generated'] is True and job.to_dict()['plan_reason']


def test_lock_routes_planner_only_and_day_lock_covers_every_job(client, db_session, admin_user):
    plan = _week(db_session, admin_user)
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    job = _all_jobs(plan)[0]
    headers = get_auth_header(client, admin_user.email, 'admin123')

    r = client.post(f'/api/work-plans/{plan.id}/jobs/{job.id}/lock', json={'locked': True}, headers=headers)
    assert r.status_code == 200 and r.get_json()['locked'] is True
    assert client.post(f'/api/work-plans/{plan.id}/jobs/{job.id}/lock', json={'locked': 'yes'},
                       headers=headers).status_code == 400

    r = client.post(f'/api/work-plans/{plan.id}/days/{job.work_plan_day_id}/lock',
                    json={'locked': True}, headers=headers)
    assert r.status_code == 200
    db.session.expire_all()
    assert all(j.locked for j in db.session.get(WorkPlanJob, job.id).day.jobs)

    worker = _user(db_session, 'Worker')
    worker.set_password('secret1')
    db.session.commit()
    w = get_auth_header(client, worker.email, 'secret1')
    assert client.post(f'/api/work-plans/{plan.id}/jobs/{job.id}/lock', json={'locked': False},
                       headers=w).status_code == 403
