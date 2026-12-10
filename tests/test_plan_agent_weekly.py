"""AI Planner, step 1 (Ali, 2026-12-10): the weekly run with the fixed rules.

"when i make ai he make the plan and everything by himself without my
interaction, he make the weekly plan". The agent finds or makes next week,
holds back orders waiting for parts, runs the app's own Generate, publishes as
a person would, logs every change and reports. Every run can be undone.
"""

from datetime import datetime, timedelta

import pytest

from app.extensions import db
from app.models import (
    Notification,
    SAPWorkOrder,
    WorkPlan,
    WorkPlanDay,
    WorkPlanJob,
    WorkPlanJobTracking,
    WorkPlanMustDo,
)
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent import weekly
from app.services.plan_agent.mode import set_mode
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _machine, _order, _rule, _user

REAL_PARTS_READER = weekly.orders_waiting_for_parts  # before the fixture swaps it
SUNDAY = MONDAY - timedelta(days=1)  # 2026-08-23, a planning week's first day


@pytest.fixture
def ai_on(app, db_session, admin_user):
    """Server switch on, board on AI, switched by the admin."""
    old = app.config.get("PLAN_AGENT_ENABLED")
    app.config["PLAN_AGENT_ENABLED"] = True
    set_mode("ai", admin_user.id)
    db.session.commit()
    yield
    app.config["PLAN_AGENT_ENABLED"] = old


@pytest.fixture(autouse=True)
def no_background_threads(monkeypatch):
    """The PDF / email thread must not outlive a test's database."""
    started = []

    class Quiet:
        def __init__(self, target=None, daemon=None):
            self.target = target

        def start(self):
            started.append(self.target)

    monkeypatch.setattr("app.services.plan_publish.threading.Thread", Quiet)
    return started


@pytest.fixture(autouse=True)
def parts_files_are_old(monkeypatch):
    """Default: no fresh parts files, so nothing is held (the real default too)."""
    monkeypatch.setattr(
        weekly, "orders_waiting_for_parts", lambda now=None: (set(), True)
    )


def _yard(db_session, orders=("7001", "7002")):
    men = [_user(db_session, "Ali"), _user(db_session, "Zaid")]
    _rule(db_session, "west", "regular_pm", men)
    for index, number in enumerate(orders):
        _order(db_session, _machine(db_session, f"RS10{index}", "RS"), number)
    return men


def _jobs(plan):
    return [job for day in plan.days for job in day.jobs]


def _admin(client):
    return get_auth_header(client, "admin@test.com", "admin123")


def test_the_agent_plans_and_publishes_the_week_by_itself(
    client, db_session, admin_user, ai_on, no_background_threads
):
    _yard(db_session)
    run = weekly.run_weekly(week_start=SUNDAY)
    assert run.status == "done", run.summary
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    assert plan.status == "published" and plan.published_by_id == admin_user.id
    jobs = _jobs(plan)
    assert {j.sap_order_number for j in jobs} == {"7001", "7002"}
    assert all(j.assignments for j in jobs), (
        "the app's own rules put a crew on each job"
    )
    assert [a.tool for a in run.actions] == ["generate", "publish"]
    assert f"Planned {len(jobs)} jobs" in run.report_en and "published" in run.report_en
    assert f"تم تخطيط {len(jobs)}" in run.report_ar
    assert "AI head: off" in run.report_en, "step 1 is fixed rules only and says so"
    assert len(no_background_threads) == 1, "PDF + emails are queued, as for a person"
    told = Notification.query.filter_by(user_id=admin_user.id, type="plan_agent").all()
    assert len(told) == 1, "the planner is told once"


def test_a_person_gets_points_for_publishing_and_the_agent_does_not(
    client, db_session, admin_user, ai_on, monkeypatch
):
    _yard(db_session)
    seen = {}

    def fake_publish(plan, user_id, send_email=True, award_points=True):
        seen.update(send_email=send_email, award_points=award_points)
        plan.status = "published"
        db.session.commit()

    monkeypatch.setattr("app.services.plan_publish.publish_work_plan", fake_publish)
    weekly.run_weekly(week_start=SUNDAY)
    assert seen == {"send_email": True, "award_points": False}


def test_an_order_waiting_for_parts_stays_in_the_pool(
    client, db_session, admin_user, ai_on, monkeypatch
):
    _yard(db_session)
    monkeypatch.setattr(
        weekly, "orders_waiting_for_parts", lambda now=None: ({"7001"}, False)
    )
    run = weekly.run_weekly(week_start=SUNDAY)
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    assert {j.sap_order_number for j in _jobs(plan)} == {"7002"}
    held = SAPWorkOrder.query.filter_by(order_number="7001").one()
    assert held.status == "pending" and held.work_plan_id is None
    assert "1 waiting for parts" in run.report_en


