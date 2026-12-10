"""AI Planner, step 0 (Ali, 2026-12-10): the Manual / AI switch and its guards.

"a button that i make manul or ai". Nothing plans by itself yet — this step is
the switch, the master off switch on the server, and the rule that a hand edit
in AI mode locks the job for good ("Never touch it again").
"""

from datetime import timedelta

import pytest

from app.extensions import db
from app.models import WorkPlanDay, WorkPlanJob
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent.mode import ai_mode_on, note_hand_edit, set_mode
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _plan, _user

URL = "/api/work-plans/agent/settings"


@pytest.fixture
def agent_allowed(app):
    """The server's master switch, on for one test."""
    old = app.config.get("PLAN_AGENT_ENABLED")
    app.config["PLAN_AGENT_ENABLED"] = True
    yield
    app.config["PLAN_AGENT_ENABLED"] = old


def _admin(client):
    return get_auth_header(client, "admin@test.com", "admin123")


def _week(db_session, admin_user):
    plan = _plan(db_session, admin_user)
    days = [
        WorkPlanDay(work_plan_id=plan.id, date=MONDAY + timedelta(days=i))
        for i in range(2)
    ]
    db.session.add_all(days)
    db.session.commit()
    job = WorkPlanJob(
        work_plan_day_id=days[0].id,
        job_type="pm",
        berth="west",
        description="250HR SERVICE",
        estimated_hours=4.5,
    )
    db.session.add(job)
    db.session.commit()
    return plan, days, job


def test_the_board_starts_on_manual_and_the_server_switch_is_off(
    client, db_session, admin_user
):
    data = client.get(URL, headers=_admin(client)).get_json()["data"]
    assert data["mode"] == "manual" and data["effective_mode"] == "manual"
    assert data["enabled"] is False, "PLAN_AGENT_ENABLED must default to off"


def test_ai_is_refused_while_the_server_switch_is_off(client, db_session, admin_user):
    r = client.put(URL, json={"mode": "ai"}, headers=_admin(client))
    assert r.status_code == 400 and "PLAN_AGENT_ENABLED" in r.get_json()["message"]
    assert ai_mode_on() is False


def test_an_admin_switches_to_ai_and_it_stays(
    client, db_session, admin_user, agent_allowed
):
    r = client.put(URL, json={"mode": "ai"}, headers=_admin(client))
    assert r.status_code == 200, r.get_json()
    data = client.get(URL, headers=_admin(client)).get_json()["data"]
    assert data["mode"] == "ai" and data["effective_mode"] == "ai"
    assert data["changed_by_id"] == admin_user.id
    assert (
        client.put(URL, json={"mode": "robot"}, headers=_admin(client)).status_code
        == 400
    )


def test_only_an_admin_may_flip_the_switch(
    client, db_session, admin_user, engineer, agent_allowed
):
    eng = get_auth_header(client, engineer.email, "test123")
    assert client.get(URL, headers=eng).status_code == 200, "a planner may read it"
    assert client.put(URL, json={"mode": "ai"}, headers=eng).status_code == 403
    assert client.get(URL).status_code == 401


def test_the_board_says_ai_but_the_server_says_no(
    client, db_session, admin_user, app, agent_allowed
):
    client.put(URL, json={"mode": "ai"}, headers=_admin(client))
    app.config["PLAN_AGENT_ENABLED"] = False  # the kill switch
    data = client.get(URL, headers=_admin(client)).get_json()["data"]
    assert data["mode"] == "ai" and data["effective_mode"] == "manual"
    assert ai_mode_on() is False


def test_a_hand_move_in_ai_mode_locks_the_job_for_good(
    client, db_session, admin_user, agent_allowed
):
    plan, days, job = _week(db_session, admin_user)
    client.put(URL, json={"mode": "ai"}, headers=_admin(client))
    r = client.post(
        f"/api/work-plans/{plan.id}/jobs/{job.id}/move",
        json={"target_day_id": days[1].id},
        headers=_admin(client),
    )
    assert r.status_code == 200, r.get_json()
    db.session.refresh(job)
    assert job.locked is True and job.lock_source == "human"


def test_a_hand_move_in_manual_mode_locks_nothing(
    client, db_session, admin_user, agent_allowed
):
    plan, days, job = _week(db_session, admin_user)
    r = client.post(
        f"/api/work-plans/{plan.id}/jobs/{job.id}/move",
        json={"target_day_id": days[1].id},
        headers=_admin(client),
    )
    assert r.status_code == 200, r.get_json()
    db.session.refresh(job)
    assert job.locked is False and job.lock_source is None


def test_adding_a_man_by_hand_in_ai_mode_locks_the_job(
    client, db_session, admin_user, agent_allowed
):
    plan, days, job = _week(db_session, admin_user)
    man = _user(db_session, "Ali")
    client.put(URL, json={"mode": "ai"}, headers=_admin(client))
    r = client.post(
        f"/api/work-plans/{plan.id}/jobs/{job.id}/assignments",
        json={"user_id": man.id},
        headers=_admin(client),
    )
    assert r.status_code in (200, 201), r.get_json()
    db.session.refresh(job)
    assert job.locked is True and job.lock_source == "human"


