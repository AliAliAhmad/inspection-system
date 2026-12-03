"""
Work plan settings: capacity config, worker skills, equipment restrictions.

Moved out of app/api/work_plans.py unchanged (knot 4, option C, 2026-12-04 —
tasks/split-work-plans.md). Same blueprint, same URLs, same function names.
"""

from datetime import datetime
from flask import request, jsonify
from flask_jwt_extended import jwt_required
from app.extensions import db
from app.models import CapacityConfig, Equipment, EquipmentRestriction, User, WorkerSkill
from app.exceptions.api_exceptions import ValidationError, NotFoundError
from app.services.notification_service import NotificationService
from app.utils.decorators import get_current_user
from app.api.work_plans import bp, admin_required, engineer_or_admin_required


# ==================== CAPACITY CONFIG ====================

@bp.route('/capacity-config', methods=['GET'])
@jwt_required()
def list_capacity_configs():
    """List capacity configurations."""
    user = get_current_user()

    configs = CapacityConfig.query.filter_by(is_active=True).all()

    return jsonify({
        'status': 'success',
        'configs': [c.to_dict() for c in configs],
        'count': len(configs)
    }), 200


@bp.route('/capacity-config', methods=['POST'])
@jwt_required()
def create_capacity_config():
    """
    Create a capacity configuration.

    Request body:
        {
            "name": "Standard Day Shift",
            "role": "specialist",
            "shift": "day",
            "max_hours_per_day": 8,
            "max_jobs_per_day": 5,
            "min_rest_hours": 12,
            "overtime_threshold_hours": 8,
            "max_overtime_hours": 4,
            "break_duration_minutes": 60,
            "concurrent_jobs_allowed": 1
        }
    """
    user = admin_required()
    data = request.get_json()

    if not data or not data.get('name'):
        raise ValidationError("name is required")

    config = CapacityConfig(
        name=data['name'],
        role=data.get('role'),
        shift=data.get('shift'),
        max_hours_per_day=data.get('max_hours_per_day', 8),
        max_jobs_per_day=data.get('max_jobs_per_day', 5),
        min_rest_hours=data.get('min_rest_hours', 12),
        overtime_threshold_hours=data.get('overtime_threshold_hours', 8),
        max_overtime_hours=data.get('max_overtime_hours', 4),
        break_duration_minutes=data.get('break_duration_minutes', 60),
        concurrent_jobs_allowed=data.get('concurrent_jobs_allowed', 1),
        is_active=True
    )

    db.session.add(config)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Capacity config created',
        'config': config.to_dict()
    }), 201


@bp.route('/capacity-config/<int:id>', methods=['PUT'])
@jwt_required()
def update_capacity_config(id):
    """Update a capacity configuration."""
    user = admin_required()

    config = db.session.get(CapacityConfig, id)
    if not config:
        raise NotFoundError("Capacity config not found")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    if 'name' in data:
        config.name = data['name']
    if 'role' in data:
        config.role = data['role']
    if 'shift' in data:
        config.shift = data['shift']
    if 'max_hours_per_day' in data:
        config.max_hours_per_day = data['max_hours_per_day']
    if 'max_jobs_per_day' in data:
        config.max_jobs_per_day = data['max_jobs_per_day']
    if 'min_rest_hours' in data:
        config.min_rest_hours = data['min_rest_hours']
    if 'overtime_threshold_hours' in data:
        config.overtime_threshold_hours = data['overtime_threshold_hours']
    if 'max_overtime_hours' in data:
        config.max_overtime_hours = data['max_overtime_hours']
    if 'break_duration_minutes' in data:
        config.break_duration_minutes = data['break_duration_minutes']
    if 'concurrent_jobs_allowed' in data:
        config.concurrent_jobs_allowed = data['concurrent_jobs_allowed']
    if 'is_active' in data:
        config.is_active = data['is_active']

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Capacity config updated',
        'config': config.to_dict()
    }), 200


@bp.route('/capacity-config/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_capacity_config(id):
    """Delete a capacity configuration."""
    user = admin_required()

    config = db.session.get(CapacityConfig, id)
    if not config:
        raise NotFoundError("Capacity config not found")

    db.session.delete(config)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Capacity config deleted'
    }), 200


# ==================== WORKER SKILLS ====================

@bp.route('/skills', methods=['GET'])
@jwt_required()
def list_skills():
    """List all distinct skill names in the system."""
    user = get_current_user()

    skills = db.session.query(WorkerSkill.skill_name).distinct().all()

    return jsonify({
        'status': 'success',
        'skills': [s[0] for s in skills]
    }), 200


