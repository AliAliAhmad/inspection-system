"""
Work plan AI routes (/ai/...): auto-schedule, suggest team, predictions,
checks, natural query, simulate, compare, voice handover.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Ali: "keep them all, just move" — no screen calls
them today; nothing about them changed. Same blueprint, same URLs and names.
"""

from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import JobTemplate, WorkPlan, WorkPlanAssignment, WorkPlanJob, WorkerSkill
from app.exceptions.api_exceptions import ValidationError, NotFoundError, ForbiddenError
from app.utils.decorators import get_current_user
from app.api.work_plans import bp, ai_service, create_plan_version, engineer_or_admin_required


# ==================== AI FEATURES ====================

@bp.route('/ai/auto-schedule/<int:plan_id>', methods=['POST'])
@jwt_required()
def ai_auto_schedule(plan_id):
    """
    AI auto-schedule jobs.

    Request body:
        {
            "options": {
                "priority_weight": 0.5,
                "balance_berths": true,
                "consider_skills": true,
                "minimize_travel": true
            }
        }
    """
    user = engineer_or_admin_required()
    from app.services.plan_agent.mode import refuse_if_ai_planning
    refuse_if_ai_planning()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    if plan.status == 'published':
        raise ForbiddenError("Cannot auto-schedule a published plan")

    data = request.get_json() or {}
    options = data.get('options', {})

    result = ai_service.auto_schedule_jobs(plan_id, options)

    # Apply the scheduled assignments if requested
    if data.get('apply', True) and result.get('scheduled'):
        for assignment_data in result['scheduled']:
            assignment = WorkPlanAssignment(
                work_plan_job_id=assignment_data['job_id'],
                user_id=assignment_data['user_id'],
                is_lead=True  # First assignment is lead
            )
            db.session.add(assignment)

        create_plan_version(plan, 'updated', f'AI auto-scheduled {len(result["scheduled"])} jobs', user.id)
        db.session.commit()

    return jsonify({
        'status': 'success',
        **result
    }), 200


@bp.route('/ai/suggest-team/<int:job_id>', methods=['GET'])
@jwt_required()
def ai_suggest_team(job_id):
    """AI suggest optimal team for a job."""
    user = get_current_user()

    job = db.session.get(WorkPlanJob, job_id)
    if not job:
        raise NotFoundError("Job not found")

    suggestions = ai_service.suggest_optimal_team(job_id)

    return jsonify({
        'status': 'success',
        'job_id': job_id,
        'suggestions': suggestions
    }), 200


@bp.route('/ai/optimize-sequence', methods=['POST'])
@jwt_required()
def ai_optimize_sequence():
    """
    Optimize job sequence for a worker.

    Request body:
        {
            "day_id": 1,
            "user_id": 5
        }
    """
    user = get_current_user()

    data = request.get_json()
    if not data or not data.get('day_id') or not data.get('user_id'):
        raise ValidationError("day_id and user_id are required")

    optimized = ai_service.optimize_job_sequence(data['day_id'], data['user_id'])

    return jsonify({
        'status': 'success',
        'optimized_sequence': optimized
    }), 200


@bp.route('/ai/balance-workload/<int:plan_id>', methods=['POST'])
@jwt_required()
def ai_balance_workload(plan_id):
    """Rebalance workload across workers."""
    user = engineer_or_admin_required()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    result = ai_service.balance_workload(plan_id)

    return jsonify({
        'status': 'success',
        **result
    }), 200


@bp.route('/ai/predict-duration', methods=['POST'])
@jwt_required()
def ai_predict_duration():
    """
    Predict job duration.

    Request body:
        {
            "job_type": "pm",
            "equipment_id": 1,
            "team_size": 2
        }
    """
    user = get_current_user()

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    prediction = ai_service.predict_job_duration(data)

    return jsonify({
        'status': 'success',
        **prediction
    }), 200


