"""Crew fuel gauge (Ali, 2026-12-10): the board shows each crew's day as
used / (men x 6 h), from the SAME budget Generate and Spread use."""
from datetime import timedelta

from app.extensions import db
from app.models import WorkPlanDay, WorkPlanJob
from app.models.roster import RosterEntry
from app.services.day_gauges import week_gauges
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _plan, _rule, _user


def _week(db_session, admin_user, men=('Ali', 'Zaid')):
    users = [_user(db_session, name) for name in men]
    _rule(db_session, 'west', 'regular_pm', users)
    plan = _plan(db_session, admin_user)
    days = [WorkPlanDay(work_plan_id=plan.id, date=MONDAY + timedelta(days=i)) for i in range(2)]
    db.session.add_all(days)
    db.session.commit()
    return plan, days, users


def _job(day, job_type='pm', berth='west', hours=4.5, description='250HR SERVICE'):
    job = WorkPlanJob(work_plan_day_id=day.id, job_type=job_type, berth=berth,
                      description=description, estimated_hours=hours)
    db.session.add(job)
    db.session.commit()
    return job


def test_a_day_is_measured_against_its_men_times_six(client, db_session, admin_user):
    plan, days, _ = _week(db_session, admin_user)
    _job(days[0])                                   # a pair x 4.5 h = 9 man-hours
    rows = week_gauges(plan)[days[0].id]['west']
    assert rows == [{'team': 'all', 'men': 2, 'plannable': 12.0, 'full': 16.0, 'used': 9.0}]
    assert week_gauges(plan)[days[1].id]['west'][0]['used'] == 0.0


def test_a_man_who_is_off_shrinks_that_day_only(client, db_session, admin_user):
    plan, days, users = _week(db_session, admin_user)
    db.session.add(RosterEntry(user_id=users[0].id, date=days[0].date, shift='off'))
    db.session.commit()
    gauges = week_gauges(plan)
    assert gauges[days[0].id]['west'][0]['plannable'] == 6.0
    assert gauges[days[1].id]['west'][0]['plannable'] == 12.0


def test_work_on_the_other_berth_is_not_charged_here(client, db_session, admin_user):
    plan, days, _ = _week(db_session, admin_user)
    _job(days[0], berth='east')
    gauges = week_gauges(plan)
    assert gauges[days[0].id]['west'][0]['used'] == 0.0


def test_an_inspection_job_costs_the_crew_nothing(client, db_session, admin_user):
    plan, days, _ = _week(db_session, admin_user)
    _job(days[0], job_type='inspection', description='Daily inspection')
    assert week_gauges(plan)[days[0].id]['west'][0]['used'] == 0.0


def test_no_team_rules_means_no_gauge_never_a_fake_one(client, db_session, admin_user):
    plan = _plan(db_session, admin_user)
    db.session.add(WorkPlanDay(work_plan_id=plan.id, date=MONDAY))
    db.session.commit()
    assert week_gauges(plan) is None
    r = client.get(f'/api/work-plans/{plan.id}/day-gauges',
                   headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert r.status_code == 200 and r.get_json()['data'] == {'available': False, 'days': {}}


def test_route_is_for_planners_and_keys_days_by_id(client, db_session, admin_user):
    plan, days, _ = _week(db_session, admin_user)
    _job(days[0])
    assert client.get(f'/api/work-plans/{plan.id}/day-gauges').status_code == 401
    r = client.get(f'/api/work-plans/{plan.id}/day-gauges',
                   headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    data = r.get_json()['data']
    assert data['available'] is True
    assert data['days'][str(days[0].id)]['west'][0]['used'] == 9.0