@bp.route('/skills/users/<int:user_id>', methods=['GET'])
@jwt_required()
def get_user_skills(user_id):
    """Get skills for a user."""
    user = get_current_user()

    target_user = db.session.get(User, user_id)
    if not target_user:
        raise NotFoundError("User not found")

    skills = WorkerSkill.query.filter_by(user_id=user_id).all()

    return jsonify({
        'status': 'success',
        'user_id': user_id,
        'skills': [s.to_dict() for s in skills]
    }), 200


@bp.route('/skills/users/<int:user_id>', methods=['POST'])
@jwt_required()
def add_user_skill(user_id):
    """
    Add a skill to a user.

    Request body:
        {
            "skill_name": "Electrical",
            "skill_level": 4,
            "certification_name": "Electrical Safety Certificate",
            "certification_number": "ESC-2024-001",
            "issued_date": "2024-01-15",
            "expiry_date": "2026-01-15",
            "issuing_authority": "Safety Authority",
            "document_file_id": 123
        }
    """
    user = engineer_or_admin_required()

    target_user = db.session.get(User, user_id)
    if not target_user:
        raise NotFoundError("User not found")

    data = request.get_json()
    if not data or not data.get('skill_name'):
        raise ValidationError("skill_name is required")

    # Check if already exists
    existing = WorkerSkill.query.filter_by(
        user_id=user_id,
        skill_name=data['skill_name']
    ).first()

    if existing:
        raise ValidationError(f"User already has skill '{data['skill_name']}'")

    skill = WorkerSkill(
        user_id=user_id,
        skill_name=data['skill_name'],
        skill_level=data.get('skill_level', 1),
        certification_name=data.get('certification_name'),
        certification_number=data.get('certification_number'),
        issued_date=datetime.strptime(data['issued_date'], '%Y-%m-%d').date() if data.get('issued_date') else None,
        expiry_date=datetime.strptime(data['expiry_date'], '%Y-%m-%d').date() if data.get('expiry_date') else None,
        issuing_authority=data.get('issuing_authority'),
        document_file_id=data.get('document_file_id'),
        is_verified=False
    )

    db.session.add(skill)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Skill added',
        'skill': skill.to_dict()
    }), 201


@bp.route('/skills/<int:skill_id>', methods=['PUT'])
@jwt_required()
def update_skill(skill_id):
    """Update a skill."""
    user = engineer_or_admin_required()

    skill = db.session.get(WorkerSkill, skill_id)
    if not skill:
        raise NotFoundError("Skill not found")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    if 'skill_name' in data:
        skill.skill_name = data['skill_name']
    if 'skill_level' in data:
        skill.skill_level = data['skill_level']
    if 'certification_name' in data:
        skill.certification_name = data['certification_name']
    if 'certification_number' in data:
        skill.certification_number = data['certification_number']
    if 'issued_date' in data:
        skill.issued_date = datetime.strptime(data['issued_date'], '%Y-%m-%d').date() if data['issued_date'] else None
    if 'expiry_date' in data:
        skill.expiry_date = datetime.strptime(data['expiry_date'], '%Y-%m-%d').date() if data['expiry_date'] else None
    if 'issuing_authority' in data:
        skill.issuing_authority = data['issuing_authority']
    if 'document_file_id' in data:
        skill.document_file_id = data['document_file_id']

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Skill updated',
        'skill': skill.to_dict()
    }), 200


@bp.route('/skills/<int:skill_id>', methods=['DELETE'])
@jwt_required()
def delete_skill(skill_id):
    """Delete a skill."""
    user = engineer_or_admin_required()

    skill = db.session.get(WorkerSkill, skill_id)
    if not skill:
        raise NotFoundError("Skill not found")

    db.session.delete(skill)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Skill deleted'
    }), 200


@bp.route('/skills/<int:skill_id>/verify', methods=['POST'])
@jwt_required()
def verify_skill(skill_id):
    """Verify a skill/certification."""
    user = admin_required()

    skill = db.session.get(WorkerSkill, skill_id)
    if not skill:
        raise NotFoundError("Skill not found")

    skill.is_verified = True
    skill.verified_by_id = user.id
    skill.verified_at = datetime.utcnow()

    db.session.commit()

    # Notify the user
    NotificationService.create_notification(
        user_id=skill.user_id,
        type='skill_verified',
        title='Skill Verified',
        message=f'Your skill "{skill.skill_name}" has been verified.',
        related_type='skill',
        related_id=skill.id
    )

    return jsonify({
        'status': 'success',
        'message': 'Skill verified',
        'skill': skill.to_dict()
    }), 200


