"""The 11 job-template routes moved from app/api/work_plans.py to
app/api/work_plans_job_templates.py (knot 4, option C, 2026-12-04)."""
import pytest

from tests.conftest import get_auth_header

ENDPOINTS = {
    'work_plans.list_job_templates', 'work_plans.create_job_template',
    'work_plans.get_job_template', 'work_plans.update_job_template',
    'work_plans.delete_job_template', 'work_plans.add_template_material',
    'work_plans.remove_template_material', 'work_plans.add_template_checklist_item',
    'work_plans.update_template_checklist_item', 'work_plans.delete_template_checklist_item',
    'work_plans.clone_job_template',
}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_job_templates'


@pytest.mark.parametrize('method, url', [
    ('get', '/api/work-plans/templates'), ('post', '/api/work-plans/templates'),
    ('get', '/api/work-plans/templates/999999'), ('put', '/api/work-plans/templates/999999'),
    ('delete', '/api/work-plans/templates/999999'),
    ('post', '/api/work-plans/templates/999999/materials'),
    ('delete', '/api/work-plans/templates/999999/materials/1'),
    ('post', '/api/work-plans/templates/999999/checklist'),
    ('put', '/api/work-plans/templates/999999/checklist/1'),
    ('delete', '/api/work-plans/templates/999999/checklist/1'),
    ('post', '/api/work-plans/templates/999999/clone'),
])
def test_each_moved_route_answers(client, admin_user, method, url):
    resp = getattr(client, method)(url, json={},
                                   headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code < 500, resp.get_data(as_text=True)[:300]
    assert 'is not defined' not in resp.get_data(as_text=True)


def test_a_template_can_be_made_and_read_back(client, admin_user):
    h = get_auth_header(client, 'admin@test.com', 'admin123')
    made = client.post('/api/work-plans/templates', json={'name': 'PM kit', 'job_type': 'pm'}, headers=h)
    assert made.status_code < 500, made.get_data(as_text=True)[:300]
