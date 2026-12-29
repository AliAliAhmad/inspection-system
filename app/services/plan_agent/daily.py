"""The daily run: every morning the agent reads yesterday and re-aligns today.

Ali, 2026-12-10: "daily he check and tarck it and allign it". 05:40 Baghdad by
default, after the 05:00 SAP sync. Fixed rules only (the AI head joins later).

For each maintenance job that sat on YESTERDAY, in a published week:

  truth        what the agent does
  -----------  -----------------------------------------------------------
  done         nothing.
  no_report    Ali's choice: treated as NOT done and MOVED to today — the
               same job row, because nobody ever touched it. Counted per
               supervisor in the report, so the gap is seen every morning.
  not_done /   a PERSON answered. His answer stays on its day as the record;
  partly       the remaining hours are carried to today the way a planner's
               carry-over does it (merge into a planned continuation when
               one exists, else a copy with the same crew).
  timer still  left alone and named: a worker's clock is running.
  running

NEVER TOUCHED: a job a person locked or edited by hand (`lock_source` human).
Room on today is made with the app's own `make_room`, which never moves a job
somebody has started; the agent also shields every hand-locked job from it.

Every change is one ledger action, so the run can be undone.
"""

import json
import logging
from datetime import datetime, timedelta

from app.extensions import db
from app.models import (
    WorkPlan,
    WorkPlanAssignment,
    WorkPlanCarryOver,
    WorkPlanDay,
    WorkPlanJob,
    WorkPlanJobTracking,
)
from app.models.plan_agent import PlanAgentRun
from app.services.plan_agent import ledger
from app.services.plan_agent.day_close import (
    DONE,
    NO_REPORT,
    NOT_DONE,
    PARTLY,
    day_truth,
    sap_closed_orders,
)
from app.services.plan_agent.mode import ai_mode_on, read_settings
from app.services.plan_agent.report import clean_ai_text, known_order_numbers
from app.services.plan_agent.weekly import SUNDAY, agent_author_id

logger = logging.getLogger(__name__)

HUMAN_LOCKS = (None, "human")


def _is_hand_locked(job):
    return bool(job.locked) and job.lock_source in HUMAN_LOCKS


def _published_day(date):
    """The published planning week's day for `date` (never a Monday inspection plan)."""
    days = (
        WorkPlanDay.query.join(WorkPlan, WorkPlan.id == WorkPlanDay.work_plan_id)
        .filter(WorkPlanDay.date == date, WorkPlan.status == "published")
        .all()
    )
    return next((d for d in days if d.work_plan.week_start.weekday() == SUNDAY), None)


def _make_room(target_day, job, hours, shield):
    """Free man-hours on the target day's crew wallet. Returns the chain moved."""
    from app.services.day_ripple import _job_wallet_key, make_room
    from app.services.job_durations import MIN_CREW

    key = _job_wallet_key(job)
    if key is None or not hours:
        return []
    crew = max(MIN_CREW, len(job.assignments or []))
    return make_room(
        target_day.work_plan,
        target_day,
        float(hours) * crew,
        job.berth or "both",
        key,
        protect_job_ids=set(shield) | {job.id},
    )


def _move_untouched(run, job, target_day, shield):
    """Nobody reported and nobody worked: the same job simply goes to today."""
    chain = _make_room(target_day, job, job.estimated_hours, shield)
    before = {"day_id": job.work_plan_day_id, "position": job.position}
    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).first()
    if tracking is not None:  # wipe the 19:00 machine guess
        tracking.status = "pending"
        tracking.auto_flagged = False
        tracking.completed_at = None
        tracking.incomplete_reason_category = None
    job.work_plan_day_id = target_day.id
    ledger.record(
        run,
        "move",
        job_id=job.id,
        order=job.sap_order_number,
        reason="Nobody reported on it",
        before=before,
        after={"day_id": target_day.id, "ripple": chain},
    )
    db.session.commit()
    return chain


def _remaining_hours(job, tracking):
    """Ali's chain: the person's stated figure > estimated - actual > the estimate."""
    if tracking.remaining_hours is not None:
        return float(tracking.remaining_hours)
    estimated = float(job.estimated_hours or 0)
    actual = float(tracking.actual_hours or 0)
    if actual > 0 and estimated > actual:
        return round(max(0.5, estimated - actual), 2)
    return estimated or None


