"""Settings B (2026-12-04): Generate never plans a machine on a blacked-out day."""
from datetime import timedelta

from app.extensions import db
from app.models import EquipmentRestriction
from app.services.equipment_blackout import blocked_days
from app.services.work_plan_generator_service import WorkPlanGeneratorService
from tests.test_generator_assignment import MONDAY, _all_jobs, _machine, _order, _plan, _rule, _user


def _blackout(eq, start=None, end=None, permanent=False, active=True):
    r = EquipmentRestriction(equipment_id=eq.id, restriction_type='blackout', start_date=start,
                             end_date=end, is_permanent=permanent, is_active=active, reason='in workshop')
    db.session.add(r)
    db.session.commit()
    return r


def test_the_rule(db_session):
    eq = _machine(db_session, 'TT060', 'truck')
    days = [MONDAY + timedelta(days=i) for i in range(4)]
    _blackout(eq, MONDAY + timedelta(days=1), MONDAY + timedelta(days=2))
    assert blocked_days({eq.id}, days) == {(eq.id, days[1]), (eq.id, days[2])}


def test_inactive_or_other_types_block_nothing(db_session):
    eq = _machine(db_session, 'TT061', 'truck')
    _blackout(eq, permanent=True, active=False)
    db.session.add(EquipmentRestriction(equipment_id=eq.id, restriction_type='crew_size', is_permanent=True))
    db.session.commit()
    assert blocked_days({eq.id}, [MONDAY]) == set()


def test_generate_skips_the_blocked_days(db_session, admin_user, monkeypatch):
    import app.services.work_plan_generator_service as gen
    monkeypatch.setattr(gen, 'first_placeable_date', lambda: MONDAY)
    _rule(db_session, 'west', 'regular_pm', [_user(db_session, 'Ali'), _user(db_session, 'Zaid')])
    plan = _plan(db_session, admin_user)
    eq = _machine(db_session, 'TT062', 'truck')
    _order(db_session, eq, '700000004000')
    _blackout(eq, MONDAY, MONDAY + timedelta(days=3))
    WorkPlanGeneratorService.generate_plan(plan_id=plan.id)
    [job] = _all_jobs(plan)
    assert job.day.date > MONDAY + timedelta(days=3)


def test_blocked_all_week_stays_in_the_pool_with_its_reason(db_session, admin_user):
    plan = _plan(db_session, admin_user)
    eq = _machine(db_session, 'TT063', 'truck')
    _order(db_session, eq, '700000004001')
    _blackout(eq, permanent=True)
    summary = WorkPlanGeneratorService.generate_plan(plan_id=plan.id)['summary']
    assert _all_jobs(plan) == []
    assert summary['unscheduled_items'][0]['reason'] == 'machine_blocked'


def test_works_when_the_table_lacks_model_columns(db_session):
    """Production's table has no `value` column; Generate must not crash on it."""
    eq = _machine(db_session, 'TT064', 'truck')
    _blackout(eq, permanent=True)
    db.session.execute(db.text('ALTER TABLE equipment_restrictions DROP COLUMN value'))
    assert blocked_days({eq.id}, [MONDAY]) == {(eq.id, MONDAY)}
