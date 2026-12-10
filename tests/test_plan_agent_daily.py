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


# ── Review fixes (2026-12-11 night) ─────────────────────────────────────────

def test_a_job_a_worker_started_is_never_wiped_back_to_not_started(client, db_session, admin_user,
                                                                   ai_on):
    """What the 19:00 auto-flag REALLY leaves on a started job: incomplete,
    time_ran_out, auto_flagged — with started_at set. That is partly done, not
    "no report", so the worker's start is kept and only what is left moves."""
    plan, days = _week(admin_user)
    job = _job(days[0], hours=6)
    _track(job, "incomplete", started_at=datetime(2026, 8, 23, 7, 0), actual_hours=2,
           incomplete_reason_category="time_ran_out", auto_flagged=True,
           auto_flag_type="not_completed")
    run = daily.run_daily(today=TODAY)
    db.session.refresh(job)
    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one()
    assert job.work_plan_day_id == days[0].id and tracking.started_at is not None
    assert tracking.status == "incomplete", "the worker's record stays as it was"
    carried = WorkPlanJob.query.filter(WorkPlanJob.id != job.id).one()
    assert float(carried.estimated_hours) == 4.0, "6 planned - 2 worked"
    assert run.report_en.count("no report (moved to today)") == 1 and "0 with no report" in run.report_en


def test_a_job_whose_line_timer_ran_is_not_no_report(client, db_session, admin_user, ai_on):
    from app.models.work_plan_job_task import WorkPlanJobTask, anchor_for
    from app.services.plan_agent.day_close import PARTLY, day_truth
    plan, days = _week(admin_user)
    job = _job(days[0])
    kind, key = anchor_for(job)
    db.session.add(WorkPlanJobTask(anchor_kind=kind, anchor_key=key, source="sap",
                                   operation_number="0010", content="Change oil",
                                   status="pending", started_at=datetime(2026, 8, 23, 8, 0),
                                   created_by_id=admin_user.id))
    db.session.commit()
    assert day_truth(job)["truth"] == PARTLY


def test_a_starred_job_on_today_is_never_pushed_out_to_make_room(client, db_session, admin_user,
                                                                 ai_on, monkeypatch):
    plan, days = _week(admin_user)
    starred = _job(days[1], "7009", locked=True, lock_source="must_do")
    _job(days[0], "7001")
    seen = {}

    def fake_make_room(plan_, day, needed, berth, key, protect_job_ids=None, **kw):
        seen["protected"] = set(protect_job_ids or ())
        return []

    monkeypatch.setattr("app.services.day_ripple.make_room", fake_make_room)
    daily.run_daily(today=TODAY)
    assert starred.id in seen["protected"]


def test_a_crew_whose_job_slid_away_is_told(client, db_session, admin_user, ai_on, monkeypatch):
    from app.models import Notification
    plan, days = _week(admin_user)
    man = _user(db_session, "Omar")
    victim = _job(days[1], "7050")
    db.session.add(WorkPlanAssignment(work_plan_job_id=victim.id, user_id=man.id))
    db.session.commit()
    _job(days[0], "7001")
    monkeypatch.setattr("app.services.day_ripple.make_room",
                        lambda *a, **k: [{"job_id": victim.id, "from": days[1].date.isoformat(),
                                          "to": "box"}])
    run = daily.run_daily(today=TODAY)
    told = Notification.query.filter_by(user_id=man.id).all()
    assert len(told) == 1 and "taken off" in told[0].message
    assert "went back to the POOL" in run.report_en


def test_an_order_already_on_this_weeks_plan_is_not_moved_twice(client, db_session, admin_user,
                                                                ai_on):
    """Week A's last day -> week B's first day. Friday's weekly run already put
    the order on week B, so the morning check must not move the old one too."""
    week_a = WorkPlan(week_start=SUNDAY - timedelta(days=7), week_end=SUNDAY - timedelta(days=1),
                      status="published", created_by_id=admin_user.id)
    db.session.add(week_a)
    db.session.flush()
    saturday = WorkPlanDay(work_plan_id=week_a.id, date=SUNDAY - timedelta(days=1))
    db.session.add(saturday)
    db.session.commit()
    plan_b, days_b = _week(admin_user)
    old = _job(saturday, "7001")
    _job(days_b[1], "7001")                          # Friday's weekly run carried it already
    run = daily.run_daily(today=SUNDAY)
    db.session.refresh(old)
    assert old.work_plan_day_id == saturday.id
    assert WorkPlanJob.query.filter_by(sap_order_number="7001").count() == 2
    assert "already on this week's plan" in run.report_en


