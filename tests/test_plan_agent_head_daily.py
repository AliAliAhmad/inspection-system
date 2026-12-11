"""The AI head in the morning check (2026-12-11), tested with a fake AI.

After the rules move yesterday's work, the head may move a not-started job
within the week, place an open order from the pool, and leave a note. The
guard — not the model — decides what is allowed.
"""

from datetime import datetime, timedelta

import pytest

from app.extensions import db
from app.models import (SAPWorkOrder, WorkPlan, WorkPlanAssignment, WorkPlanDay, WorkPlanJob,
                        WorkPlanJobTracking)
from app.services.plan_agent import brain, daily
from app.services.plan_agent.mode import set_mode
from tests.conftest import get_auth_header
from tests.test_generator_assignment import MONDAY, _machine, _order, _rule, _user
from tests.test_plan_agent_head import FakeAI, _call, _done, _turn

SUNDAY = MONDAY - timedelta(days=1)
TODAY = MONDAY


@pytest.fixture
def ai_on(app, db_session, admin_user, monkeypatch):
    old = app.config.get("PLAN_AGENT_ENABLED")
    app.config["PLAN_AGENT_ENABLED"] = True
    set_mode("ai", admin_user.id)
    db.session.commit()
    monkeypatch.setattr("app.services.plan_agent.weekly.orders_waiting_for_parts",
                        lambda now=None: (set(), True))
    monkeypatch.setattr("app.services.plan_agent.head.machines_down", lambda: None)
    yield
    app.config["PLAN_AGENT_ENABLED"] = old


def _week(admin_user):
    plan = WorkPlan(week_start=SUNDAY, week_end=SUNDAY + timedelta(days=6), status="published",
                    created_by_id=admin_user.id)
    db.session.add(plan)
    db.session.flush()
    days = [WorkPlanDay(work_plan_id=plan.id, date=SUNDAY + timedelta(days=i)) for i in range(7)]
    db.session.add_all(days)
    db.session.commit()
    return plan, days


def _job(day, order, hours=4.5, **extra):
    job = WorkPlanJob(work_plan_day_id=day.id, job_type="pm", berth="west",
                      description="250HR SERVICE", estimated_hours=hours,
                      sap_order_number=order, **extra)
    db.session.add(job)
    db.session.commit()
    return job


def _use(monkeypatch, fake):
    monkeypatch.setattr(brain, "make_client", lambda: fake)


def _admin(client):
    return get_auth_header(client, "admin@test.com", "admin123")


def test_the_head_moves_a_job_and_its_note_reaches_the_report(client, db_session, admin_user,
                                                              ai_on, monkeypatch):
    plan, days = _week(admin_user)
    job = _job(days[3], "7001")
    _use(monkeypatch, FakeAI(
        _turn(_call("move_job", job_id=job.id, to_date=days[2].date.isoformat(),
                    reason="Join it with the other work on this machine.")),
        _turn(_call("planner_note", english="Moved one job a day earlier.",
                    arabic="نقلت عملاً واحداً يوماً أبكر.")),
        _done()))
    run = daily.run_daily(today=TODAY)
    db.session.refresh(job)
    assert job.work_plan_day_id == days[2].id and run.head_used is True
    assert "AI moved job #" in run.report_en and "Moved one job a day earlier." in run.report_en
    assert "نقل الذكاء الاصطناعي" in run.report_ar


def test_the_head_places_an_open_order_from_the_pool(client, db_session, admin_user, ai_on,
                                                     monkeypatch):
    plan, days = _week(admin_user)
    _rule(db_session, "west", "defect_mech", [_user(db_session, "Ali"), _user(db_session, "Zaid")])
    _order(db_session, _machine(db_session, "RS300", "RS"), "7100", priority="urgent",
           job_type="corrective", activity="COM", hours=3, description="Hydraulic leak")
    fake = FakeAI(_turn(_call("place_order", order_number="7100", date=days[1].date.isoformat(),
                              reason="Urgent breakdown.")), _done())
    _use(monkeypatch, fake)
    run = daily.run_daily(today=TODAY)
    placed = WorkPlanJob.query.filter_by(sap_order_number="7100").one()
    assert placed.work_plan_day_id == days[1].id and placed.assignments
    assert SAPWorkOrder.query.filter_by(order_number="7100").one().status == "scheduled"
    assert '"order_number": "7100"' in fake.requests[0]["messages"][0]["content"]
    r = client.post(f"/api/work-plans/agent-runs/{run.id}/undo", headers=_admin(client))
    assert r.status_code == 200, r.get_json()
    assert WorkPlanJob.query.filter_by(sap_order_number="7100").count() == 0
    assert SAPWorkOrder.query.filter_by(order_number="7100").one().status == "pending"