@bp.route('/ai/predict-delay/<int:job_id>', methods=['GET'])
@jwt_required()
def ai_predict_delay(job_id):
    """Predict delay risk for a job."""
    user = get_current_user()

    job = db.session.get(WorkPlanJob, job_id)
    if not job:
        raise NotFoundError("Job not found")

    prediction = ai_service.predict_delay_risk(job_id)

    return jsonify({
        'status': 'success',
        **prediction
    }), 200


@bp.route('/ai/predict-completion/<int:plan_id>', methods=['GET'])
@jwt_required()
def ai_predict_completion(plan_id):
    """Predict plan completion rate."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    prediction = ai_service.predict_completion_rate(plan_id)

    return jsonify({
        'status': 'success',
        **prediction
    }), 200


@bp.route('/ai/forecast-workload', methods=['GET'])
@jwt_required()
def ai_forecast_workload():
    """
    Forecast upcoming workload.

    Query params:
        - weeks_ahead: Number of weeks to forecast (default 4)
    """
    user = get_current_user()

    weeks_ahead = request.args.get('weeks_ahead', 4, type=int)
    weeks_ahead = min(weeks_ahead, 12)  # Max 12 weeks

    forecasts = ai_service.forecast_workload(weeks_ahead)

    return jsonify({
        'status': 'success',
        'forecasts': forecasts,
        'weeks_ahead': weeks_ahead
    }), 200


@bp.route('/ai/detect-anomalies/<int:plan_id>', methods=['GET'])
@jwt_required()
def ai_detect_anomalies(plan_id):
    """Detect schedule anomalies."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    anomalies = ai_service.detect_schedule_anomalies(plan_id)

    return jsonify({
        'status': 'success',
        'plan_id': plan_id,
        'anomalies': anomalies,
        'count': len(anomalies)
    }), 200


@bp.route('/ai/bottlenecks/<int:plan_id>', methods=['GET'])
@jwt_required()
def ai_identify_bottlenecks(plan_id):
    """Identify scheduling bottlenecks."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    bottlenecks = ai_service.identify_bottlenecks(plan_id)

    return jsonify({
        'status': 'success',
        'plan_id': plan_id,
        'bottlenecks': bottlenecks,
        'count': len(bottlenecks)
    }), 200


@bp.route('/ai/critical-path/<int:plan_id>', methods=['GET'])
@jwt_required()
def ai_critical_path(plan_id):
    """Calculate critical path."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    result = ai_service.calculate_critical_path(plan_id)

    return jsonify({
        'status': 'success',
        **result
    }), 200