def test_a_failed_morning_check_says_what_it_could_not_put_back(client, db_session, admin_user,
                                                                ai_on, monkeypatch):
    plan, days = _week(admin_user)
    _job(days[0], "7001")
    _job(days[0], "7002")
    calls = {"n": 0}
    real = daily._move_untouched

    def second_one_dies(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("boom")
        return real(*args, **kwargs)

    monkeypatch.setattr(daily, "_move_untouched", second_one_dies)
    run = daily.run_daily(today=TODAY)
    assert run.status == "failed" and "What it could put back was put back" in run.report_en
    assert {j.work_plan_day_id for j in WorkPlanJob.query.all()} == {days[0].id}, "the first move undone"


# ── Step 4 leftover: a man away today (2026-12-11 night) ───────────────────

def _team_week(db_session, admin_user, members):
    from tests.test_generator_assignment import _rule
    _rule(db_session, "west", "regular_pm", members)
    return _week(admin_user)


def _off_today(user, kind="leave"):
    from app.models.roster import RosterEntry
    db.session.add(RosterEntry(user_id=user.id, date=TODAY, shift=kind))
    db.session.commit()


def test_a_man_on_leave_today_is_swapped_for_a_free_man_of_his_team(client, db_session, admin_user,
                                                                    ai_on):
    from app.models import Notification
    ali, zaid, omar = (_user(db_session, n) for n in ("Ali", "Zaid", "Omar"))
    plan, days = _team_week(db_session, admin_user, [ali, zaid, omar])
    job = _job(days[1])
    db.session.add_all([WorkPlanAssignment(work_plan_job_id=job.id, user_id=ali.id, is_lead=True),
                        WorkPlanAssignment(work_plan_job_id=job.id, user_id=zaid.id)])
    db.session.commit()
    _off_today(ali)
    run = daily.run_daily(today=TODAY)
    crew = {(a.user_id, a.is_lead) for a in WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id)}
    assert crew == {(zaid.id, False), (omar.id, True)}, "Omar in, and he takes the lead role"
    assert "Ali is away today — Omar takes his place" in run.report_en
    assert Notification.query.filter_by(user_id=omar.id).count() == 1
    r = client.post(f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client))
    assert r.status_code == 200, r.get_json()
    crew = {(a.user_id, a.is_lead) for a in WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id)}
    assert crew == {(zaid.id, False), (ali.id, True)}, "Undo puts the crew back as it was"


def test_with_no_free_man_he_is_taken_off_and_the_job_is_named(client, db_session, admin_user,
                                                               ai_on):
    ali, zaid = _user(db_session, "Ali"), _user(db_session, "Zaid")
    plan, days = _team_week(db_session, admin_user, [ali, zaid])
    job = _job(days[1])
    db.session.add_all([WorkPlanAssignment(work_plan_job_id=job.id, user_id=ali.id),
                        WorkPlanAssignment(work_plan_job_id=job.id, user_id=zaid.id)])
    db.session.commit()
    _off_today(ali, "night")
    run = daily.run_daily(today=TODAY)
    crew = [a.user_id for a in WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id)]
    assert crew == [zaid.id]
    assert "NO free man of the team was found" in run.report_en


def test_a_started_job_keeps_its_crew(client, db_session, admin_user, ai_on):
    ali, omar = _user(db_session, "Ali"), _user(db_session, "Omar")
    plan, days = _team_week(db_session, admin_user, [ali, omar])
    job = _job(days[1])
    db.session.add(WorkPlanAssignment(work_plan_job_id=job.id, user_id=ali.id))
    db.session.commit()
    _track(job, "in_progress", started_at=datetime.utcnow())
    _off_today(ali)
    daily.run_daily(today=TODAY)
    assert [a.user_id for a in WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id)] == [ali.id]
