"""The 4 bulk routes moved from app/api/work_plans.py to
app/api/work_plans_jobs_bulk.py (knot 4, option C, 2026-12-04)."""
from datetime import date, timedelta

import pytest

from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
from tests.conftest import get_auth_header

ENDPOINTS = {'work_plans.bulk_move_jobs', 'work_plans.bulk_delete_jobs',
             'work_plans.bulk_update_priority', 'work_plans.bulk_assign_users'}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_jobs_bulk'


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
    j = WorkPlanJob(work_plan_day_id=d.id, job_type='corrective', berth='east',
                    description='x', estimated_hours=2)
    db_session.session.add(j)
    db_session.session.commit()
    return j


@pytest.mark.parametrize('tail, body', [
    ('bulk-move', {'job_ids': ['J'], 'target_day_id': 'D'}),
    ('bulk-priority', {'job_ids': ['J'], 'priority': 'urgent'}),
    ('bulk-assign', {'job_ids': ['J'], 'user_ids': ['U']}),
    ('bulk-delete', {'job_ids': ['J']}),
])
def test_each_moved_route_answers(client, admin_user, job, tail, body):
    fill = {'J': job.id, 'D': job.work_plan_day_id, 'U': admin_user.id}
    body = {k: ([fill.get(x, x) for x in v] if isinstance(v, list) else fill.get(v, v)) for k, v in body.items()}
    resp = client.post(f'/api/work-plans/{job.day.work_plan_id}/jobs/{tail}', json=body,
                       headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
