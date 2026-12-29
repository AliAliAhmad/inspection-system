"""AI planner step 5b (Ali, 2026-12-28): inspections.

His answers: (1) a new CRITICAL or HIGH inspection defect goes into this week from
the morning check, medium and low wait for Friday; (2) after 13:00, a machine on
tomorrow's inspection list that also has a job later this week gets that job
moved to tomorrow — one visit; (3) the agent fills unassigned inspection rows
with a mechanical and an electrical inspector who work that shift.

The AI head now SEES inspection defects too ("D-<id>"), may star or hold them,
and may never hold a critical or high one.
"""

from datetime import datetime, timedelta

from app.extensions import db
from app.models import Defect, WorkPlan, WorkPlanJob, WorkPlanMustDo
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent import daily, ledger, weekly
from tests.test_generator_assignment import _machine
from tests.test_job_details import _worker
from tests.test_new_inspection_defects import _inspection
from tests.test_plan_agent_daily import (
    TODAY,
    _job,
    _week,
    ai_on,  # noqa: F401  (fixture)
)
from tests.test_plan_agent_head import (
    SUNDAY,
    FakeAI,
    _call,
    _done,
    _turn,
    _use,
    _yard,
    quiet_world,
)


def _defect(machine, severity="critical", created=None, status="open", tag="a"):
    insp = _inspection(
        db.session, machine, _worker(db, f"i{tag}@t.iq", f"Insp {tag}"), tag
    )
    d = Defect(
        inspection_id=insp.id,
        description="hydraulic leak",
        severity=severity,
        category="mechanical",
        status=status,
        due_date=datetime.utcnow().date() + timedelta(days=6),
    )
    db.session.add(d)
    db.session.commit()
    if created is not None:
        d.created_at = created
        db.session.commit()
    return d


# ── 1a: the head sees defects ───────────────────────────────────────────────


def test_the_head_is_shown_inspection_defects_by_a_D_name(
    client, db_session, admin_user, ai_on, monkeypatch
):
    _yard(db_session, orders=("7001",))
    leak = _defect(_machine(db_session, "TT05", "TT"), severity="medium")
    fake = FakeAI(_done())
    _use(monkeypatch, fake)
    weekly.run_weekly(week_start=SUNDAY)
    sent = fake.requests[0]["messages"][0]["content"]
    assert f'"order_number": "D-{leak.id}"' in sent
    assert '"severity": "medium"' in sent


def test_the_head_can_star_a_defect_and_undo_takes_it_off(
    client, db_session, admin_user, ai_on, monkeypatch
):
    _yard(db_session, orders=("7001",))
    leak = _defect(_machine(db_session, "TT05", "TT"), severity="low")
    _use(
        monkeypatch,
        FakeAI(
            _turn(
                _call(
                    "star_must_do",
                    order_number=f"D-{leak.id}",
                    reason="Leak on a busy tractor.",
                )
            ),
            _done(),
        ),
    )
    run = weekly.run_weekly(week_start=SUNDAY)
    plan = WorkPlan.query.filter_by(week_start=SUNDAY).one()
    mark = WorkPlanMustDo.query.filter_by(work_plan_id=plan.id, defect_id=leak.id).one()
    assert mark.sap_order_number is None
    assert WorkPlanJob.query.filter_by(defect_id=leak.id).count() == 1
    ledger.undo_run(run)
    assert WorkPlanMustDo.query.filter_by(defect_id=leak.id).count() == 0


def test_the_head_may_hold_a_low_defect_but_never_a_high_one(
    client, db_session, admin_user, ai_on, monkeypatch
):
    _yard(db_session, orders=("7001",))
    low = _defect(_machine(db_session, "TT05", "TT"), severity="low", tag="l")
    high = _defect(_machine(db_session, "TT06", "TT"), severity="high", tag="h")
    fake = FakeAI(
        _turn(
            _call("hold_order", order_number=f"D-{low.id}", reason="Parts first."),
            _call("hold_order", order_number=f"D-{high.id}", reason="Can wait."),
        ),
        _done(),
    )
    _use(monkeypatch, fake)
    weekly.run_weekly(week_start=SUNDAY)
    assert WorkPlanJob.query.filter_by(defect_id=low.id).count() == 0, (
        "held, left in the pool"
    )
    assert WorkPlanJob.query.filter_by(defect_id=high.id).count() == 1, (
        "high work is never held"
    )
    refused = [r for r in fake.results(0) if r.get("is_error")]
    assert len(refused) == 1 and "urgent work" in str(refused[0]["content"])


# ── 1b: the morning check places NEW critical / high defects ────────────────


def _morning_week(admin_user):
    plan, days = _week(admin_user, days=4)
    _job(days[0], "7001")  # yesterday had published work, so the morning check runs
    return plan, days