def test_a_persons_lock_and_unlock_say_who(client, db_session, admin_user):
    plan, days, job = _week(db_session, admin_user)
    url = f"/api/work-plans/{plan.id}/jobs/{job.id}/lock"
    client.post(url, json={"locked": True}, headers=_admin(client))
    db.session.refresh(job)
    assert (job.locked, job.lock_source) == (True, "human")
    client.post(url, json={"locked": False}, headers=_admin(client))
    db.session.refresh(job)
    assert (job.locked, job.lock_source) == (False, None)


def test_note_hand_edit_is_silent_outside_ai_mode(
    client, db_session, admin_user, agent_allowed
):
    plan, days, job = _week(db_session, admin_user)
    assert note_hand_edit(job) == 0 and job.locked is False
    set_mode("ai", admin_user.id)
    db.session.commit()
    assert note_hand_edit(job, None) == 1 and job.lock_source == "human"


def test_the_run_log_is_for_planners_and_starts_empty(client, db_session, admin_user):
    plan, days, job = _week(db_session, admin_user)
    url = f"/api/work-plans/{plan.id}/agent-runs"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=_admin(client)).get_json()["data"] == []
    db.session.add(
        PlanAgentRun(
            work_plan_id=plan.id,
            kind="weekly",
            status="done",
            report_en="Planned 12 jobs.",
            report_ar="تم تخطيط 12 عملاً.",
        )
    )
    db.session.commit()
    rows = client.get(url, headers=_admin(client)).get_json()["data"]
    assert rows[0]["report"] == "Planned 12 jobs." and rows[0]["actions"] == []
    assert (
        client.get(
            "/api/work-plans/999999/agent-runs", headers=_admin(client)
        ).status_code
        == 404
    )


# ── The schema: migration b8c9d0e1f2a3 and the same lines in start.sh ─────────

def _load_migration():
    import importlib.util
    import pathlib
    path = (pathlib.Path(__file__).resolve().parents[1]
            / 'migrations/versions/b8c9d0e1f2a3_plan_agent_foundations.py')
    spec = importlib.util.spec_from_file_location('m_plan_agent', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _upgrade(engine, migration):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()


def test_the_migration_adds_only_what_is_missing_and_can_run_twice():
    import sqlalchemy as sa
    migration = _load_migration()
    engine = sa.create_engine('sqlite://')
    with engine.begin() as conn:
        conn.execute(sa.text('CREATE TABLE work_plan_jobs (id INTEGER PRIMARY KEY, locked BOOLEAN)'))
        conn.execute(sa.text('INSERT INTO work_plan_jobs (id, locked) VALUES (1, 1)'))
    _upgrade(engine, migration)
    _upgrade(engine, migration)                       # a rerun changes nothing
    inspector = sa.inspect(engine)
    for table in ('plan_agent_settings', 'plan_agent_runs', 'plan_agent_actions'):
        assert inspector.has_table(table), table
    assert 'lock_source' in {c['name'] for c in inspector.get_columns('work_plan_jobs')}
    with engine.begin() as conn:
        row = conn.execute(sa.text('SELECT locked, lock_source FROM work_plan_jobs')).one()
    assert tuple(row) == (1, None), 'an old lock stays a lock, and NULL reads as a person'


def _python_blocks(text):
    """(line, bytes) of every python -c "..." block in start.sh."""
    out, at = [], 0
    while True:
        start = text.find('python -c "', at)
        if start < 0:
            return out
        body = start + len('python -c "')
        end = body
        while True:
            end = text.index('"', end)
            if text[end - 1] != "\\":
                break
            end += 1
        out.append((text.count("\n", 0, start) + 1, len(text[body:end].encode("utf-8"))))
        at = end + 1


def test_no_start_sh_python_block_is_too_long_for_linux_to_start():
    """Linux refuses one command-line argument over 131,072 bytes ("Argument list
    too long", exit 126). The boot block was 461 bytes under it; the AI planner's
    lines pushed it over and the 2026-12-10 deploy could not start (Render kept
    the old version). New schema goes in a MIGRATION, not in that block."""
    import pathlib

    text = (pathlib.Path(__file__).resolve().parents[1] / "start.sh").read_text(encoding="utf-8")
    blocks = _python_blocks(text)
    assert blocks, "start.sh has python -c blocks"
    for line, size in blocks:
        assert size < 131072 - 256, f"start.sh line {line}: {size} bytes, the limit is 131,072"


def test_the_ai_planner_schema_is_in_the_migration_not_in_start_sh():
    import pathlib

    text = (pathlib.Path(__file__).resolve().parents[1] / "start.sh").read_text(encoding="utf-8")
    assert "plan_agent" not in text and "lock_source" not in text


def test_a_bulk_move_locks_only_the_jobs_that_moved(client, db_session, admin_user, agent_allowed):
    plan, days, job = _week(db_session, admin_user)
    already_there = WorkPlanJob(work_plan_day_id=days[1].id, job_type='pm', berth='west',
                                description='500HR SERVICE', estimated_hours=4.5)
    db.session.add(already_there)
    db.session.commit()
    client.put(URL, json={'mode': 'ai'}, headers=_admin(client))
    r = client.post(f'/api/work-plans/{plan.id}/jobs/bulk-move',
                    json={'job_ids': [job.id, already_there.id], 'target_day_id': days[1].id},
                    headers=_admin(client))
    assert r.status_code == 200, r.get_json()
    db.session.refresh(job)
    db.session.refresh(already_there)
    assert job.locked is True and already_there.locked is False
