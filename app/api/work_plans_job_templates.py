"""
Job templates: list/create/get/update/delete, materials, checklist items, clone.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
Production holds 0 job templates (checked 2026-12-04).
"""

from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import JobTemplate, JobTemplateMaterial, JobTemplateChecklist, Material
from app.exceptions.api_exceptions import ValidationError, NotFoundError
from app.utils.decorators import get_current_user, get_language
from app.api.work_plans import bp, engineer_or_admin_required


# ==================== JOB TEMPLATES ====================

@bp.route('/templates', methods=['GET'])
@jwt_required()
def list_job_templates():
    """
    List job templates with optional filtering.

    Query params:
        - job_type: Filter by job type (pm, defect, inspection)
        - equipment_type: Filter by equipment type
        - active_only: Only active templates (default true)
    """
    user = get_current_user()
    language = get_language(user)

    job_type = request.args.get('job_type')
    equipment_type = request.args.get('equipment_type')
    active_only = request.args.get('active_only', 'true').lower() == 'true'

    query = JobTemplate.query

    if job_type:
        query = query.filter(JobTemplate.job_type == job_type)

    if equipment_type:
        query = query.filter(JobTemplate.equipment_type == equipment_type)

    if active_only:
        query = query.filter(JobTemplate.is_active == True)

    templates = query.order_by(JobTemplate.name).all()

    return jsonify({
        'status': 'success',
        'templates': [t.to_dict(language, include_materials=False, include_checklist=False) for t in templates],
        'count': len(templates)
    }), 200


@bp.route('/templates', methods=['POST'])
@jwt_required()
def create_job_template():
    """
    Create a new job template.

    Request body:
        {
            "name": "250 Hours PM",
            "name_ar": "صيانة 250 ساعة",
            "job_type": "pm",
            "equipment_id": null,
            "equipment_type": "RTG",
            "berth": "both",
            "estimated_hours": 4.0,
            "priority": "normal",
            "description": "Regular 250h maintenance",
            "recurrence_type": "weekly",
            "recurrence_day": 1,
            "default_team_size": 2,
            "required_certifications": ["electrical"]
        }
    """
    user = engineer_or_admin_required()
    data = request.get_json()

    if not data:
        raise ValidationError("Request body is required")

    if not data.get('name'):
        raise ValidationError("name is required")
    if not data.get('job_type'):
        raise ValidationError("job_type is required")
    if data.get('estimated_hours') is None:
        raise ValidationError("estimated_hours is required")

    template = JobTemplate(
        name=data['name'],
        name_ar=data.get('name_ar'),
        job_type=data['job_type'],
        equipment_id=data.get('equipment_id'),
        equipment_type=data.get('equipment_type'),
        berth=data.get('berth'),
        estimated_hours=float(data['estimated_hours']),
        priority=data.get('priority', 'normal'),
        description=data.get('description'),
        description_ar=data.get('description_ar'),
        recurrence_type=data.get('recurrence_type'),
        recurrence_day=data.get('recurrence_day'),
        default_team_size=data.get('default_team_size', 1),
        required_certifications=data.get('required_certifications'),
        is_active=True,
        created_by_id=user.id
    )

    db.session.add(template)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Job template created',
        'template': template.to_dict(user.language or 'en')
    }), 201


@bp.route('/templates/<int:id>', methods=['GET'])
@jwt_required()
def get_job_template(id):
    """Get a job template with materials and checklist."""
    user = get_current_user()
    language = get_language(user)

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    return jsonify({
        'status': 'success',
        'template': template.to_dict(language, include_materials=True, include_checklist=True)
    }), 200


@bp.route('/templates/<int:id>', methods=['PUT'])
@jwt_required()
def update_job_template(id):
    """Update a job template."""
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    # Update fields
    if 'name' in data:
        template.name = data['name']
    if 'name_ar' in data:
        template.name_ar = data['name_ar']
    if 'job_type' in data:
        template.job_type = data['job_type']
    if 'equipment_id' in data:
        template.equipment_id = data['equipment_id']
    if 'equipment_type' in data:
        template.equipment_type = data['equipment_type']
    if 'berth' in data:
        template.berth = data['berth']
    if 'estimated_hours' in data:
        template.estimated_hours = float(data['estimated_hours'])
    if 'priority' in data:
        template.priority = data['priority']
    if 'description' in data:
        template.description = data['description']
    if 'description_ar' in data:
        template.description_ar = data['description_ar']
    if 'recurrence_type' in data:
        template.recurrence_type = data['recurrence_type']
    if 'recurrence_day' in data:
        template.recurrence_day = data['recurrence_day']
    if 'default_team_size' in data:
        template.default_team_size = data['default_team_size']
    if 'required_certifications' in data:
        template.required_certifications = data['required_certifications']
    if 'is_active' in data:
        template.is_active = data['is_active']

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Job template updated',
        'template': template.to_dict(user.language or 'en')
    }), 200


@bp.route('/templates/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_job_template(id):
    """Delete a job template."""
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    db.session.delete(template)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Job template deleted'
    }), 200


@bp.route('/templates/<int:id>/materials', methods=['POST'])
@jwt_required()
def add_template_material(id):
    """
    Add a material to a template.

    Request body:
        {
            "material_id": 1,
            "quantity": 2.0,
            "is_optional": false
        }
    """
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    data = request.get_json()
    if not data or not data.get('material_id'):
        raise ValidationError("material_id is required")

    material = db.session.get(Material, data['material_id'])
    if not material:
        raise NotFoundError("Material not found")

    # Check if already exists
    existing = JobTemplateMaterial.query.filter_by(
        template_id=id,
        material_id=data['material_id']
    ).first()

    if existing:
        existing.quantity = data.get('quantity', existing.quantity)
        existing.is_optional = data.get('is_optional', existing.is_optional)
    else:
        tm = JobTemplateMaterial(
            template_id=id,
            material_id=data['material_id'],
            quantity=data.get('quantity', 1),
            is_optional=data.get('is_optional', False)
        )
        db.session.add(tm)

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Material added to template',
        'template': template.to_dict(user.language or 'en')
    }), 201


