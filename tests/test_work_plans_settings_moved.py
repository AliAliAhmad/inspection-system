"""The 14 settings routes moved from app/api/work_plans.py to
app/api/work_plans_settings.py (knot 4, option C, 2026-12-04)."""
import pytest

from tests.conftest import get_auth_header

ENDPOINTS = {
    'work_plans.list_capacity_configs', 'work_plans.create_capacity_config',
    'work_plans.update_capacity_config', 'work_plans.delete_capacity_config',
    'work_plans.list_skills', 'work_plans.get_user_skills', 'work_plans.add_user_skill',
    'work_plans.update_skill', 'work_plans.delete_skill', 'work_plans.verify_skill',
    'work_plans.list_equipment_restrictions', 'work_plans.add_equipment_restriction',
    'work_plans.update_equipment_restriction', 'work_plans.delete_equipment_restriction',
}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_settings'


@pytest.mark.parametrize('method, url', [
    ('get', '/api/work-plans/capacity-config'), ('post', '/api/work-plans/capacity-config'),
    ('put', '/api/work-plans/capacity-config/999999'), ('delete', '/api/work-plans/capacity-config/999999'),
    ('get', '/api/work-plans/skills'), ('get', '/api/work-plans/skills/users/ADMIN'),
    ('post', '/api/work-plans/skills/users/ADMIN'), ('put', '/api/work-plans/skills/999999'),
    ('delete', '/api/work-plans/skills/999999'), ('post', '/api/work-plans/skills/999999/verify'),
    ('get', '/api/work-plans/equipment-restrictions'), ('post', '/api/work-plans/equipment-restrictions'),
    ('put', '/api/work-plans/equipment-restrictions/999999'),
    ('delete', '/api/work-plans/equipment-restrictions/999999'),
])
def test_each_moved_route_answers(client, admin_user, method, url):
    resp = getattr(client, method)(url.replace('ADMIN', str(admin_user.id)), json={},
                                   headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)
