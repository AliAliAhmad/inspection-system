"""Auto crew on drop + crew check on move (Ali, 2026-12-04).

After a drop the board offers [Auto crew]; a moved crew with men away that day
gets [Keep crew] [Pick new crew]. Same rule as Generate (staff_one_job).
"""
import pytest

from tests.conftest import get_auth_header
from app.extensions import db
from app.models import Leave, WorkPlanAssignment, WorkPlanDay, WorkPlanJob
from tests.test_generator_assignment import MONDAY, _machine, _plan, _rule, _user


@pytest.fixture
def board(db_session, admin_user):
    ali, zaid = _user(db_session, 'Ali'), _user(db_session, 'Zaid')
    rule = _rule(db_session, 'west', 'regular_pm', [ali, zaid])
    rule.primary_mech_lead_id = ali.id      # the lead is the rule's named lead, as in Generate
    plan = _plan(db_session, admin_user)
    day = WorkPlanDay(work_plan_id=plan.id, date=MONDAY)
    db.session.add(day)
    db.session.flush()
    job = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', berth='west', estimated_hours=4,
                      equipment_id=_machine(db_session, 'TT097', 'truck').id)
    db.session.add(job)
    db.session.commit()
    return dict(plan=plan, day=day, job=job, ali=ali, zaid=zaid)


def _h(client):
    return get_auth_header(client, 'admin@test.com', 'admin123')


def _url(b, what):
    return f"/api/work-plans/{b['plan'].id}/jobs/{b['job'].id}/{what}"


def test_auto_crew_fills_by_the_rule_with_one_lead(client, board):
    r = client.post(_url(board, 'auto-crew'), json={}, headers=_h(client))
    assert r.status_code == 200, r.get_data(as_text=True)
    crew = r.get_json()['crew']
    assert {c['id'] for c in crew} == {board['ali'].id, board['zaid'].id}
    assert [c['id'] for c in crew if c['is_lead']] == [board['ali'].id]


def test_a_job_with_a_crew_is_not_refilled_unless_replace(client, board):
    client.post(_url(board, 'auto-crew'), json={}, headers=_h(client))
    assert client.post(_url(board, 'auto-crew'), json={}, headers=_h(client)).status_code == 400
    assert client.post(_url(board, 'auto-crew'), json={'replace': True}, headers=_h(client)).status_code == 200
    assert WorkPlanAssignment.query.filter_by(work_plan_job_id=board['job'].id).count() == 2


def test_auto_crew_skips_a_man_on_leave(client, board):
    db.session.add(Leave(user_id=board['zaid'].id, leave_type='annual', date_from=MONDAY,
                         date_to=MONDAY, total_days=1, status='approved'))
    db.session.commit()
    crew = client.post(_url(board, 'auto-crew'), json={}, headers=_h(client)).get_json()['crew']
    assert board['zaid'].id not in {c['id'] for c in crew}


def test_auto_crew_fills_the_berth_supervisor(client, board, db_session):
    from tests.test_week_supervisors import _person
    west = _person('west@t.iq', 'engineer')
    board['plan'].supervisor_west_id = west.id
    db.session.commit()
    r = client.post(_url(board, 'auto-crew'), json={}, headers=_h(client))
    assert r.get_json()['supervisor_id'] == west.id


def test_crew_check_names_the_man_away_that_day(client, board):
    for u, lead in ((board['ali'], True), (board['zaid'], False)):
        db.session.add(WorkPlanAssignment(work_plan_job_id=board['job'].id, user_id=u.id, is_lead=lead))
    db.session.add(Leave(user_id=board['zaid'].id, leave_type='annual', date_from=MONDAY,
                         date_to=MONDAY, total_days=1, status='approved'))
    db.session.commit()
    body = client.get(_url(board, 'crew-check'), headers=_h(client)).get_json()
    assert [c['id'] for c in body['off']] == [board['zaid'].id]


def test_a_job_from_another_plan_is_refused(client, board, db_session, admin_user):
    from datetime import timedelta
    from app.models import WorkPlan
    other = WorkPlan(week_start=MONDAY + timedelta(days=7), week_end=MONDAY + timedelta(days=13),
                     status='draft', created_by_id=admin_user.id)
    db.session.add(other)
    db.session.commit()
    r = client.post(f"/api/work-plans/{other.id}/jobs/{board['job'].id}/auto-crew", json={},
                    headers=_h(client))
    assert r.status_code == 404