def _carry_answered(run, job, target_day, shield, author_id):
    """A person said not done / partly: carry what is left, keep his record."""
    from app.api.work_plans import job_work_state

    tracking = WorkPlanJobTracking.query.filter_by(work_plan_job_id=job.id).first()
    remaining = _remaining_hours(job, tracking)
    count = (tracking.carry_over_count or 0) + 1

    # Merge, never duplicate: a split service already has its other half planned.
    merged = None
    if job.sap_order_number:
        later = (
            WorkPlanJob.query.join(
                WorkPlanDay, WorkPlanJob.work_plan_day_id == WorkPlanDay.id
            )
            .filter(
                WorkPlanJob.sap_order_number == job.sap_order_number,
                WorkPlanJob.id != job.id,
                WorkPlanDay.date >= target_day.date,
            )
            .order_by(WorkPlanDay.date)
            .all()
        )
        merged = next(
            (c for c in later if job_work_state(c) is None and not _is_hand_locked(c)),
            None,
        )

    if merged is None and _already_planned(job, target_day.work_plan, target_day.date):
        return None, []  # the order is on this week's plan already: never a second copy
    if merged is not None:
        old_hours = float(merged.estimated_hours or 0)
        extra = max(0.0, (remaining or 0) - old_hours)
        chain = _make_room(merged.day, merged, extra, shield) if extra else []
        if remaining is not None:
            merged.estimated_hours = remaining
        merged.notes = f"[CARRY-OVER] {merged.notes or ''}".strip()
        new_job, after = (
            merged,
            {
                "new_job_id": merged.id,
                "merged": True,
                "old_hours": old_hours,
                "ripple": chain,
            },
        )
    else:
        new_job = WorkPlanJob(
            work_plan_day_id=target_day.id,
            job_type=job.job_type,
            berth=job.berth,
            priority=job.priority,
            equipment_id=job.equipment_id,
            defect_id=job.defect_id,
            estimated_hours=remaining if remaining is not None else job.estimated_hours,
            inspection_assignment_id=job.inspection_assignment_id,
            cycle_id=job.cycle_id,
            pm_template_id=job.pm_template_id,
            sap_order_number=job.sap_order_number,
            sap_order_type=job.sap_order_type,
            work_center=job.work_center,
            engineer_id=job.engineer_id,
            description=job.description,
            notes=f"[CARRY-OVER] {job.notes or ''}".strip(),
        )
        db.session.add(new_job)
        db.session.flush()
        for mate in WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id).all():
            db.session.add(
                WorkPlanAssignment(
                    work_plan_job_id=new_job.id,
                    user_id=mate.user_id,
                    is_lead=mate.is_lead,
                )
            )
        db.session.flush()
        chain = _make_room(target_day, new_job, new_job.estimated_hours, shield)
        after = {"new_job_id": new_job.id, "merged": False, "ripple": chain}

    new_tracking = WorkPlanJobTracking.query.filter_by(
        work_plan_job_id=new_job.id
    ).first()
    if new_tracking is None:
        new_tracking = WorkPlanJobTracking(
            work_plan_job_id=new_job.id, status="pending"
        )
        db.session.add(new_tracking)
    new_tracking.is_carry_over = True
    new_tracking.original_job_id = job.id
    new_tracking.carry_over_count = count
    record = WorkPlanCarryOver(
        original_job_id=job.id,
        new_job_id=new_job.id,
        reason_category=tracking.incomplete_reason_category or "other",
        reason_details=tracking.incomplete_reason_details,
        hours_spent_original=tracking.actual_hours,
        carried_over_by_id=author_id,
    )
    db.session.add(record)
    db.session.flush()
    after["carry_over_id"] = record.id
    ledger.record(
        run,
        "carry",
        job_id=job.id,
        order=job.sap_order_number,
        reason=f"Not finished: {tracking.incomplete_reason_category or 'other'}",
        before={"remaining_hours": remaining},
        after=after,
    )
    db.session.commit()
    return new_job, chain


