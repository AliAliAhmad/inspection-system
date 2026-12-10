"""AI planner step 4 (2026-12-11): the morning check.

Ali: "daily he check and tarck it and allign it". Yesterday's jobs are read
with the one truth (SAP, a person, a running timer — never assumed). A job
nobody reported on is treated as NOT done and moved to today (his choice); a
job a person answered for is carried the way a planner's carry-over does it.
A job set by hand is never touched. Every change can be undone.
"""

from datetime import datetime, timedelta

import pytest

from app.extensions import db
from app.models import (WorkPlan, WorkPlanAssignment, WorkPlanCarryOver, WorkPlanDay,
                        WorkPlanJob, WorkPlanJobTracking)
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent import daily
from app.services.plan_agent.mode import set_mode
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _user

SUNDAY = MONDAY - timedelta(days=1)
TODAY = MONDAY                     # so "yesterday" is Sunday, the week's first day


@pytest.fixture
def ai_on(app, db_session, admin_user):
    old = app.config.get("PLAN_AGENT_ENABLED")
    app.config["PLAN_AGENT_ENABLED"] = True
    set_mode("ai", admin_user.id)
    db.session.commit()
    yield
    app.config["PLAN_AGENT_ENABLED"] = old


def _week(admin_user, status="published", days=3):
    plan = WorkPlan(week_start=SUNDAY, week_end=SUNDAY + timedelta(days=6), status=status,
                    created_by_id=admin_user.id)
    db.session.add(plan)
    db.session.flush()
    rows = [WorkPlanDay(work_plan_id=plan.id, date=SUNDAY + timedelta(days=i)) for i in range(days)]
    db.session.add_all(rows)
    db.session.commit()
    return plan, rows


def _job(day, order="7001", hours=4.5, **extra):
    job = WorkPlanJob(work_plan_day_id=day.id, job_type="pm", berth="west",
                      description="250HR SERVICE", estimated_hours=hours,
                      sap_order_number=order, **extra)
    db.session.add(job)
    db.session.commit()
    return job


def _track(job, status, **fields):
    db.session.add(WorkPlanJobTracking(work_plan_job_id=job.id, status=status, **fields))
    db.session.commit()
    db.session.refresh(job)


def _admin(client):
    return get_auth_header(client, "admin@test.com", "admin123")


def test_a_job_nobody_reported_on_moves_to_today(client, db_session, admin_user, ai_on):
    plan, days = _week(admin_user)
    boss = _user(db_session, "Hassan")
    job = _job(days[0], engineer_id=boss.id)
    _track(job, "not_started", auto_flagged=True, auto_flag_type="not_started")
    run = daily.run_daily(today=TODAY)
    db.session.refresh(job)
    assert run.status == "done", run.summary
    assert job.work_plan_day_id == days[1].id, "moved to today, the same job row"
    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one()
    assert tracking.status == "pending" and tracking.auto_flagged is False
    assert [a.tool for a in run.actions] == ["move"]
    assert "NOBODY REPORTED on 1 of yesterday's 1 jobs" in run.report_en
    assert "No report — Hassan: 1 jobs" in run.report_en
    assert "لم يُبلِّغ أحد" in run.report_ar


def test_a_finished_job_and_a_running_timer_are_left_alone(client, db_session, admin_user, ai_on):
    plan, days = _week(admin_user)
    done, running = _job(days[0], "7001"), _job(days[0], "7002")
    _track(done, "completed")
    _track(running, "in_progress", started_at=datetime.utcnow())
    run = daily.run_daily(today=TODAY)
    for job in (done, running):
        db.session.refresh(job)
        assert job.work_plan_day_id == days[0].id
    assert run.actions.count() == 0
    assert "1 done" in run.report_en and "timer running" in run.report_en


def test_a_job_a_person_said_was_not_done_is_carried_and_his_answer_stays(client, db_session,
                                                                         admin_user, ai_on):
    plan, days = _week(admin_user)
    man = _user(db_session, "Ali")
    job = _job(days[0])
    db.session.add(WorkPlanAssignment(work_plan_job_id=job.id, user_id=man.id, is_lead=True))
    _track(job, "incomplete", incomplete_reason_category="missing_parts", remaining_hours=3)
    run = daily.run_daily(today=TODAY)
    db.session.refresh(job)
    assert job.work_plan_day_id == days[0].id, "his answer stays on its day as the record"
    assert WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one().status == "incomplete"
    carried = WorkPlanJob.query.filter(WorkPlanJob.id != job.id).one()
    assert carried.work_plan_day_id == days[1].id and float(carried.estimated_hours) == 3.0
    assert carried.sap_order_number == "7001" and carried.notes.startswith("[CARRY-OVER]")
    assert [(a.user_id, a.is_lead) for a in carried.assignments] == [(man.id, True)]
    record = WorkPlanCarryOver.query.one()
    assert (record.original_job_id, record.new_job_id, record.reason_category) == \
        (job.id, carried.id, "missing_parts")
    assert "1 not finished (carried to today)" in run.report_en


