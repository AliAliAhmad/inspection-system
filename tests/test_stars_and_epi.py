"""Engineer stars and EPI read fields that never existed (2026-12-04).

`plan_date`, `day_id`, `job.status`, `reviewer_id`, `review_date`, assignment
`job_id`. The nightly star job swallowed each error per engineer, so engineers got
NO daily stars at all, and the leaderboard EPI for an engineer crashed. These run
the real code against a real day.
"""
from datetime import date, datetime, timedelta

import pytest

from tests.conftest import make_equipment
from app.extensions import db
from app.models import (User, WorkPlan, WorkPlanAssignment, WorkPlanDailyReview, WorkPlanDay,
                        WorkPlanJob, WorkPlanJobTracking)
from app.models.star_history import StarHistory
from app.services.epi_service import EPIService
from app.services.rating_calculation_service import RatingCalculationService

DAY = date.today() - timedelta(days=1)


def _user(email, role):
    u = User(email=email, full_name=email.split('@')[0], role=role,
             role_id=email.split('@')[0].upper()[:12], shift='day')
    u.set_password('x12345')
    db.session.add(u)
    db.session.flush()
    return u


@pytest.fixture
def day_of_work(db_session, admin_user):
    eng = _user('eng@test.com', 'engineer')
    fitter = _user('fit@test.com', 'specialist')
    plan = WorkPlan(week_start=DAY, week_end=DAY + timedelta(days=6), status='published',
                    created_by_id=eng.id)
    db.session.add(plan)
    db.session.flush()
    day = WorkPlanDay(work_plan_id=plan.id, date=DAY)
    db.session.add(day)
    db.session.flush()
    eq = make_equipment(db_session, 'RS109', 'RS109')
    jobs = []
    for done in (True, True, True, True, True, True, True, True, True, False):  # 9 of 10 done
        j = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', equipment_id=eq.id,
                        estimated_hours=4, berth='east', engineer_id=eng.id)
        db.session.add(j)
        db.session.flush()
        db.session.add(WorkPlanAssignment(work_plan_job_id=j.id, user_id=fitter.id, is_lead=True))
        db.session.add(WorkPlanJobTracking(work_plan_job_id=j.id, shift_type='day',
                                           status='completed' if done else 'in_progress'))
        jobs.append(j)
    db.session.add(WorkPlanDailyReview(engineer_id=eng.id, date=DAY, shift_type='day',
                                       status='submitted',
                                       submitted_at=datetime.combine(DAY, datetime.min.time()) + timedelta(hours=20)))
    db.session.add(StarHistory(user_id=fitter.id, role='specialist', target_type='specialist_job',
                               target_date=DAY, total_stars=5))
    db.session.commit()
    return dict(eng=eng, fitter=fitter, day=day)


def test_engineer_daily_stars(day_of_work):
    stars = RatingCalculationService().calculate_engineer_daily_stars(day_of_work['eng'].id, DAY)
    assert stars['star_1'] is True      # 9 of 10 finished = 90%
    assert stars['star_2'] is True      # his review for the day was submitted
    assert stars['star_3'] is True      # no machine went to stop
    assert stars['star_4'] is True      # his crew averages 5 stars


def test_plan_completion_star_needs_90_percent(day_of_work):
    t = WorkPlanJobTracking.query.filter_by(status='completed').first()
    t.status = 'in_progress'
    db.session.commit()
    stars = RatingCalculationService().calculate_engineer_daily_stars(day_of_work['eng'].id, DAY)
    assert stars['star_1'] is False     # 8 of 10


def test_nightly_run_saves_engineer_stars(day_of_work):
    result = RatingCalculationService().calculate_all_daily_stars(DAY)
    assert result['engineer_count'] >= 1
    assert StarHistory.query.filter_by(user_id=day_of_work['eng'].id, role='engineer').count() == 1


@pytest.mark.parametrize('role', ['engineer', 'specialist', 'inspector'])
def test_epi_answers_for_every_role(day_of_work, role):
    user = {'engineer': day_of_work['eng'], 'specialist': day_of_work['fitter']}.get(role) \
        or _user('insp@test.com', 'inspector')
    epi = EPIService().calculate_epi(user.id, role, days=30)
    assert 'total' in epi or 'epi' in epi or epi, epi


def test_engineer_epi_counts_his_jobs_and_reviews(day_of_work):
    epi = EPIService()._calc_engineer_epi(day_of_work['eng'].id, DAY - timedelta(days=1))
    assert epi['completion'] == pytest.approx(18.0)   # 9/10 x 20
    assert epi['timeliness'] == pytest.approx(20.0)   # submitted on the day


def test_weekly_snapshots_run(day_of_work):
    EPIService().generate_weekly_snapshots()