def _tell_crews(job_ids, target_day):
    """One notice per man whose job the agent put on today."""
    from app.services.notification_service import NotificationService

    if not job_ids:
        return 0
    people = {
        a.user_id
        for a in WorkPlanAssignment.query.filter(
            WorkPlanAssignment.work_plan_job_id.in_(job_ids)
        ).all()
    }
    day = target_day.date.strftime("%Y-%m-%d")
    for uid in people:
        try:
            NotificationService.create_notification(
                user_id=uid,
                type="work_plan",
                related_type="work_plan",
                related_id=target_day.work_plan_id,
                title="Your plan for today changed",
                message=f"Work that was not finished was moved to {day}. Open your plan.",
                title_ar="تغيّرت خطتك لليوم",
                message_ar=f"تم نقل عمل لم يكتمل إلى {day}. افتح خطتك.",
            )
        except Exception:
            logger.warning(
                "plan agent daily: notice to user %s failed", uid, exc_info=True
            )
    return len(people)


def _team_pool(job):
    """The men of the team that staffs this job (the same rule match Generate
    and `staff_one_job` use), in a fixed order."""
    from app.models import WorkerAssignmentRule
    from app.services.day_budget import _rule_member_ids
    from app.services.work_plan_generator_service import (_determine_team_type, _get_category,
                                                          _normalize_berth)

    berth = _normalize_berth(job.berth) or "both"
    team_type = _determine_team_type(job)
    machine = job.equipment
    category = _get_category(machine.equipment_type) if machine and machine.equipment_type else "all"
    rules = WorkerAssignmentRule.query.filter_by(is_active=True).all()
    match = ([r for r in rules if (r.berth, r.team_type, r.equipment_category) == (berth, team_type, category)]
             or [r for r in rules if (r.berth, r.team_type, r.equipment_category) == (berth, team_type, "all")])
    pool = set()
    for rule in match:
        pool |= _rule_member_ids(rule)
    return sorted(pool)


def swap_away_men(run, target_day, shield):
    """A man planned on today's job who is off, on leave or on nights today is
    taken off; a free man of the same team takes his place (and his lead role).
    No free man -> he is still taken off and the job is named for a person.

    Never touches a job somebody has started or a person's lock. Returns
    (swapped, left_short) as lists of plain dicts for the report.
    """
    from app.models import User
    from app.services.crew_change import apply_change, job_has_started, notify_crew_moved
    from app.services.day_budget import unavailable_by_date
    from app.utils.home_berth import home_berth_allows

    plan = target_day.work_plan
    away = set(unavailable_by_date(plan.week_start, plan.week_end).get(target_day.date, set()))
    busy = {a.user_id for j in target_day.jobs for a in j.assignments}
    swapped, short = [], []
    for job in sorted(target_day.jobs, key=lambda j: j.id):
        if job.job_type == "inspection" or job.id in shield and _is_hand_locked(job):
            continue
        gone = [a for a in job.assignments if a.user_id in away]
        if not gone or job_has_started(job):
            continue
        label = (job.equipment.name if job.equipment else None) or job.sap_order_number or f"#{job.id}"
        for row in gone:
            removed, was_lead = row.user_id, bool(row.is_lead)
            spec = getattr(db.session.get(User, removed), "specialization", None)
            pool = [db.session.get(User, uid) for uid in _team_pool(job)]
            free = [u for u in pool if u is not None and u.is_active and u.id not in away
                    and u.id not in busy and home_berth_allows(u, job.berth)]
            free.sort(key=lambda u: (u.specialization != spec, u.id))
            added = free[0].id if free else None
            apply_change(job, remove_user_id=removed, add_user_id=added)
            db.session.flush()
            if added:
                busy.add(added)
            ledger.record(run, "swap", job_id=job.id, order=job.sap_order_number,
                          reason="Off, on leave or on nights today",
                          before={"user_id": removed, "is_lead": was_lead},
                          after={"user_id": added})
            db.session.commit()
            notify_crew_moved(job, added_id=added, removed_id=removed)
            names = {u.id: u.full_name for u in pool if u is not None}
            gone_name = getattr(db.session.get(User, removed), "full_name", str(removed))
            if added:
                swapped.append({"job": label, "out": gone_name, "in": names.get(added, str(added))})
            else:
                short.append({"job": label, "out": gone_name})
    return swapped, short


