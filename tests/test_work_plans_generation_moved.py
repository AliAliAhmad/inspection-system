"""The 9 generation routes (generate, reject, score, preview, auto-schedule,
conflicts x3, validate) moved from app/api/work_plans.py to
app/api/work_plans_generation.py (knot 4, option C, 2026-12-04). This proves each
one is still at its old address, under its old name, and finds every name it uses.

A route that lost an import would raise NameError: in testing that surfaces as an
exception or as a 500 whose message says "is not defined".
"""
from datetime import date, timedelta

import pytest

from app.models import WorkPlan
from tests.conftest import get_auth_header

ENDPOINTS = {
    'work_plans.generate_plan', 'work_plans.reject_generation',
    'work_plans.get_plan_score', 'work_plans.preview_candidates',
    'work_plans.auto_schedule', 'work_plans.get_plan_conflicts',
    'work_plans.resolve_conflict', 'work_plans.ignore_conflict',
    'work_plans.validate_plan',
}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_generation'


@pytest.fixture
def plan(db_session, admin_user):
    start = date(2026, 11, 29)
    p = WorkPlan(week_start=start, week_end=start + timedelta(days=6),
                 status='draft', created_by_id=admin_user.id)
    db_session.session.add(p)
    db_session.session.commit()
    return p


@pytest.mark.parametrize('method, url', [
    ('post', '/api/work-plans/{id}/generate'),
    ('post', '/api/work-plans/{id}/generate/reject'),
    ('get', '/api/work-plans/{id}/score'),
    ('get', '/api/work-plans/{id}/generate/preview'),
    ('post', '/api/work-plans/{id}/auto-schedule'),
    ('get', '/api/work-plans/{id}/conflicts'),
    ('post', '/api/work-plans/{id}/conflicts/999999/resolve'),
    ('post', '/api/work-plans/{id}/conflicts/999999/ignore'),
    ('post', '/api/work-plans/{id}/validate'),
])
def test_each_moved_route_answers_without_a_missing_name(client, admin_user, plan, method, url):
    headers = get_auth_header(client, 'admin@test.com', 'admin123')
    resp = getattr(client, method)(url.format(id=plan.id), headers=headers, json={})
    assert resp.status_code != 405
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)
