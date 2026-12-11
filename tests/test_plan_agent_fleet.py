"""AI planner step 5 (2026-12-11): fleet knowledge.

Ali: the planner must know the minimum machines of each type that must stay
working and how important each type is — "AI works them out", he corrects.
A person's rule is final. A week that would leave a type below its minimum is
reported loudly. Availability history starts building every day.
"""

from datetime import date, timedelta
from types import SimpleNamespace as NS

import pytest

from app.extensions import db
from app.models import Equipment, WorkPlan, WorkPlanDay, WorkPlanJob
from app.models.plan_agent_fleet import FleetAvailabilityDay, PlanAgentFleetRule
from app.services.plan_agent import brain, fleet, head, weekly
from app.services.plan_agent.mode import set_mode
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _order, _rule, _user
from tests.test_plan_agent_head import FakeAI, _call, _done, _turn

SUNDAY = MONDAY - timedelta(days=1)


@pytest.fixture
def mail(monkeypatch):
    """The planners' availability mail: which machines are down. None = no fresh mail."""
    box = {"down": set(), "missing": set()}

    def keys():
        if box["down"] is None:
            return None
        listed = {e.name.split()[0].upper() for e in Equipment.query.all()} - box["missing"]
        return {"up": listed - box["down"], "down": set(box["down"])}

    monkeypatch.setattr(fleet, "mail_keys", keys)
    return box


def _fleet(kind="RS", count=4, names=None):
    machines = []
    for index in range(count):
        name = (names or [f"{kind}10{index}" for index in range(count)])[index]
        machine = Equipment(name=name, serial_number=f"SN-{name}", equipment_type=kind, berth="west")
        db.session.add(machine)
        machines.append(machine)
    db.session.commit()
    return machines


def _admin(client):
    return get_auth_header(client, "admin@test.com", "admin123")


def test_the_fleet_is_counted_per_type_and_matched_to_the_mail_by_name(client, db_session, mail):
    _fleet("RS", 3, names=["RS101 Reach Stacker", "RS102", "RS103"])
    _fleet("TT", 2)
    mail["down"] = {"RS101", "TT100"}
    assert fleet.fleet_now() == {"RS": {"total": 3, "down": 1, "unknown": 0},
                                 "TT": {"total": 2, "down": 1, "unknown": 0}}
    mail["down"] = None
    assert fleet.fleet_now()["RS"] == {"total": 3, "down": None, "unknown": None}, \
        "old news is not sent as fact"


def test_history_is_written_once_a_day_and_never_changed(client, db_session, mail):
    _fleet("RS", 4)
    mail["down"] = {"RS100"}
    day = date(2026, 12, 11)
    assert fleet.record_day(day) == 1
    mail["down"] = {"RS100", "RS101", "RS102"}
    assert fleet.record_day(day) == 0, "the day's row is never rewritten"
    row = FleetAvailabilityDay.query.one()
    assert (row.total, row.available) == (4, 3)
    mail["down"] = None
    assert fleet.record_day(day + timedelta(days=1)) == 0, "no fresh mail, no row"


def test_a_persons_rule_is_final_for_the_ai(client, db_session, mail, admin_user):
    _fleet("RS", 4)
    fleet.set_rule("RS", 3, 1, "ai", note="Core quay machine")
    fleet.set_rule("RS", 2, 1, "human", user_id=admin_user.id)
    db.session.commit()
    with pytest.raises(ValueError, match="a person set the rule"):
        fleet.set_rule("RS", 4, 1, "ai")
    assert PlanAgentFleetRule.query.one().min_available == 2


def test_a_rule_must_fit_the_fleet(client, db_session, mail):
    _fleet("RS", 4)
    for bad in ((5, 1), (-1, 1), (2, 0), (2, 100), ("3", 1), (True, 1)):
        with pytest.raises(ValueError):
            fleet.set_rule("RS", bad[0], bad[1], "human")
    with pytest.raises(ValueError, match="no machine type"):
        fleet.set_rule("XX", 1, 1, "human")


def _week_with_jobs(admin_user, machines_per_day):
    plan = WorkPlan(week_start=SUNDAY, week_end=SUNDAY + timedelta(days=6), status="draft",
                    created_by_id=admin_user.id)
    db.session.add(plan)
    db.session.flush()
    for offset, machines in enumerate(machines_per_day):
        day = WorkPlanDay(work_plan_id=plan.id, date=SUNDAY + timedelta(days=offset))
        db.session.add(day)
        db.session.flush()
        for machine in machines:
            db.session.add(WorkPlanJob(work_plan_day_id=day.id, job_type="pm", berth="west",
                                       description="250HR SERVICE", estimated_hours=4,
                                       equipment_id=machine.id))
    db.session.commit()
    return plan


