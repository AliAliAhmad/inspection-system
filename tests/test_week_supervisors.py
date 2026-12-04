"""This week's supervisors (Ali, 2026-12-04): "one supervisor per berth for day, the
night is one for both, and it is changeable, and the supervisors are the engineers"."""
from datetime import timedelta

import pytest

from tests.conftest import get_auth_header
from app.extensions import db
from app.models import User, WorkPlan, WorkPlanDay, WorkPlanJob
from app.services.week_supervisors import fill_missing_supervisors
from app.services.work_plan_generator_service import WorkPlanGeneratorService
from tests.test_generator_assignment import MONDAY, _all_jobs, _machine, _order, _plan, _rule, _user


def _person(email, role):
    u = User(email=email, full_name=email.split('@')[0], role=role,
             role_id=email.split('@')[0].upper()[:12], shift='day')
    u.set_password('test123')
    db.session.add(u)
    db.session.commit()
    return u


def _h(client):
    return get_auth_header(client, 'admin@test.com', 'admin123')


def test_set_and_read_the_three(client, db_session, admin_user):
    plan = _plan(db_session, admin_user)
    east, west, night = (_person(f'{n}@t.iq', 'engineer') for n in ('east', 'west', 'night'))
    r = client.put(f'/api/work-plans/{plan.id}/supervisors',
                   json={'east': east.id, 'west': west.id, 'night': night.id}, headers=_h(client))
    assert r.status_code == 200
    got = client.get(f'/api/work-plans/{plan.id}/supervisors', headers=_h(client)).get_json()['supervisors']
    assert (got['east']['id'], got['west']['id'], got['night']['id']) == (east.id, west.id, night.id)


def test_only_engineers_or_admins_may_supervise(client, db_session, admin_user):
    plan = _plan(db_session, admin_user)
    fitter = _person('fit@t.iq', 'specialist')
    r = client.put(f'/api/work-plans/{plan.id}/supervisors', json={'east': fitter.id}, headers=_h(client))
    assert r.status_code == 400


def test_a_new_week_starts_with_last_weeks(client, db_session, admin_user):
    east = _person('east@t.iq', 'engineer')
    old = _plan(db_session, admin_user)
    old.supervisor_east_id = east.id
    new = WorkPlan(week_start=MONDAY + timedelta(days=7), week_end=MONDAY + timedelta(days=13),
                   status='draft', created_by_id=admin_user.id)
    db.session.add(new)
    db.session.commit()
    got = client.get(f'/api/work-plans/{new.id}/supervisors', headers=_h(client)).get_json()['supervisors']
    assert got['east']['id'] == east.id


def test_fill_by_berth_never_over_a_hand_set_one(db_session, admin_user):
    plan = _plan(db_session, admin_user)
    east, west, mine = (_person(f'{n}@t.iq', 'engineer') for n in ('east', 'west', 'mine'))
    plan.supervisor_east_id, plan.supervisor_west_id = east.id, west.id
    day = WorkPlanDay(work_plan_id=plan.id, date=MONDAY)
    db.session.add(day)
    db.session.flush()
    eq = _machine(db_session, 'TT095', 'truck')
    jw = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', equipment_id=eq.id, berth='west', estimated_hours=2)
    jb = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', equipment_id=eq.id, berth='both', estimated_hours=2)
    jh = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', equipment_id=eq.id, berth='west', estimated_hours=2,
                     engineer_id=mine.id)
    db.session.add_all([jw, jb, jh])
    db.session.flush()
    assert fill_missing_supervisors(plan, [jw, jb, jh]) == 2
    assert (jw.engineer_id, jb.engineer_id, jh.engineer_id) == (west.id, east.id, mine.id)


def test_generate_fills_the_supervisor(db_session, admin_user, monkeypatch):
    import app.services.work_plan_generator_service as gen
    monkeypatch.setattr(gen, 'first_placeable_date', lambda: MONDAY)
    _rule(db_session, 'west', 'regular_pm', [_user(db_session, 'Ali'), _user(db_session, 'Zaid')])
    plan = _plan(db_session, admin_user)
    west = _person('west@t.iq', 'engineer')
    plan.supervisor_west_id = west.id
    db.session.commit()
    _order(db_session, _machine(db_session, 'TT096', 'truck'), '700000009001')
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    [job] = _all_jobs(plan)
    assert job.engineer_id == west.id