def _already_planned(job, target_plan, from_date):
    """True when today's week already holds this order (or defect) on another
    job from today on — e.g. Friday's weekly run collected it as last week's
    unfinished work. Moving it as well would put one order on two jobs."""
    if target_plan is None:
        return False
    for day in target_plan.days:
        if day.date < from_date:
            continue
        for other in day.jobs:
            if other.id == job.id:
                continue
            if job.sap_order_number and other.sap_order_number == job.sap_order_number:
                return True
            if job.defect_id and other.defect_id == job.defect_id:
                return True
    return False


def _tell_rippled(chain, crews_before, target_plan):
    """Tell the crew of every job make_room slid to a later day or back to the pool."""
    from app.services.notification_service import NotificationService

    told = set()
    for step in chain or []:
        dropped = step.get("to") == "box"
        when = step.get("to")
        for uid in crews_before.get(step.get("job_id"), []):
            if uid in told:
                continue
            told.add(uid)
            try:
                NotificationService.create_notification(
                    user_id=uid, type="work_plan", related_type="work_plan",
                    related_id=target_plan.id if target_plan else None,
                    title="Your plan changed",
                    message=("A job of yours was taken off this week's plan to make room."
                             if dropped else f"A job of yours moved to {when} to make room."),
                    title_ar="تغيّرت خطتك",
                    message_ar=("أُزيل عمل من أعمالك من خطة هذا الأسبوع لإفساح المجال."
                                if dropped else f"نُقل عمل من أعمالك إلى {when} لإفساح المجال."))
            except Exception:
                logger.warning("plan agent daily: notice to user %s failed", uid, exc_info=True)
    return len(told)


