"""The weekly run: the agent plans next week by itself (Ali, 2026-12-10).

"when i make ai he make the plan and everything by himself without my
interaction, he make the weekly plan". Friday 18:00 Baghdad by default.

Step 1 = fixed rules only (the AI head arrives in step 2). In order:

  1. find or make the week (EXACT Sunday start — never the background Monday
     plans the inspection lists live on);
  2. hold back orders that are waiting for parts — only when the parts files
     are fresh, and never an order a person starred ⭐;
  3. run the app's own Generate (crews, supervisors, 6 h a man, home berth…);
  4. publish it exactly as a person would, minus the leaderboard points;
  5. write what happened to the ledger and report to the planners.

WHAT IT REFUSES TO TOUCH (skipped, with the reason in the run):
  * a week that is already published — changing it is the daily run's job;
  * a week where anybody has recorded work — Generate clears its own earlier
    jobs without checking, so it must only ever meet an untouched draft.

Jobs a person put on the draft by hand are kept: Generate never removes a job
it did not make.
"""

import logging
import resource
import sys
from datetime import datetime, timedelta

from app.extensions import db
from app.models import User, WorkPlan, WorkPlanDay
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent import ledger
from app.services.plan_agent.mode import ai_mode_on, get_settings, read_settings
from app.services.plan_agent.report import send_to_planners, weekly_report

logger = logging.getLogger(__name__)

RECIPE = "priority_first"
SUNDAY = 6  # date.weekday()
MAX_FAILED_TRIES = 2  # per week, before the timer stops trying
STUCK_AFTER = timedelta(minutes=30)  # a "running" run older than this was killed


def next_week_start(today):
    """The Sunday strictly after `today`."""
    ahead = (SUNDAY - today.weekday()) % 7 or 7
    return today + timedelta(days=ahead)


def agent_author_id():
    """Whose name the agent's rows carry: the admin who switched it to AI.

    There is no separate "robot" user on purpose. The plan's creator is who the
    app already tells when a job starts or a day is flagged, so those notices
    must reach a real person; and `users.role` allows six roles by a database
    rule that is not worth altering on production for a label. The run log says
    it was the agent.
    """
    row = read_settings()
    if row and row.changed_by_id and db.session.get(User, row.changed_by_id):
        return row.changed_by_id
    admin = User.query.filter_by(role="admin", is_active=True).order_by(User.id).first()
    return admin.id if admin else None


def ensure_week(week_start, author_id):
    """The plan starting EXACTLY on this Sunday, created with its 7 days."""
    plan = WorkPlan.query.filter_by(week_start=week_start).first()
    if plan is None:
        plan = WorkPlan(
            week_start=week_start,
            week_end=week_start + timedelta(days=6),
            status="draft",
            created_by_id=author_id,
        )
        db.session.add(plan)
        db.session.flush()
    have = {d.date for d in plan.days}
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        if day not in have:
            db.session.add(WorkPlanDay(work_plan_id=plan.id, date=day))
    db.session.commit()
    return plan


def orders_waiting_for_parts(now=None):
    """(order numbers to hold, files_are_stale). Stale files hold NOTHING: a
    hold built on old news would block jobs whose parts already came."""
    from app.api.parts_status import summary
    from app.services.parts_feed import load_status
    from app.services.parts_status import WAITING

    data = summary(load_status(), now=now)
    if not data.get("available") or data.get("stale"):
        return set(), True
    return {
        order for order, row in data["by_order"].items() if row.get("status") == WAITING
    }, False


def _job_ids(plan):
    return {job.id for day in plan.days for job in day.jobs}


def _why_not(plan):
    """A reason this week must be left alone, or None."""
    from app.api.work_plans import job_work_state

    if plan.status == "published":
        return "already_published"
    for day in plan.days:
        for job in day.jobs:
            if job_work_state(job) is not None:
                return "work_recorded"
    return None


def _peak_mb():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024))


def prepare_weekly(week_start=None, triggered_by_id=None, today=None):
    """Make sure the week exists and open a run on it. Fast; no planning yet."""
    from app.utils.decorators import planning_today

    week_start = week_start or next_week_start(today or planning_today())
    if week_start.weekday() != SUNDAY:
        raise ValueError("A planning week starts on a Sunday")
    author_id = agent_author_id()
    if author_id is None:
        raise ValueError("No admin exists to own the plan")
    plan = ensure_week(week_start, author_id)
    fail_stuck_runs(plan.id)
    run = ledger.start_run("weekly", plan_id=plan.id, triggered_by_id=triggered_by_id)
    return plan, run


