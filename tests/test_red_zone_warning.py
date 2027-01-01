"""The 80%-of-planned-time warning. It crashed on Postgres every time a job
reached it: `operator does not exist: json ~~ text` (production, 2027-01-01)."""

from datetime import datetime, timedelta

from app.models import Notification
from app.models.work_plan_job_log import WorkPlanJobLog
from app.models.work_plan_job_tracking import WorkPlanJobTracking
from app.services import run_once
from tests.test_scheduler_two_fixes import (  # noqa: F401 (fixtures)
    YESTERDAY, _day, _failures, _job, _worker, clock, tasks,
)

NOON = datetime(YESTERDAY.year, YESTERDAY.month, YESTERDAY.day, 12)


def _running(db_session, admin_user, equipment, hours):
    job = _job(db_session, _day(db_session, admin_user), equipment,
               _worker(db_session, "w@test.com"), "in_progress")
    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one()
    tracking.started_at = NOON - timedelta(hours=hours)
    return job


def _warnings():
    return Notification.query.filter_by(type="red_zone_alert").all()


def _run(tasks, clock, monkeypatch):  # noqa: F811
    # Let the task run twice: otherwise the run-once claim hides a broken "once".
    monkeypatch.setattr(run_once, "claim", lambda *a, **k: True)
    clock(NOON)
    tasks["check_red_zone"]()


def test_the_planner_is_warned_once_in_both_languages(
    db_session, admin_user, sample_equipment, tasks, clock, monkeypatch, caplog  # noqa: F811
):
    job = _running(db_session, admin_user, sample_equipment, hours=1.7)  # of 2.0
    # The 19:00 auto-flag writes the same event type: it is not a warning.
    db_session.session.add(WorkPlanJobLog(
        work_plan_job_id=job.id, user_id=admin_user.id, event_type="auto_flagged",
        event_data={"type": "other"}))
    db_session.session.add(WorkPlanJobLog(
        work_plan_job_id=job.id, user_id=admin_user.id, event_type="auto_flagged"))
    db_session.session.commit()
    _run(tasks, clock, monkeypatch)
    assert _failures(caplog) == []
    (warning,) = _warnings()
    assert warning.user_id == admin_user.id
    assert "80%" in warning.message and "80%" in warning.message_ar
    _run(tasks, clock, monkeypatch)
    assert len(_warnings()) == 1


def test_no_warning_before_80_percent(
    db_session, admin_user, sample_equipment, tasks, clock, monkeypatch, caplog  # noqa: F811
):
    _running(db_session, admin_user, sample_equipment, hours=1.0)
    db_session.session.commit()
    _run(tasks, clock, monkeypatch)
    assert _failures(caplog) == [] and _warnings() == []
