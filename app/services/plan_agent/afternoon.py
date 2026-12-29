"""The afternoon run: tomorrow's inspections (AI planner step 5b, 2026-12-28).

Inspection lists for TOMORROW are made at 13:00. From AFTERNOON_HOUR:MINUTE on,
once per day, in AI mode only, the agent:
  1. moves later work of tomorrow's inspected machines onto tomorrow, when the
     week is published (`one_visit.join_inspections`);
  2. names inspectors on tomorrow's still-unassigned rows
     (`inspectors.fill_lists`).

"Due" is a STATE, not a clock: tomorrow's lists exist and no finished run for
tomorrow exists yet — so a late or doubled timer does nothing twice. Every
change is in the ledger; a failure undoes what it did.
"""

import json
import logging
from datetime import datetime, timedelta

from app.extensions import db
from app.models import InspectionList
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent import ledger
from app.services.plan_agent.mode import ai_mode_on

logger = logging.getLogger(__name__)

AFTERNOON_HOUR, AFTERNOON_MINUTE = 13, 15  # the lists are made at 13:00 Baghdad


def _report(tomorrow, visit, staff):
    from app.services.plan_agent import inspectors, one_visit

    day = tomorrow.strftime("%d %b %Y")
    en = [f"AI planner — tomorrow's inspections ({day})"]
    ar = [f"المخطِّط الآلي — فحوص الغد ({day})"]
    for lines_en, lines_ar in (
        one_visit.report_lines(visit),
        inspectors.report_lines(staff),
    ):
        en.extend(lines_en)
        ar.extend(lines_ar)
    if len(en) == 1:
        en.append(
            "Nothing to change: the lists are assigned and no job could join an inspection."
        )
        ar.append("لا شيء للتغيير: القوائم مكلَّفة ولا عمل يمكن ضمّه إلى فحص.")
    return "\n".join(en), "\n".join(ar)


def _planning_week(date):
    """The exact-Sunday planning week holding `date`, any status (never a
    background Monday inspection plan)."""
    from app.models import WorkPlan

    plans = WorkPlan.query.filter(WorkPlan.week_start <= date, WorkPlan.week_end >= date).all()
    return next((p for p in plans if p.week_start.weekday() == 6), None)


def run_afternoon(today=None, triggered_by_id=None):
    """Align tomorrow with its inspections. Never raises: a failure is a failed run."""
    from app.services.plan_agent.daily import _published_day
    from app.services.plan_agent.inspectors import fill_lists
    from app.services.plan_agent.one_visit import join_inspections
    from app.services.plan_agent.weekly import agent_author_id
    from app.utils.decorators import planning_today

    tomorrow = (today or planning_today()) + timedelta(days=1)
    day = _published_day(tomorrow)
    # The run hangs on tomorrow's planning week (exact Sunday, draft or published)
    # so it shows in the board's run list and can be undone there. No such week:
    # nothing is assigned — an assignment nobody can undo is not made.
    week = _planning_week(tomorrow)
    run = ledger.start_run(
        "afternoon",
        plan_id=week.id if week else None,
        triggered_by_id=triggered_by_id,
    )
    run.summary = json.dumps({"for_date": tomorrow.isoformat()})
    db.session.commit()
    run_id = run.id
    visit, staff = {}, {}
    try:
        if week is None:
            return ledger.finish(
                run, "skipped",
                summary={"for_date": tomorrow.isoformat(), "skipped": "no_planning_week"},
                report_en="Nothing done: tomorrow is in no planning week yet.",
                report_ar="لم يُفعل شيء: الغد ليس في أي أسبوع تخطيط بعد.",
            )
        if day is not None:
            visit = join_inspections(run, day)
        staff = fill_lists(run, tomorrow, agent_author_id())
        report_en, report_ar = _report(tomorrow, visit, staff)
        run = db.session.get(PlanAgentRun, run_id)
        facts = {
            "for_date": tomorrow.isoformat(),
            "one_visit": visit,
            "inspectors": staff,
            "no_published_week": day is None,
        }
        # A run that changed nothing is "skipped", so it never blocks the Undo of
        # the morning or weekly run beneath it (only the newest DONE run may be undone).
        changed = bool(visit.get("moved") or staff.get("assigned"))
        ledger.finish(
            run, "done" if changed else "skipped",
            report_en=report_en, report_ar=report_ar, summary=facts,
        )
        if visit.get("moved") or staff.get("assigned") or staff.get("no_one_free"):
            from app.services.plan_agent.report import send_to_planners

            send_to_planners(
                "AI planner: tomorrow's inspections",
                report_en,
                "المخطِّط الآلي: فحوص الغد",
                report_ar,
                plan_id=run.work_plan_id,
            )
        logger.info("plan agent afternoon run %s done: %s", run_id, facts)
        return run
    except Exception as error:
        logger.exception("plan agent afternoon run %s failed", run_id)
        db.session.rollback()
        run = db.session.get(PlanAgentRun, run_id)
        try:
            ledger.undo_run(run)
        except Exception:
            logger.exception("plan agent afternoon: undo after failure also failed")
            db.session.rollback()
            run = db.session.get(PlanAgentRun, run_id)
        return ledger.finish(
            run,
            "failed",
            summary={"for_date": tomorrow.isoformat(), "error": type(error).__name__},
            report_en=f"Tomorrow's inspection check failed ({type(error).__name__}). "
            "What it could put back was put back.",
            report_ar="فشل فحص قوائم الغد. أُعيد ما أمكن إعادته.",
        )


def afternoon_due(now):
    """True when the timer should run now (Baghdad wall time): AI mode, from
    13:15, tomorrow's lists exist, and no run for tomorrow has finished."""
    from app.services.plan_agent.weekly import MAX_FAILED_TRIES, is_stuck

    if not ai_mode_on():
        return False
    start = datetime.combine(now.date(), datetime.min.time()) + timedelta(
        hours=AFTERNOON_HOUR, minutes=AFTERNOON_MINUTE
    )
    if now < start:
        return False
    tomorrow = now.date() + timedelta(days=1)
    if InspectionList.query.filter_by(target_date=tomorrow).first() is None:
        return False
    marker = f'"for_date": "{tomorrow.isoformat()}"'
    already = PlanAgentRun.query.filter(
        PlanAgentRun.kind == "afternoon", PlanAgentRun.summary.like(f"%{marker}%")
    ).all()
    if any(r.status in ("done", "skipped", "undone") for r in already):
        return False
    if any(r.status == "running" and not is_stuck(r) for r in already):
        return False
    return (
        sum(1 for r in already if r.status == "failed" or is_stuck(r))
        < MAX_FAILED_TRIES
    )