def execute_weekly(run_id):
    """Plan the week of an opened run. Never raises: a failure is a failed run."""
    run = db.session.get(PlanAgentRun, run_id)
    plan = db.session.get(WorkPlan, run.work_plan_id)
    facts = {
        "planned": 0,
        "crewless": 0,
        "left_in_pool": [],
        "published": False,
        "parts_stale": False,
        "kept_by_hand": 0,
        "head_used": False,
    }
    before_ids = None
    try:
        reason = _why_not(plan)
        if reason:
            return ledger.finish(
                run,
                "skipped",
                summary={"skipped": reason},
                report_en=f"Nothing done: {reason.replace('_', ' ')}.",
                report_ar="لم يُنفَّذ شيء.",
            )

        from app.services.work_plan_generator_service import WorkPlanGeneratorService

        hold, facts["parts_stale"] = orders_waiting_for_parts()

        # Step 2: the AI head may star and hold before Generate. It never raises;
        # with no key or any failure the week is planned by the fixed rules.
        from app.services.plan_agent.head import advise_week

        advice = advise_week(plan, run, hold, agent_author_id())
        facts["head_used"] = advice["used"]
        facts["head"] = {"why_off": advice["why_off"], "stars": len(advice["starred"]),
                         "holds": len(advice["holds"]), "tokens": advice["tokens"],
                         "seen": advice.get("seen"), "total": advice.get("total"),
                         "provider": advice.get("provider"), "model": advice.get("model"),
                         "skipped": advice.get("skipped") or []}
        run = db.session.get(PlanAgentRun, run_id)
        run.head_used = advice["used"]
        db.session.commit()
        hold = set(hold) | set(advice["holds"])
        before_ids = _job_ids(plan)
        result = WorkPlanGeneratorService.generate_plan(
            plan_id=plan.id, recipe=RECIPE, hold_orders=hold
        )
        summary = result["summary"]
        db.session.refresh(plan)
        new_ids = sorted(_job_ids(plan) - before_ids)

        facts["planned"] = len(new_ids)
        facts["kept_by_hand"] = len(before_ids & _job_ids(plan))
        facts["crewless"] = len(summary.get("crewless_jobs") or [])
        facts["left_in_pool"] = list(summary.get("held_items") or []) + list(
            summary.get("unscheduled_items") or []
        )
        for item in facts["left_in_pool"]:      # the head's holds carry their own reason
            if item.get("order_number") in advice["holds"]:
                item["reason"] = "held_by_planner"
                item["why"] = advice["holds"][item["order_number"]]
        ledger.record(
            run,
            "generate",
            reason="Weekly plan by the fixed rules",
            before={"status": "draft", "job_ids": sorted(before_ids)},
            after={
                "job_ids": new_ids,
                "held": len(hold),
                "unscheduled": summary.get("unscheduled", 0),
            },
        )
        # Saved NOW: Generate has already committed its jobs, so the record that
        # lets Undo find them must not wait for the steps that can still fail.
        db.session.commit()

        settings = get_settings()
        if settings.auto_publish and plan.get_total_jobs() > 0:
            from app.services.plan_publish import publish_work_plan

            publish_work_plan(
                plan, agent_author_id(), send_email=True, award_points=False
            )
            ledger.record(
                run,
                "publish",
                reason="Auto-publish is on",
                before={"status": "draft"},
                after={"status": "published"},
            )
            db.session.commit()
            facts["published"] = True

        from app.services.plan_agent.fleet import week_risks

        try:  # a warning must never be the reason a published week is withdrawn
            facts["fleet_risks"] = week_risks(plan)
        except Exception:
            logger.warning("plan agent: fleet check failed", exc_info=True)
            db.session.rollback()
            facts["fleet_risks"] = []
        report_en, report_ar = weekly_report(plan.week_start, facts)
        from app.services.plan_agent.report import clean_ai_text, known_order_numbers

        allowed = known_order_numbers(plan)
        advice["note_en"] = clean_ai_text(advice["note_en"], 1500, allowed)
        advice["note_ar"] = clean_ai_text(advice["note_ar"], 1500, allowed)
        phone_en, phone_ar = report_en, report_ar  # Telegram: no AI words (Ali: app only)
        if advice["note_en"]:
            report_en += "\n\nPlanner's note (written by the AI, not checked by a person):\n" + advice["note_en"]
        if advice["note_ar"]:
            report_ar += "\n\nملاحظة المخطِّط (كتبها الذكاء الاصطناعي ولم يراجعها شخص):\n" + advice["note_ar"]
        facts["peak_mb"] = _peak_mb()
        ledger.finish(
            run, "done", report_en=report_en, report_ar=report_ar, summary=facts
        )
        send_to_planners(
            "AI planner: the week is planned",
            report_en,
            "المخطِّط الآلي: تم تخطيط الأسبوع",
            report_ar,
            plan_id=plan.id,
            telegram_en=phone_en,
            telegram_ar=phone_ar,
        )
        logger.info("plan agent weekly run %s done: %s", run.id, facts)
        return run
    except Exception as error:
        logger.exception("plan agent weekly run %s failed", run_id)
        db.session.rollback()
        run = db.session.get(PlanAgentRun, run_id)
        try:
            _record_unlogged_jobs(run, before_ids)
            ledger.undo_run(run)  # put back whatever was already done
        except Exception:
            logger.exception("plan agent: undo after failure also failed")
            db.session.rollback()
            run = db.session.get(PlanAgentRun, run_id)
        # The type only: an error's text can hold paths and data.
        return ledger.finish(
            run,
            "failed",
            summary={"error": type(error).__name__},
            report_en=f"The weekly run failed ({type(error).__name__}). "
            "Nothing was left half done.",
            report_ar="فشل التشغيل الأسبوعي. لم يُترك شيء في منتصف الطريق.",
        )


