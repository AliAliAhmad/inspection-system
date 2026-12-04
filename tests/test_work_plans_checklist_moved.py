"""The 3 job-checklist routes moved from app/api/work_plans.py to
app/api/work_plans_checklist.py (knot 4, option C, 2026-12-04)."""
import pytest

from tests.conftest import get_auth_header

ENDPOINTS = {'work_plans.get_job_checklist', 'work_plans.respond_to_checklist_item',
             'work_plans.complete_job_checklist'}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_checklist'


@pytest.mark.parametrize('method, url', [
    ('get', '/api/work-plans/999999/jobs/999999/checklist'),
    ('post', '/api/work-plans/999999/jobs/999999/checklist/1/respond'),
    ('post', '/api/work-plans/999999/jobs/999999/checklist/complete'),
])
def test_each_moved_route_answers(client, admin_user, method, url):
    resp = getattr(client, method)(url, json={},
                                   headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)