def daily_report(for_date, facts, allowed=(), ai_words=True):
    """(english, arabic). Pure. `ai_words=False` leaves out the AI's own reasons
    (the Telegram copy — Ali: the AI's words stay in the app)."""
    day = for_date.strftime("%d %b %Y")
    en = [f"AI planner — morning check for {day}"]
    ar = [f"المخطِّط الآلي — فحص الصباح ليوم {day}"]
    if facts["no_report"] and facts["no_report"] >= max(1, facts["looked_at"] // 2):
        en.append(
            f"NOBODY REPORTED on {facts['no_report']} of yesterday's {facts['looked_at']} jobs. "
            "They were moved to today and pushed later work out. Close the day to stop this."
        )
        ar.append(
            f"لم يُبلِّغ أحد عن {facts['no_report']} من {facts['looked_at']} عملاً أمس. "
            "نُقلت إلى اليوم ودفعت أعمالاً لاحقة. أغلِق اليوم لإيقاف ذلك."
        )
    en.append(
        f"Yesterday: {facts['done']} done, {facts['carried']} not finished (carried to today), "
        f"{facts['no_report']} with no report (moved to today)."
    )
    ar.append(
        f"أمس: {facts['done']} تم، {facts['carried']} لم يكتمل (رُحِّل إلى اليوم)، "
        f"{facts['no_report']} بلا تقرير (نُقل إلى اليوم)."
    )
    for name, count in sorted(
        facts["no_report_by_supervisor"].items(), key=lambda kv: -kv[1]
    ):
        en.append(f"  No report — {name}: {count} jobs")
        ar.append(f"  بلا تقرير — {name}: {count} أعمال")
    if facts["pushed"]:
        en.append(
            f"To make room, {facts['pushed']} other jobs slid to a later day or back to the pool."
        )
        ar.append(
            f"لإفساح المجال، انزلق {facts['pushed']} عملاً آخر إلى يوم لاحق أو إلى قائمة الانتظار."
        )
    if facts["running"]:
        en.append(
            f"{facts['running']} jobs still have a worker's timer running — left alone."
        )
        ar.append(
            f"{facts['running']} أعمال ما زال مؤقّت العامل يعمل عليها — تُركت كما هي."
        )
    if facts["locked"]:
        en.append(
            f"{facts['locked']} unfinished jobs were set by hand, so I did not move them."
        )
        ar.append(f"{facts['locked']} أعمال غير مكتملة وُضعت يدوياً فلم أنقلها.")
    for swap in facts.get("swapped") or []:
        en.append(f"{swap['job']}: {swap['out']} is away today — {swap['in']} takes his place.")
        ar.append(f"{swap['job']}: {swap['out']} غائب اليوم — {swap['in']} يأخذ مكانه.")
    for gap in facts.get("left_short") or []:
        en.append(f"{gap['job']}: {gap['out']} is away today and NO free man of the team was found "
                  "— add someone.")
        ar.append(f"{gap['job']}: {gap['out']} غائب اليوم ولم يوجد رجل متاح من الفريق — أضف أحداً.")
    from app.services.plan_agent.defects import report_lines

    defect_en, defect_ar = report_lines(facts.get("defects") or {})
    en.extend(defect_en)
    ar.extend(defect_ar)
    head = facts.get("head") or {}
    for change in head.get("changes") or []:
        if ai_words:
            why = clean_ai_text(change["reason"], 300, allowed)
            why_en, why_ar = f" — the AI says: {why}", f" — يقول الذكاء الاصطناعي: {why}"
        else:
            why_en, why_ar = " — the reason is in the app.", " — السبب في التطبيق."
        if change["kind"] == "move":
            en.append(f"AI moved job #{change['job_id']} to {change['date']}{why_en}")
            ar.append(f"نقل الذكاء الاصطناعي العمل #{change['job_id']} إلى {change['date']}{why_ar}")
        else:
            crew_en = "" if change.get("crew") else " — NO CREW could be found, add men"
            en.append(f"AI planned order {change['order']} on {change['date']}{crew_en}{why_en}")
            crew_ar = "" if change.get("crew") else " — لم يوجد فريق، أضف رجالاً"
            ar.append(f"خطّط الذكاء الاصطناعي الأمر {change['order']} يوم {change['date']}{crew_ar}{why_ar}")
    if head.get("used") and head.get("provider"):
        from app.services.plan_agent.brain import LABELS

        who = LABELS.get(head["provider"], "")
        if who:
            en.append(f"The AI this morning: {who}.")
            ar.append(f"الذكاء الاصطناعي هذا الصباح: {who}.")
        for miss in head.get("skipped") or []:
            name = LABELS.get(miss.get("provider"), "")
            if name and who:
                en.append(f"{name} failed ({miss.get('error')}); {who} did the work. Check its key or model.")
                ar.append(f"فشل {name} ({miss.get('error')})؛ قام {who} بالعمل. افحص مفتاحه أو نموذجه.")
    if head.get("used") and head.get("why_off"):
        en.append(f"The AI stopped early ({head['why_off']}); the changes above stand and can be undone.")
        ar.append(f"توقف الذكاء الاصطناعي مبكراً ({head['why_off']})؛ التغييرات أعلاه باقية ويمكن التراجع عنها.")
    if facts.get("sent_to_pool"):
        en.append(f"{facts['sent_to_pool']} of those went back to the POOL (no day had room) — "
                  "their crews were told.")
        ar.append(f"{facts['sent_to_pool']} منها عادت إلى قائمة الانتظار (لم يتسع لها يوم) — "
                  "وأُبلغت فرقها.")
    if facts.get("already_planned"):
        en.append(f"{facts['already_planned']} unfinished jobs are already on this week's plan, "
                  "so they were not moved twice.")
        ar.append(f"{facts['already_planned']} أعمال غير مكتملة موجودة أصلاً في خطة هذا الأسبوع، "
                  "فلم تُنقل مرتين.")
    if facts.get("no_target"):
        en.append("Today has no published plan, so nothing could be moved.")
        ar.append("لا توجد خطة منشورة لليوم، فلم يُنقل شيء.")
    return "\n".join(en), "\n".join(ar)


def run_daily(today=None, triggered_by_id=None):
    """Read yesterday, re-align today. Never raises: a failure is a failed run."""
    from app.utils.decorators import planning_today

    today = today or planning_today()
    yesterday = today - timedelta(days=1)
    source_day, target_day = _published_day(yesterday), _published_day(today)
    plan_id = (
        (target_day or source_day).work_plan_id if (target_day or source_day) else None
    )
    run = ledger.start_run("daily", plan_id=plan_id, triggered_by_id=triggered_by_id)
    run.summary = json.dumps({"for_date": today.isoformat()})
    db.session.commit()
    run_id = run.id
    facts = {
        "for_date": today.isoformat(),
        "looked_at": 0,
        "done": 0,
        "carried": 0,
        "no_report": 0,
        "running": 0,
        "locked": 0,
        "pushed": 0,
        "told": 0,
        "no_report_by_supervisor": {},
        "no_target": False,
        "already_planned": 0,
        "sent_to_pool": 0,
    }
    try:
        if source_day is None:
            return ledger.finish(
                run,
                "skipped",
                summary={**facts, "skipped": "no_published_yesterday"},
                report_en="Nothing to check: yesterday had no published plan.",
                report_ar="لا شيء للفحص: لم تكن لأمس خطة منشورة.",
            )
        author_id = agent_author_id()
        jobs = [j for j in source_day.jobs if j.job_type != "inspection"]
        closed = sap_closed_orders(j.sap_order_number for j in jobs)
        target_plan = target_day.work_plan if target_day else None
        # make_room never pushes a LOCKED job — a person's, a ⭐ must-do, or one
        # the agent pinned. Only unlocked, untouched work may slide.
        shield = {j.id for d in (target_plan.days if target_plan else []) for j in d.jobs
                  if j.locked}
        # Who is on each job of today's week BEFORE anything slides: a job pushed
        # back to the pool is deleted, and its crew must still be told.
        crews_before = {j.id: [a.user_id for a in j.assignments]
                        for d in (target_plan.days if target_plan else []) for j in d.jobs}
        placed, rippled = [], []
        note_en = note_ar = ""
        for job in sorted(jobs, key=lambda j: j.id):
            facts["looked_at"] += 1
            truth = day_truth(job, closed)
            if truth["truth"] == DONE:
                facts["done"] += 1
                continue
            if truth["reason"] == "still_running":
                facts["running"] += 1
                continue
            if WorkPlanCarryOver.query.filter_by(original_job_id=job.id).first():
                facts["carried"] += 1  # a planner already carried it
                continue
            if _is_hand_locked(job):
                facts["locked"] += 1
                continue
            if target_day is None:
                facts["no_target"] = True
                continue
            if truth["truth"] == NO_REPORT:
                if _already_planned(job, target_plan, target_day.date):
                    facts["already_planned"] += 1
                    continue
                name = job.engineer.full_name if job.engineer else "no supervisor"
                facts["no_report_by_supervisor"][name] = (
                    facts["no_report_by_supervisor"].get(name, 0) + 1
                )
                facts["no_report"] += 1
                chain = _move_untouched(run, job, target_day, shield)
                placed.append(job.id)
            elif truth["truth"] in (NOT_DONE, PARTLY):
                new_job, chain = _carry_answered(
                    run, job, target_day, shield, author_id
                )
                if new_job is None:  # already planned this week, nothing to merge into
                    facts["already_planned"] += 1
                    continue
                facts["carried"] += 1
                placed.append(new_job.id)
            else:
                continue
            facts["pushed"] += len(chain)
            rippled.extend(chain)

        if target_day is not None:
            facts["swapped"], facts["left_short"] = swap_away_men(run, target_day, shield)
            # Step 5b (Ali, 2026-12-28): new critical / high inspection defects go in now.
            from app.services.plan_agent.defects import place_new_defects

            facts["defects"] = place_new_defects(run, target_plan, today)
            run = db.session.get(PlanAgentRun, run_id)
            # The AI head looks at the rest of the week (never raises; no key = nothing).
            from app.services.plan_agent.head_daily import advise_day

            advice = advise_day(run, target_plan, today)
            facts["head"] = {"used": advice["used"], "why_off": advice["why_off"],
                             "changes": advice["changes"], "tokens": advice["tokens"],
                             "provider": advice.get("provider"), "model": advice.get("model"),
                             "skipped": advice.get("skipped") or []}
            note_en, note_ar = advice["note_en"], advice["note_ar"]
            run = db.session.get(PlanAgentRun, run_id)
            run.head_used = advice["used"]
            db.session.commit()
            facts["told"] = _tell_crews(placed, target_day)
            facts["told"] += _tell_rippled(rippled, crews_before, target_plan)
            facts["sent_to_pool"] = sum(1 for step in rippled if step.get("to") == "box")
        allowed = known_order_numbers(target_plan) if target_day is not None else set()
        report_en, report_ar = daily_report(today, facts, allowed)
        phone_en, phone_ar = daily_report(today, facts, ai_words=False)
        note_en = clean_ai_text(note_en, 1500, allowed)
        note_ar = clean_ai_text(note_ar, 1500, allowed)
        if target_day is not None and note_en:
            report_en += "\n\nPlanner's note (written by the AI, not checked by a person):\n" + note_en
        if target_day is not None and note_ar:
            report_ar += "\n\nملاحظة المخطِّط (كتبها الذكاء الاصطناعي ولم يراجعها شخص):\n" + note_ar
        run = db.session.get(PlanAgentRun, run_id)
        ledger.finish(
            run, "done", report_en=report_en, report_ar=report_ar, summary=facts
        )
        new_defects = facts.get("defects") or {}
        if (placed or facts["no_target"] or facts.get("swapped") or facts.get("left_short")
                or (facts.get("head") or {}).get("changes")
                or new_defects.get("placed") or new_defects.get("no_room")):
            from app.services.plan_agent.report import send_to_planners

            send_to_planners(
                "AI planner: morning check",
                report_en,
                "المخطِّط الآلي: فحص الصباح",
                report_ar,
                plan_id=plan_id,
                telegram_en=phone_en,
                telegram_ar=phone_ar,
            )
        logger.info("plan agent daily run %s done: %s", run_id, facts)
        return run
    except Exception as error:
        logger.exception("plan agent daily run %s failed", run_id)
        db.session.rollback()
        run = db.session.get(PlanAgentRun, run_id)
        undone, undo_ok = {}, True
        try:
            undone = ledger.undo_run(run)
        except Exception:
            logger.exception("plan agent daily: undo after failure also failed")
            db.session.rollback()
            run = db.session.get(PlanAgentRun, run_id)
            undo_ok = False
        stuck_en, stuck_ar = "", ""
        if not undo_ok:
            stuck_en = " Putting things back ALSO failed — check today's plan by hand."
            stuck_ar = " وفشلت أيضاً إعادة الأمور — راجع خطة اليوم يدوياً."
        elif undone.get("back_in_pool"):
            stuck_en = (f" {undone['back_in_pool']} jobs it had pushed back to the pool stay "
                        "there — plan them again by hand.")
            stuck_ar = (f" {undone['back_in_pool']} أعمال دفعها إلى قائمة الانتظار بقيت هناك — "
                        "خطِّطها يدوياً من جديد.")
        return ledger.finish(
            run,
            "failed",
            summary={**facts, "error": type(error).__name__, "undo": undone},
            report_en=f"The morning check failed ({type(error).__name__}). "
            "What it could put back was put back." + stuck_en,
            report_ar="فشل فحص الصباح. أُعيد ما أمكن إعادته." + stuck_ar,
        )


def daily_due(now):
    """True when the timer should run the morning check now (Baghdad wall time):
    from the configured time on, once per day, AI mode only."""
    if not ai_mode_on():
        return False
    settings = read_settings()
    start = datetime.combine(now.date(), datetime.min.time()) + timedelta(
        hours=settings.daily_hour, minutes=settings.daily_minute
    )
    if now < start:
        return False
    marker = f'"for_date": "{now.date().isoformat()}"'
    already = PlanAgentRun.query.filter(
        PlanAgentRun.kind == "daily", PlanAgentRun.summary.like(f"%{marker}%")
    ).all()
    from app.services.plan_agent.weekly import MAX_FAILED_TRIES, is_stuck

    if any(r.status in ("done", "skipped", "undone") for r in already):
        return False
    if any(r.status == "running" and not is_stuck(r) for r in already):
        return False
    return (
        sum(1 for r in already if r.status == "failed" or is_stuck(r))
        < MAX_FAILED_TRIES
    )