@bp.route('/templates/<int:id>/materials/<int:mat_id>', methods=['DELETE'])
@jwt_required()
def remove_template_material(id, mat_id):
    """Remove a material from a template."""
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    tm = db.session.get(JobTemplateMaterial, mat_id)
    if not tm or tm.template_id != id:
        raise NotFoundError("Material not found in this template")

    db.session.delete(tm)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Material removed from template'
    }), 200


@bp.route('/templates/<int:id>/checklist', methods=['POST'])
@jwt_required()
def add_template_checklist_item(id):
    """
    Add a checklist item to a template.

    Request body:
        {
            "item_code": "CHK-001",
            "question": "Check oil level",
            "question_ar": "فحص مستوى الزيت",
            "answer_type": "pass_fail",
            "is_required": true,
            "order_index": 1,
            "fail_action": "Report to supervisor"
        }
    """
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    data = request.get_json()
    if not data or not data.get('question'):
        raise ValidationError("question is required")

    # Get next order index if not provided
    if data.get('order_index') is None:
        max_order = db.session.query(db.func.max(JobTemplateChecklist.order_index)).filter_by(
            template_id=id
        ).scalar() or 0
        order_index = max_order + 1
    else:
        order_index = data['order_index']

    item = JobTemplateChecklist(
        template_id=id,
        item_code=data.get('item_code'),
        question=data['question'],
        question_ar=data.get('question_ar'),
        answer_type=data.get('answer_type', 'pass_fail'),
        is_required=data.get('is_required', True),
        order_index=order_index,
        fail_action=data.get('fail_action'),
        fail_action_ar=data.get('fail_action_ar')
    )

    db.session.add(item)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Checklist item added',
        'item': item.to_dict(user.language or 'en')
    }), 201


@bp.route('/templates/<int:id>/checklist/<int:item_id>', methods=['PUT'])
@jwt_required()
def update_template_checklist_item(id, item_id):
    """Update a checklist item."""
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    item = db.session.get(JobTemplateChecklist, item_id)
    if not item or item.template_id != id:
        raise NotFoundError("Checklist item not found in this template")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    if 'item_code' in data:
        item.item_code = data['item_code']
    if 'question' in data:
        item.question = data['question']
    if 'question_ar' in data:
        item.question_ar = data['question_ar']
    if 'answer_type' in data:
        item.answer_type = data['answer_type']
    if 'is_required' in data:
        item.is_required = data['is_required']
    if 'order_index' in data:
        item.order_index = data['order_index']
    if 'fail_action' in data:
        item.fail_action = data['fail_action']
    if 'fail_action_ar' in data:
        item.fail_action_ar = data['fail_action_ar']

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Checklist item updated',
        'item': item.to_dict(user.language or 'en')
    }), 200


@bp.route('/templates/<int:id>/checklist/<int:item_id>', methods=['DELETE'])
@jwt_required()
def delete_template_checklist_item(id, item_id):
    """Delete a checklist item."""
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    item = db.session.get(JobTemplateChecklist, item_id)
    if not item or item.template_id != id:
        raise NotFoundError("Checklist item not found in this template")

    db.session.delete(item)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Checklist item deleted'
    }), 200


@bp.route('/templates/<int:id>/clone', methods=['POST'])
@jwt_required()
def clone_job_template(id):
    """
    Clone a job template.

    Request body:
        {
            "new_name": "250 Hours PM - Copy",
            "new_name_ar": "صيانة 250 ساعة - نسخة"
        }
    """
    user = engineer_or_admin_required()

    template = db.session.get(JobTemplate, id)
    if not template:
        raise NotFoundError("Job template not found")

    data = request.get_json() or {}

    new_template = JobTemplate(
        name=data.get('new_name', f"{template.name} (Copy)"),
        name_ar=data.get('new_name_ar', f"{template.name_ar} (نسخة)" if template.name_ar else None),
        job_type=template.job_type,
        equipment_id=template.equipment_id,
        equipment_type=template.equipment_type,
        berth=template.berth,
        estimated_hours=template.estimated_hours,
        priority=template.priority,
        description=template.description,
        description_ar=template.description_ar,
        recurrence_type=template.recurrence_type,
        recurrence_day=template.recurrence_day,
        default_team_size=template.default_team_size,
        required_certifications=template.required_certifications,
        is_active=True,
        created_by_id=user.id
    )

    db.session.add(new_template)
    db.session.flush()

    # Clone materials
    for mat in template.materials:
        new_mat = JobTemplateMaterial(
            template_id=new_template.id,
            material_id=mat.material_id,
            quantity=mat.quantity,
            is_optional=mat.is_optional
        )
        db.session.add(new_mat)

    # Clone checklist items
    for item in template.checklist_items:
        new_item = JobTemplateChecklist(
            template_id=new_template.id,
            item_code=item.item_code,
            question=item.question,
            question_ar=item.question_ar,
            answer_type=item.answer_type,
            is_required=item.is_required,
            order_index=item.order_index,
            fail_action=item.fail_action,
            fail_action_ar=item.fail_action_ar
        )
        db.session.add(new_item)

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Template cloned',
        'template': new_template.to_dict(user.language or 'en')
    }), 201