def test_a_started_job_a_locked_job_and_a_past_day_are_refused(client, db_session, admin_user,
                                                               ai_on, monkeypatch):
    plan, days = _week(admin_user)
    started, locked, free = _job(days[2], "7001"), _job(days[2], "7002", locked=True), _job(days[2], "7003")
    db.session.add(WorkPlanJobTracking(work_plan_job_id=started.id, status="in_progress",
                                       started_at=datetime.utcnow()))
    db.session.commit()
    to = days[4].date.isoformat()
    fake = FakeAI(_turn(_call("move_job", job_id=started.id, to_date=to, reason="x"),
                        _call("move_job", job_id=locked.id, to_date=to, reason="x"),
                        _call("move_job", job_id=free.id, to_date=SUNDAY.isoformat(), reason="x"),
                        _call("move_job", job_id=99999, to_date=to, reason="x"),
                        _call("place_order", order_number="0000", date=to, reason="x")),
                  _done())
    _use(monkeypatch, fake)
    daily.run_daily(today=TODAY)
    answers = fake.results(0)
    assert [a.get("is_error") for a in answers] == [True] * 5
    assert "started" in answers[0]["content"] and "locked" in answers[1]["content"]
    assert "not a day of this week" in answers[2]["content"]
    for job in (started, locked, free):
        db.session.refresh(job)
        assert job.work_plan_day_id == days[2].id


def test_a_move_that_would_pass_the_crews_full_shift_is_refused(client, db_session, admin_user,
                                                                ai_on, monkeypatch):
    ali, zaid = _user(db_session, "Ali"), _user(db_session, "Zaid")
    _rule(db_session, "west", "regular_pm", [ali, zaid])          # 2 men: full shift 16 man-hours
    plan, days = _week(admin_user)
    _job(days[3], "7001", hours=7)                                # 14 man-hours already there
    mover = _job(days[2], "7002", hours=4)                        # +8 would be 22 > 16
    fake = FakeAI(_turn(_call("move_job", job_id=mover.id, to_date=days[3].date.isoformat(),
                              reason="x")), _done())
    _use(monkeypatch, fake)
    daily.run_daily(today=TODAY)
    db.session.refresh(mover)
    assert mover.work_plan_day_id == days[2].id
    assert "no room" in fake.results(0)[0]["content"]


def test_changes_are_capped_each_morning(client, db_session, admin_user, ai_on, monkeypatch):
    from app.services.plan_agent import head_daily
    plan, days = _week(admin_user)
    jobs = [_job(days[2], str(7000 + i)) for i in range(head_daily.MAX_CHANGES + 2)]
    to = days[5].date.isoformat()
    fake = FakeAI(_turn(*[_call("move_job", job_id=j.id, to_date=to, reason="x") for j in jobs]),
                  _done())
    _use(monkeypatch, fake)
    daily.run_daily(today=TODAY)
    moved = WorkPlanJob.query.filter_by(work_plan_day_id=days[5].id).count()
    assert moved == head_daily.MAX_CHANGES


