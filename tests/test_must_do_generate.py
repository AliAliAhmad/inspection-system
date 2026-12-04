"""⭐ must-do in Generate (Ali, 2026-12-04): "I choose what I will do this week so you add".

His rules: ⭐ go FIRST; ⭐ may fill a day to the full 8 h shift while filler stops at
6 h; a placed ⭐ job is locked so Re-generate leaves it; a ⭐ that does not fit is
named first. One placeable day and a 2-man team (16 h shift, 12 h ordinary) make
every rule visible.
"""
from datetime import timedelta

import pytest

from app.extensions import db
from app.models import WorkPlanMustDo
from app.services.work_plan_generator_service import WorkPlanGeneratorService
from tests.test_generator_assignment import MONDAY, _all_jobs, _machine, _order, _plan, _rule, _user

LAST_DAY = MONDAY + timedelta(days=6)


@pytest.fixture
def week(db_session, admin_user, monkeypatch):
    import app.services.work_plan_generator_service as gen
    monkeypatch.setattr(gen, 'first_placeable_date', lambda: LAST_DAY)
    _rule(db_session, 'west', 'regular_pm', [_user(db_session, 'Ali'), _user(db_session, 'Zaid')])
    return _plan(db_session, admin_user)


def _star(plan, order):
    db.session.add(WorkPlanMustDo(work_plan_id=plan.id, sap_order_number=order.order_number,
                                  created_by_id=plan.created_by_id))
    db.session.commit()


def _placed(plan):
    return {j.sap_order_number for j in _all_jobs(plan)}


def test_a_star_beats_a_more_urgent_job_for_the_last_slot(db_session, week):
    urgent = _order(db_session, _machine(db_session, 'TT070', 'truck'), '700000007001',
                    hours=4.5, priority='urgent')
    mine = _order(db_session, _machine(db_session, 'TT071', 'truck'), '700000007002',
                  hours=4.5, priority='low')
    _star(week, mine)
    WorkPlanGeneratorService.generate_plan(plan_id=week.id)
    assert _placed(week) == {mine.order_number}      # 9 + 9 man-hours > 16: only one fits


def _day_already_holding_7_man_hours(db_session, plan):
    """A hand-placed 3.5 h PM on the only open day: a pair = 7 of the 16 h shift."""
    from app.models import WorkPlanDay, WorkPlanJob
    day = WorkPlanDay(work_plan_id=plan.id, date=LAST_DAY)
    db.session.add(day)
    db.session.flush()
    eq = _machine(db_session, 'TT090', 'truck')
    db.session.add(WorkPlanJob(work_plan_day_id=day.id, job_type='pm', equipment_id=eq.id,
                               estimated_hours=3.5, berth='west'))
    db.session.commit()


def test_a_star_may_use_the_full_shift(db_session, week):
    _day_already_holding_7_man_hours(db_session, week)
    mine = _order(db_session, _machine(db_session, 'TT072', 'truck'), '700000007003', hours=4.5)
    _star(week, mine)
    WorkPlanGeneratorService.generate_plan(plan_id=week.id)
    assert mine.order_number in _placed(week)        # 7 + 9 = 16: the full shift


def test_filler_still_stops_at_six_hours(db_session, week):
    _day_already_holding_7_man_hours(db_session, week)
    other = _order(db_session, _machine(db_session, 'TT074', 'truck'), '700000007005', hours=4.5)
    WorkPlanGeneratorService.generate_plan(plan_id=week.id)
    assert other.order_number not in _placed(week)   # 16 > 12: the old rule


def test_a_placed_star_is_locked_and_survives_regenerate(db_session, week):
    mine = _order(db_session, _machine(db_session, 'TT076', 'truck'), '700000007007', hours=4.5)
    _star(week, mine)
    WorkPlanGeneratorService.generate_plan(plan_id=week.id)
    [job] = _all_jobs(week)
    assert job.locked is True
    first_id = job.id
    WorkPlanGeneratorService.generate_plan(plan_id=week.id)
    assert [j.id for j in _all_jobs(week)] == [first_id]


def test_a_star_that_does_not_fit_is_named_first(db_session, week):
    big = _order(db_session, _machine(db_session, 'TT077', 'truck'), '700000007008', hours=4.5)
    other = _order(db_session, _machine(db_session, 'TT078', 'truck'), '700000007009', hours=4.5)
    filler = _order(db_session, _machine(db_session, 'TT079', 'truck'), '700000007010', hours=4.5)
    _star(week, big)
    _star(week, other)
    items = WorkPlanGeneratorService.generate_plan(plan_id=week.id)['summary']['unscheduled_items']
    assert items[0]['reason'] == 'must_do_no_room'
    assert {i['order_number'] for i in items} >= {filler.order_number}
