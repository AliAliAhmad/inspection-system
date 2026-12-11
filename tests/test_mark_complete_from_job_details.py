"""Mark Complete in Job Details (Ali, 2026-12-12: "the mark complete ... not working").

It had never worked: the route logged the event as 'admin_completed', a name the
log table's CHECK (check_valid_log_event_type) refuses, so every press was a 500.
And the board never showed a finished job, so even a working press looked dead.
"""

from datetime import timedelta

from app.extensions import db
from app.models import WorkPlan, WorkPlanDay, WorkPlanJob
from app.models.work_plan_job_log import WorkPlanJobLog
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY


def _job(admin_user):
    sunday = MONDAY - timedelta(days=1)
    plan = WorkPlan(
        week_start=sunday,
        week_end=sunday + timedelta(days=6),
        status="draft",
        created_by_id=admin_user.id,
    )
    db.session.add(plan)
    db.session.flush()
    day = WorkPlanDay(work_plan_id=plan.id, date=sunday)
    db.session.add(day)
    db.session.flush()
    job = WorkPlanJob(
        work_plan_day_id=day.id,
        job_type="pm",
        berth="east",
        description="250HR SERVICE",
        estimated_hours=4.5,
    )
    db.session.add(job)
    db.session.commit()
    return plan, job


def test_mark_complete_saves_and_the_board_shows_it(client, db_session, admin_user):
    plan, job = _job(admin_user)
    headers = get_auth_header(client, "admin@test.com", "admin123")

    r = client.post(
        f"/api/work-plan-tracking/jobs/{job.id}/admin-complete",
        json={"notes": "done"},
        headers=headers,
    )
    assert r.status_code == 200, r.get_json()
    log = WorkPlanJobLog.query.filter_by(work_plan_job_id=job.id).one()
    assert log.event_type == "completed" and log.event_data["admin_completed"] is True

    day = client.get(f"/api/work-plans/{plan.id}", headers=headers).get_json()["work_plan"][
        "days"
    ][0]
    shown = (day.get("jobs_east") or day.get("jobs"))[0]
    assert shown["tracking_status"] == "completed", (
        "the board must be able to show it is done"
    )


def test_an_unstarted_job_reads_as_no_status(client, db_session, admin_user):
    plan, job = _job(admin_user)
    headers = get_auth_header(client, "admin@test.com", "admin123")
    day = client.get(f"/api/work-plans/{plan.id}", headers=headers).get_json()["work_plan"][
        "days"
    ][0]
    assert (day.get("jobs_east") or day.get("jobs"))[0]["tracking_status"] is None


def test_a_busy_day_still_carries_materials_and_done_status(client, db_session, admin_user):
    """Every real day has > 10 jobs, so the board gets the COMPACT job payload.
    Job Details read materials from it, and they were missing (audit 2026-12-12)."""
    plan, job = _job(admin_user)
    for i in range(11):
        db.session.add(WorkPlanJob(work_plan_day_id=job.work_plan_day_id, job_type="pm",
                                   berth="east", description=f"extra {i}", estimated_hours=1))
    db.session.commit()
    headers = get_auth_header(client, "admin@test.com", "admin123")
    day = client.get(f"/api/work-plans/{plan.id}", headers=headers).get_json()["work_plan"]["days"][0]
    rows = day.get("jobs_east") or day.get("jobs")
    assert len(rows) == 12
    assert all("materials" in r and "tracking_status" in r for r in rows)
    # Job Details treats a job WITHOUT a day id as a pool item (read-only): every day job needs it.
    assert all(r["work_plan_day_id"] == job.work_plan_day_id for r in rows)