def test_an_order_a_person_starred_is_never_held(
    client, db_session, admin_user, ai_on, monkeypatch
):
    _yard(db_session)
    plan = weekly.ensure_week(SUNDAY, admin_user.id)
    db.session.add(
        WorkPlanMustDo(
            work_plan_id=plan.id, sap_order_number="7001", created_by_id=admin_user.id
        )
    )
    db.session.commit()
    monkeypatch.setattr(
        weekly, "orders_waiting_for_parts", lambda now=None: ({"7001"}, False)
    )
    weekly.run_weekly(week_start=SUNDAY)
    assert "7001" in {j.sap_order_number for j in _jobs(plan)}, (
        "his star wins over the hold"
    )


def test_old_parts_files_hold_nothing_and_the_report_says_so(
    client, db_session, admin_user, ai_on
):
    _yard(db_session)
    run = weekly.run_weekly(week_start=SUNDAY)
    assert "parts files are old" in run.report_en
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    assert {j.sap_order_number for j in _jobs(plan)} == {"7001", "7002"}


def test_a_job_placed_by_hand_is_left_exactly_where_it_is(
    client, db_session, admin_user, ai_on
):
    _yard(db_session)
    plan = weekly.ensure_week(SUNDAY, admin_user.id)
    day = sorted(plan.days, key=lambda d: d.date)[3]
    mine = WorkPlanJob(
        work_plan_day_id=day.id,
        job_type="corrective",
        berth="west",
        description="Weld the ladder",
        estimated_hours=2,
    )
    db.session.add(mine)
    db.session.commit()
    run = weekly.run_weekly(week_start=SUNDAY)
    db.session.refresh(mine)
    assert mine.work_plan_day_id == day.id
    assert "1 jobs placed by hand" in run.report_en


def test_a_published_week_is_not_touched(client, db_session, admin_user, ai_on):
    _yard(db_session)
    plan = weekly.ensure_week(SUNDAY, admin_user.id)
    plan.status = "published"
    db.session.commit()
    run = weekly.run_weekly(week_start=SUNDAY)
    assert run.status == "skipped" and _jobs(plan) == []


def test_a_week_with_work_recorded_is_not_touched(
    client, db_session, admin_user, ai_on
):
    _yard(db_session)
    plan = weekly.ensure_week(SUNDAY, admin_user.id)
    day = sorted(plan.days, key=lambda d: d.date)[0]
    job = WorkPlanJob(
        work_plan_day_id=day.id,
        job_type="pm",
        berth="west",
        description="250HR SERVICE",
        estimated_hours=4.5,
    )
    db.session.add(job)
    db.session.flush()
    db.session.add(
        WorkPlanJobTracking(
            work_plan_job_id=job.id, status="in_progress", started_at=datetime.utcnow()
        )
    )
    db.session.commit()
    run = weekly.run_weekly(week_start=SUNDAY)
    assert run.status == "skipped" and len(_jobs(plan)) == 1


def test_auto_publish_off_leaves_a_draft(client, db_session, admin_user, ai_on):
    from app.services.plan_agent.mode import get_settings

    _yard(db_session)
    get_settings().auto_publish = False
    db.session.commit()
    run = weekly.run_weekly(week_start=SUNDAY)
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    assert plan.status == "draft"
    assert {j.sap_order_number for j in _jobs(plan)} == {"7001", "7002"}
    assert "NOT published" in run.report_en and [a.tool for a in run.actions] == [
        "generate"
    ]


def test_a_crash_leaves_a_failed_run_and_nothing_half_done(
    client, db_session, admin_user, ai_on, monkeypatch
):
    _yard(db_session)
    from app.services.work_plan_generator_service import WorkPlanGeneratorService

    def boom(**kwargs):
        raise RuntimeError("/secret/path exploded")

    monkeypatch.setattr(WorkPlanGeneratorService, "generate_plan", staticmethod(boom))
    run = weekly.run_weekly(week_start=SUNDAY)
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    assert run.status == "failed" and plan.status == "draft" and _jobs(plan) == []
    assert "RuntimeError" in run.report_en and "secret" not in run.report_en


def test_undo_puts_the_jobs_back_in_the_pool_and_the_week_back_to_draft(
    client, db_session, admin_user, ai_on
):
    _yard(db_session)
    run = weekly.run_weekly(week_start=SUNDAY)
    made = WorkPlanJob.query.count()  # a long service is split over two days
    r = client.post(f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client))
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["data"] == {
        "removed": made,
        "unpublished": True,
        "kept_started": [],
    }
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    assert plan.status == "draft" and _jobs(plan) == []
    assert {o.status for o in SAPWorkOrder.query.all()} == {"pending"}
    assert db.session.get(PlanAgentRun, run.id).status == "undone"
    again = client.post(
        f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client)
    )
    assert again.status_code == 400, "a run is undone once"