def test_a_day_that_takes_a_type_below_its_minimum_is_named(client, db_session, mail, admin_user):
    machines = _fleet("RS", 4)
    mail["down"] = {"RS100"}
    fleet.set_rule("RS", 2, 1, "human")
    db.session.commit()
    plan = _week_with_jobs(admin_user, [[machines[1]], [machines[1], machines[2]]])
    risks = fleet.week_risks(plan)
    assert risks == [{"date": (SUNDAY + timedelta(days=1)).isoformat(), "type": "RS", "minimum": 2,
                      "total": 4, "down": 1, "planned": 2, "left": 1}], "Sunday leaves 2: fine"
    facts = {"planned": 3, "crewless": 0, "left_in_pool": [], "published": False,
             "fleet_risks": risks}
    en, ar = __import__("app.services.plan_agent.report", fromlist=["x"]).weekly_report(SUNDAY, facts)
    assert "FLEET WARNING" in en and "only 1 RS left working (minimum 2" in en
    assert "تحذير الأسطول" in ar


def test_no_rule_means_no_warning(client, db_session, mail, admin_user):
    machines = _fleet("RS", 2)
    plan = _week_with_jobs(admin_user, [machines])
    assert fleet.week_risks(plan) == []


def test_the_ai_head_proposes_rules_and_undo_takes_them_back(client, db_session, admin_user, app,
                                                             monkeypatch, mail):
    _fleet("RS", 6)
    _fleet("TT", 3)
    _rule(db_session, "west", "regular_pm", [_user(db_session, "Ali"), _user(db_session, "Zaid")])
    machine = Equipment.query.filter_by(name="RS100").one()
    _order(db_session, machine, "7001")
    fleet.set_rule("TT", 1, 3, "human")
    db.session.commit()
    app.config["PLAN_AGENT_ENABLED"] = True
    try:
        set_mode("ai", admin_user.id)
        db.session.commit()
        monkeypatch.setattr(weekly, "orders_waiting_for_parts", lambda now=None: (set(), True))
        monkeypatch.setattr(head, "machines_down", lambda: None)
        monkeypatch.setattr("app.services.plan_publish.threading.Thread",
                            lambda target=None, daemon=None: NS(start=lambda: None))
        fake = FakeAI(_turn(
            _call("propose_fleet_rule", equipment_type="RS", min_available=4, importance_rank=1,
                  reason="Reach stackers serve the quay."),
            _call("propose_fleet_rule", equipment_type="TT", min_available=3, importance_rank=1,
                  reason="Override.")), _done())
        monkeypatch.setattr(brain, "make_client", lambda: fake)
        run = weekly.run_weekly(week_start=SUNDAY)
        sent = fake.requests[0]["messages"][0]["content"]
        assert '"equipment_type": "RS", "total": 6' in sent
        answers = fake.results(0)
        assert "is_error" not in answers[0] and "a person set the rule" in answers[1]["content"]
        rules = {r.equipment_type: r for r in PlanAgentFleetRule.query.all()}
        assert (rules["RS"].min_available, rules["RS"].source) == (4, "ai")
        assert (rules["TT"].min_available, rules["TT"].source) == (1, "human")
        r = client.post(f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client))
        assert r.status_code == 200, r.get_json()
        assert {r.equipment_type for r in PlanAgentFleetRule.query.all()} == {"TT"}
    finally:
        app.config["PLAN_AGENT_ENABLED"] = False


def test_the_fleet_routes(client, db_session, mail, admin_user, engineer):
    _fleet("RS", 4)
    mail["down"] = {"RS101"}
    eng = get_auth_header(client, engineer.email, "test123")
    rows = client.get("/api/work-plans/agent/fleet", headers=eng).get_json()["data"]
    assert rows == [{"equipment_type": "RS", "total": 4, "down_now": 1, "unknown": 0, "rule": None}]
    url = "/api/work-plans/agent/fleet/RS"
    assert client.put(url, json={"min_available": 2, "importance_rank": 1}, headers=eng).status_code == 403
    r = client.put(url, json={"min_available": 9, "importance_rank": 1}, headers=_admin(client))
    assert r.status_code == 400 and "from 0 to 4" in r.get_json()["message"]
    r = client.put(url, json={"min_available": 2, "importance_rank": 1, "note": "Quay"},
                   headers=_admin(client))
    assert r.status_code == 200 and r.get_json()["data"]["source"] == "human"


