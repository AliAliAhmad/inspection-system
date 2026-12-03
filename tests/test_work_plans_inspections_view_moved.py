"""The 3 inspection-view routes moved from app/api/work_plans.py to
app/api/work_plans_inspections_view.py (knot 4, option C, 2026-12-04)."""
import pytest

from tests.conftest import get_auth_header

ENDPOINTS = {'work_plans.get_day_inspections', 'work_plans.get_week_inspections',
             'work_plans.get_day_inspection_equipment'}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_inspections_view'


@pytest.mark.parametrize('url', [
    '/api/work-plans/day-inspections?date=2026-12-01',
    '/api/work-plans/week-inspections?start=2026-11-29&end=2026-12-05',
    '/api/work-plans/day-inspection-equipment?date=2026-12-01',
])
def test_each_moved_route_answers(client, admin_user, url):
    resp = client.get(url, headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)
