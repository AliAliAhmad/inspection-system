"""
Work plan admin tools: debug view, clean up duplicate jobs, clear a week's jobs.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
"""

from datetime import datetime
from flask import jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import (SAPWorkOrder, WorkPlan, WorkPlanAssignment, WorkPlanJob,
                        WorkPlanJobTracking, WorkPlanMaterial)
from app.utils.decorators import admin_required as admin_decorator
from app.api.work_plans import (bp, engineer_or_admin_required, job_work_state, logger,
                                pool_orders_query)


# ==================== DIAGNOSTIC ====================

@bp.route('/debug/<week_start_str>', methods=['GET'])
@jwt_required()
@admin_decorator()
def debug_work_plan(week_start_str):
    """Debug endpoint to check work plan loading (admin only)."""
    try:
        from collections import Counter

        week_date = datetime.strptime(week_start_str, '%Y-%m-%d').date()

        # Get the plan
        plan = WorkPlan.query.filter_by(week_start=week_date).first()
        if not plan:
            return jsonify({'status': 'no_plan'}), 200

        # Get all scheduled jobs for this plan
        all_jobs = []
        for day in plan.days:
            for job in day.jobs:
                all_jobs.append({
                    'id': job.id,
                    'day': day.date.isoformat(),
                    'sap_order': job.sap_order_number,
                    'equipment_id': job.equipment_id
                })

        # Get pending SAP orders in the pool
        # Counts the shared box as well, or the planner reports "0 waiting"
        # while /pool on the phone reports 202 — same question, two answers.
        pending_sap_orders = pool_orders_query(plan.id).count()

        scheduled_sap_orders = SAPWorkOrder.query.filter_by(
            work_plan_id=plan.id,
            status='scheduled'
        ).count()

        return jsonify({
            'status': 'ok',
            'plan_id': plan.id,
            'total_scheduled_jobs': len(all_jobs),
            'sap_orders_in_pool': pending_sap_orders,
            'sap_orders_scheduled': scheduled_sap_orders,
            'sample_jobs': all_jobs[:5]
        }), 200

    except Exception as e:
        logger.error(f'Debug work plan error: {e}')
        return jsonify({
            'status': 'error',
            'message': 'Internal server error'
        }), 500


@bp.route('/cleanup/<week_start_str>', methods=['POST'])
@jwt_required()
@admin_decorator()
def cleanup_duplicate_jobs(week_start_str):
    """Remove duplicate jobs (keep first occurrence by SAP order). Admin only."""
    try:
        week_date = datetime.strptime(week_start_str, '%Y-%m-%d').date()
        plan = WorkPlan.query.filter_by(week_start=week_date).first()
        if not plan:
            return jsonify({'status': 'no_plan'}), 404

        # Collect all jobs with SAP orders
        seen_orders = set()
        jobs_to_delete = []

        for day in plan.days:
            for job in day.jobs:
                # A split PM (part 1/2 + 2/2) shares ONE order number on purpose —
                # never a duplicate (2026-12-04: this deleted part 2 of every split).
                if job.sap_order_number and not job.is_split:
                    if job.sap_order_number in seen_orders:
                        jobs_to_delete.append(job.id)
                    else:
                        seen_orders.add(job.sap_order_number)

        # Delete duplicates
        deleted = 0
        for job_id in jobs_to_delete:
            job = db.session.get(WorkPlanJob, job_id)
            if job:
                db.session.delete(job)
                deleted += 1

        db.session.commit()

        return jsonify({
            'status': 'ok',
            'deleted': deleted,
            'remaining': len(seen_orders)
        }), 200

    except Exception as e:
        db.session.rollback()
        logger.error(f'Cleanup duplicate jobs error: {e}')
        return jsonify({
            'status': 'error',
            'message': 'Internal server error'
        }), 500