def test_a_head_that_fails_half_way_takes_its_fleet_rules_back(client, db_session, admin_user, app,
                                                               monkeypatch, mail):
    _fleet("RS", 6)
    _rule(db_session, "west", "regular_pm", [_user(db_session, "Ali"), _user(db_session, "Zaid")])
    _order(db_session, Equipment.query.filter_by(name="RS100").one(), "7001")
    app.config["PLAN_AGENT_ENABLED"] = True
    try:
        set_mode("ai", admin_user.id)
        db.session.commit()
        monkeypatch.setattr(weekly, "orders_waiting_for_parts", lambda now=None: (set(), True))
        monkeypatch.setattr(head, "machines_down", lambda: None)
        monkeypatch.setattr("app.services.plan_publish.threading.Thread",
                            lambda target=None, daemon=None: NS(start=lambda: None))
        fake = FakeAI(_turn(_call("propose_fleet_rule", equipment_type="RS", min_available=4,
                                  importance_rank=1, reason="Quay.")),
                      RuntimeError("timeout"))
        monkeypatch.setattr(brain, "make_client", lambda: fake)
        run = weekly.run_weekly(week_start=SUNDAY)
        assert run.head_used is False
        assert PlanAgentFleetRule.query.count() == 0, '"AI head: off" must be true'
    finally:
        app.config["PLAN_AGENT_ENABLED"] = False


def test_a_machine_that_is_down_and_planned_for_repair_is_counted_once(client, db_session, mail,
                                                                       admin_user):
    machines = _fleet("RS", 4)
    mail["down"] = {"RS100"}
    fleet.set_rule("RS", 2, 1, "human")
    db.session.commit()
    plan = _week_with_jobs(admin_user, [[machines[0], machines[1]]])   # RS100's repair + RS101
    assert fleet.week_risks(plan) == [], "4 - 1 down - 1 more = 2 left: at the minimum, fine"


def test_a_broken_fleet_check_never_withdraws_a_published_week(client, db_session, admin_user, app,
                                                               monkeypatch, mail):
    from app.models import WorkPlan as Plan
    _fleet("RS", 2)
    _rule(db_session, "west", "regular_pm", [_user(db_session, "Ali"), _user(db_session, "Zaid")])
    _order(db_session, Equipment.query.filter_by(name="RS100").one(), "7001")
    app.config["PLAN_AGENT_ENABLED"] = True
    try:
        set_mode("ai", admin_user.id)
        db.session.commit()
        monkeypatch.setattr(weekly, "orders_waiting_for_parts", lambda now=None: (set(), True))
        monkeypatch.setattr("app.services.plan_publish.threading.Thread",
                            lambda target=None, daemon=None: NS(start=lambda: None))

        def boom(plan):
            raise RuntimeError("fleet data broken")

        monkeypatch.setattr(fleet, "week_risks", boom)
        run = weekly.run_weekly(week_start=SUNDAY)
        assert run.status == "done"
        assert Plan.query.filter_by(week_start=SUNDAY).one().status == "published"
    finally:
        app.config["PLAN_AGENT_ENABLED"] = False


def test_the_fleet_migration_adds_only_what_is_missing_and_can_run_twice():
    import importlib.util
    import pathlib

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = (pathlib.Path(__file__).resolve().parents[1]
            / "migrations/versions/f4e3d2c1b0a9_fleet_knowledge.py")
    spec = importlib.util.spec_from_file_location("m_fleet", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine("sqlite://")
    for _ in range(2):
        with engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
    inspector = sa.inspect(engine)
    assert inspector.has_table("fleet_availability_days") and inspector.has_table("plan_agent_fleet_rules")


def test_the_history_timer_runs_even_with_the_ai_switched_off(client, db_session, mail, app):
    import pathlib
    from app.services.plan_agent.mode import agent_enabled
    _fleet("RS", 2)
    mail["down"] = {"RS100"}
    assert agent_enabled() is False
    source = (pathlib.Path(__file__).resolve().parents[1]
              / "app/services/scheduler_service.py").read_text(encoding="utf-8")
    block = source[source.index("def record_fleet_availability"):]
    block = block[:block.index("scheduler.add_job")]
    assert "agent_enabled" not in block, "Ali, 2026-12-11: build the history now"


def test_a_machine_missing_from_the_mail_is_unknown_never_working(client, db_session, mail):
    """Ali, 2026-12-11: the mail lists EVERY machine. One that is missing is a
    name mismatch or a gap — the history must not count it as working."""
    _fleet("RS", 4)
    mail["down"] = {"RS100"}
    mail["missing"] = {"RS103"}
    assert fleet.fleet_now()["RS"] == {"total": 4, "down": 1, "unknown": 1}
    fleet.record_day(date(2026, 12, 11))
    assert FleetAvailabilityDay.query.one().available == 2, "4 - 1 down - 1 unknown"
