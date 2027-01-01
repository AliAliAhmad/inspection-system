"""Honest job hours (Ali, 2027-01-01): "when somebody finish the job i realise
that it did not count the actual time".

The clock only measures from Start to Finish. The worker may now type the real
hours; both numbers are kept. Mark Complete never passes the ESTIMATE off as a
measured time again.
"""

from datetime import datetime, timedelta

import pytest

from app.extensions import db
from app.models.work_plan_job_log import WorkPlanJobLog
from app.models.work_plan_job_tracking import WorkPlanJobTracking
from tests.conftest import get_auth_header
from tests.test_mark_complete_from_job_details import _job


@pytest.fixture
def setup(client, db_session, admin_user):
    _, job = _job(admin_user)  # estimated_hours=4.5
    return job, get_auth_header(client, "admin@test.com", "admin123")


def _track(job, status, started_minutes_ago, **extra):
    now = datetime.utcnow()
    row = WorkPlanJobTracking(
        work_plan_job_id=job.id,
        status=status,
        started_at=now - timedelta(minutes=started_minutes_ago),
        **extra,
    )
    db.session.add(row)
    db.session.commit()
    return row


def _post(client, headers, job, door, body):
    return client.post(
        f"/api/work-plan-tracking/jobs/{job.id}/{door}", json=body, headers=headers
    )


def _saved(job):
    db.session.expire_all()
    row = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one()
    log = WorkPlanJobLog.query.filter_by(
        work_plan_job_id=job.id, event_type="completed"
    ).one()
    return row, log.event_data


def test_typed_hours_count_and_the_clock_is_kept(client, setup):
    job, headers = setup
    _track(job, "in_progress", 1)
    r = _post(client, headers, job, "complete", {"actual_hours": 3.5})
    assert r.status_code == 200, r.get_json()
    row, log = _saved(job)
    assert float(row.actual_hours) == 3.5
    assert log["hours_source"] == "typed" and log["clock_hours"] == 0.02


def test_an_old_phone_that_sends_no_hours_still_finishes(client, setup):
    job, headers = setup
    _track(job, "in_progress", 120)
    assert (
        _post(client, headers, job, "complete", {"work_notes": "ok"}).status_code == 200
    )
    row, log = _saved(job)
    assert float(row.actual_hours) == 2.0
    assert log["hours_source"] == "clock" and log["time_confirmed"] is False


def test_finishing_while_paused_does_not_count_the_pause(client, setup):
    job, headers = setup
    _track(job, "paused", 180, paused_at=datetime.utcnow() - timedelta(minutes=120))
    r = _post(client, headers, job, "complete", {"time_confirmed": True})
    assert r.status_code == 200
    row, log = _saved(job)
    assert float(row.actual_hours) == 1.0 and row.paused_at is None
    assert log["time_confirmed"] is True


@pytest.mark.parametrize("bad", [0, -1, 100, "abc", "nan", "inf", True, [1]])
@pytest.mark.parametrize("door", ["complete", "admin-complete"])
def test_bad_hours_are_refused_and_nothing_changes(client, setup, door, bad):
    job, headers = setup
    _track(job, "in_progress", 30)
    assert _post(client, headers, job, door, {"actual_hours": bad}).status_code == 400
    db.session.expire_all()
    row = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one()
    assert row.status == "in_progress" and row.completed_at is None


def test_mark_complete_never_saves_the_estimate(client, setup):
    job, headers = setup
    assert _post(client, headers, job, "admin-complete", {}).status_code == 200
    row, log = _saved(job)
    assert row.status == "completed" and row.actual_hours is None
    assert log["hours_source"] == "not_measured"


def test_mark_complete_takes_the_real_hours(client, setup):
    job, headers = setup
    r = _post(client, headers, job, "admin-complete", {"actual_hours": 2.25})
    assert r.status_code == 200
    row, log = _saved(job)
    assert float(row.actual_hours) == 2.25 and log["hours_source"] == "typed"


def test_mark_complete_keeps_the_workers_clock_without_the_pause(client, setup):
    job, headers = setup
    _track(job, "paused", 180, paused_at=datetime.utcnow() - timedelta(minutes=60))
    assert _post(client, headers, job, "admin-complete", {}).status_code == 200
    row, log = _saved(job)
    assert float(row.actual_hours) == 2.0 and log["hours_source"] == "clock"


def test_mark_complete_next_day_does_not_count_the_night(client, setup):
    job, headers = setup
    _track(
        job,
        "incomplete",
        24 * 60,
        auto_flagged=True,
        completed_at=datetime.utcnow() - timedelta(hours=21),
    )
    assert _post(client, headers, job, "admin-complete", {}).status_code == 200
    row, _ = _saved(job)
    assert float(row.actual_hours) == 3.0
