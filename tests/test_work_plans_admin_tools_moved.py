"""The 3 admin-tool routes moved from app/api/work_plans.py to
app/api/work_plans_admin_tools.py (knot 4, option C, 2026-12-04)."""
from tests.conftest import get_auth_header

ENDPOINTS = {'work_plans.debug_work_plan', 'work_plans.cleanup_duplicate_jobs',
             'work_plans.clear_all_jobs'}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_admin_tools'


def test_each_moved_route_answers(client, admin_user):
    h = get_auth_header(client, 'admin@test.com', 'admin123')
    for method, url in (('get', '/api/work-plans/debug/2026-11-29'),
                        ('post', '/api/work-plans/cleanup/2026-11-29'),
                        ('post', '/api/work-plans/clear-jobs/2026-11-29')):
        r = getattr(client, method)(url, headers=h)
        assert r.status_code < 500, (url, r.get_data(as_text=True)[:200])
        assert 'is not defined' not in r.get_data(as_text=True)