@bp.route('/ai/live-status/<int:plan_id>', methods=['GET'])
@jwt_required()
def ai_live_status(plan_id):
    """Real-time plan status summary."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    status = ai_service.get_live_status_summary(plan_id)

    return jsonify({
        'status': 'success',
        **status
    }), 200


@bp.route('/ai/skill-gaps', methods=['GET'])
@jwt_required()
def ai_skill_gaps():
    """Get skill gap analysis."""
    user = get_current_user()

    gaps = ai_service.get_skill_gap_analysis()

    return jsonify({
        'status': 'success',
        'skill_gaps': gaps,
        'count': len(gaps)
    }), 200


@bp.route('/ai/efficiency-score', methods=['GET'])
@jwt_required()
def ai_efficiency_score():
    """
    Get efficiency score.

    Query params:
        - plan_id: For plan efficiency
        - user_id: For worker efficiency
    """
    user = get_current_user()

    plan_id = request.args.get('plan_id', type=int)
    user_id = request.args.get('user_id', type=int)

    if not plan_id and not user_id:
        raise ValidationError("Either plan_id or user_id is required")

    score = ai_service.calculate_efficiency_score(plan_id=plan_id, user_id=user_id)

    return jsonify({
        'status': 'success',
        **score
    }), 200


@bp.route('/ai/natural-query', methods=['POST'])
@jwt_required()
def ai_natural_query():
    """
    Natural language planning query.

    Request body:
        {
            "query": "Schedule pump maintenance for Monday"
        }
    """
    user = get_current_user()

    data = request.get_json()
    if not data or not data.get('query'):
        raise ValidationError("query is required")

    # Use OpenAI to interpret and respond
    try:
        result = ai_service.openai_service.analyze_report_text(
            f"Work planning query: {data['query']}\n\nInterpret this as a scheduling request and provide structured JSON response with: action, parameters, and suggested_steps."
        )

        return jsonify({
            'status': 'success',
            'query': data['query'],
            'interpretation': result,
            'suggestions': [
                "Based on your query, I recommend reviewing available jobs in the pool.",
                "Check worker availability for the requested day.",
                "Consider existing assignments to avoid conflicts."
            ]
        }), 200
    except Exception as e:
        return jsonify({
            'status': 'success',
            'query': data['query'],
            'interpretation': "Query received. Please use specific scheduling endpoints for actions.",
            'error_details': str(e)
        }), 200


@bp.route('/ai/simulate', methods=['POST'])
@jwt_required()
def ai_simulate():
    """
    Simulate a scheduling scenario.

    Request body:
        {
            "plan_id": 1,
            "scenario": {
                "type": "worker_absence",
                "params": {"user_id": 5}
            }
        }
    """
    user = get_current_user()

    data = request.get_json()
    if not data or not data.get('plan_id') or not data.get('scenario'):
        raise ValidationError("plan_id and scenario are required")

    plan = db.session.get(WorkPlan, data['plan_id'])
    if not plan:
        raise NotFoundError("Work plan not found")

    scenario = data['scenario']
    scenario_type = scenario.get('type')
    params = scenario.get('params', {})

    # Simulate based on scenario type
    if scenario_type == 'worker_absence':
        result = ai_service.real_time_reschedule({
            'event_type': 'absence',
            'affected_user_id': params.get('user_id'),
            'details': 'Simulated absence'
        })
    elif scenario_type == 'job_delay':
        result = ai_service.real_time_reschedule({
            'event_type': 'delay',
            'affected_job_id': params.get('job_id'),
            'details': 'Simulated delay'
        })
    else:
        result = {'message': 'Unknown scenario type', 'adjustments': [], 'notifications': []}

    return jsonify({
        'status': 'success',
        'scenario': scenario,
        'simulation_result': result
    }), 200


@bp.route('/ai/compare/<int:plan_a>/<int:plan_b>', methods=['GET'])
@jwt_required()
def ai_compare_plans(plan_a, plan_b):
    """Compare two plans."""
    user = get_current_user()

    plan_a_obj = db.session.get(WorkPlan, plan_a)
    plan_b_obj = db.session.get(WorkPlan, plan_b)

    if not plan_a_obj or not plan_b_obj:
        raise NotFoundError("One or both plans not found")

    # Calculate metrics for both plans
    def get_plan_metrics(plan):
        total_jobs = sum(len(day.jobs) for day in plan.days)
        total_hours = sum(sum(job.estimated_hours or 0 for job in day.jobs) for day in plan.days)
        assigned_jobs = sum(1 for day in plan.days for job in day.jobs if job.assignments)
        unique_workers = len(set(
            a.user_id for day in plan.days for job in day.jobs for a in job.assignments
        ))

        return {
            'plan_id': plan.id,
            'week_start': plan.week_start.isoformat(),
            'status': plan.status,
            'total_jobs': total_jobs,
            'total_hours': round(total_hours, 1),
            'assigned_jobs': assigned_jobs,
            'assignment_rate': round(assigned_jobs / total_jobs * 100, 1) if total_jobs > 0 else 0,
            'unique_workers': unique_workers
        }

    metrics_a = get_plan_metrics(plan_a_obj)
    metrics_b = get_plan_metrics(plan_b_obj)

    # Calculate differences
    differences = {
        'jobs_diff': metrics_b['total_jobs'] - metrics_a['total_jobs'],
        'hours_diff': round(metrics_b['total_hours'] - metrics_a['total_hours'], 1),
        'assignment_rate_diff': round(metrics_b['assignment_rate'] - metrics_a['assignment_rate'], 1),
        'workers_diff': metrics_b['unique_workers'] - metrics_a['unique_workers']
    }

    return jsonify({
        'status': 'success',
        'plan_a': metrics_a,
        'plan_b': metrics_b,
        'differences': differences
    }), 200


@bp.route('/ai/safety-check/<int:plan_id>', methods=['GET'])
@jwt_required()
def ai_safety_check(plan_id):
    """Check safety compliance for a plan."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    issues = []
    warnings = []

    # Check for required certifications
    for day in plan.days:
        for job in day.jobs:
            if job.template_id:
                template = db.session.get(JobTemplate, job.template_id)
                if template and template.required_certifications:
                    for assignment in job.assignments:
                        user_skills = WorkerSkill.query.filter_by(user_id=assignment.user_id).all()
                        skill_names = {s.skill_name.lower() for s in user_skills if s.is_verified and not s.is_expired}

                        for cert in template.required_certifications:
                            if cert.lower() not in skill_names:
                                issues.append({
                                    'type': 'missing_certification',
                                    'severity': 'error',
                                    'job_id': job.id,
                                    'user_id': assignment.user_id,
                                    'certification': cert,
                                    'description': f'Worker lacks required certification: {cert}'
                                })

    # Check for expired certifications
    for day in plan.days:
        for job in day.jobs:
            for assignment in job.assignments:
                expired_skills = WorkerSkill.query.filter_by(user_id=assignment.user_id).all()
                for skill in expired_skills:
                    if skill.is_expired:
                        warnings.append({
                            'type': 'expired_certification',
                            'severity': 'warning',
                            'job_id': job.id,
                            'user_id': assignment.user_id,
                            'skill': skill.skill_name,
                            'expired_date': skill.expiry_date.isoformat() if skill.expiry_date else None
                        })

    compliant = len(issues) == 0

    return jsonify({
        'status': 'success',
        'plan_id': plan_id,
        'compliant': compliant,
        'issues': issues,
        'warnings': warnings,
        'summary': {
            'issues_count': len(issues),
            'warnings_count': len(warnings)
        }
    }), 200


