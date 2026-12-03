"""The 5 pool routes moved from app/api/work_plans.py to
app/api/work_plans_sap_import.py (knot 4, option C, 2026-12-04)."""
import pytest

from tests.conftest import get_auth_header

ENDPOINTS = {'work_plans.clear_sap_pool', 'work_plans.import_sap_orders',
             'work_plans.get_available_jobs', 'work_plans.download_sap_import_template',
             'work_plans.download_materials_template'}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_sap_import'


@pytest.mark.parametrize('method, url', [
    ('get', '/api/work-plans/available-jobs?berth=east'),
    ('get', '/api/work-plans/templates/sap-import'),
    ('get', '/api/work-plans/templates/materials'),
    ('post', '/api/work-plans/import-sap'),
    ('post', '/api/work-plans/clear-pool/2026-11-29'),
])
def test_each_moved_route_answers(client, admin_user, method, url):
    resp = getattr(client, method)(url, headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code < 500
    if resp.mimetype == 'application/json':      # the templates answer with an Excel file
        assert 'is not defined' not in resp.get_data(as_text=True)
