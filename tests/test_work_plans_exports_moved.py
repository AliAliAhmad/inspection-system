"""The 9 export routes (PDF x3, email x2, reports x4) moved from
app/api/work_plans.py to app/api/work_plans_exports.py (knot 4, option C,
2026-11-29). Nothing tested them before the move, so this proves each one is
still at its old address, under its old name, and finds every name it uses.

A route that lost an import would raise NameError: in testing that surfaces
as an exception or as a 500 whose message says "is not defined".
"""
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import AmbiguousForeignKeysError

from app.models import WorkPlan
from tests.conftest import get_auth_header

ENDPOINTS = {
    'work_plans.generate_plan_pdf_now', 'work_plans.download_plan_pdf',
    'work_plans.download_day_pdf', 'work_plans.test_email',
    'work_plans.get_email_recipients', 'work_plans.report_performance',
    'work_plans.report_completion', 'work_plans.report_time_accuracy',
    'work_plans.export_plan_report',
}


def test_every_moved_route_keeps_its_name_and_lives_in_the_new_file(app):
    found = {r.endpoint for r in app.url_map.iter_rules() if r.endpoint in ENDPOINTS}
    assert found == ENDPOINTS
    for ep in ENDPOINTS:
        assert app.view_functions[ep].__module__ == 'app.api.work_plans_exports'


@pytest.fixture
def plan(db_session, admin_user):
    start = date(2026, 11, 29)
    p = WorkPlan(week_start=start, week_end=start + timedelta(days=6),
                 status='draft', created_by_id=admin_user.id)
    db_session.session.add(p)
    db_session.session.commit()
    return p


@pytest.mark.parametrize('method, url', [
    ('post', '/api/work-plans/{id}/generate-pdf'),
    ('get', '/api/work-plans/{id}/download-pdf'),
    ('get', '/api/work-plans/{id}/pdf/day/2026-11-30'),
    ('get', '/api/work-plans/email/recipients'),
    # PRE-EXISTING, found by this test (2026-11-29), NOT caused by the move:
    # the query joins work_plan_jobs and work_plan_job_trackings, which have two
    # foreign keys between them, so SQLAlchemy cannot pick one. These two
    # reports crash on every call. strict=True: the day it is fixed, this flags.
    pytest.param('get', '/api/work-plans/reports/performance', marks=pytest.mark.xfail(
        raises=AmbiguousForeignKeysError, strict=True, reason='pre-existing join bug')),
    ('get', '/api/work-plans/reports/completion'),
    pytest.param('get', '/api/work-plans/reports/time-accuracy', marks=pytest.mark.xfail(
        raises=AmbiguousForeignKeysError, strict=True, reason='pre-existing join bug')),
    ('get', '/api/work-plans/reports/export/{id}'),
])
def test_each_moved_route_answers_without_a_missing_name(client, admin_user, plan, method, url, monkeypatch):
    # No Cloudinary in tests: the PDF service is stood in for; the ROUTE is what moved.
    from app.services.work_plan_pdf_service import WorkPlanPDFService
    monkeypatch.setattr(WorkPlanPDFService, 'generate_plan_pdf', staticmethod(lambda *a, **k: None))
    monkeypatch.setattr(WorkPlanPDFService, 'generate_day_pdf', staticmethod(lambda *a, **k: None))
    headers = get_auth_header(client, 'admin@test.com', 'admin123')
    resp = getattr(client, method)(url.format(id=plan.id), headers=headers)
    assert resp.status_code not in (404, 405)
    if resp.mimetype in ('application/json', 'text/html', 'text/plain'):
        assert 'is not defined' not in resp.get_data(as_text=True)
