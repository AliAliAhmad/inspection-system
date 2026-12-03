"""The 8 task routes moved from app/api/work_plans.py to app/api/work_plans_tasks.py
(knot 4, option C, 2026-12-04)."""
from datetime import date, timedelta

import pytest

from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
from tests.conftest import get_auth_header

ENDPOINTS = {'work_plans.get_plan_job_tasks', 'work_plans.get_job_tasks', 'work_plans.add_job_task',
             'work_plans.update_job_task', 'work_plans.job_task_timer',
             'work_plans.assign_to_operation', 'work_plans.unassign_from_operation',
             'work_plans.delete_job_task'}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_tasks'


@pytest.fixture
def job(db_session, admin_user):
    start = date(2026, 11, 29)
    p = WorkPlan(week_start=start, week_end=start + timedelta(days=6), status='draft',
                 created_by_id=admin_user.id)
    db_session.session.add(p)
    db_session.session.flush()
    d = WorkPlanDay(work_plan_id=p.id, date=start + timedelta(days=1))
    db_session.session.add(d)
    db_session.session.flush()
    j = WorkPlanJob(work_plan_day_id=d.id, job_type='pm', berth='east', description='x',
                    estimated_hours=2, sap_order_number='700009990001')
    db_session.session.add(j)
    db_session.session.commit()
    return j


@pytest.mark.parametrize('method, url, body', [
    ('get', '/api/work-plans/{plan}/job-tasks', None),
    ('get', '/api/work-plans/jobs/{job}/tasks', None),
    ('post', '/api/work-plans/jobs/{job}/tasks', {'content': 'check oil'}),
    ('patch', '/api/work-plans/jobs/{job}/tasks/999999', {'is_done': True}),
    ('post', '/api/work-plans/jobs/{job}/tasks/999999/timer', {'action': 'start'}),
    ('post', '/api/work-plans/jobs/{job}/tasks/999999/assignees', {}),
    ('delete', '/api/work-plans/jobs/{job}/tasks/999999/assignees/999999', None),
    ('delete', '/api/work-plans/jobs/{job}/tasks/999999', None),
])
def test_each_moved_route_answers(client, admin_user, job, method, url, body):
    resp = getattr(client, method)(url.format(plan=job.day.work_plan_id, job=job.id), json=body,
                                   headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)