# ==================== EQUIPMENT RESTRICTIONS ====================

@bp.route('/equipment-restrictions', methods=['GET'])
@jwt_required()
def list_equipment_restrictions():
    """
    List equipment restrictions.

    Query params:
        - equipment_id: Filter by equipment
        - active_only: Only active restrictions (default true)
    """
    user = get_current_user()

    equipment_id = request.args.get('equipment_id', type=int)
    active_only = request.args.get('active_only', 'true').lower() == 'true'

    query = EquipmentRestriction.query

    if equipment_id:
        query = query.filter(EquipmentRestriction.equipment_id == equipment_id)

    if active_only:
        query = query.filter(EquipmentRestriction.is_active == True)

    # The settings page's "filter by type" sent this and it was ignored
    # (2026-09-24 audit).
    restriction_type = (request.args.get('restriction_type') or '').strip()
    if restriction_type:
        query = query.filter(EquipmentRestriction.restriction_type == restriction_type)

    restrictions = query.all()

    return jsonify({
        'status': 'success',
        'restrictions': [r.to_dict() for r in restrictions],
        'count': len(restrictions)
    }), 200


@bp.route('/equipment-restrictions', methods=['POST'])
@jwt_required()
def add_equipment_restriction():
    """
    Add an equipment restriction.

    Request body:
        {
            "equipment_id": 1,
            "restriction_type": "blackout",
            "value": {"reason": "scheduled maintenance"},
            "reason": "Major overhaul scheduled",
            "start_date": "2026-02-15",
            "end_date": "2026-02-20",
            "is_permanent": false
        }
    """
    user = engineer_or_admin_required()
    data = request.get_json()

    if not data or not data.get('equipment_id'):
        raise ValidationError("equipment_id is required")
    if not data.get('restriction_type'):
        raise ValidationError("restriction_type is required")

    equipment = db.session.get(Equipment, data['equipment_id'])
    if not equipment:
        raise NotFoundError("Equipment not found")

    restriction = EquipmentRestriction(
        equipment_id=data['equipment_id'],
        restriction_type=data['restriction_type'],
        value=data.get('value'),
        reason=data.get('reason'),
        start_date=datetime.strptime(data['start_date'], '%Y-%m-%d').date() if data.get('start_date') else None,
        end_date=datetime.strptime(data['end_date'], '%Y-%m-%d').date() if data.get('end_date') else None,
        is_permanent=data.get('is_permanent', False),
        is_active=True,
        created_by_id=user.id
    )

    db.session.add(restriction)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Restriction added',
        'restriction': restriction.to_dict()
    }), 201


@bp.route('/equipment-restrictions/<int:id>', methods=['PUT'])
@jwt_required()
def update_equipment_restriction(id):
    """Update an equipment restriction."""
    user = engineer_or_admin_required()

    restriction = db.session.get(EquipmentRestriction, id)
    if not restriction:
        raise NotFoundError("Restriction not found")

    data = request.get_json()
    if not data:
        raise ValidationError("Request body is required")

    if 'restriction_type' in data:
        restriction.restriction_type = data['restriction_type']
    if 'value' in data:
        restriction.value = data['value']
    if 'reason' in data:
        restriction.reason = data['reason']
    if 'start_date' in data:
        restriction.start_date = datetime.strptime(data['start_date'], '%Y-%m-%d').date() if data['start_date'] else None
    if 'end_date' in data:
        restriction.end_date = datetime.strptime(data['end_date'], '%Y-%m-%d').date() if data['end_date'] else None
    if 'is_permanent' in data:
        restriction.is_permanent = data['is_permanent']
    if 'is_active' in data:
        restriction.is_active = data['is_active']

    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Restriction updated',
        'restriction': restriction.to_dict()
    }), 200


@bp.route('/equipment-restrictions/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_equipment_restriction(id):
    """Delete an equipment restriction."""
    user = engineer_or_admin_required()

    restriction = db.session.get(EquipmentRestriction, id)
    if not restriction:
        raise NotFoundError("Restriction not found")

    db.session.delete(restriction)
    db.session.commit()

    return jsonify({
        'status': 'success',
        'message': 'Restriction deleted'
    }), 200
