"""AI planner step 3 (2026-12-11): close the day, and the one truth per job.

Ali: the truth about a job comes from SAP, from the supervisor closing the day,
or from the worker's own buttons — and is NEVER assumed. Production had 561 of
566 jobs "not started" because nobody presses Start, so one person answering
for the day is how the app finally learns what happened.
"""

from datetime import datetime, timedelta

import pytest

from app.extensions import db
from app.models import (
    WorkPlan,
    WorkPlanDay,
    WorkPlanJob,
    WorkPlanJobLog,
    WorkPlanJobTracking,
)
from app.models.sap_reconciliation_event import SapReconciliationEvent
from app.services.plan_agent import day_close
from app.services.plan_agent.day_close import (
    DONE,
    NO_REPORT,
    NOT_DONE,
    PARTLY,
    day_truth,
)
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _user

SUNDAY = MONDAY - timedelta(days=1)
URL = "/api/work-plans/day-close"


@pytest.fixture
def today_is_sunday(monkeypatch):
    monkeypatch.setattr("app.api.work_plans_day_close.planning_today", lambda: SUNDAY)


def _week(admin_user, status="published", supervisor=None):
    plan = WorkPlan(
        week_start=SUNDAY,
        week_end=SUNDAY + timedelta(days=6),
        status=status,
        created_by_id=admin_user.id,
        supervisor_west_id=supervisor.id if supervisor else None,
    )
    db.session.add(plan)
    db.session.flush()
    days = [
        WorkPlanDay(work_plan_id=plan.id, date=SUNDAY + timedelta(days=i))
        for i in range(2)
    ]
    db.session.add_all(days)
    db.session.commit()
    return plan, days


def _job(day, order="7001", **extra):
    job = WorkPlanJob(
        work_plan_day_id=day.id,
        job_type="pm",
        berth="west",
        description="250HR SERVICE",
        estimated_hours=4.5,
        sap_order_number=order,
        **extra,
    )
    db.session.add(job)
    db.session.commit()
    return job


def _track(job, status, **fields):
    row = WorkPlanJobTracking(work_plan_job_id=job.id, status=status, **fields)
    db.session.add(row)
    db.session.commit()
    db.session.refresh(job)
    return row


def _login(client, user, password="x"):
    return get_auth_header(client, user.email, password)


def _admin(client):
    return get_auth_header(client, "admin@test.com", "admin123")


# ── The truth, in order: SAP, a person, a worker — never assumed ────────────


def test_a_job_nobody_reported_on_is_no_report_never_done(
    client, db_session, admin_user
):
    plan, days = _week(admin_user)
    job = _job(days[0])
    assert day_truth(job)["truth"] == NO_REPORT
    _track(job, "not_started")
    assert day_truth(job)["truth"] == NO_REPORT


def test_the_1900_auto_flag_is_the_machine_guessing_not_a_report(
    client, db_session, admin_user
):
    plan, days = _week(admin_user)
    job = _job(days[0])
    _track(
        job, "incomplete", incomplete_reason_category="time_ran_out", auto_flagged=True
    )
    assert day_truth(job)["truth"] == NO_REPORT, (
        "nobody said this — the machine wrote it"
    )


def test_sap_closing_the_order_wins_over_everything(client, db_session, admin_user):
    plan, days = _week(admin_user)
    job = _job(days[0])
    _track(job, "incomplete", incomplete_reason_category="missing_parts")
    db.session.add(
        SapReconciliationEvent(
            event_type="job_completion_confirmed",
            order_number="7001",
            sap_state="done",
            work_plan_id=plan.id,
            work_plan_job_id=job.id,
            summary="closed in SAP",
            status="resolved",
        )
    )
    db.session.commit()
    closed = day_close.sap_closed_orders(["7001", "7002"])
    assert closed == {"7001"}
    assert day_truth(job, closed) == {
        "truth": DONE,
        "source": "sap",
        "reason": None,
        "remaining_hours": None,
    }