def test_a_new_critical_defect_goes_on_today(client, db_session, admin_user, ai_on):
    plan, days = _morning_week(admin_user)
    leak = _defect(_machine(db_session, "TT05", "TT"))
    run = daily.run_daily(today=TODAY)
    job = WorkPlanJob.query.filter_by(defect_id=leak.id).one()
    assert job.work_plan_day_id == days[1].id and job.job_type == "defect"
    assert job.priority == "urgent" and float(job.estimated_hours) == 2.0
    assert "New critical inspection defect on TT05 put on" in run.report_en
    assert "عطل فحص جديد" in run.report_ar


def test_medium_old_closed_and_already_planned_defects_are_not_placed(
    client, db_session, admin_user, ai_on
):
    plan, days = _morning_week(admin_user)
    machine = _machine(db_session, "TT05", "TT")
    medium = _defect(machine, severity="medium", tag="m")
    old = _defect(machine, created=datetime(2020, 1, 1), tag="o")
    closed = _defect(machine, status="closed", tag="c")
    planned = _defect(machine, tag="p")
    db.session.add(
        WorkPlanJob(
            work_plan_day_id=days[2].id,
            job_type="defect",
            defect_id=planned.id,
            berth="west",
            estimated_hours=2,
        )
    )
    db.session.commit()
    daily.run_daily(today=TODAY)
    for d in (medium, old, closed):
        assert WorkPlanJob.query.filter_by(defect_id=d.id).count() == 0, d.severity
    assert WorkPlanJob.query.filter_by(defect_id=planned.id).count() == 1, "never twice"


def test_a_second_morning_run_places_nothing_twice(
    client, db_session, admin_user, ai_on
):
    plan, days = _morning_week(admin_user)
    leak = _defect(_machine(db_session, "TT05", "TT"))
    daily.run_daily(today=TODAY)
    daily.run_daily(today=TODAY + timedelta(days=1))
    assert WorkPlanJob.query.filter_by(defect_id=leak.id).count() == 1


def test_at_most_five_a_morning_and_the_rest_are_named(
    client, db_session, admin_user, ai_on
):
    from app.services.plan_agent.defects import MAX_A_MORNING

    plan, days = _morning_week(admin_user)
    machine = _machine(db_session, "TT05", "TT")
    for i in range(MAX_A_MORNING + 2):
        _defect(machine, tag=f"n{i}")
    run = daily.run_daily(today=TODAY)
    assert (
        WorkPlanJob.query.filter(WorkPlanJob.defect_id.isnot(None)).count()
        == MAX_A_MORNING
    )
    assert "2 more wait for tomorrow" in run.report_en


def test_undo_removes_the_defect_jobs_it_placed(client, db_session, admin_user, ai_on):
    plan, days = _morning_week(admin_user)
    leak = _defect(_machine(db_session, "TT05", "TT"))
    run = daily.run_daily(today=TODAY)
    ledger.undo_run(db.session.get(PlanAgentRun, run.id))
    assert WorkPlanJob.query.filter_by(defect_id=leak.id).count() == 0


# ── 2 + 3: the afternoon run (tomorrow's inspections) ───────────────────────

from app.models import (
    InspectionAssignment,
    InspectionList,
    Leave,
    RosterEntry,
    User,
    WorkPlanAssignment,
)
from app.services.plan_agent import afternoon

TOMORROW = TODAY + timedelta(days=1)


def _inspector(name, trade, roster=None):
    user = User(
        email=f"{name}@t.iq",
        full_name=name,
        role="inspector",
        role_id=name.upper()[:10],
        specialization=trade,
        shift="day",
    )
    user.set_password("x")
    db.session.add(user)
    db.session.commit()
    if roster:
        db.session.add(RosterEntry(user_id=user.id, date=TOMORROW, shift=roster))
        db.session.commit()
    return user


def _list(machines, shift="day", berth="west"):
    il = InspectionList(shift=shift, target_date=TOMORROW, total_assets=len(machines))
    db.session.add(il)
    db.session.flush()
    rows = [
        InspectionAssignment(
            inspection_list_id=il.id,
            equipment_id=m.id,
            shift=shift,
            berth=berth,
            status="unassigned",
        )
        for m in machines
    ]
    db.session.add_all(rows)
    db.session.commit()
    return il, rows


