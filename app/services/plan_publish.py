"""Publishing a week, in one place.

Moved out of `publish_plan` in app/api/work_plans.py UNCHANGED (2026-12-10) so
that a person's Publish button and the AI planner publish in exactly the same
way: mark the week published, tell every assigned person, then — in the
background — make the PDF, send the emails (planning team + store) and award
the planner's points.

The only thing a caller may switch off is the points: a machine that publishes
must not climb the engineers' leaderboard (`award_points=False`).

The caller checks the plan may be published (exists, not already published, not
empty); this function does the publishing.
"""

import logging
import os
import threading
from datetime import datetime

from flask import current_app

from app.extensions import db
from app.models import WorkPlan
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


def publish_work_plan(plan, user_id, send_email=True, award_points=True):
    # Update status FIRST (fast — respond before heavy tasks)
    plan.status = "published"
    plan.published_at = datetime.utcnow()
    plan.published_by_id = user_id

    # Send in-app notifications to all assigned users
    assigned_user_ids = set()
    for day in plan.days:
        for job in day.jobs:
            for assignment in job.assignments:
                assigned_user_ids.add(assignment.user_id)

    week_str = plan.week_start.strftime("%Y-%m-%d")
    for uid in assigned_user_ids:
        NotificationService.create_notification(
            user_id=uid,
            type="work_plan",
            title="Work Plan Published",
            message=f"A new work plan for week {week_str} has been published with jobs assigned to you.",
            related_type="work_plan",
            related_id=plan.id,
        )

    db.session.commit()

    # Background: PDF, email, points (non-blocking — don't delay response)
    plan_id_for_bg = plan.id
    user_id_for_bg = user_id
    # Capture the current app for the background thread
    _app = current_app._get_current_object()

    def _publish_background_tasks():
        """Run PDF generation, email, and points in background thread."""
        with _app.app_context():
            _plan = db.session.get(WorkPlan, plan_id_for_bg)
            if not _plan:
                return

            # Generate PDF
            pdf_file = None
            try:
                from app.services.work_plan_pdf_service import WorkPlanPDFService

                pdf_file = WorkPlanPDFService.generate_plan_pdf(_plan)
                _plan.pdf_file_id = pdf_file.id if pdf_file else None
                db.session.commit()
                if pdf_file:
                    logger.info(
                        f"PDF generated OK for plan {plan_id_for_bg}: file_id={pdf_file.id}"
                    )
                else:
                    logger.warning(
                        f"PDF generation returned None for plan {plan_id_for_bg}"
                    )
            except Exception as e:
                import traceback

                logger.error(
                    f"PDF generation failed for plan {plan_id_for_bg}: {e}\n{traceback.format_exc()}"
                )

            # Send email
            if send_email:
                try:
                    from app.services.email_service import EmailService

                    EmailService.send_work_plan_notification(_plan, pdf_file)

                    # Materials email to store team
                    store_emails = [
                        e.strip()
                        for e in os.getenv("STORE_EMAILS", "").split(",")
                        if e.strip()
                    ]
                    if store_emails:
                        mat_totals = {}
                        for day in _plan.days:
                            for job in day.jobs:
                                for wpm in job.materials or []:
                                    mid = wpm.material_id
                                    if mid not in mat_totals:
                                        mat_totals[mid] = {
                                            "code": wpm.material.code
                                            if wpm.material
                                            else "",
                                            "name": wpm.material.name
                                            if wpm.material
                                            else "",
                                            "unit": wpm.material.unit
                                            if wpm.material
                                            else "",
                                            "location": wpm.material.storage_location
                                            if (
                                                wpm.material
                                                and hasattr(
                                                    wpm.material, "storage_location"
                                                )
                                            )
                                            else None,
                                            "total_qty": 0,
                                        }
                                    mat_totals[mid]["total_qty"] += wpm.quantity or 0
                        materials_summary = sorted(
                            mat_totals.values(), key=lambda x: x["code"]
                        )
                        if materials_summary:
                            EmailService.send_store_materials_notification(
                                _plan, materials_summary, store_emails
                            )
                except Exception as e:
                    logger.error(f"Email notification failed: {e}")

            # Award points
            if award_points:
                try:
                    from app.services.leaderboard_ai_service import LeaderboardAIService

                    lb = LeaderboardAIService()
                    lb.award_engineer_points(
                        user_id_for_bg, "publish_plan", f"week {week_str}"
                    )
                except Exception as e:
                    logger.warning(f"Engineer publish points failed: {e}")

    threading.Thread(target=_publish_background_tasks, daemon=True).start()
