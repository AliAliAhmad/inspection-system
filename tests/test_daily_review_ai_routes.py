"""The daily-review AI panels must answer, not 500 (seen live 2026-12-03 19:26 UTC).

They asked for fields that never existed (`reviewed_by_id`, tracking `date`/`shift`,
`WorkPlanJobAssignment`) and joined job->tracking without saying which of the two
links to use. Each route is opened here against real rows.
"""
from datetime import date, datetime, timedelta

import pytest

from tests.conftest import get_auth_header, make_equipment
from app.extensions import db
from app.models import (User, WorkPlan, WorkPlanAssignment, WorkPlanDailyReview, WorkPlanDay,
                        WorkPlanJob, WorkPlanJobRating, WorkPlanJobTracking)


@pytest.fixture
def world(db_session, admin_user):
    today = date.today()
    plan = WorkPlan(week_start=today, week_end=today + timedelta(days=6),
                    status='published', created_by_id=admin_user.id)
    db.session.add(plan)
    db.session.flush()
    day = WorkPlanDay(work_plan_id=plan.id, date=today)
    db.session.add(day)
    db.session.flush()
    eq = make_equipment(db_session, 'RS109', 'RS109')
    job = WorkPlanJob(work_plan_day_id=day.id, job_type='pm', equipment_id=eq.id,
                      estimated_hours=8, berth='east')
    db.session.add(job)
    db.session.flush()
    db.session.add(WorkPlanAssignment(work_plan_job_id=job.id, user_id=admin_user.id, is_lead=True))
    db.session.add(WorkPlanJobTracking(work_plan_job_id=job.id, status='completed', shift_type='day',
                                       actual_hours=10, completed_at=datetime.utcnow()))
    # A second, unfinished job for the same man: his completion rate is 50%,
    # so predict-incomplete reaches its prediction (8h job + weak record).
    job2 = WorkPlanJob(work_plan_day_id=day.id, job_type='defect', equipment_id=eq.id,
                       estimated_hours=8, berth='west')
    db.session.add(job2)
    db.session.flush()
    db.session.add(WorkPlanAssignment(work_plan_job_id=job2.id, user_id=admin_user.id, is_lead=True))
    # total 10, approved 5: the 'Low Completion Rate' insight branch.
    review = WorkPlanDailyReview(engineer_id=admin_user.id, date=today, shift_type='day',
                                 total_jobs=10, approved_jobs=5)
    db.session.add(review)
    db.session.flush()
    # 11 ratings by the admin (one per man per job): past bias-check's "< 10" door.
    for i in range(11):
        man = User(email=f'm{i}@test.com', full_name=f'Man {i}', role='specialist',
                   role_id=f'M{i:03d}', shift='day')
        man.set_password('x12345')
        db.session.add(man)
        db.session.flush()
        db.session.add(WorkPlanJobRating(work_plan_job_id=job.id, user_id=man.id,
                                         qc_rating=5 if i % 2 else 3, rated_by_id=admin_user.id,
                                         daily_review_id=review.id))
    db.session.commit()
    return dict(review=review, admin=admin_user, today=today)


@pytest.mark.parametrize('path', [
    '/api/work-plan-tracking/ai/time-accuracy?days=30',
    '/api/work-plan-tracking/ai/predict-incomplete?date={today}',
    '/api/work-plan-tracking/ai/bias-check/{admin}?days=30',
    '/api/work-plan-tracking/ai/feedback-summary/{admin}',
    '/api/work-plan-tracking/{review}/ai/suggest-ratings',
    '/api/work-plan-tracking/{review}/ai/insights',
    '/api/work-plan-tracking/{review}/ai/recommendations',
])
def test_every_panel_answers(client, world, path):
    url = path.format(today=world['today'].isoformat(), admin=world['admin'].id,
                      review=world['review'].id)
    resp = client.get(url, headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.status_code == 200, resp.get_data(as_text=True)[:300]


def test_time_accuracy_sees_the_finished_job(client, world):
    resp = client.get('/api/work-plan-tracking/ai/time-accuracy?days=30',
                      headers=get_auth_header(client, 'admin@test.com', 'admin123'))
    assert resp.get_json()['data']['sample_size'] == 1


def _get(client, url):
    return client.get(url, headers=get_auth_header(client, 'admin@test.com', 'admin123')).get_json()['data']


def test_the_deep_branches_run(client, world):
    bias = _get(client, f"/api/work-plan-tracking/ai/bias-check/{world['admin'].id}?days=30")
    assert bias.get('has_sufficient_data') is not False, bias
    preds = _get(client, f"/api/work-plan-tracking/ai/predict-incomplete?date={world['today'].isoformat()}")
    assert preds and all('risk_score' in p for p in preds)
    recs = _get(client, f"/api/work-plan-tracking/{world['review'].id}/ai/recommendations")
    assert recs
    insights = _get(client, f"/api/work-plan-tracking/{world['review'].id}/ai/insights")
    assert any('Completion' in i.get('title', '') for i in insights)
    assert _get(client, f"/api/work-plan-tracking/{world['review'].id}/ai/suggest-ratings")