def test_without_a_key_the_morning_check_runs_on_rules_only(client, db_session, admin_user, ai_on,
                                                            monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    plan, days = _week(admin_user)
    job = _job(days[3], "7001")
    run = daily.run_daily(today=TODAY)
    db.session.refresh(job)
    assert run.status == "done" and run.head_used is False
    assert job.work_plan_day_id == days[3].id


def test_a_job_too_big_for_one_day_is_refused_not_squeezed(client, db_session, admin_user, ai_on,
                                                           monkeypatch):
    """A reach-stacker service is priced 12 h x 2 men = 24 man-hours; a 2-man
    crew's whole day is 16. The guard refuses it rather than overfill the day."""
    plan, days = _week(admin_user)
    _rule(db_session, "west", "regular_pm", [_user(db_session, "Ali"), _user(db_session, "Zaid")])
    _order(db_session, _machine(db_session, "RS301", "RS"), "7200", priority="urgent")
    fake = FakeAI(_turn(_call("place_order", order_number="7200", date=days[1].date.isoformat(),
                              reason="Urgent.")), _done())
    _use(monkeypatch, fake)
    daily.run_daily(today=TODAY)
    assert WorkPlanJob.query.filter_by(sap_order_number="7200").count() == 0
    assert "no room" in fake.results(0)[0]["content"]


# ── Security review (2026-12-11) ────────────────────────────────────────────

def test_the_ai_cannot_move_a_starred_or_agent_locked_job_either(client, db_session, admin_user,
                                                                 ai_on, monkeypatch):
    plan, days = _week(admin_user)
    starred = _job(days[2], "7001", locked=True, lock_source="must_do")
    pinned = _job(days[2], "7002", locked=True, lock_source="agent")
    to = days[4].date.isoformat()
    fake = FakeAI(_turn(_call("move_job", job_id=starred.id, to_date=to, reason="x"),
                        _call("move_job", job_id=pinned.id, to_date=to, reason="x")), _done())
    _use(monkeypatch, fake)
    daily.run_daily(today=TODAY)
    assert all(a["is_error"] and "locked" in a["content"] for a in fake.results(0))
    for job in (starred, pinned):
        db.session.refresh(job)
        assert job.work_plan_day_id == days[2].id


def test_ai_written_words_lose_links_addresses_and_phone_numbers(client, db_session, admin_user,
                                                                 ai_on, monkeypatch):
    from app.services.plan_agent.report import clean_ai_text
    assert clean_ai_text("Call +964 770 123 4567 or see http://evil.example/x and mail a@b.io") == \
        "Call [number removed] or see [link removed] and mail [address removed]"
    known = {"700001896146"}
    assert clean_ai_text("Order 700001896146 first", allowed_numbers=known) == "Order 700001896146 first"
    assert clean_ai_text("Call 07701234567", allowed_numbers=known) == "Call [number removed]", \
        "a phone number has an order number's shape: only KNOWN orders stay"
    assert clean_ai_text("Visit evil.xyz or evil．example", allowed_numbers=known).count("[link removed]") == 2, \
        "any ending, and a look-alike dot"
    assert clean_ai_text("Ring 00964770123456") == "Ring [number removed]"
    assert clean_ai_text("Needs 4.5 h, e.g. tomorrow") == "Needs 4.5 h, e.g. tomorrow"
    assert clean_ai_text("Call 0770/123/4567 now", allowed_numbers=known) == "Call [number removed] now"
    assert clean_ai_text("See evil[.]com or evil dot com") == "See [link removed] or [link removed]"
    assert clean_ai_text("Do it on 2026-12-14", allowed_numbers={"20261214"}) == "Do it on 2026-12-14", \
        "a day of this plan stays"
    assert clean_ai_text("Do it on 0770-12-34") == "Do it on [number removed]", "a date shape alone is not enough"
    assert clean_ai_text("Call 0770\n123\n4567") == "Call [number removed]", "no hiding across lines"
    plan, days = _week(admin_user)
    job = _job(days[3], "7001")
    _use(monkeypatch, FakeAI(
        _turn(_call("move_job", job_id=job.id, to_date=days[2].date.isoformat(),
                    reason="Urgent, call 0770 123 4567")),
        _turn(_call("planner_note", english="Details at https://evil.example", arabic="تفاصيل")),
        _done()))
    run = daily.run_daily(today=TODAY)
    assert "0770" not in run.report_en and "evil.example" not in run.report_en
    assert "the AI says:" in run.report_en and "[number removed]" in run.report_en


def _catch_telegram(monkeypatch, admin_user):
    """Every Telegram message the run would send, as text."""
    sent = []

    class _Client:
        def send_message(self, chat_id, text, *a, **k):
            sent.append(text)

    monkeypatch.setattr("app.services.telegram.ask.recipients", lambda: [(admin_user, 1)])
    monkeypatch.setattr("app.services.telegram.client.TelegramClient", _Client)
    return sent


def test_the_ais_own_words_stay_in_the_app_not_telegram(client, db_session, admin_user, ai_on,
                                                        monkeypatch):
    """Ali, 2026-12-11: "now only app". The AI's note and reasons are shown in the
    app; Telegram gets only the facts the code wrote."""
    plan, days = _week(admin_user)
    job = _job(days[3], "7001")
    _use(monkeypatch, FakeAI(
        _turn(_call("move_job", job_id=job.id, to_date=days[2].date.isoformat(),
                    reason="SECRET-REASON join the work.")),
        _turn(_call("planner_note", english="SECRET-NOTE moved one.", arabic="ملاحظة-سرية")),
        _done()))
    sent = _catch_telegram(monkeypatch, admin_user)
    run = daily.run_daily(today=TODAY)

    assert "SECRET-REASON" in run.report_en and "SECRET-NOTE" in run.report_en, "the app keeps them"
    assert sent, "the morning check still tells Telegram"
    assert all("SECRET" not in text and "ملاحظة-سرية" not in text for text in sent)
    assert any(f"AI moved job #{job.id}" in text and "in the app" in text for text in sent)


def test_the_cleaner_drops_letter_split_numbers_and_hosts_in_any_script():
    """Security review #5: a word-by-word allowlist after the patterns."""
    from app.services.plan_agent.report import clean_ai_text

    known = {"700001896146"}
    assert clean_ai_text("Call 07a70b123c4567", allowed_numbers=known) == "Call [number removed]"
    assert clean_ai_text("Visit موقع.عراق now") == "Visit [link removed] now"
    assert clean_ai_text("Visit evil。example now") == "Visit [link removed] now"
    assert clean_ai_text("Order 700001896146, then 4.5h e.g. Tue", allowed_numbers=known) == \
        "Order 700001896146, then 4.5h e.g. Tue"


def test_the_ais_reason_is_cleaned_before_it_is_stored(client, db_session, admin_user, ai_on,
                                                       monkeypatch):
    """Security review #5: the ledger and the summary hold the cleaned reason, not the raw one."""
    from app.models.plan_agent import PlanAgentAction

    plan, days = _week(admin_user)
    job = _job(days[3], "7001")
    _use(monkeypatch, FakeAI(
        _turn(_call("move_job", job_id=job.id, to_date=days[2].date.isoformat(),
                    reason="Call 07701234567 at evil.example")),
        _done()))
    run = daily.run_daily(today=TODAY)
    stored = PlanAgentAction.query.filter_by(run_id=run.id, tool="move").one().reason
    assert "0770" not in stored and "evil" not in stored
    assert "0770" not in str(run.summary) and "evil" not in str(run.summary)