@bp.route('/ai/sla-check/<int:plan_id>', methods=['GET'])
@jwt_required()
def ai_sla_check(plan_id):
    """Check SLA compliance for a plan."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    violations = []
    at_risk = []

    for day in plan.days:
        for job in day.jobs:
            # Check overdue jobs
            if job.overdue_value and job.overdue_value > 0:
                violations.append({
                    'type': 'overdue',
                    'job_id': job.id,
                    'equipment': job.equipment.name if job.equipment else 'N/A',
                    'overdue_by': f"{job.overdue_value} {job.overdue_unit}",
                    'scheduled_for': day.date.isoformat()
                })

            # Check high priority jobs scheduled late in week
            if job.priority in ('urgent', 'high') and day.date.weekday() >= 3:
                at_risk.append({
                    'type': 'late_week_priority',
                    'job_id': job.id,
                    'priority': job.priority,
                    'scheduled_for': day.date.isoformat(),
                    'recommendation': 'Consider moving to earlier in the week'
                })

    compliant = len(violations) == 0

    return jsonify({
        'status': 'success',
        'plan_id': plan_id,
        'compliant': compliant,
        'violations': violations,
        'at_risk': at_risk,
        'summary': {
            'violations_count': len(violations),
            'at_risk_count': len(at_risk)
        }
    }), 200


@bp.route('/ai/transcribe-handover', methods=['POST'])
@jwt_required()
def ai_transcribe_handover():
    """
    Transcribe voice handover using multi-provider AI.
    Priority: Google Cloud → Gemini → Together AI → Groq → OpenAI

    Request body:
        {
            "audio_file_id": 123,
            "language_hint": "en"  # optional
        }
    """
    import os
    import tempfile
    import requests
    import logging as log
    from app.models.file import File

    from app.services.google_cloud_service import is_google_cloud_configured, get_speech_service as get_google_speech
    from app.services.gemini_service import is_gemini_configured, get_speech_service as get_gemini_speech
    from app.services.together_ai_service import is_together_configured, get_speech_service as get_together_speech
    from app.services.groq_service import is_groq_configured, get_speech_service as get_groq_speech
    from app.services.translation_service import TranslationService

    user = get_current_user()

    data = request.get_json()
    if not data or not data.get('audio_file_id'):
        raise ValidationError("audio_file_id is required")

    audio_file_id = data['audio_file_id']
    language_hint = data.get('language_hint', 'en')

    # Get the file record
    file_record = db.session.get(File, audio_file_id)
    if not file_record:
        raise NotFoundError("Audio file not found")

    if not file_record.file_path:
        raise ValidationError("Audio file has no URL")

    try:
        # Download audio from Cloudinary
        response = requests.get(file_record.file_path, timeout=30)
        if response.status_code != 200:
            raise ValidationError("Could not download audio file")

        audio_content = response.content

        # Create temp file
        suffix = '.wav'
        if file_record.original_name and '.' in file_record.original_name:
            suffix = '.' + file_record.original_name.rsplit('.', 1)[1].lower()

        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(audio_content)
            tmp_path = tmp.name

        try:
            result = None

            # Priority 1: Google Cloud
            if is_google_cloud_configured():
                log.getLogger(__name__).info("Using Google Cloud Speech-to-Text")
                speech_service = get_google_speech()
                result = speech_service.transcribe_file(tmp_path, language_hint)

            # Priority 2: Gemini
            elif is_gemini_configured():
                log.getLogger(__name__).info("Using Gemini Audio")
                speech_service = get_gemini_speech()
                result = speech_service.transcribe_file(tmp_path, language_hint)

            # Priority 3: Together AI
            elif is_together_configured():
                log.getLogger(__name__).info("Using Together AI Whisper")
                speech_service = get_together_speech()
                result = speech_service.transcribe_file(tmp_path, language_hint)

            # Priority 4: Groq
            elif is_groq_configured():
                log.getLogger(__name__).info("Using Groq Whisper")
                speech_service = get_groq_speech()
                result = speech_service.transcribe_file(tmp_path, language_hint)

            # Priority 5: OpenAI
            else:
                api_key = os.getenv('OPENAI_API_KEY')
                if api_key:
                    from openai import OpenAI
                    client = OpenAI(api_key=api_key)
                    with open(tmp_path, 'rb') as f:
                        transcript = client.audio.transcriptions.create(
                            model='whisper-1',
                            file=f,
                            response_format='text'
                        )
                    if transcript:
                        result = {'text': transcript.strip()}

            if not result or not result.get('text'):
                return jsonify({
                    'status': 'error',
                    'message': 'No AI transcription service configured',
                    'hint': 'Set GEMINI_API_KEY, GROQ_API_KEY, or OPENAI_API_KEY'
                }), 400

            # Process transcription
            text = result['text'].strip()

            # Check if provider returned bilingual
            if result.get('en') and result.get('ar'):
                en_text = result['en']
                ar_text = result['ar']
            else:
                translated = TranslationService.auto_translate(text)
                en_text = translated.get('en') or text
                ar_text = translated.get('ar') or text

            return jsonify({
                'status': 'success',
                'audio_file_id': audio_file_id,
                'transcription': {
                    'text': text,
                    'en': en_text,
                    'ar': ar_text,
                    'confidence': result.get('confidence', 0.95),
                    'language': result.get('detected_language', language_hint)
                }
            }), 200

        finally:
            os.unlink(tmp_path)

    except Exception as e:
        log.getLogger(__name__).error(f"Transcription failed: {e}")
        return jsonify({
            'status': 'error',
            'message': f'Transcription failed: {str(e)}'
        }), 500
