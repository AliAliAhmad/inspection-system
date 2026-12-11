"""'Check found OK' (Ali, 2026-12-12) on a defect an inspection found.

His choices: the defect is CLOSED in one press, an optional note is added to the
fixed one, admins AND engineers may press it, and a plan job for that defect is
marked done too.
"""

from datetime import timedelta

from app.extensions import db
from app.models import User, WorkPlan, WorkPlanDay, WorkPlanJob
from app.models.work_plan_job_tracking import WorkPlanJobTracking
from tests.conftest import get_auth_header, make_equipment
from tests.test_generator_assignment import MONDAY
from tests.test_job_details import _worker
from tests.test_new_inspection_defects import _found, _inspection


def _defect(db_session, with_inspection=True):
    eq = make_equipment(db_session)
    inspector = _worker(db_session)
    d = _found(_inspection(db_session, eq, inspector, "v1"))
    if not with_inspection:
        d.inspection_id = None
        db.session.commit()
    return d


def _press(client, defect_id, who=("admin@test.com", "admin123"), note=None):
    return client.post(
        f"/api/defects/{defect_id}/found-ok",
        json={"note": note} if note else {},
        headers=get_auth_header(client, *who),
    )


def test_found_ok_closes_the_defect_with_the_note(client, db_session, admin_user):
    d = _defect(db_session)
    r = _press(client, d.id, note="repaired with the 2000HR service")
    assert r.status_code == 200, r.get_json()
    db.session.refresh(d)
    assert d.status == "closed" and d.resolved_at is not None
    assert d.resolution_notes == "Checked — found OK: repaired with the 2000HR service"


def test_a_planned_job_for_it_is_marked_done(client, db_session, admin_user):
    d = _defect(db_session)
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
        job_type="defect",
        berth="east",
        defect_id=d.id,
        description="leak",
        estimated_hours=2,
    )
    db.session.add(job)
    db.session.commit()

    r = _press(client, d.id)
    assert r.get_json()["jobs_done"] == 1
    assert (
        WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).one().status
        == "completed"
    )


def test_an_engineer_may_press_it_a_specialist_may_not(client, db_session, admin_user):
    eng = User(
        email="eng@test.com",
        full_name="Eng One",
        role="engineer",
        role_id="ENG1",
        shift="day",
    )
    eng.set_password("test123")
    db.session.add(eng)
    db.session.commit()
    d = _defect(db_session)
    assert _press(client, d.id, who=("w@test.com", "test123")).status_code == 403
    assert _press(client, d.id, who=("eng@test.com", "test123")).status_code == 200


def test_not_for_a_defect_without_an_inspection(client, db_session, admin_user):
    d = _defect(db_session, with_inspection=False)
    assert _press(client, d.id).status_code == 400


def test_a_closed_defect_cannot_be_pressed_again(client, db_session, admin_user):
    d = _defect(db_session)
    assert _press(client, d.id).status_code == 200
    assert _press(client, d.id).status_code == 400
