"""The 15 jobs-on-a-day routes moved from app/api/work_plans.py to
app/api/work_plans_jobs.py (knot 4, option C, 2026-12-04). Each is still at its
old address, under its old name, and finds every name it uses (a lost import
surfaces as a 500 / "is not defined").
"""
from datetime import date, timedelta

import pytest

from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
from tests.conftest import get_auth_header

ENDPOINTS = {
    'work_plans.add_job', 'work_plans.schedule_sap_order', 'work_plans.update_job',
    'work_plans.link_sap_order', 'work_plans.link_candidates', 'work_plans.remove_job',
    'work_plans.get_job_details', 'work_plans.add_material', 'work_plans.remove_material',
    'work_plans.move_job', 'work_plans.get_job_dependencies', 'work_plans.add_job_dependency',
    'work_plans.remove_job_dependency', 'work_plans.split_job', 'work_plans.classify_job',
}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_jobs'


@pytest.fixture
def job(db_session, admin_user):
    start = date(2026, 11, 29)
    p = WorkPlan(week_start=start, week_end=start + timedelta(days=6),
                 status='draft', created_by_id=admin_user.id)
    db_session.session.add(p)
    db_session.session.flush()
    days = [WorkPlanDay(work_plan_id=p.id, date=start + timedelta(days=i)) for i in (1, 2)]
    db_session.session.add_all(days)
    db_session.session.flush()
    j = WorkPlanJob(work_plan_day_id=days[0].id, job_type='corrective', berth='east',
                    description='Typed by hand', estimated_hours=4)
    db_session.session.add(j)
    db_session.session.commit()
    j._other_day = days[1].id
    return j


@pytest.mark.parametrize('method, url, body', [
    ('post', '/api/work-plans/{plan}/jobs', {}),
    ('post', '/api/work-plans/{plan}/schedule-sap-order', {}),
    ('put', '/api/work-plans/{plan}/jobs/{job}', {'description': 'changed'}),
    ('post', '/api/work-plans/{plan}/jobs/{job}/link-sap-order', {}),
    ('get', '/api/work-plans/{plan}/jobs/{job}/link-candidates', None),
    ('get', '/api/work-plans/jobs/{job}/details', None),
    ('post', '/api/work-plans/{plan}/jobs/{job}/materials', {}),
    ('delete', '/api/work-plans/{plan}/jobs/{job}/materials/999999', None),
    ('post', '/api/work-plans/{plan}/jobs/{job}/move', {'day_id': 'OTHER'}),
    ('get', '/api/work-plans/{plan}/jobs/{job}/dependencies', None),
    ('post', '/api/work-plans/{plan}/jobs/{job}/dependencies', {}),
    ('delete', '/api/work-plans/{plan}/jobs/{job}/dependencies/999999', None),
    ('post', '/api/work-plans/{plan}/jobs/{job}/split', {}),
    ('post', '/api/work-plans/classify-job', {'description': 'replace hydraulic pump'}),
    ('delete', '/api/work-plans/{plan}/jobs/{job}', None),
])
def test_each_moved_route_answers_without_a_missing_name(client, admin_user, job, method, url, body, monkeypatch):
    import app.api.work_plans as wp
    monkeypatch.setattr(wp, '_classify_with_gemini', lambda *a, **k: None, raising=False)
    import app.api.work_plans_jobs as wpj
    monkeypatch.setattr(wpj, '_classify_with_gemini', lambda *a, **k: None)
    headers = get_auth_header(client, 'admin@test.com', 'admin123')
    if body and body.get('day_id') == 'OTHER':
        body = {'day_id': job._other_day}
    resp = getattr(client, method)(url.format(plan=job.day.work_plan_id, job=job.id),
                                   headers=headers, json=body)
    assert resp.status_code != 405
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)