def test_a_running_timer_is_partly_done(client, db_session, admin_user):
    plan, days = _week(admin_user)
    job = _job(days[0])
    _track(job, "in_progress", started_at=datetime.utcnow())
    assert day_truth(job) == {
        "truth": PARTLY,
        "source": "worker",
        "reason": "still_running",
        "remaining_hours": None,
    }


# ── Closing a job ──────────────────────────────────────────────────────────


def test_a_supervisor_says_done(client, db_session, admin_user, today_is_sunday):
    boss = _user(db_session, "Hassan")
    plan, days = _week(admin_user, supervisor=boss)
    job = _job(days[0])
    r = client.post(
        f"{URL}/jobs/{job.id}", json={"outcome": "done"}, headers=_login(client, boss)
    )
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["data"]["truth"] == DONE
    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one()
    assert tracking.status == "completed" and float(tracking.actual_hours) == 4.5
    log = WorkPlanJobLog.query.filter_by(work_plan_job_id=job.id).one()
    assert log.user_id == boss.id and log.event_data["closed_by"] == "day_close"


def test_a_supervisor_says_not_done_with_a_reason_and_hours_left(
    client, db_session, admin_user, today_is_sunday
):
    boss = _user(db_session, "Hassan")
    plan, days = _week(admin_user, supervisor=boss)
    job = _job(days[0])
    _track(job, "not_started", auto_flagged=True)  # what the 19:00 flag leaves behind
    r = client.post(
        f"{URL}/jobs/{job.id}",
        headers=_login(client, boss),
        json={
            "outcome": "not_done",
            "reason": "missing_parts",
            "remaining_hours": 4.5,
            "notes": "Filter did not arrive",
        },
    )
    assert r.status_code == 200, r.get_json()
    data = r.get_json()["data"]
    assert (data["truth"], data["reason"], data["remaining_hours"]) == (
        NOT_DONE,
        "missing_parts",
        4.5,
    )
    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one()
    assert tracking.auto_flagged is False, (
        "a person answered: the machine's guess is gone"
    )


def test_not_done_needs_a_real_reason(client, db_session, admin_user, today_is_sunday):
    plan, days = _week(admin_user)
    job = _job(days[0])
    for body in (
        {"outcome": "not_done"},
        {"outcome": "not_done", "reason": "lazy"},
        {"outcome": "maybe"},
        {"outcome": "not_done", "reason": "other", "remaining_hours": 500},
    ):
        r = client.post(f"{URL}/jobs/{job.id}", json=body, headers=_admin(client))
        assert r.status_code == 400, body
    assert WorkPlanJobLog.query.count() == 0, "a refused answer leaves no trace"


def test_a_finished_job_and_a_running_timer_cannot_be_overwritten(
    client, db_session, admin_user, today_is_sunday
):
    plan, days = _week(admin_user)
    finished, running = _job(days[0], "7001"), _job(days[0], "7002")
    _track(finished, "completed")
    _track(running, "in_progress", started_at=datetime.utcnow())
    for job in (finished, running):
        r = client.post(
            f"{URL}/jobs/{job.id}",
            json={"outcome": "not_done", "reason": "other"},
            headers=_admin(client),
        )
        assert r.status_code == 400, job.sap_order_number
    assert (
        WorkPlanJobTracking.query.filter_by(work_plan_job_id=finished.id).one().status
        == "completed"
    )


# ── Who may close what ─────────────────────────────────────────────────────