@bp.route('/clear-jobs/<week_start_str>', methods=['POST'])
@jwt_required()
def clear_all_jobs(week_start_str):
    """Remove ALL jobs from a plan. Admin or engineer only, destructive operation."""
    user = engineer_or_admin_required()
    try:
        week_date = datetime.strptime(week_start_str, '%Y-%m-%d').date()
        plan = WorkPlan.query.filter_by(week_start=week_date).first()
        if not plan:
            return jsonify({'status': 'no_plan'}), 404

        from app.models.sap_work_order import SAPWorkOrder
        from app.models.work_plan_job_tracking import WorkPlanJobTracking
        from app.models.work_plan_assignment import WorkPlanAssignment
        from app.models.work_plan_material import WorkPlanMaterial

        # Collect job IDs and SAP order numbers in one pass.
        #
        # Jobs carrying a record of real work are KEPT, not cleared — one button
        # must not quietly destroy a week of the crew's tracking, checklists and
        # materials. They are reported back so nothing disappears silently.
        scheduled_sap_numbers = set()
        job_ids = []
        kept = []
        for day in plan.days:
            for job in day.jobs:
                # 🔒 A locked job is never cleared (Ali, 2026-12-04 — the lock's promise).
                state = 'locked' if getattr(job, 'locked', False) else job_work_state(job)
                if state is not None:
                    kept.append({'job_id': job.id, 'state': state,
                                 'sap_order_number': job.sap_order_number})
                    continue
                if job.sap_order_number:
                    scheduled_sap_numbers.add(job.sap_order_number)
                job_ids.append(job.id)

        # Admin A (2026-12-04): ?preview=1 answers what WOULD happen, deleting nothing,
        # so the confirm can show real numbers before anything is gone.
        from flask import request
        if request.args.get('preview'):
            return jsonify({
                'status': 'preview', 'would_delete': len(job_ids),
                'sap_orders_back_to_pool': len(scheduled_sap_numbers),
                'kept_worked': sum(1 for k in kept if k['state'] != 'locked'),
                'kept_locked': sum(1 for k in kept if k['state'] == 'locked'),
            }), 200

        # AI planner (2026-12-10): the real Clear is refused while the agent owns
        # the week. The preview above stays open — it deletes nothing.
        from app.services.plan_agent.mode import AI_RUNS_THE_BOARD_EN, ai_mode_on
        if ai_mode_on():
            return jsonify({'status': 'error', 'message': AI_RUNS_THE_BOARD_EN}), 403

        if not job_ids:
            return jsonify({
                'status': 'ok', 'deleted': 0, 'sap_orders_reset': 0,
                'kept': len(kept), 'kept_jobs': kept,
                'message': (f'Nothing cleared — {len(kept)} job(s) have work recorded.'
                            if kept else 'No jobs to clear.'),
            }), 200

        # Delete child records FIRST to avoid FK violations
        # 1. Tracking rows (NOT NULL FK, no cascade)
        WorkPlanJobTracking.query.filter(
            WorkPlanJobTracking.work_plan_job_id.in_(job_ids)
        ).delete(synchronize_session=False)

        # Also clean up tracking rows referencing these as original_job_id
        WorkPlanJobTracking.query.filter(
            WorkPlanJobTracking.original_job_id.in_(job_ids)
        ).update({'original_job_id': None}, synchronize_session=False)

        # 2. Assignments (cascade should handle, but be explicit for safety)
        WorkPlanAssignment.query.filter(
            WorkPlanAssignment.work_plan_job_id.in_(job_ids)
        ).delete(synchronize_session=False)

        # 3. Materials
        WorkPlanMaterial.query.filter(
            WorkPlanMaterial.work_plan_job_id.in_(job_ids)
        ).delete(synchronize_session=False)

        # 3b. Ratings — NOT NULL FK to work_plan_jobs. Previously missing, which
        # made clearing a week containing any rated job fail with an IntegrityError.
        from app.models.work_plan_job_rating import WorkPlanJobRating
        WorkPlanJobRating.query.filter(
            WorkPlanJobRating.work_plan_job_id.in_(job_ids)
        ).delete(synchronize_session=False)

        # 4. Now delete the jobs themselves
        from app.models.work_plan_job import WorkPlanJob as WPJ
        deleted = WPJ.query.filter(WPJ.id.in_(job_ids)).delete(synchronize_session=False)

        # 5. Reset SAP orders back to pending
        sap_reset = 0
        if scheduled_sap_numbers:
            sap_reset = SAPWorkOrder.query.filter(
                SAPWorkOrder.work_plan_id == plan.id,
                SAPWorkOrder.order_number.in_(scheduled_sap_numbers),
                SAPWorkOrder.status == 'scheduled',
            ).update({'status': 'pending'}, synchronize_session=False)

        db.session.commit()
        logger.info(f'clear_all_jobs | plan_id={plan.id} deleted={deleted} sap_reset={sap_reset} kept={len(kept)}')

        return jsonify({
            'status': 'ok',
            'deleted': deleted,
            'sap_orders_reset': sap_reset,
            'kept': len(kept),
            'kept_jobs': kept,
            'message': (f'Cleared {deleted}. Kept {len(kept)} job(s) that have work recorded.'
                        if kept else f'Cleared {deleted} job(s).'),
        }), 200

    except Exception as e:
        db.session.rollback()
        logger.error(f'Clear all jobs error: {e}')
        import traceback
        traceback.print_exc()
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500



# ==================== CHECK THIS WEEK (Ali, 2026-12-04 — Admin B) ====================

def week_health(plan, today):
    """Three lists of things to look at, read-only:
    duplicates (one order on 2+ jobs, split parts excepted), unstarted jobs on
    days already over, and jobs with nobody on them (inspections excepted)."""
    by_order, past, crewless = {}, [], []
    for day in sorted(plan.days, key=lambda d: d.date):
        for job in day.jobs:
            row = {'job_id': job.id, 'date': day.date.isoformat(),
                   'equipment_name': job.equipment.name if job.equipment else None,
                   'description': (job.description or '')[:100]}
            if job.sap_order_number and not job.is_split:
                by_order.setdefault(job.sap_order_number, []).append(row)
            if day.date < today and job_work_state(job) is None:
                past.append(row)
            if job.job_type != 'inspection' and not job.assignments:
                crewless.append(row)
    dups = [{'order_number': n, 'jobs': rows} for n, rows in by_order.items() if len(rows) > 1]
    return {'duplicates': dups, 'past_unstarted': past, 'crewless': crewless}


@bp.route('/<int:plan_id>/health', methods=['GET'])
@jwt_required()
def check_week(plan_id):
    engineer_or_admin_required()
    from app.exceptions.api_exceptions import NotFoundError
    from app.utils.decorators import planning_today
    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")
    return jsonify({'status': 'success', 'data': week_health(plan, planning_today())}), 200
