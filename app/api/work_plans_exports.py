"""
Work plan exports: PDF, reports and email.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-11-29 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names:
these routes are registered on `work_plans.bp`, so `url_for('work_plans.X')`
and every address the web and phone call stay exactly as they were.
"""

import logging
from flask import request, jsonify, Response
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import WorkPlan
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.utils.decorators import get_current_user, get_language
from app.api.work_plans import bp, ai_service
from datetime import datetime, timedelta, date
from io import BytesIO

logger = logging.getLogger('app.api.work_plans')


def _parse_pdf_filters_from_body(body):
    """Extract filter dict from JSON body. Returns {} if no filters set."""
    if not body:
        return {}
    filters = {
        'days': body.get('days'),
        'berths': body.get('berths'),
        'work_centers': body.get('work_centers'),
        'job_types': body.get('job_types'),
    }
    # Strip empty values so the service treats them as "no filter"
    return {k: v for k, v in filters.items() if v}


def _parse_pdf_filters_from_query():
    """Extract filter dict from query string (comma-separated list values).
    Used for GET requests where we cannot accept a JSON body.
    Returns {} if no filters set."""
    def _split(val):
        if not val:
            return None
        return [v.strip() for v in val.split(',') if v.strip()]

    filters = {
        'days': _split(request.args.get('days')),
        'berths': _split(request.args.get('berths')),
        'work_centers': _split(request.args.get('work_centers')),
        'job_types': _split(request.args.get('job_types')),
    }
    return {k: v for k, v in filters.items() if v}


@bp.route('/<int:plan_id>/generate-pdf', methods=['POST'])
@jwt_required()
def generate_plan_pdf_now(plan_id):
    """Generate PDF for a plan synchronously (not background). Returns error details if it fails.

    Optional JSON body for filtering (all keys optional):
        days: ["2026-04-05", "2026-04-06"]     # ISO date list
        berths: ["east", "west"]               # any of: east, west
        work_centers: ["MECH", "ELEC"]         # any of: MECH, ELEC
        job_types: ["pm", "defect"]            # any of: pm, defect, inspection
    """
    user = get_current_user()
    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    try:
        # Log plan details for debugging
        days_info = []
        for d in plan.days:
            job_count = len(list(d.jobs))
            days_info.append(f"{d.date.isoformat()}: {job_count} jobs")
        logger.info(f"Generating PDF for plan {plan.id}: {len(plan.days)} days — {days_info}")

        lang = request.args.get('lang', 'en')
        filters = _parse_pdf_filters_from_body(request.get_json(silent=True) or {})
        from app.services.work_plan_pdf_service import WorkPlanPDFService
        pdf_file = WorkPlanPDFService.generate_plan_pdf(
            plan, language=lang, filters=filters or None,
        )
        if not pdf_file:
            return jsonify({'status': 'error', 'message': 'PDF generation returned None — check Cloudinary config'}), 500

        plan.pdf_file_id = pdf_file.id
        db.session.commit()

        return jsonify({
            'status': 'success',
            'message': f'PDF generated ({len(plan.days)} days)',
            'pdf_url': pdf_file.get_url(),
            'days_count': len(plan.days),
            'days_detail': days_info,
        }), 200
    except Exception as e:
        import traceback
        return jsonify({
            'status': 'error',
            'message': str(e),
            'traceback': traceback.format_exc()
        }), 500


