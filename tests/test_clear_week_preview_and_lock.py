"""Admin A (2026-12-04): Clear week previews before deleting, and never clears a locked job."""
from datetime import date, timedelta

from app.extensions import db
from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
from tests.conftest import get_auth_header


def _week(admin_user):
    start = date(2026, 11, 29)
    plan = WorkPlan(week_start=start, week_end=start + timedelta(days=6), status='draft',
                    created_by_id=admin_user.id)
    db.session.add(plan)
    db.session.flush()
    day = WorkPlanDay(work_plan_id=plan.id, date=start + timedelta(days=1))
    db.session.add(day)
    db.session.flush()
    jobs = [WorkPlanJob(work_plan_day_id=day.id, job_type='corrective', berth='east',
                        description=f'j{i}', estimated_hours=2) for i in range(3)]
    db.session.add_all(jobs)
    db.session.commit()
    return plan, jobs


def test_preview_deletes_nothing_and_counts_the_lock(client, db_session, admin_user):
    plan, jobs = _week(admin_user)
    jobs[0].locked = True
    db.session.commit()
    h = get_auth_header(client, 'admin@test.com', 'admin123')
    r = client.post('/api/work-plans/clear-jobs/2026-11-29?preview=1', headers=h)
    assert r.get_json() == {'status': 'preview', 'would_delete': 2, 'sap_orders_back_to_pool': 0,
                            'kept_worked': 0, 'kept_locked': 1}
    assert WorkPlanJob.query.count() == 3


def test_clear_keeps_the_locked_job(client, db_session, admin_user):
    plan, jobs = _week(admin_user)
    jobs[0].locked = True
    db.session.commit()
    locked_id = jobs[0].id
    r = client.post('/api/work-plans/clear-jobs/2026-11-29',
                    headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert r.status_code == 200
    assert [j.id for j in WorkPlanJob.query.all()] == [locked_id]


def test_cleanup_never_deletes_part_2_of_a_split_pm(client, db_session, admin_user):
    plan, jobs = _week(admin_user)
    for j in jobs[:2]:
        j.sap_order_number, j.is_split = '700000005000', True
    db.session.commit()
    client.post('/api/work-plans/cleanup/2026-11-29',
                headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert WorkPlanJob.query.count() == 3


def test_check_week_lists_the_three_kinds(client, db_session, admin_user, monkeypatch):
    plan, jobs = _week(admin_user)
    jobs[0].sap_order_number = jobs[1].sap_order_number = '700000005001'
    db.session.commit()
    import app.utils.decorators as deco
    monkeypatch.setattr(deco, 'planning_today', lambda: date(2026, 12, 5))
    r = client.get(f'/api/work-plans/{plan.id}/health',
                   headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    d = r.get_json()['data']
    assert [x['order_number'] for x in d['duplicates']] == ['700000005001']
    assert len(d['past_unstarted']) == 3          # Monday 30 Nov is over, nothing started
    assert len(d['crewless']) == 3                # nobody on any of them
