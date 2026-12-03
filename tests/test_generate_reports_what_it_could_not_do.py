"""Generate says what it could NOT do (Ali, 2026-12-04, Generation idea A).

Before: the result carried only two numbers ('unscheduled', 'jobs_without_worker')
and the board showed one of them with no names. Now each comes with a list:
which job, which machine, which day, and why.
"""
from app.extensions import db
from app.services import work_plan_generator_service as gen
from app.services.work_plan_generator_service import WorkPlanGeneratorService
from tests.test_generator_assignment import _machine, _order, _plan, _rule, _user


def _east(db_session, name):
    u = _user(db_session, name)
    u.home_berth = 'east'
    db_session.session.commit()
    return u


def test_a_west_job_with_only_east_men_on_its_rule_is_listed_as_nobody_free(db_session, admin_user):
    _rule(db_session, 'west', 'regular_pm', [_east(db_session, 'Hassan'), _east(db_session, 'Omar')])
    plan = _plan(db_session, admin_user)
    _order(db_session, _machine(db_session, 'TT024', 'truck'), '700000002000')

    summary = WorkPlanGeneratorService.generate_plan(plan_id=plan.id)['summary']

    assert summary['jobs_without_worker'] == 1
    [row] = summary['crewless_jobs']
    assert row['reason'] == 'nobody_free'
    assert row['equipment_name'] == 'TT024'
    assert row['berth'] == 'west' and row['date'] and row['job_id']


def test_no_rule_and_nobody_fits_is_listed_as_no_rule(db_session, admin_user):
    admin_user.home_berth = 'east'           # the only other user, kept off a West job
    db_session.session.commit()
    _east(db_session, 'Karim')
    plan = _plan(db_session, admin_user)
    _order(db_session, _machine(db_session, 'TT025', 'truck'), '700000002001')

    summary = WorkPlanGeneratorService.generate_plan(plan_id=plan.id)['summary']

    assert [r['reason'] for r in summary['crewless_jobs']] == ['no_rule']


def test_work_that_found_no_day_is_named_with_its_order(db_session, admin_user, monkeypatch):
    monkeypatch.setattr(gen, '_plan_bundle_placement', lambda *a, **k: [])
    plan = _plan(db_session, admin_user)
    _order(db_session, _machine(db_session, 'TT026', 'truck'), '700000002002', hours=6)

    summary = WorkPlanGeneratorService.generate_plan(plan_id=plan.id)['summary']

    assert summary['unscheduled'] == 1
    [row] = summary['unscheduled_items']
    assert row['estimated_hours'] > 0           # the generator's own price, not SAP's
    del row['estimated_hours']
    assert row == {'order_number': '700000002002', 'equipment_name': 'TT026',
                   'description': '250HR SERVICE', 'berth': 'west', 'reason': 'week_full'}


def test_a_crewed_job_is_not_listed(db_session, admin_user):
    _rule(db_session, 'west', 'regular_pm', [_user(db_session, 'Ali'), _user(db_session, 'Zaid')])
    plan = _plan(db_session, admin_user)
    _order(db_session, _machine(db_session, 'TT027', 'truck'), '700000002003')

    summary = WorkPlanGeneratorService.generate_plan(plan_id=plan.id)['summary']

    assert summary['crewless_jobs'] == [] and summary['unscheduled_items'] == []