@bp.route('/<int:plan_id>/download-pdf', methods=['GET'])
@jwt_required()
def download_plan_pdf(plan_id):
    """Generate and serve PDF directly with proper headers.
    No Cloudinary dependency — generates fresh PDF on demand.

    Optional query string filters (comma-separated values):
        ?days=2026-04-05,2026-04-06
        ?berths=east,west
        ?work_centers=MECH,ELEC
        ?job_types=pm,defect,inspection
    """

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        return jsonify({'status': 'error', 'message': 'Plan not found'}), 404

    # Generate PDF fresh (no Cloudinary) — applies filters inline
    from app.services.work_plan_pdf_service import (
        WorkPlanPDF,
        _apply_filters_to_jobs,
        _build_filter_note,
    )
    lang = request.args.get('lang', 'en')
    filters = _parse_pdf_filters_from_query() or None
    # Version stamp so the Render logs reveal which code version is live.
    # Bump the suffix on every PDF-service edit.
    logger.info(
        'PDF VERSION round4 download-pdf | plan_id=%s lang=%s filters=%s',
        plan_id, lang, bool(filters),
    )
    try:
        # Pre-compute filtered jobs per day (mirror of service logic)
        allowed_day_dates = set(filters['days']) if filters and filters.get('days') else None
        filtered_jobs_by_day = {}
        for day in plan.days:
            if allowed_day_dates is not None and day.date.strftime('%Y-%m-%d') not in allowed_day_dates:
                filtered_jobs_by_day[day.id] = []
                continue
            filtered_jobs_by_day[day.id] = _apply_filters_to_jobs(
                list(day.jobs) if day.jobs else [], filters,
            )

        filter_note = _build_filter_note(filters, lang) if filters else ''

        pdf = WorkPlanPDF(plan, language=lang)
        # Embed defect photo thumbnails when filters are active (per-day,
        # per-berth, etc.) — skipped for full-week PDFs to avoid downloading
        # hundreds of images.
        pdf.filters_active = bool(filters)
        pdf.add_cover_page(
            filtered_jobs_by_day=filtered_jobs_by_day if filters else None,
            filter_note=filter_note,
        )
        for day in sorted(plan.days, key=lambda d: d.date):
            day_jobs = filtered_jobs_by_day.get(day.id)
            if filters and not day_jobs:
                continue  # Skip empty days under active filters
            try:
                pdf.add_day_page(day, filtered_jobs=day_jobs)
            except Exception as e:
                logger.error(f"PDF day render error {day.date}: {e}")
                pdf.current_day_label = day.date.strftime('%A, %d %B %Y') + ' (ERROR)'
                pdf.current_day_stats = ''
                pdf.add_page()

        pdf_bytes = bytes(pdf.output())
        filename = 'work_plan_%s.pdf' % plan.week_start.strftime('%Y_%m_%d')

        return Response(
            pdf_bytes,
            mimetype='application/pdf',
            headers={
                'Content-Disposition': 'inline; filename="%s"' % filename,
                'Content-Type': 'application/pdf',
                'Cache-Control': 'no-cache',
            }
        )
    except Exception as e:
        logger.error(f"PDF generation failed: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/<int:plan_id>/pdf/day/<day_date>', methods=['GET'])
@jwt_required()
def download_day_pdf(plan_id, day_date):
    """
    Generate and download PDF for a specific day.
    """
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    lang = request.args.get('lang', 'en')
    from app.services.work_plan_pdf_service import WorkPlanPDFService
    pdf_file = WorkPlanPDFService.generate_day_pdf(plan, day_date, language=lang)

    if not pdf_file:
        raise ValidationError("Failed to generate PDF")

    return jsonify({
        'status': 'success',
        'pdf_url': pdf_file.get_url()
    }), 200


@bp.route('/email/test', methods=['POST'])
@jwt_required()
def test_email():
    """
    Send a test email to verify email configuration.
    Only admins can use this endpoint.
    """
    user = get_current_user()
    if user.role != 'admin':
        raise ForbiddenError("Only admins can test email configuration")

    data = request.get_json() or {}
    to_email = data.get('email', user.email)

    if not to_email:
        raise ValidationError("Email address required")

    from app.services.email_service import EmailService
    success = EmailService.send_test_email(to_email)

    return jsonify({
        'status': 'success' if success else 'error',
        'message': 'Test email sent' if success else 'Failed to send test email. Check email configuration.',
        'to': to_email
    }), 200 if success else 500


@bp.route('/email/recipients', methods=['GET'])
@jwt_required()
def get_email_recipients():
    """
    Get configured planning team email recipients.
    """
    user = get_current_user()
    if user.role not in ['admin', 'engineer']:
        raise ForbiddenError("Only admins and engineers can view email recipients")

    from app.services.email_service import EmailService
    recipients = EmailService.get_planning_recipients()

    return jsonify({
        'status': 'success',
        'recipients': recipients
    }), 200


# ==================== REPORTS ====================

@bp.route('/reports/performance', methods=['GET'])
@jwt_required()
def report_performance():
    """
    Get performance report.

    Query params:
        - period: weekly, monthly, quarterly (default monthly)
        - user_id: Specific user (optional)
    """
    user = get_current_user()

    period = request.args.get('period', 'monthly')
    user_id = request.args.get('user_id', type=int)

    result = ai_service.analyze_historical_performance(period)

    # Filter by user if specified
    if user_id and result.get('top_performers'):
        result['top_performers'] = [p for p in result['top_performers'] if p.get('user_id') == user_id]

    return jsonify({
        'status': 'success',
        'report': result
    }), 200


@bp.route('/reports/completion', methods=['GET'])
@jwt_required()
def report_completion():
    """
    Get completion report.

    Query params:
        - from: Start date (YYYY-MM-DD)
        - to: End date (YYYY-MM-DD)
    """
    user = get_current_user()

    from_date_str = request.args.get('from')
    to_date_str = request.args.get('to')

    if from_date_str:
        from_date = datetime.strptime(from_date_str, '%Y-%m-%d').date()
    else:
        from_date = date.today() - timedelta(days=30)

    if to_date_str:
        to_date = datetime.strptime(to_date_str, '%Y-%m-%d').date()
    else:
        to_date = date.today()

    # Get plans in date range
    plans = WorkPlan.query.filter(
        WorkPlan.week_start >= from_date,
        WorkPlan.week_end <= to_date
    ).all()

    report_data = []
    for plan in plans:
        total_jobs = sum(len(day.jobs) for day in plan.days)
        completed_jobs = sum(
            1 for day in plan.days for job in day.jobs
            if hasattr(job, 'tracking') and job.tracking and job.tracking.status == 'completed'
        )
        completion_rate = (completed_jobs / total_jobs * 100) if total_jobs > 0 else 0

        report_data.append({
            'plan_id': plan.id,
            'week_start': plan.week_start.isoformat(),
            'week_end': plan.week_end.isoformat(),
            'total_jobs': total_jobs,
            'completed_jobs': completed_jobs,
            'completion_rate': round(completion_rate, 1)
        })

    overall_total = sum(r['total_jobs'] for r in report_data)
    overall_completed = sum(r['completed_jobs'] for r in report_data)
    overall_rate = (overall_completed / overall_total * 100) if overall_total > 0 else 0

    return jsonify({
        'status': 'success',
        'period': {
            'from': from_date.isoformat(),
            'to': to_date.isoformat()
        },
        'plans': report_data,
        'overall': {
            'total_jobs': overall_total,
            'completed_jobs': overall_completed,
            'completion_rate': round(overall_rate, 1)
        }
    }), 200


@bp.route('/reports/time-accuracy', methods=['GET'])
@jwt_required()
def report_time_accuracy():
    """Get time estimation accuracy report."""
    user = get_current_user()

    issues = ai_service.detect_time_estimation_issues()

    return jsonify({
        'status': 'success',
        'estimation_issues': issues,
        'recommendations': [
            'Review and adjust time estimates for job types with high error rates',
            'Consider equipment-specific adjustments',
            'Train planners on accurate estimation techniques'
        ]
    }), 200


@bp.route('/reports/export/<int:plan_id>', methods=['GET'])
@jwt_required()
def export_plan_report(plan_id):
    """
    Export plan to Excel/CSV.

    Query params:
        - format: xlsx or csv (default xlsx)
    """
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    export_format = request.args.get('format', 'xlsx')
    language = get_language(user)

    # Build data for export
    rows = []
    for day in plan.days:
        for job in day.jobs:
            workers = ', '.join([a.user.full_name for a in job.assignments if a.user])
            materials_list = ', '.join([f"{m.material.name} ({m.quantity})" for m in job.materials if m.material])

            rows.append({
                'Day': day.date.strftime('%A'),
                'Date': day.date.isoformat(),
                'Job Type': job.job_type,
                'Equipment': job.equipment.name if job.equipment else '',
                'Berth': job.berth or '',
                'Description': job.description or '',
                'SAP Order': job.sap_order_number or '',
                'Estimated Hours': job.estimated_hours or 0,
                'Priority': job.priority,
                'Workers': workers,
                'Materials': materials_list
            })

    import pandas as pd
    df = pd.DataFrame(rows)

    output = BytesIO()

    if export_format == 'csv':
        df.to_csv(output, index=False)
        mimetype = 'text/csv'
        filename = f'work_plan_{plan.week_start}_export.csv'
    else:
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, sheet_name='Work Plan', index=False)
        mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        filename = f'work_plan_{plan.week_start}_export.xlsx'

    output.seek(0)

    return Response(
        output.getvalue(),
        mimetype=mimetype,
        headers={
            'Content-Disposition': f'attachment; filename={filename}'
        }
    )
