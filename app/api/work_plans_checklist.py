"""
Job checklists: read a job's checklist, answer an item, complete the checklist.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
No web or phone screen calls these, and production holds 0 checklist answers.
"""

from datetime import datetime
from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import JobChecklistResponse, JobTemplate, JobTemplateChecklist, WorkPlan, WorkPlanJob
from app.exceptions.api_exceptions import ValidationError, NotFoundError
from app.utils.decorators import get_current_user, get_language
from app.api.work_plans import bp


# ==================== JOB CHECKLISTS ====================

@bp.route('/<int:plan_id>/jobs/<int:job_id>/checklist', methods=['GET'])
@jwt_required()
def get_job_checklist(plan_id, job_id):
    """Get checklist for a job (from template)."""
    user = get_current_user()
    language = get_language(user)

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    # Get checklist items from job template if linked
    checklist_items = []
    if job.template_id:
        template = db.session.get(JobTemplate, job.template_id)
        if template:
            checklist_items = [item.to_dict(language) for item in template.checklist_items]

    # Get existing responses
    responses = JobChecklistResponse.query.filter_by(work_plan_job_id=job_id).all()
    response_map = {r.checklist_item_id: r.to_dict() for r in responses}

    # Merge items with responses
    for item in checklist_items:
        item['response'] = response_map.get(item['id'])

    return jsonify({
        'status': 'success',
        'job_id': job_id,
        'checklist_items': checklist_items,
        'responses': [r.to_dict() for r in responses],
        'total_items': len(checklist_items),
        'answered_items': len(responses)
    }), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/checklist/<int:item_id>/respond', methods=['POST'])
@jwt_required()
def respond_to_checklist_item(plan_id, job_id, item_id):
    """
    Submit a response to a checklist item.

    Request body:
        {
            "answer_value": "pass",
            "notes": "All good",
            "photo_file_id": 123
        }
    """
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    checklist_item = db.session.get(JobTemplateChecklist, item_id)
    if not checklist_item:
        raise NotFoundError("Checklist item not found")

    data = request.get_json()
    if not data or data.get('answer_value') is None:
        raise ValidationError("answer_value is required")

    # Check if response already exists
    existing = JobChecklistResponse.query.filter_by(
        work_plan_job_id=job_id,
        checklist_item_id=item_id
    ).first()

    answer_value = str(data['answer_value'])

    # Determine pass/fail status
    is_passed = None
    if checklist_item.answer_type in ('pass_fail', 'yes_no'):
        is_passed = answer_value.lower() in ('pass', 'yes', 'true', '1')

    if existing:
        existing.answer_value = answer_value
        existing.is_passed = is_passed
        existing.notes = data.get('notes', existing.notes)
        existing.photo_file_id = data.get('photo_file_id', existing.photo_file_id)
        existing.answered_by_id = user.id
        existing.answered_at = datetime.utcnow()
        response = existing
    else:
        response = JobChecklistResponse(
            work_plan_job_id=job_id,
            checklist_item_id=item_id,
            question=checklist_item.question,
            answer_type=checklist_item.answer_type,
            answer_value=answer_value,
            is_passed=is_passed,
            notes=data.get('notes'),
            photo_file_id=data.get('photo_file_id'),
            answered_by_id=user.id,
            answered_at=datetime.utcnow()
        )
        db.session.add(response)

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Response recorded',
        'response': response.to_dict()
    }), 200


@bp.route('/<int:plan_id>/jobs/<int:job_id>/checklist/complete', methods=['POST'])
@jwt_required()
def complete_job_checklist(plan_id, job_id):
    """Mark checklist as complete (validates all required items answered)."""
    user = get_current_user()

    plan = db.session.get(WorkPlan, plan_id)
    if not plan:
        raise NotFoundError("Work plan not found")

    job = db.session.get(WorkPlanJob, job_id)
    if not job or job.day.work_plan_id != plan_id:
        raise NotFoundError("Job not found in this plan")

    # Get required checklist items
    required_items = []
    if job.template_id:
        template = db.session.get(JobTemplate, job.template_id)
        if template:
            required_items = [item for item in template.checklist_items if item.is_required]

    # Get existing responses
    responses = JobChecklistResponse.query.filter_by(work_plan_job_id=job_id).all()
    answered_item_ids = {r.checklist_item_id for r in responses}

    # Check if all required items are answered
    missing_items = [item for item in required_items if item.id not in answered_item_ids]

    if missing_items:
        return jsonify({
            'status': 'error',
            'message': f'{len(missing_items)} required items not answered',
            'missing_items': [{'id': item.id, 'question': item.question} for item in missing_items],
            'is_complete': False
        }), 400

    # Check for any failed items
    failed_responses = [r for r in responses if r.is_passed == False]

    return jsonify({
        'status': 'success',
        'message': 'Checklist complete',
        'is_complete': True,
        'total_items': len(required_items),
        'answered_items': len(responses),
        'passed_items': len([r for r in responses if r.is_passed == True]),
        'failed_items': len(failed_responses),
        'failed_details': [{'item_id': r.checklist_item_id, 'question': r.question, 'notes': r.notes} for r in failed_responses]
    }), 200
