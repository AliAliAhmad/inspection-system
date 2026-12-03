"""The 6 crew routes (assign, unassign, crew-change options/list/create/withdraw)
moved from app/api/work_plans.py to app/api/work_plans_crew.py (knot 4, option C,
2026-12-04). Each is still at its old address, under its old name, and finds
every name it uses (a lost import surfaces as a 500 / "is not defined").
"""
from datetime import date, timedelta

import pytest

from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
from tests.conftest import get_auth_header

ENDPOINTS = {
    'work_plans.assign_user', 'work_plans.unassign_user',
    'work_plans.crew_change_options', 'work_plans.list_crew_change_requests',
    'work_plans.create_crew_change_request', 'work_plans.withdraw_crew_change_request',
}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_crew'


@pytest.fixture
def job(db_session, admin_user):
    start = date(2026, 11, 29)
    p = WorkPlan(week_start=start, week_end=start + timedelta(days=6),
                 status='draft', created_by_id=admin_user.id)
    db_session.session.add(p)
    db_session.session.flush()
    d = WorkPlanDay(work_plan_id=p.id, date=start + timedelta(days=1))
    db_session.session.add(d)
    db_session.session.flush()
    j = WorkPlanJob(work_plan_day_id=d.id, job_type='pm', berth='east',
                    description='250HR', estimated_hours=4)
    db_session.session.add(j)
    db_session.session.commit()
    return j


@pytest.mark.parametrize('method, url, body', [
    ('post', '/api/work-plans/{plan}/jobs/{job}/assignments', {'user_id': 'ADMIN'}),
    ('delete', '/api/work-plans/{plan}/jobs/{job}/assignments/999999', None),
    ('get', '/api/work-plans/jobs/{job}/crew-change-options', None),
    ('get', '/api/work-plans/jobs/{job}/crew-change-requests', None),
    ('post', '/api/work-plans/jobs/{job}/crew-change-requests', {}),
    ('delete', '/api/work-plans/crew-change-requests/999999', None),
])
def test_each_moved_route_answers_without_a_missing_name(client, admin_user, job, method, url, body):
    headers = get_auth_header(client, 'admin@test.com', 'admin123')
    if body and body.get('user_id') == 'ADMIN':
        body = {'user_id': admin_user.id}
    resp = getattr(client, method)(url.format(plan=job.day.work_plan_id, job=job.id),
                                   headers=headers, json=body)
    assert resp.status_code != 405
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)