def _record_unlogged_jobs(run, before_ids):
    """Generate commits its jobs itself. If the run died before the ledger knew
    about them, write them down now so the undo that follows can remove them."""
    if before_ids is None:
        return
    logged = any(a.tool == "generate" for a in run.actions)
    plan = db.session.get(WorkPlan, run.work_plan_id)
    left = sorted(_job_ids(plan) - before_ids)
    if left and not logged:
        ledger.record(run, "generate", reason="Found after a failed run",
                      before={"status": "draft", "job_ids": sorted(before_ids)},
                      after={"job_ids": left})
        db.session.commit()


def is_stuck(run, now=None):
    """A run still "running" long after it could be: the server restarted under
    it. Without an age limit it would block its week for ever."""
    if run.status != "running":
        return False
    return (now or datetime.utcnow()) - run.started_at > STUCK_AFTER


def fail_stuck_runs(plan_id):
    for run in PlanAgentRun.query.filter_by(work_plan_id=plan_id, status="running").all():
        if is_stuck(run):
            ledger.finish(run, "failed", summary={"error": "interrupted"},
                          report_en="The run was interrupted (the server restarted).",
                          report_ar="انقطع التشغيل (أُعيد تشغيل الخادم).")


def run_weekly(week_start=None, triggered_by_id=None, today=None):
    plan, run = prepare_weekly(week_start, triggered_by_id, today)
    return execute_weekly(run.id)


def weekly_due(now):
    """True when the timer should plan next week now. `now` = Baghdad wall time.

    Due from the configured weekday + hour until the week starts, once: not
    again after a run that stands or was skipped, not after repeated failures
    (a person must look) — and NOT after an Undo. An admin who undid the week
    said no; re-planning it 15 minutes later would overrule him, re-publish and
    re-send the emails. After an Undo only "Plan this week now" plans it again.
    """
    if not ai_mode_on():
        return False
    settings = read_settings()
    target = next_week_start(now.date())
    back = (target.weekday() - settings.weekly_weekday) % 7 or 7
    due_from = datetime.combine(
        target - timedelta(days=back), datetime.min.time()
    ) + timedelta(hours=settings.weekly_hour)
    if now < due_from:
        return False
    plan = WorkPlan.query.filter_by(week_start=target).first()
    if plan is None:
        return True
    if plan.status == "published":
        return False
    runs = PlanAgentRun.query.filter_by(work_plan_id=plan.id, kind="weekly").all()
    if any(r.status in ("done", "skipped", "undone") for r in runs):
        return False
    if any(r.status == "running" and not is_stuck(r) for r in runs):
        return False
    failed = sum(1 for r in runs if r.status == "failed" or is_stuck(r))
    return failed < MAX_FAILED_TRIES