def test_undo_keeps_a_job_someone_has_started_and_names_it(
    client, db_session, admin_user, ai_on
):
    _yard(db_session)
    run = weekly.run_weekly(week_start=SUNDAY)
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    started = next(j for j in _jobs(plan) if j.sap_order_number == "7001")
    db.session.add(
        WorkPlanJobTracking(
            work_plan_job_id=started.id,
            status="in_progress",
            started_at=datetime.utcnow(),
        )
    )
    db.session.commit()
    total = len(_jobs(plan))
    data = client.post(
        f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client)
    ).get_json()["data"]
    assert data["removed"] == total - 1
    assert [k["sap_order_number"] for k in data["kept_started"]] == ["7001"]
    assert db.session.get(WorkPlanJob, started.id) is not None


def test_run_now_is_for_admins_in_ai_mode_only(
    client, db_session, admin_user, engineer, app, monkeypatch
):
    _yard(db_session)
    url = "/api/work-plans/agent/run"
    body = {"week_start": SUNDAY.isoformat()}
    monkeypatch.setattr("app.utils.decorators.planning_today", lambda: SUNDAY)
    assert client.post(url, json=body, headers=_admin(client)).status_code == 400, (
        "Manual mode"
    )
    app.config["PLAN_AGENT_ENABLED"] = True
    try:
        set_mode("ai", admin_user.id)
        db.session.commit()
        eng = get_auth_header(client, engineer.email, "test123")
        assert client.post(url, json=body, headers=eng).status_code == 403
        monkeypatch.setattr(
            "app.api.work_plans_agent._run_in_background",
            lambda run_id: weekly.execute_weekly(run_id),
        )
        assert (
            client.post(
                url, json={"week_start": "2026-08-24"}, headers=_admin(client)
            ).status_code
            == 400
        ), "a Monday is not a week start"
        r = client.post(url, json=body, headers=_admin(client))
        assert r.status_code == 202, r.get_json()
        runs = client.get(
            f"/api/work-plans/{r.get_json()['data']['work_plan_id']}/agent-runs",
            headers=_admin(client),
        ).get_json()["data"]
        assert runs[0]["status"] == "done" and len(runs[0]["actions"]) == 2
    finally:
        app.config["PLAN_AGENT_ENABLED"] = False


def test_generate_reject_and_clear_are_refused_while_the_agent_owns_the_week(
    client, db_session, admin_user, ai_on
):
    _yard(db_session)
    plan = weekly.ensure_week(SUNDAY, admin_user.id)
    for path in (
        f"/api/work-plans/{plan.id}/generate",
        f"/api/work-plans/{plan.id}/generate/reject",
        f"/api/work-plans/clear-jobs/{SUNDAY.isoformat()}",
    ):
        r = client.post(path, json={}, headers=_admin(client))
        assert r.status_code == 403 and "AI planner" in r.get_json()["message"], path
    preview = client.post(
        f"/api/work-plans/clear-jobs/{SUNDAY.isoformat()}?preview=1",
        headers=_admin(client),
    )
    assert preview.status_code == 200, "looking is always allowed"


def test_telegram_generate_answers_in_words_while_the_agent_owns_the_week(
    client, db_session, admin_user, ai_on
):
    from app.services.telegram.generate import generate, undo

    _yard(db_session)
    assert "AI planner" in generate(admin_user, "en")[0]
    assert "المخطِّط الآلي" in undo(admin_user, "ar")[0]
    assert WorkPlanJob.query.count() == 0


def test_the_timer_plans_once_from_friday_evening(
    client, db_session, admin_user, ai_on
):
    _yard(db_session)
    friday = SUNDAY - timedelta(days=2)
    at = lambda day, hour: (
        datetime.combine(day, datetime.min.time()) + timedelta(hours=hour)
    )
    assert weekly.next_week_start(friday) == SUNDAY
    assert weekly.next_week_start(SUNDAY) == SUNDAY + timedelta(days=7)
    assert weekly.weekly_due(at(friday, 17)) is False, "before 18:00"
    assert weekly.weekly_due(at(friday, 18)) is True
    assert weekly.weekly_due(at(friday + timedelta(days=1), 9)) is True, (
        "a missed Friday still plans"
    )
    weekly.run_weekly(week_start=SUNDAY)
    assert weekly.weekly_due(at(friday, 19)) is False, "once per week"


def test_the_timer_does_nothing_in_manual_mode(client, db_session, admin_user):
    friday = SUNDAY - timedelta(days=2)
    assert (
        weekly.weekly_due(
            datetime.combine(friday, datetime.min.time()) + timedelta(hours=20)
        )
        is False
    )