def test_inspectors_are_named_from_those_working_that_shift(
    client, db_session, admin_user, ai_on
):
    _week(admin_user, days=5)
    _inspector("NightMech", "mechanical", roster="night")
    away = _inspector("AwayMech", "mechanical")
    db.session.add(
        Leave(
            user_id=away.id,
            leave_type="annual",
            date_from=TOMORROW,
            date_to=TOMORROW,
            total_days=1,
            status="approved",
            reason="x",
        )
    )
    db.session.commit()
    mech = _inspector("DayMech", "mechanical", roster="day")
    elec = _inspector(
        "Elec", "electrical"
    )  # no roster entry counts as available, as on the page
    il, rows = _list(
        [_machine(db_session, "TT05", "TT"), _machine(db_session, "TT06", "TT")]
    )
    run = afternoon.run_afternoon(today=TODAY)
    for row in rows:
        db.session.refresh(row)
        assert (
            row.status,
            row.mechanical_inspector_id,
            row.electrical_inspector_id,
        ) == ("assigned", mech.id, elec.id)
    assert "DayMech + Elec" in run.report_en and "المفتشون" in run.report_ar
    assert [a.tool for a in run.actions] == ["inspect_assign"]


def test_a_row_a_person_assigned_is_never_touched(
    client, db_session, admin_user, ai_on
):
    _week(admin_user, days=5)
    person_mech = _inspector("TheirMech", "mechanical")
    person_elec = _inspector("TheirElec", "electrical")
    _inspector("OtherMech", "mechanical")
    _inspector("OtherElec", "electrical")
    il, rows = _list([_machine(db_session, "TT05", "TT")])
    rows[0].mechanical_inspector_id, rows[0].electrical_inspector_id = (
        person_mech.id,
        person_elec.id,
    )
    rows[0].status = "assigned"
    db.session.commit()
    run = afternoon.run_afternoon(today=TODAY)
    db.session.refresh(rows[0])
    assert rows[0].mechanical_inspector_id == person_mech.id
    assert run.actions.count() == 0


def test_no_free_electrician_is_named_and_nothing_is_half_assigned(
    client, db_session, admin_user, ai_on
):
    _week(admin_user, days=5)
    _inspector("DayMech", "mechanical")
    _inspector("NightElec", "electrical", roster="night")
    il, rows = _list([_machine(db_session, "TT05", "TT")])
    run = afternoon.run_afternoon(today=TODAY)
    db.session.refresh(rows[0])
    assert rows[0].status == "unassigned" and rows[0].mechanical_inspector_id is None
    assert "No free electrical inspector" in run.report_en


def test_undo_unassigns_and_removes_the_inspection_jobs_it_caused(
    client, db_session, admin_user, ai_on
):
    _week(admin_user, days=5)
    _inspector("DayMech", "mechanical")
    _inspector("Elec", "electrical")
    il, rows = _list([_machine(db_session, "TT05", "TT")])
    run = afternoon.run_afternoon(today=TODAY)
    assert (
        WorkPlanJob.query.filter_by(
            job_type="inspection", inspection_assignment_id=rows[0].id
        ).count()
        == 1
    )
    ledger.undo_run(db.session.get(PlanAgentRun, run.id))
    db.session.refresh(rows[0])
    assert rows[0].status == "unassigned" and rows[0].mechanical_inspector_id is None
    assert WorkPlanJob.query.filter_by(job_type="inspection").count() == 0


def test_a_later_job_of_an_inspected_machine_moves_to_tomorrow(
    client, db_session, admin_user, ai_on
):
    plan, days = _week(admin_user, days=5)  # Sunday .. Thursday; tomorrow = days[2]
    machine = _machine(db_session, "RS109", "RS")
    job = _job(days[4], "7001", equipment_id=machine.id)
    _list([machine])
    run = afternoon.run_afternoon(today=TODAY)
    db.session.refresh(job)
    assert job.work_plan_day_id == days[2].id
    assert "RS109: 1 jobs moved" in run.report_en and "زيارة واحدة" in run.report_ar
    ledger.undo_run(db.session.get(PlanAgentRun, run.id))
    db.session.refresh(job)
    assert job.work_plan_day_id == days[4].id, "Undo puts it back"


def test_locked_split_and_crew_away_jobs_stay(client, db_session, admin_user, ai_on):
    from tests.test_generator_assignment import _user

    plan, days = _week(admin_user, days=5)
    locked_m, split_m, away_m = (
        _machine(db_session, n, "RS") for n in ("RS1", "RS2", "RS3")
    )
    locked = _job(
        days[3], "7001", equipment_id=locked_m.id, locked=True, lock_source="human"
    )
    half1 = _job(days[3], "7002", equipment_id=split_m.id)
    _job(days[4], "7002", equipment_id=split_m.id)  # the other half of a split service
    away = _job(days[4], "7003", equipment_id=away_m.id)
    man = _user(db_session, "Ali")
    db.session.add(WorkPlanAssignment(work_plan_job_id=away.id, user_id=man.id))
    db.session.add(RosterEntry(user_id=man.id, date=TOMORROW, shift="off"))
    db.session.commit()
    _list([locked_m, split_m, away_m])
    afternoon.run_afternoon(today=TODAY)
    for job, day in ((locked, days[3]), (half1, days[3]), (away, days[4])):
        db.session.refresh(job)
        assert job.work_plan_day_id == day.id, job.sap_order_number


