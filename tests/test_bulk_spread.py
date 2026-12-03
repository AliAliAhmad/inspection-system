"""Bulk A — "Spread from <day>" (Ali, 2026-12-04): fill each day only up to its
real budget (men x 6 h, per berth and team), then the next; never overfill;
name what fits nowhere."""
from datetime import timedelta

from app.extensions import db
from app.models import WorkPlanDay, WorkPlanJob
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _plan, _rule, _user


def _week(db_session, admin_user):
    _rule(db_session, 'west', 'regular_pm', [_user(db_session, 'Ali'), _user(db_session, 'Zaid')])
    plan = _plan(db_session, admin_user)
    days = [WorkPlanDay(work_plan_id=plan.id, date=MONDAY + timedelta(days=i)) for i in range(7)]
    db.session.add_all(days)
    db.session.commit()
    return plan, days


def _pm(day, hours=4.5):
    job = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', berth='west',
                      description='250HR SERVICE', estimated_hours=hours)
    db.session.add(job)
    db.session.commit()
    return job


def _spread(client, plan, jobs, day):
    return client.post(f'/api/work-plans/{plan.id}/jobs/bulk-spread',
                       json={'job_ids': [j.id for j in jobs], 'from_day_id': day.id},
                       headers=get_auth_header(client, 'admin@test.com', 'admin123'))


def test_each_day_takes_only_what_its_crew_can_do(client, db_session, admin_user):
    plan, days = _week(db_session, admin_user)
    # 2 men x 6 h = 12 man-hours a day; a 4.5 h PM for a pair costs 9.
    jobs = [_pm(days[0]) for _ in range(3)]
    r = _spread(client, plan, jobs, days[1])
    assert r.status_code == 200, r.get_json()
    placed = {p['job_id']: p['day_id'] for p in r.get_json()['placed']}
    assert [placed[j.id] for j in jobs] == [days[1].id, days[2].id, days[3].id]
    assert r.get_json()['unplaced'] == []


def test_work_already_on_a_day_counts(client, db_session, admin_user):
    plan, days = _week(db_session, admin_user)
    _pm(days[1])                              # Tuesday already holds 9 of its 12
    job = _pm(days[0])
    r = _spread(client, plan, [job], days[1])
    assert r.get_json()['placed'][0]['day_id'] == days[2].id


def test_a_job_bigger_than_any_day_is_named_and_not_moved(client, db_session, admin_user):
    plan, days = _week(db_session, admin_user)
    big = _pm(days[0], hours=20)              # 40 man-hours > 12 on every day
    r = _spread(client, plan, [big], days[1])
    assert r.get_json()['placed'] == []
    assert r.get_json()['unplaced'][0]['job_id'] == big.id
    db.session.refresh(big)
    assert big.work_plan_day_id == days[0].id


def test_no_team_rules_means_no_budget_and_a_clear_refusal(client, db_session, admin_user):
    plan = _plan(db_session, admin_user)
    day = WorkPlanDay(work_plan_id=plan.id, date=MONDAY)
    db.session.add(day)
    db.session.commit()
    r = _spread(client, plan, [_pm(day)], day)
    assert r.status_code == 400