def test_the_week_is_the_exact_sunday_never_an_overlapping_plan(
    client, db_session, admin_user, ai_on
):
    """The inspection lists live on background MONDAY plans that overlap."""
    monday_plan = WorkPlan(
        week_start=SUNDAY - timedelta(days=6),
        week_end=SUNDAY,
        status="draft",
        created_by_id=admin_user.id,
    )
    db.session.add(monday_plan)
    db.session.commit()
    plan = weekly.ensure_week(SUNDAY, admin_user.id)
    assert plan.id != monday_plan.id and plan.week_start == SUNDAY
    assert WorkPlanDay.query.filter_by(work_plan_id=plan.id).count() == 7


# ── Review fixes (2026-12-10) ────────────────────────────────────────────────

def test_the_timer_never_overrules_an_undo(client, db_session, admin_user, ai_on):
    """An admin undid the week: re-planning it 15 minutes later would re-publish
    and re-send the emails against his word."""
    _yard(db_session)
    friday = SUNDAY - timedelta(days=2)
    evening = datetime.combine(friday, datetime.min.time()) + timedelta(hours=19)
    run = weekly.run_weekly(week_start=SUNDAY)
    client.post(f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client))
    assert WorkPlan.query.filter_by(week_start=SUNDAY).one().status == "draft"
    assert weekly.weekly_due(evening) is False
    again = weekly.run_weekly(week_start=SUNDAY)          # "Plan this week now" still works
    assert again.status == "done"


def test_a_run_killed_by_a_restart_does_not_block_its_week_for_ever(client, db_session,
                                                                    admin_user, ai_on):
    _yard(db_session)
    friday = SUNDAY - timedelta(days=2)
    evening = datetime.combine(friday, datetime.min.time()) + timedelta(hours=19)
    plan, run = weekly.prepare_weekly(week_start=SUNDAY)      # opened, never executed
    assert weekly.weekly_due(evening) is False, "a fresh run is really working"
    run.started_at = datetime.utcnow() - timedelta(minutes=45)
    db.session.commit()
    assert weekly.is_stuck(run) is True
    assert weekly.weekly_due(evening) is True, "a dead run counts as a failure, not as busy"
    second = weekly.run_weekly(week_start=SUNDAY)
    assert second.status == "done"
    assert db.session.get(PlanAgentRun, run.id).status == "failed"


def test_a_crash_after_generate_takes_its_jobs_back_out(client, db_session, admin_user, ai_on,
                                                        monkeypatch):
    """Generate commits its own jobs. If publishing then dies, "nothing was left
    half done" must still be true."""
    _yard(db_session)

    def boom(plan, user_id, send_email=True, award_points=True):
        raise RuntimeError("mail server down")

    monkeypatch.setattr("app.services.plan_publish.publish_work_plan", boom)
    run = weekly.run_weekly(week_start=SUNDAY)
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    assert run.status == "failed" and plan.status == "draft"
    assert _jobs(plan) == [], "the jobs Generate had already saved are gone again"
    assert {o.status for o in SAPWorkOrder.query.all()} == {"pending"}


def test_the_real_parts_reader_holds_only_waiting_orders_from_fresh_files(client, db_session,
                                                                          app, tmp_path):
    import json
    import os

    old = app.config.get("UPLOAD_FOLDER")
    app.config["UPLOAD_FOLDER"] = str(tmp_path)
    try:
        os.makedirs(tmp_path / "sap_sync")
        now = datetime(2026, 12, 10, 8, 0)
        fresh = {"me5k": "2026-12-09T20:00:00", "me5a": "2026-12-09T20:00:00",
                 "me2l": "2026-12-09T20:00:00"}
        status = {"written_at": "2026-12-10T02:02:00", "files": fresh,
                  "by_order": {"7001": {"status": "waiting", "parts": []},
                               "7002": {"status": "clear", "parts": []},
                               "7003": {"status": "unknown", "parts": []}}}
        path = tmp_path / "sap_sync" / "parts_status.json"
        path.write_text(json.dumps(status))
        assert REAL_PARTS_READER(now=now) == ({"7001"}, False)

        status["files"] = {key: "2026-11-27T20:00:00" for key in fresh}     # 13 days old
        path.write_text(json.dumps(status))
        assert REAL_PARTS_READER(now=now) == (set(), True), "old news holds nothing"

        path.unlink()
        assert REAL_PARTS_READER(now=now) == (set(), True), "no file holds nothing"
    finally:
        app.config["UPLOAD_FOLDER"] = old


def test_the_other_auto_schedule_door_is_closed_too(client, db_session, admin_user, ai_on):
    plan = weekly.ensure_week(SUNDAY, admin_user.id)
    r = client.post(f"/api/work-plans/ai/auto-schedule/{plan.id}", json={}, headers=_admin(client))
    assert r.status_code == 403 and "AI planner" in r.get_json()["message"]
    r = client.post(f"/api/work-plans/{plan.id}/auto-schedule", json={}, headers=_admin(client))
    assert r.status_code == 403