def test_a_split_service_is_merged_into_its_planned_other_half(client, db_session, admin_user,
                                                               ai_on):
    plan, days = _week(admin_user)
    part1, part2 = _job(days[0], "7001", hours=8), _job(days[1], "7001", hours=4)
    _track(part1, "incomplete", incomplete_reason_category="time_ran_out", remaining_hours=6)
    daily.run_daily(today=TODAY)
    db.session.refresh(part2)
    assert WorkPlanJob.query.count() == 2, "no second copy of the machine beside its other half"
    assert float(part2.estimated_hours) == 6.0
    assert WorkPlanCarryOver.query.one().new_job_id == part2.id


def test_a_job_set_by_hand_is_never_moved(client, db_session, admin_user, ai_on):
    plan, days = _week(admin_user)
    by_person = _job(days[0], "7001", locked=True, lock_source="human")
    old_lock = _job(days[0], "7002", locked=True)             # NULL = a person, from before
    must_do = _job(days[0], "7003", locked=True, lock_source="must_do")
    run = daily.run_daily(today=TODAY)
    for job in (by_person, old_lock, must_do):
        db.session.refresh(job)
    assert by_person.work_plan_day_id == days[0].id and old_lock.work_plan_day_id == days[0].id
    assert must_do.work_plan_day_id == days[1].id, "Generate's own lock is the agent's to move"
    assert "2 unfinished jobs were set by hand" in run.report_en


def test_a_job_a_planner_already_carried_is_not_carried_twice(client, db_session, admin_user,
                                                              ai_on):
    plan, days = _week(admin_user)
    job, copy = _job(days[0]), _job(days[1])
    _track(job, "incomplete", incomplete_reason_category="other")
    db.session.add(WorkPlanCarryOver(original_job_id=job.id, new_job_id=copy.id,
                                     reason_category="other", carried_over_by_id=admin_user.id))
    db.session.commit()
    daily.run_daily(today=TODAY)
    assert WorkPlanJob.query.count() == 2 and WorkPlanCarryOver.query.count() == 1


def test_running_twice_changes_nothing_the_second_time(client, db_session, admin_user, ai_on):
    plan, days = _week(admin_user)
    _job(days[0])
    daily.run_daily(today=TODAY)
    second = daily.run_daily(today=TODAY)
    assert second.actions.count() == 0 and WorkPlanJob.query.count() == 1


def test_a_draft_week_is_not_touched(client, db_session, admin_user, ai_on):
    plan, days = _week(admin_user, status="draft")
    job = _job(days[0])
    run = daily.run_daily(today=TODAY)
    db.session.refresh(job)
    assert run.status == "skipped" and job.work_plan_day_id == days[0].id


def test_when_today_has_no_plan_nothing_moves_and_the_report_says_so(client, db_session,
                                                                     admin_user, ai_on):
    plan, days = _week(admin_user, days=1)                     # the week has only Sunday
    job = _job(days[0])
    run = daily.run_daily(today=TODAY)
    db.session.refresh(job)
    assert job.work_plan_day_id == days[0].id
    assert "Today has no published plan" in run.report_en


def test_undo_puts_the_moved_job_back_and_removes_the_carried_copy(client, db_session, admin_user,
                                                                   ai_on):
    plan, days = _week(admin_user)
    silent, answered = _job(days[0], "7001"), _job(days[0], "7002")
    _track(answered, "incomplete", incomplete_reason_category="missing_parts", remaining_hours=2)
    run = daily.run_daily(today=TODAY)
    assert WorkPlanJob.query.count() == 3
    r = client.post(f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client))
    assert r.status_code == 200, r.get_json()
    db.session.refresh(silent)
    assert silent.work_plan_day_id == days[0].id
    assert WorkPlanJob.query.count() == 2 and WorkPlanCarryOver.query.count() == 0
    assert WorkPlanJobTracking.query.filter_by(work_plan_job_id=answered.id).one().status == "incomplete"


def test_the_timer_runs_once_a_morning_in_ai_mode_only(client, db_session, admin_user, app):
    at = lambda hour, minute=0: datetime.combine(TODAY, datetime.min.time()) + timedelta(
        hours=hour, minutes=minute)
    assert daily.daily_due(at(6)) is False, "Manual mode"
    app.config["PLAN_AGENT_ENABLED"] = True
    try:
        set_mode("ai", admin_user.id)
        db.session.commit()
        plan, days = _week(admin_user)
        _job(days[0])
        assert daily.daily_due(at(5, 30)) is False, "before 05:40"
        assert daily.daily_due(at(5, 40)) is True
        daily.run_daily(today=TODAY)
        assert daily.daily_due(at(9)) is False, "once a day"
        tomorrow = datetime.combine(TODAY + timedelta(days=1), datetime.min.time()) + timedelta(hours=6)
        assert daily.daily_due(tomorrow) is True
    finally:
        app.config["PLAN_AGENT_ENABLED"] = False


def test_run_now_can_ask_for_the_morning_check(client, db_session, admin_user, ai_on, monkeypatch):
    plan, days = _week(admin_user)
    _job(days[0])
    monkeypatch.setattr("app.utils.decorators.planning_today", lambda: TODAY)
    r = client.post("/api/work-plans/agent/run", json={"kind": "daily"}, headers=_admin(client))
    assert r.status_code == 200, r.get_json()
    run = db.session.get(PlanAgentRun, r.get_json()["data"]["run_id"])
    assert run.kind == "daily" and run.status == "done"
