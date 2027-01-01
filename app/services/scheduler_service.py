"""
Background scheduled tasks using APScheduler.
Handles: daily list generation, backlog detection, stalled jobs,
expired leaves, QE SLA monitoring.
"""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
import atexit
import logging

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def init_scheduler(app):
    """Initialize and start the background scheduler."""

    def run_with_context(fn=None, *, window_seconds=None):
        """Run a job inside the app context, and only in ONE worker.

        `window_seconds` must be SHORTER than the job's own interval. The claim
        refuses a second run inside the window, and the default is an hour: a
        */5 job left on the default ran once an HOUR (found 2026-11-30 — the
        delivery check, so new orders reached the pool up to an hour late).
        Use @run_with_context(window_seconds=...) for anything more frequent.

        init_scheduler is called from create_app, and production runs
        GUNICORN_WORKERS=2 — so without the claim every cron trigger fires in
        both workers. The older jobs mostly tolerated that because they are
        idempotent; the Telegram pushes are not, and a doubled message is the
        nag failure the bot exists to avoid.

        The claim fails OPEN: if it cannot be recorded the job runs, because
        running twice is today's behaviour and silently running never is worse.
        """
        if fn is None:
            return lambda f: run_with_context(f, window_seconds=window_seconds)

        def wrapper():
            with app.app_context():
                from app.services.run_once import claim
                window = {'window_seconds': window_seconds} if window_seconds else {}
                if not claim(app, fn.__name__, **window):
                    logger.debug('Scheduled task %s already claimed by another worker',
                                 fn.__name__)
                    return
                try:
                    fn()
                except Exception as e:
                    logger.error(f"Scheduled task {fn.__name__} failed: {e}")
        return wrapper

    # 1. Generate daily inspection lists at 1:00 PM
    @run_with_context
    def generate_daily_lists():
        from app.services.inspection_list_service import InspectionListService
        from datetime import date, timedelta
        logger.info("Running: generate_daily_lists")

        tomorrow = date.today() + timedelta(days=1)
        for shift in ['day', 'night']:
            try:
                il = InspectionListService.generate_daily_list(tomorrow, shift)
                logger.info(f"Generated {il.total_assets} assignments for {tomorrow} {shift}")
            except Exception as e:
                logger.warning(f"List generation for {tomorrow} {shift}: {e}")

    # 2. Check for backlog (assignments past 30-hour deadline)
    @run_with_context
    def check_backlog():
        from app.services.inspection_list_service import InspectionListService
        logger.info("Running: check_backlog")
        overdue = InspectionListService.check_backlog()
        if overdue:
            logger.warning(f"Found {len(overdue)} overdue assignments")

    # 3. Detect stalled jobs (paused 3+ days) and notify
    @run_with_context
    def detect_stalled_jobs():
        from app.services.takeover_service import TakeoverService
        from app.services.notification_service import NotificationService
        from app.models import User
        logger.info("Running: detect_stalled_jobs")

        stalled = TakeoverService.get_stalled_jobs()
        if stalled:
            # Notify all same-role users
            users = User.query.filter_by(is_active=True, is_on_leave=False).all()
            for job_info in stalled:
                for u in users:
                    if u.has_role('specialist') and job_info['job_type'] == 'specialist':
                        NotificationService.create_notification(
                            user_id=u.id,
                            type='stalled_job_available',
                            title='Stalled Job Available for Takeover',
                            message=f'{job_info["job_type"]} job #{job_info["job_id"]} is available for takeover',
                            related_type='job_takeover',
                            related_id=job_info['job_id'],
                            priority='warning'
                        )
            logger.info(f"Found {len(stalled)} stalled jobs, notifications sent")

    # 4. End expired leaves
    @run_with_context
    def check_expired_leaves():
        from app.services.leave_service import LeaveService
        logger.info("Running: check_expired_leaves")
        expired = LeaveService.check_expired_leaves()
        if expired:
            logger.info(f"Ended {len(expired)} expired leaves")

    # 5. Activate leaves that start today
    @run_with_context
    def activate_starting_leaves():
        from app.models import Leave, User
        from app.extensions import db
        from datetime import date
        logger.info("Running: activate_starting_leaves")

        today = date.today()
        starting = Leave.query.filter(
            Leave.status == 'approved',
            Leave.date_from == today
        ).all()
        for leave in starting:
            user = db.session.get(User, leave.user_id)
            if user and not user.is_on_leave:
                user.is_on_leave = True
                logger.info(f"Activated leave for {user.full_name}")
        db.session.commit()

    # 6. Monitor QE SLA deadlines
    @run_with_context
    def monitor_qe_sla():
        from app.services.quality_service import QualityService
        from app.services.notification_service import NotificationService
        logger.info("Running: monitor_qe_sla")

        overdue = QualityService.get_overdue_reviews()
        for review in overdue:
            NotificationService.create_notification(
                user_id=review.qe_id,
                type='sla_warning',
                title='SLA Deadline Exceeded',
                message=f'Quality review #{review.id} has passed its SLA deadline',
                related_type='quality_review',
                related_id=review.id,
                priority='urgent'
            )
        if overdue:
            logger.warning(f"Found {len(overdue)} overdue QE reviews")

    # 7. Auto-flag work plan jobs at end of day shift (7 PM)
    @run_with_context
    def auto_flag_day_shift():
        from app.api.work_plan_tracking import _auto_flag_jobs
        from datetime import date
        logger.info("Running: auto_flag_day_shift")
        flagged = _auto_flag_jobs(date.today(), 'day')
        if flagged:
            logger.info(f"Auto-flagged {flagged} day shift jobs")

    # 8. Auto-flag work plan jobs at end of night shift (7 AM)
    @run_with_context
    def auto_flag_night_shift():
        from app.api.work_plan_tracking import _auto_flag_jobs
        from datetime import date, timedelta
        logger.info("Running: auto_flag_night_shift")
        # Night shift date is the previous day (started 7 PM yesterday)
        flagged = _auto_flag_jobs(date.today() - timedelta(days=1), 'night')
        if flagged:
            logger.info(f"Auto-flagged {flagged} night shift jobs")

    # 9. Send daily review reminders (hourly check)
    @run_with_context
    def send_review_reminders():
        from app.extensions import db
        from app.models.work_plan_daily_review import WorkPlanDailyReview
        from app.services.notification_service import NotificationService
        from datetime import date, datetime, timedelta
        logger.info("Running: send_review_reminders")

        now = datetime.utcnow()
        hour = now.hour
        today = date.today()

        # Day shift review window: 5 PM (17:00) - 1 AM (01:00)
        # Night shift review window: 3 AM (03:00) - 6 AM (06:00)
        if 17 <= hour or hour < 1:
            # Check day shift reviews
            reviews = WorkPlanDailyReview.query.filter_by(
                date=today, shift_type='day'
            ).filter(WorkPlanDailyReview.status != 'submitted').all()
            for review in reviews:
                review.reminders_sent = (review.reminders_sent or 0) + 1
                review.last_reminder_at = now
                NotificationService.create_notification(
                    user_id=review.engineer_id,
                    type='review_reminder',
                    title='Daily Review Reminder',
                    message=f'Your day shift review for {today.isoformat()} is still pending. Please complete it.',
                    related_type='work_plan_daily_review',
                    related_id=review.id,
                    priority='critical' if review.reminders_sent > 2 else 'urgent'
                )
            db.session.commit()

        if 3 <= hour < 6:
            # Check night shift reviews
            yesterday = today - timedelta(days=1)
            reviews = WorkPlanDailyReview.query.filter_by(
                date=yesterday, shift_type='night'
            ).filter(WorkPlanDailyReview.status != 'submitted').all()
            for review in reviews:
                review.reminders_sent = (review.reminders_sent or 0) + 1
                review.last_reminder_at = now
                NotificationService.create_notification(
                    user_id=review.engineer_id,
                    type='review_reminder',
                    title='Night Shift Review Reminder',
                    message=f'Your night shift review for {yesterday.isoformat()} is still pending.',
                    related_type='work_plan_daily_review',
                    related_id=review.id,
                    priority='critical' if review.reminders_sent > 2 else 'urgent'
                )
            db.session.commit()

    # 10. Compute daily performance at midnight
    @run_with_context
    def compute_daily_performance():
        from app.api.work_plan_tracking import _compute_daily_performance
        from datetime import date, timedelta
        logger.info("Running: compute_daily_performance")
        yesterday = date.today() - timedelta(days=1)
        computed = _compute_daily_performance(yesterday)
        logger.info(f"Computed performance for {computed} workers")

    # 11. Send morning job notifications (7 AM)
    @run_with_context
    def send_morning_notifications():
        from app.extensions import db
        from app.models import WorkPlanAssignment, WorkPlanJob, WorkPlanDay
        from app.models.work_plan_job_tracking import WorkPlanJobTracking
        from app.models.work_plan_performance import WorkPlanPerformance
        from app.services.notification_service import NotificationService
        from datetime import date, timedelta
        logger.info("Running: send_morning_notifications")

        today = date.today()
        yesterday = today - timedelta(days=1)

        # Get all users with assignments today
        assignments = db.session.query(
            WorkPlanAssignment.user_id
        ).join(
            WorkPlanJob, WorkPlanAssignment.work_plan_job_id == WorkPlanJob.id
        ).join(
            WorkPlanDay, WorkPlanJob.work_plan_day_id == WorkPlanDay.id
        ).filter(
            WorkPlanDay.date == today
        ).distinct().all()

        for (user_id,) in assignments:
            # Count today's jobs
            today_count = db.session.query(WorkPlanAssignment).join(
                WorkPlanJob, WorkPlanAssignment.work_plan_job_id == WorkPlanJob.id
            ).join(
                WorkPlanDay, WorkPlanJob.work_plan_day_id == WorkPlanDay.id
            ).filter(
                WorkPlanAssignment.user_id == user_id,
                WorkPlanDay.date == today
            ).count()

            # Count carry-overs
            carry_over_count = db.session.query(WorkPlanJobTracking).join(
                WorkPlanJob, WorkPlanJobTracking.work_plan_job_id == WorkPlanJob.id
            ).join(
                WorkPlanDay, WorkPlanJob.work_plan_day_id == WorkPlanDay.id
            ).filter(
                WorkPlanDay.date == today,
                WorkPlanJobTracking.is_carry_over == True
            ).count()

            # Yesterday's stats
            yesterday_perf = WorkPlanPerformance.query.filter_by(
                user_id=user_id,
                period_type='daily',
                period_start=yesterday
            ).first()

            msg = f"Today: {today_count} jobs assigned"
            if carry_over_count:
                msg += f" ({carry_over_count} carry-over)"
            if yesterday_perf:
                msg += f". Yesterday: {yesterday_perf.completion_rate}% completion"

            NotificationService.create_notification(
                user_id=user_id,
                type='morning_briefing',
                title='Good Morning - Daily Briefing',
                message=msg,
                priority='info'
            )

        logger.info(f"Sent morning notifications to {len(assignments)} workers")

    # 12. Red zone alert - check jobs exceeding 80% estimated time
    @run_with_context
    def check_red_zone():
        from app.extensions import db
        from app.models import WorkPlanJob, WorkPlanDay, WorkPlan
        from app.models.work_plan_job_tracking import WorkPlanJobTracking
        from app.services.notification_service import NotificationService
        from datetime import date, datetime
        logger.info("Running: check_red_zone")

        today = date.today()
        now = datetime.utcnow()

        # Get all in-progress jobs
        in_progress = db.session.query(WorkPlanJobTracking).join(
            WorkPlanJob, WorkPlanJobTracking.work_plan_job_id == WorkPlanJob.id
        ).join(
            WorkPlanDay, WorkPlanJob.work_plan_day_id == WorkPlanDay.id
        ).filter(
            WorkPlanDay.date == today,
            WorkPlanJobTracking.status == 'in_progress'
        ).all()

        for tracking in in_progress:
            job = tracking.work_plan_job
            if not job.estimated_hours or not tracking.started_at:
                continue

            elapsed_seconds = (now - tracking.started_at).total_seconds()
            paused_seconds = (tracking.total_paused_minutes or 0) * 60
            working_seconds = elapsed_seconds - paused_seconds
            working_hours = working_seconds / 3600

            threshold = float(job.estimated_hours) * 0.8
            if working_hours >= threshold:
                # Already sent alert? Check logs
                from app.models.work_plan_job_log import WorkPlanJobLog
                # Compared here, not in SQL: event_data is a plain JSON column and
                # Postgres has no "contains" for it (crashed until 2027-01-01).
                already_alerted = any(
                    (log.event_data or {}).get('type') == 'red_zone'
                    for log in WorkPlanJobLog.query.filter_by(
                        work_plan_job_id=job.id,
                        event_type='auto_flagged'
                    )
                )

                if not already_alerted:
                    day = db.session.get(WorkPlanDay, job.work_plan_day_id)
                    plan = db.session.get(WorkPlan, day.work_plan_id) if day else None

                    if plan and plan.created_by_id:
                        machine = job.equipment.name if job.equipment else None
                        NotificationService.create_notification(
                            user_id=plan.created_by_id,
                            type='red_zone_alert',
                            title_ar='تنبيه: الوقت المخطط يوشك على الانتهاء',
                            message_ar=(
                                f'العمل على {machine or "معدة غير معروفة"} تجاوز 80% من الوقت المخطط '
                                f'({round(working_hours, 1)} من {job.estimated_hours} ساعة)'
                            ),
                            title='Red Zone Alert',
                            message=f'Job on {machine or "unknown"} has exceeded 80% of estimated time ({round(working_hours, 1)}h / {job.estimated_hours}h)',
                            related_type='work_plan_job',
                            related_id=job.id,
                            priority='urgent'
                        )

                        # Log the alert
                        log = WorkPlanJobLog(
                            work_plan_job_id=job.id,
                            user_id=plan.created_by_id,
                            event_type='auto_flagged',
                            event_data={'type': 'red_zone', 'working_hours': round(working_hours, 1)}
                        )
                        db.session.add(log)

        db.session.commit()
        logger.info(f"Red zone check completed for {len(in_progress)} in-progress jobs")

    # 13. Generate daily leaderboard snapshot (midnight)
    @run_with_context
    def generate_leaderboard_snapshot():
        from app.services.leaderboard_ai_service import LeaderboardAIService
        logger.info("Running: generate_leaderboard_snapshot")
        service = LeaderboardAIService()
        count = service.generate_daily_snapshot()
        logger.info(f"Generated leaderboard snapshots for {count} users")

    # 14. Create weekly challenges (Sunday night at 11 PM)
    @run_with_context
    def create_weekly_challenges():
        from app.services.gamification_service import GamificationService
        logger.info("Running: create_weekly_challenges")
        service = GamificationService()
        count = service.create_weekly_challenges()
        if count:
            logger.info(f"Created {count} weekly challenges")
        else:
            logger.info("Weekly challenges already exist or none created")

    # 15. Check for broken streaks and send reminders
    @run_with_context
    def check_broken_streaks():
        from app.services.gamification_service import GamificationService
        logger.info("Running: check_broken_streaks")
        service = GamificationService()
        at_risk = service.check_broken_streaks()
        if at_risk:
            logger.info(f"Sent {at_risk} streak reminder notifications")

    # 16. Update achievement progress periodically
    @run_with_context
    def update_achievement_progress():
        from app.services.gamification_service import GamificationService
        logger.info("Running: update_achievement_progress")
        service = GamificationService()
        updated = service.update_achievement_progress()
        logger.info(f"Updated progress for {updated} achievements")

    # Schedule jobs
    scheduler.add_job(
        generate_daily_lists,
        CronTrigger(hour=13, minute=0),
        id='generate_daily_lists',
        name='Generate daily inspection lists at 1:00 PM',
        replace_existing=True
    )

    scheduler.add_job(
        check_backlog,
        IntervalTrigger(hours=1),
        id='check_backlog',
        name='Check for overdue assignments every hour',
        replace_existing=True
    )

    scheduler.add_job(
        detect_stalled_jobs,
        IntervalTrigger(hours=6),
        id='detect_stalled_jobs',
        name='Detect stalled jobs every 6 hours',
        replace_existing=True
    )

    scheduler.add_job(
        check_expired_leaves,
        CronTrigger(hour=0, minute=30),
        id='check_expired_leaves',
        name='Check expired leaves daily at 00:30',
        replace_existing=True
    )

    scheduler.add_job(
        activate_starting_leaves,
        CronTrigger(hour=0, minute=15),
        id='activate_starting_leaves',
        name='Activate starting leaves daily at 00:15',
        replace_existing=True
    )

    scheduler.add_job(
        monitor_qe_sla,
        IntervalTrigger(hours=4),
        id='monitor_qe_sla',
        name='Monitor QE SLA every 4 hours',
        replace_existing=True
    )

    # Work Plan Tracking jobs
    scheduler.add_job(
        auto_flag_day_shift,
        CronTrigger(hour=19, minute=0),
        id='auto_flag_day_shift',
        name='Auto-flag unfinished day shift jobs at 7 PM',
        replace_existing=True
    )

    scheduler.add_job(
        auto_flag_night_shift,
        CronTrigger(hour=7, minute=0),
        id='auto_flag_night_shift',
        name='Auto-flag unfinished night shift jobs at 7 AM',
        replace_existing=True
    )

    scheduler.add_job(
        send_review_reminders,
        IntervalTrigger(hours=1),
        id='send_review_reminders',
        name='Send hourly review reminders during review windows',
        replace_existing=True
    )

    scheduler.add_job(
        compute_daily_performance,
        CronTrigger(hour=0, minute=45),
        id='compute_daily_performance',
        name='Compute daily performance at 00:45',
        replace_existing=True
    )

    scheduler.add_job(
        send_morning_notifications,
        CronTrigger(hour=7, minute=0),
        id='send_morning_notifications',
        name='Send morning job briefing at 7 AM',
        replace_existing=True
    )

    scheduler.add_job(
        check_red_zone,
        IntervalTrigger(minutes=30),
        id='check_red_zone',
        name='Check for jobs exceeding 80% estimated time every 30 min',
        replace_existing=True
    )

    # Leaderboard & Gamification jobs
    scheduler.add_job(
        generate_leaderboard_snapshot,
        CronTrigger(hour=0, minute=0),
        id='generate_leaderboard_snapshot',
        name='Generate daily leaderboard snapshot at midnight',
        replace_existing=True
    )

    scheduler.add_job(
        create_weekly_challenges,
        CronTrigger(day_of_week='sun', hour=23, minute=0),
        id='create_weekly_challenges',
        name='Create weekly challenges Sunday at 11 PM',
        replace_existing=True
    )

    scheduler.add_job(
        check_broken_streaks,
        CronTrigger(hour=8, minute=0),
        id='check_broken_streaks',
        name='Check for broken streaks daily at 8 AM',
        replace_existing=True
    )

    scheduler.add_job(
        update_achievement_progress,
        IntervalTrigger(hours=6),
        id='update_achievement_progress',
        name='Update achievement progress every 6 hours',
        replace_existing=True
    )

    # =========================================================================
    # Material/Stock Management Jobs
    # =========================================================================

    # 17. Daily low stock check (6 AM)
    @run_with_context
    def check_daily_low_stock():
        from app.services.stock_alert_service import StockAlertService
        logger.info("Running: check_daily_low_stock")
        alerts = StockAlertService.send_stock_alerts()
        logger.info(f"Sent {alerts} stock alerts")

    # 18. Weekly expiry check (Monday 7 AM)
    @run_with_context
    def check_weekly_expiry():
        from app.services.stock_alert_service import StockAlertService
        from app.services.notification_service import NotificationService
        from app.models import User
        from sqlalchemy import or_
        logger.info("Running: check_weekly_expiry")

        expiring = StockAlertService.check_expiring_batches(days_ahead=30)

        if expiring:
            # Notify warehouse managers and admins
            users = User.query.filter(
                User.is_active == True,
                or_(User.role == 'admin', User.role == 'warehouse')
            ).all()

            for user in users:
                NotificationService.create_notification(
                    user_id=user.id,
                    type='weekly_expiry_report',
                    title='Weekly Expiry Report',
                    message=f'{len(expiring)} batches will expire within the next 30 days',
                    related_type='batch_expiry',
                    priority='warning',
                    action_url='/materials/batches?filter=expiring'
                )

            logger.info(f"Found {len(expiring)} expiring batches, notified {len(users)} users")

    # 19. Monthly consumption report (1st of month at 6 AM)
    @run_with_context
    def generate_monthly_consumption_report():
        from app.services.material_ai_service import MaterialAIService
        from app.services.notification_service import NotificationService
        from app.models import User
        from sqlalchemy import or_
        logger.info("Running: generate_monthly_consumption_report")

        service = MaterialAIService()
        report = service.generate_consumption_report(period='monthly')

        # Notify admins and warehouse managers
        users = User.query.filter(
            User.is_active == True,
            or_(User.role == 'admin', User.role == 'warehouse')
        ).all()

        for user in users:
            NotificationService.create_notification(
                user_id=user.id,
                type='monthly_consumption_report',
                title=f'Monthly Consumption Report - {report.get("period", "This Month")}',
                message=f'Total consumed: {report.get("total_consumed", 0)} units, Value: ${report.get("total_value", 0):.2f}',
                related_type='consumption_report',
                priority='info',
                action_url='/materials/reports/consumption'
            )

        logger.info(f"Generated monthly consumption report, notified {len(users)} users")

    # 20. Daily reorder point check (8 AM)
    @run_with_context
    def check_daily_reorder():
        from app.services.stock_alert_service import StockAlertService
        from app.services.notification_service import NotificationService
        from app.models import User
        from sqlalchemy import or_
        logger.info("Running: check_daily_reorder")

        needs_reorder = StockAlertService.check_reorder_needed()
        critical = [r for r in needs_reorder if r['urgency'] == 'critical']
        high = [r for r in needs_reorder if r['urgency'] == 'high']

        if critical or high:
            users = User.query.filter(
                User.is_active == True,
                or_(User.role == 'admin', User.role == 'warehouse')
            ).all()

            for user in users:
                message = f'{len(critical)} critical and {len(high)} high priority materials need reordering'
                NotificationService.create_notification(
                    user_id=user.id,
                    type='reorder_check',
                    title='Daily Reorder Check',
                    message=message,
                    related_type='reorder_alert',
                    priority='urgent' if critical else 'warning',
                    action_url='/materials?filter=reorder_needed'
                )

            logger.info(f"Found {len(needs_reorder)} materials needing reorder ({len(critical)} critical)")

    # Schedule Material/Stock jobs
    scheduler.add_job(
        check_daily_low_stock,
        CronTrigger(hour=6, minute=0),
        id='check_daily_low_stock',
        name='Check low stock daily at 6 AM',
        replace_existing=True
    )

    scheduler.add_job(
        check_weekly_expiry,
        CronTrigger(day_of_week='mon', hour=7, minute=0),
        id='check_weekly_expiry',
        name='Check expiring batches weekly on Monday at 7 AM',
        replace_existing=True
    )

    scheduler.add_job(
        generate_monthly_consumption_report,
        CronTrigger(day=1, hour=6, minute=0),
        id='generate_monthly_consumption_report',
        name='Generate monthly consumption report on 1st at 6 AM',
        replace_existing=True
    )

    scheduler.add_job(
        check_daily_reorder,
        CronTrigger(hour=8, minute=0),
        id='check_daily_reorder',
        name='Check reorder needs daily at 8 AM',
        replace_existing=True
    )

    # ── Monitor Follow-Up Jobs ──

    # 21. Create follow-up assignments for today's scheduled follow-ups (1:05 PM)
    @run_with_context
    def create_followup_assignments():
        from app.services.monitor_followup_service import MonitorFollowupService
        from datetime import date
        logger.info("Running: create_followup_assignments")
        # The service returns a plain count (it used to be read as a dict here,
        # which crashed this log line after the work was already saved).
        created = MonitorFollowupService.create_followup_assignments_for_date(date.today())
        logger.info(f"Follow-up assignments: {created} created")

    # 22. Check for overdue follow-ups (8:30 AM)
    @run_with_context
    def check_overdue_followups():
        from app.services.monitor_followup_service import MonitorFollowupService
        logger.info("Running: check_overdue_followups")
        newly_overdue = MonitorFollowupService.check_overdue_followups()  # a plain count
        logger.info(f"Overdue check: {newly_overdue} newly overdue")

    scheduler.add_job(
        create_followup_assignments,
        CronTrigger(hour=13, minute=5),
        id='create_followup_assignments',
        name='Create follow-up inspection assignments daily at 1:05 PM',
        replace_existing=True
    )

    scheduler.add_job(
        check_overdue_followups,
        CronTrigger(hour=8, minute=30),
        id='check_overdue_followups',
        name='Check overdue follow-ups daily at 8:30 AM',
        replace_existing=True
    )

    # =========================================================================
    # Inspection Overdue Penalty Jobs
    # =========================================================================

    @run_with_context
    def apply_inspection_overdue_penalties():
        """
        Deduct 0.25 stars from inspectors who haven't completed their
        inspection (up to verdict) within 48 hours of the assignment's target date.
        Runs every 6 hours. Applied once per assignment per inspector.
        """
        from datetime import datetime, timedelta
        from app.models import InspectionAssignment, Notification
        from app.models.inspection_list import InspectionList
        from app.models.user_level import UserLevel
        from app.extensions import db

        PENALTY = 0.25
        now = datetime.utcnow()
        # target_date is a date — treat it as midnight UTC, add 48h
        cutoff_date = (now - timedelta(hours=48)).date()

        # Assignments past the 48h window that still have unfinished inspectors
        assignments = (
            InspectionAssignment.query
            .join(InspectionList, InspectionAssignment.inspection_list_id == InspectionList.id)
            .filter(
                InspectionList.target_date <= cutoff_date,
                InspectionAssignment.status.in_([
                    'assigned', 'in_progress', 'mech_complete', 'elec_complete'
                ]),
            )
            .all()
        )

        penalized = 0
        for a in assignments:
            # Mechanical inspector — not done and penalty not yet applied
            if (a.mechanical_inspector_id
                    and not a.mech_penalty_applied
                    and a.mech_completed_at is None):
                level = UserLevel.query.filter_by(user_id=a.mechanical_inspector_id).first()
                if level:
                    level.avg_rating = round((level.avg_rating or 0.0) - PENALTY, 2)
                db.session.add(Notification(
                    user_id=a.mechanical_inspector_id,
                    type='inspection_penalty',
                    title='Inspection Penalty Applied',
                    title_ar='تم تطبيق خصم الفحص',
                    message=(
                        f'0.25 stars deducted from your rating because inspection '
                        f'assignment #{a.id} was not completed within 48 hours.'
                    ),
                    message_ar=(
                        f'تم خصم 0.25 نجمة من تقييمك لأن مهمة الفحص #{a.id} '
                        f'لم تُكتمل خلال 48 ساعة.'
                    ),
                    priority='warning',
                    related_type='inspection_assignment',
                    related_id=a.id,
                ))
                a.mech_penalty_applied = True
                penalized += 1

            # Electrical inspector — not done and penalty not yet applied
            if (a.electrical_inspector_id
                    and not a.elec_penalty_applied
                    and a.elec_completed_at is None):
                level = UserLevel.query.filter_by(user_id=a.electrical_inspector_id).first()
                if level:
                    level.avg_rating = round((level.avg_rating or 0.0) - PENALTY, 2)
                db.session.add(Notification(
                    user_id=a.electrical_inspector_id,
                    type='inspection_penalty',
                    title='Inspection Penalty Applied',
                    title_ar='تم تطبيق خصم الفحص',
                    message=(
                        f'0.25 stars deducted from your rating because inspection '
                        f'assignment #{a.id} was not completed within 48 hours.'
                    ),
                    message_ar=(
                        f'تم خصم 0.25 نجمة من تقييمك لأن مهمة الفحص #{a.id} '
                        f'لم تُكتمل خلال 48 ساعة.'
                    ),
                    priority='warning',
                    related_type='inspection_assignment',
                    related_id=a.id,
                ))
                a.elec_penalty_applied = True
                penalized += 1

        if penalized:
            db.session.commit()
            logger.info("Inspection overdue penalties applied: %d inspector(s) penalized", penalized)

    scheduler.add_job(
        apply_inspection_overdue_penalties,
        IntervalTrigger(hours=6),
        id='apply_inspection_overdue_penalties',
        name='Apply 0.25-star penalty for overdue inspections every 6 hours',
        replace_existing=True
    )

    # =========================================================================
    # Rating Overhaul v2: Daily Completion, Stars, EPI
    # =========================================================================

    # 24. Daily completion bonus check (12:30 AM — after leaderboard snapshot)
    @run_with_context
    def check_daily_completion():
        from app.services.leaderboard_ai_service import LeaderboardAIService
        from app.extensions import db
        from app.models import User, InspectionAssignment, WorkPlanJob
        from app.models.inspection_list import InspectionList
        from datetime import date, timedelta

        logger.info("Running: check_daily_completion")
        yesterday = date.today() - timedelta(days=1)
        service = LeaderboardAIService()
        awarded = 0

        # --- Inspectors: all assignments for yesterday completed ---
        lists = InspectionList.query.filter_by(target_date=yesterday).all()
        list_ids = [il.id for il in lists]

        if list_ids:
            assignments = InspectionAssignment.query.filter(
                InspectionAssignment.inspection_list_id.in_(list_ids)
            ).all()

            inspector_totals = {}  # {user_id: {'total': N, 'done': N}}
            for a in assignments:
                for uid in [a.mechanical_inspector_id, a.electrical_inspector_id]:
                    if uid:
                        if uid not in inspector_totals:
                            inspector_totals[uid] = {'total': 0, 'done': 0}
                        inspector_totals[uid]['total'] += 1
                        if a.status in ('completed', 'both_complete'):
                            inspector_totals[uid]['done'] += 1

            for uid, counts in inspector_totals.items():
                if counts['total'] > 0 and counts['done'] == counts['total']:
                    try:
                        service.award_daily_completion(uid, 'inspector')
                        awarded += 1
                    except Exception as e:
                        logger.warning(f"Daily completion award failed for inspector {uid}: {e}")

        # --- Specialists: all assigned work plan jobs for yesterday completed ---
        from app.models.work_plan_day import WorkPlanDay
        from app.models.work_plan_assignment import WorkPlanAssignment

        days = WorkPlanDay.query.filter_by(date=yesterday).all()
        day_ids = [d.id for d in days]

        if day_ids:
            # Inspection jobs are the inspectors' lists, already counted above —
            # counting them here too would pay an inspector the bonus twice.
            jobs = WorkPlanJob.query.filter(
                WorkPlanJob.work_plan_day_id.in_(day_ids),
                WorkPlanJob.job_type != 'inspection',
            ).all()

            specialist_totals = {}
            for job in jobs:
                job_assignments = WorkPlanAssignment.query.filter_by(work_plan_job_id=job.id).all()
                for wa in job_assignments:
                    uid = wa.user_id
                    if uid not in specialist_totals:
                        specialist_totals[uid] = {'total': 0, 'done': 0}
                    specialist_totals[uid]['total'] += 1
                    # A job keeps its status on its tracking row, not on itself.
                    if job.tracking is not None and job.tracking.status == 'completed':
                        specialist_totals[uid]['done'] += 1

            for uid, counts in specialist_totals.items():
                if counts['total'] > 0 and counts['done'] == counts['total']:
                    user = db.session.get(User, uid)
                    role = user.role if user else 'specialist'
                    try:
                        service.award_daily_completion(uid, role)
                        awarded += 1
                    except Exception as e:
                        logger.warning(f"Daily completion award failed for {role} {uid}: {e}")

        logger.info(f"Daily completion bonuses awarded to {awarded} users")

    # 25. Calculate daily stars at 11 PM (before midnight snapshot)
    @run_with_context
    def calculate_daily_stars():
        from app.services.rating_calculation_service import RatingCalculationService
        from datetime import date
        logger.info("Running: calculate_daily_stars")

        service = RatingCalculationService()
        today = date.today()
        results = service.calculate_all_daily_stars(today)
        logger.info(
            f"Daily stars calculated: {results.get('inspector_count', 0)} inspectors, "
            f"{results.get('specialist_count', 0)} specialists, "
            f"{results.get('engineer_count', 0)} engineers"
        )

    # 26. Weekly EPI snapshot (Sunday at 11:30 PM)
    @run_with_context
    def generate_weekly_epi_snapshots():
        from app.services.epi_service import EPIService
        logger.info("Running: generate_weekly_epi_snapshots")
        service = EPIService()
        count = service.generate_weekly_snapshots()
        logger.info(f"Generated EPI snapshots for {count} users")

    scheduler.add_job(
        check_daily_completion,
        CronTrigger(hour=0, minute=30),
        id='check_daily_completion',
        name='Check daily completion and award bonus at 12:30 AM',
        replace_existing=True
    )

    scheduler.add_job(
        calculate_daily_stars,
        CronTrigger(hour=23, minute=0),
        id='calculate_daily_stars',
        name='Calculate daily star ratings at 11 PM',
        replace_existing=True
    )

    scheduler.add_job(
        generate_weekly_epi_snapshots,
        CronTrigger(day_of_week='sun', hour=23, minute=30),
        id='generate_weekly_epi_snapshots',
        name='Generate weekly EPI snapshots Sunday at 11:30 PM',
        replace_existing=True
    )

    # --- Telegram planning pushes ---------------------------------------------
    # 16:00 Baghdad -> TOMORROW's jobs. Early enough that an unassigned job can
    # still be given to somebody before the day starts.
    # 06:00 Baghdad -> TODAY's jobs.
    #
    # timezone= is NOT optional. Render runs UTC, and every other trigger in this
    # file is therefore a UTC hour; leaving it off would land these three hours
    # early, which for the 06:00 push means 03:00 in the yard.
    @run_with_context
    def telegram_push_tomorrow():
        from app.services.telegram.push import push_day_to_planners
        from datetime import timedelta
        from app.utils.decorators import planning_today
        push_day_to_planners(planning_today() + timedelta(days=1), kind='tomorrow')

    @run_with_context
    def telegram_push_today():
        from app.services.telegram.push import push_day_to_planners
        from app.utils.decorators import planning_today
        push_day_to_planners(planning_today(), kind='today')

    # 05:00 Baghdad -> rebuild the pool from whatever the courier delivered
    # overnight, so the 06:00 push an hour later reads fresh data rather than
    # yesterday's. Automatic because the alternative was a shell session that
    # drops on a weak connection, on a step that has to happen every single day.
    @run_with_context
    def rebuild_pool_nightly():
        from app.services.run_once import CrossWorkerLock
        from app.services.sap_pool_sync import sync_pool_from_delivered_files
        with CrossWorkerLock(app, 'sap-pool-rebuild') as lock:
            if not lock.acquired:
                logger.info('Nightly pool rebuild skipped — one is already running')
                return
            report = sync_pool_from_delivered_files()
            logger.info('Nightly pool rebuild: created=%s updated=%s removed=%s '
                        'unmatched_equipment=%s',
                        report.get('created'), report.get('updated'),
                        report.get('removed_from_pool'),
                        report.get('equipment_unmatched'))

            from app.services.urgent_watch import look_for_homeless_urgents
            watch = look_for_homeless_urgents()
            logger.info('Urgent watch: asked=%s checked=%s reason=%s',
                        watch.get('asked'), watch.get('checked'),
                        watch.get('reason'))

    scheduler.add_job(
        rebuild_pool_nightly,
        CronTrigger(hour=5, minute=0, timezone='Asia/Baghdad'),
        id='rebuild_pool_nightly',
        name='Rebuild the SAP job pool at 05:00 Baghdad',
        replace_existing=True
    )

    # A delivery is not orders until something reads it. The 05:00 cron above was
    # the only reader, which is invisible while the courier delivers at 22:40 —
    # and glaring on 2026-09-03, when it delivered at 13:05 and the file would
    # have sat unread until the next morning.
    #
    # Waits for the delivery to go QUIET rather than firing on arrival: the
    # courier sends ten files over about twelve minutes and IW39, the one the
    # rebuild needs, arrives EARLY. Rebuilding on its arrival would pair today's
    # IW39 with yesterday's IW49 and IK17.
    DELIVERY_QUIET_SECONDS = 15 * 60

    # Fires every 5 minutes, so its run-once window is 2 (see run_with_context).
    @run_with_context(window_seconds=120)
    def rebuild_pool_after_delivery():
        from app.api.sap_sync import (clear_delivery_marker, delivery_is_settled,
                                      sap_set_is_complete)
        from app.services.run_once import CrossWorkerLock
        from app.services.sap_pool_sync import (last_rebuild_time,
                                                sync_pool_from_delivered_files)

        settled, age = delivery_is_settled(DELIVERY_QUIET_SECONDS)
        if age is None:
            return                      # nothing the rebuild reads has arrived
        # Ali, 2026-11-30: read it as soon as it can be read. Both IW39 and
        # IW49 newer than the last rebuild = the set is in; the quiet wait
        # stays only as the fallback for a night when IW49 never comes.
        complete = not settled and sap_set_is_complete(last_rebuild_time())
        if not (settled or complete):
            logger.info('Delivery still arriving (%.0fs quiet, need %ds)',
                        age, DELIVERY_QUIET_SECONDS)
            return

        with CrossWorkerLock(app, 'sap-pool-rebuild') as lock:
            if not lock.acquired:
                logger.info('Post-delivery rebuild skipped — one is already running')
                return
            # Cleared BEFORE the rebuild, not after. A rebuild that crashes must
            # not leave the marker behind to be retried every five minutes
            # forever; the next delivery writes a fresh one, and the 05:00 cron
            # is still there as the floor.
            clear_delivery_marker()
            report = sync_pool_from_delivered_files()
            logger.info('Post-delivery pool rebuild: created=%s updated=%s '
                        'dropped=%s', report.get('created'), report.get('updated'),
                        report.get('orders_skipped_no_equipment'))

    scheduler.add_job(
        rebuild_pool_after_delivery,
        CronTrigger(minute='*/5'),
        id='rebuild_pool_after_delivery',
        name='Rebuild the SAP job pool once a delivery has finished arriving',
        replace_existing=True
    )

    # The courier has delivered the engineering workbook every day since
    # 2026-08-28 and nothing has ever read it. It carries the team roster on its
    # `All Employees Off Days` sheet, and it arrives on its OWN schedule — 08:41
    # on 2026-09-04, hours away from the 21:16 SAP batch — so it rides the same
    # delivery-settled marker rather than a second timer.
    from app.services.roster_import import COURIER_FILENAME_HINT as ROSTER_FILENAME_HINT

    @run_with_context
    def import_roster_after_delivery():
        from datetime import datetime as _dt

        from app.extensions import db as _db
        from app.services.roster_import import apply_roster
        from app.services.run_once import CrossWorkerLock
        from app.services.sap_pool_sync import _current_file_bytes

        # Gated on the FILE's own parsed_at, NOT on the delivery-quiet marker.
        #
        # That marker is consume-once: rebuild_pool_after_delivery DELETES it
        # before doing its work, and both jobs wake on the same */5 tick. Which
        # one saw it first was a thread-start coin flip, so on the days this job
        # lost, the roster was never imported and nothing said so — the same
        # shape as the material kits that could never fire, a precondition
        # consumed somewhere else.
        #
        # parsed_at exists for exactly this (see SapSyncFile), and it is set in
        # the SAME transaction as the roster rows: a crash rolls both back and
        # the file is retried, instead of being marked done and lost. The roster
        # never needed the quiet gate anyway — that exists so today's IW39 is
        # not paired with yesterday's IK17, and this is one self-contained file.
        payload, record = _current_file_bytes(filename_contains=ROSTER_FILENAME_HINT)
        if not payload or not record or record.parsed_at is not None:
            return

        with CrossWorkerLock(app, 'roster-import') as lock:
            if not lock.acquired:
                return
            # Re-read inside the lock: the other worker may have just done it.
            fresh = _db.session.get(type(record), record.id)
            if fresh is None or fresh.parsed_at is not None:
                return

            report = apply_roster(payload, commit=False)
            # Each man's post from the same workbook, sheet Policy (Ali, 2026-12-04).
            # A failure here must never cost the roster import.
            try:
                from app.services.staff_positions import apply_positions
                with _db.session.begin_nested():
                    positions = apply_positions(payload)
                logger.info('Positions from %s: rows=%s matched=%s changed=%s unknown=%s',
                            record.source_filename, positions['rows'], positions['matched'],
                            positions['changed'], positions['unknown_posts'])
            except Exception:
                logger.exception('Positions import failed; roster kept')
            fresh.parsed_at = _dt.utcnow()
            _db.session.commit()

            logger.info('Roster imported from %s: matched=%s dropped=%s '
                        'created=%s updated=%s kept_manual=%s',
                        record.source_filename, report.get('matched_people'),
                        report.get('dropped_people'), report.get('created'),
                        report.get('updated'), report.get('left_alone_manual'))

    scheduler.add_job(
        import_roster_after_delivery,
        CronTrigger(minute='*/5'),
        id='import_roster_after_delivery',
        name='Import the team roster once a delivery has finished arriving',
        replace_existing=True
    )

    # AI planner (2026-12-10): the weekly run. Checked every 15 minutes because the
    # day and hour are a setting an admin can change (default Friday 18:00 Baghdad);
    # `weekly_due` says yes ONCE per week. Does nothing unless the server switch
    # PLAN_AGENT_ENABLED is on AND the board is on AI.
    @run_with_context(window_seconds=600)
    def plan_agent_weekly_tick():
        from app.services.plan_agent.weekly import run_weekly, weekly_due
        from app.utils.decorators import planning_now
        if weekly_due(planning_now()):
            logger.info('plan agent: weekly run is due, starting')
            run_weekly()

    # AI planner step 5: one row per machine type per day, from the planners'
    # availability mail. Runs ALWAYS, whatever the switches say — Ali, 2026-12-11:
    # start building the history now. Append-only; nothing without a fresh mail.
    @run_with_context(window_seconds=600)
    def record_fleet_availability():
        from app.services.plan_agent.fleet import record_day
        from app.utils.decorators import planning_today
        written = record_day(planning_today())
        logger.info('fleet availability: %s type rows written', written)

    scheduler.add_job(
        record_fleet_availability,
        CronTrigger(hour='9,15', minute=10, timezone='Asia/Baghdad'),
        id='record_fleet_availability',
        name='Fleet availability: one row per machine type per day',
        replace_existing=True
    )

    # AI planner: the morning check (default 05:40 Baghdad, after the 05:00 SAP sync).
    # Same pattern as the weekly tick: `daily_due` says yes ONCE per day.
    @run_with_context(window_seconds=600)
    def plan_agent_daily_tick():
        from app.services.plan_agent.daily import daily_due, run_daily
        from app.utils.decorators import planning_now
        if daily_due(planning_now()):
            logger.info('plan agent: morning check is due, starting')
            run_daily()

    scheduler.add_job(
        plan_agent_daily_tick,
        CronTrigger(minute='5,20,35,50'),
        id='plan_agent_daily_tick',
        name='AI planner: the morning check when it is due',
        replace_existing=True
    )

    # AI planner step 5b (2026-12-28): after the 13:00 inspection lists, join
    # tomorrow's inspected machines with their later jobs and name inspectors.
    # `afternoon_due` says yes ONCE per day, from 13:15 Baghdad, AI mode only.
    @run_with_context(window_seconds=600)
    def plan_agent_afternoon_tick():
        from app.services.plan_agent.afternoon import afternoon_due, run_afternoon
        from app.utils.decorators import planning_now
        if afternoon_due(planning_now()):
            logger.info('plan agent: afternoon inspection run is due, starting')
            run_afternoon()

    scheduler.add_job(
        plan_agent_afternoon_tick,
        CronTrigger(minute='10,25,40,55'),
        id='plan_agent_afternoon_tick',
        name="AI planner: tomorrow's inspections when they are due",
        replace_existing=True
    )

    scheduler.add_job(
        plan_agent_weekly_tick,
        CronTrigger(minute='*/15'),
        id='plan_agent_weekly_tick',
        name='AI planner: plan next week when it is due',
        replace_existing=True
    )

    scheduler.add_job(
        telegram_push_tomorrow,
        CronTrigger(hour=16, minute=0, timezone='Asia/Baghdad'),
        id='telegram_push_tomorrow',
        name="Telegram: tomorrow's jobs at 16:00 Baghdad",
        replace_existing=True
    )

    scheduler.add_job(
        telegram_push_today,
        CronTrigger(hour=6, minute=0, timezone='Asia/Baghdad'),
        id='telegram_push_today',
        name="Telegram: today's jobs at 06:00 Baghdad",
        replace_existing=True
    )

    scheduler.start()
    atexit.register(lambda: scheduler.shutdown(wait=False))
    logger.info("Background scheduler started with %s scheduled jobs",
                len(scheduler.get_jobs()))

    return scheduler