def test_only_a_planner_or_the_jobs_supervisor_may_close_it(
    client, db_session, admin_user, today_is_sunday
):
    week_boss, job_boss, worker = (
        _user(db_session, n) for n in ("Hassan", "Karim", "Omar")
    )
    plan, days = _week(admin_user, supervisor=week_boss)
    mine = _job(days[0], "7001", engineer_id=job_boss.id)
    body = {"outcome": "done"}
    assert client.post(f"{URL}/jobs/{mine.id}", json=body).status_code == 401
    assert (
        client.post(
            f"{URL}/jobs/{mine.id}", json=body, headers=_login(client, worker)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{URL}/jobs/{mine.id}", json=body, headers=_login(client, job_boss)
        ).status_code
        == 200
    )
    other = _job(days[0], "7002")
    assert (
        client.post(
            f"{URL}/jobs/{other.id}", json=body, headers=_login(client, job_boss)
        ).status_code
        == 403
    ), "not his job"
    assert (
        client.post(
            f"{URL}/jobs/{other.id}", json=body, headers=_login(client, week_boss)
        ).status_code
        == 200
    ), "the week is his"


def test_a_draft_week_and_a_day_not_yet_come_cannot_be_closed(
    client, db_session, admin_user, today_is_sunday
):
    plan, days = _week(admin_user)
    tomorrow = _job(days[1])
    r = client.post(
        f"{URL}/jobs/{tomorrow.id}", json={"outcome": "done"}, headers=_admin(client)
    )
    assert r.status_code == 400 and "not come yet" in r.get_json()["message"]
    plan.status = "draft"
    db.session.commit()
    today = _job(days[0], "7002")
    r = client.post(
        f"{URL}/jobs/{today.id}", json={"outcome": "done"}, headers=_admin(client)
    )
    assert r.status_code == 400 and "not published" in r.get_json()["message"]


# ── The board ──────────────────────────────────────────────────────────────


def test_the_board_shows_a_supervisor_only_what_he_may_close(
    client, db_session, admin_user, today_is_sunday
):
    job_boss, worker = _user(db_session, "Karim"), _user(db_session, "Omar")
    plan, days = _week(admin_user)
    mine = _job(days[0], "7001", engineer_id=job_boss.id)
    _job(days[0], "7002")
    db.session.add(
        WorkPlanJob(
            work_plan_day_id=days[0].id,
            job_type="inspection",
            berth="west",
            description="Daily inspection",
            estimated_hours=1,
        )
    )
    db.session.commit()

    everything = client.get(URL, headers=_admin(client)).get_json()["data"]
    assert everything["available"] is True and everything["date"] == SUNDAY.isoformat()
    assert [j["sap_order_number"] for j in everything["jobs"]] == ["7001", "7002"], (
        "inspection jobs are not maintenance work to close"
    )
    assert everything["counts"] == {NO_REPORT: 2}
    assert everything["jobs"][0]["can_close"] is True

    his = client.get(URL, headers=_login(client, job_boss)).get_json()["data"]["jobs"]
    assert [j["job_id"] for j in his] == [mine.id]
    assert (
        client.get(URL, headers=_login(client, worker)).get_json()["data"]["jobs"] == []
    )
    assert client.get(URL).status_code == 401


def test_a_day_with_no_published_week_is_not_available(
    client, db_session, admin_user, today_is_sunday
):
    plan, days = _week(admin_user, status="draft")
    _job(days[0])
    data = client.get(URL, headers=_admin(client)).get_json()["data"]
    assert data["available"] is False and data["jobs"] == []
    assert client.get(f"{URL}?date=nonsense", headers=_admin(client)).status_code == 400


def test_the_overlapping_monday_inspection_plan_is_never_the_day_to_close(
    client, db_session, admin_user, today_is_sunday
):
    monday_plan = WorkPlan(
        week_start=SUNDAY - timedelta(days=6),
        week_end=SUNDAY,
        status="published",
        created_by_id=admin_user.id,
    )
    db.session.add(monday_plan)
    db.session.flush()
    db.session.add(WorkPlanDay(work_plan_id=monday_plan.id, date=SUNDAY))
    db.session.commit()
    assert (
        client.get(URL, headers=_admin(client)).get_json()["data"]["available"] is False
    )