def test_the_afternoon_run_is_due_once_after_the_lists_exist(
    client, db_session, admin_user, ai_on
):
    from datetime import datetime as dt

    at = dt.combine(TODAY, dt.min.time())
    assert afternoon.afternoon_due(at.replace(hour=14)) is False, "no lists yet"
    _list([_machine(db_session, "TT05", "TT")])
    assert afternoon.afternoon_due(at.replace(hour=13)) is False, "before 13:15"
    assert afternoon.afternoon_due(at.replace(hour=14)) is True
    afternoon.run_afternoon(today=TODAY)
    assert afternoon.afternoon_due(at.replace(hour=15)) is False, "once a day"


# ── review fixes ────────────────────────────────────────────────────────────

def test_a_placed_defect_gets_a_crew_from_the_defect_rule(client, db_session, admin_user, ai_on):
    from tests.test_generator_assignment import _rule, _user

    _rule(db_session, "west", "defect_mech", [_user(db_session, "Ali"), _user(db_session, "Zaid")])
    _morning_week(admin_user)
    leak = _defect(_machine(db_session, "TT05", "TT"))
    run = daily.run_daily(today=TODAY)
    job = WorkPlanJob.query.filter_by(defect_id=leak.id).one()
    assert len(job.assignments) == 2
    assert "(2 men)" in run.report_en


def test_a_defect_with_no_crew_says_so(client, db_session, admin_user, ai_on):
    _morning_week(admin_user)
    _defect(_machine(db_session, "TT05", "TT"))
    run = daily.run_daily(today=TODAY)
    assert "NO CREW could be found" in run.report_en


def test_a_held_defect_is_reported_as_held_by_the_planner(client, db_session, admin_user, ai_on,
                                                          monkeypatch):
    _yard(db_session, orders=("7001",))
    low = _defect(_machine(db_session, "TT05", "TT"), severity="low")
    _use(monkeypatch, FakeAI(
        _turn(_call("hold_order", order_number=f"D-{low.id}", reason="Parts first.")), _done()))
    run = weekly.run_weekly(week_start=SUNDAY)
    assert "1 held by the AI planner" in run.report_en
    assert "waiting for parts" not in run.report_en


def test_no_roster_entry_means_the_profile_shift_decides(client, db_session, admin_user, ai_on):
    _week(admin_user, days=5)
    night = _inspector("NightProfile", "mechanical")
    night.shift = "night"
    day_mech = _inspector("DayMech", "mechanical")
    elec = _inspector("Elec", "electrical")
    db.session.commit()
    il, rows = _list([_machine(db_session, "TT05", "TT")])
    afternoon.run_afternoon(today=TODAY)
    db.session.refresh(rows[0])
    assert rows[0].mechanical_inspector_id == day_mech.id != night.id
    assert rows[0].electrical_inspector_id == elec.id


def test_a_draft_week_run_is_listed_and_undone_through_the_board(client, db_session, admin_user,
                                                                 ai_on):
    from tests.conftest import get_auth_header

    plan, days = _week(admin_user, status="draft", days=5)
    _inspector("DayMech", "mechanical")
    _inspector("Elec", "electrical")
    il, rows = _list([_machine(db_session, "TT05", "TT")])
    run = afternoon.run_afternoon(today=TODAY)
    headers = get_auth_header(client, "admin@test.com", "admin123")
    listed = client.get(f"/api/work-plans/{plan.id}/agent-runs", headers=headers).get_json()
    assert run.id in [r["id"] for r in listed["data"]]
    res = client.post(f"/api/work-plans/agent-runs/{run.id}/undo", headers=headers)
    assert res.status_code == 200, res.get_json()
    db.session.refresh(rows[0])
    assert rows[0].status == "unassigned"


def test_no_planning_week_means_nothing_is_assigned(client, db_session, admin_user, ai_on):
    _inspector("DayMech", "mechanical")
    _inspector("Elec", "electrical")
    il, rows = _list([_machine(db_session, "TT05", "TT")])
    run = afternoon.run_afternoon(today=TODAY)
    db.session.refresh(rows[0])
    assert run.status == "skipped" and rows[0].status == "unassigned"


def test_an_afternoon_that_changed_nothing_does_not_block_the_morning_undo(client, db_session,
                                                                           admin_user, ai_on):
    plan, days = _week(admin_user, days=5)
    run = afternoon.run_afternoon(today=TODAY)
    assert run.status == "skipped"
